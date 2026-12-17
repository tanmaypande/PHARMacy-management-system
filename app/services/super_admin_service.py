import uuid
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.models.pharmacy import Pharmacy, Subscription, PlatformFeeTransaction, SupportTicket
from app.models.user import User, AuditLog, UserSession
from app.models.sale import Sale
from app.models.medicine import Medicine
from app.models.batch import MedicineBatch
from app.repositories.pharmacy_repository import PharmacyRepository
from app.repositories.user_repository import UserRepository
from app.repositories.support_ticket_repository import SupportTicketRepository
from app.repositories.audit_repository import AuditRepository
from app.core.security import hash_password
from app.core.validators import validate_indian_mobile, validate_email_address


VALID_PLATFORM_FEE_TYPES = {"subscription", "registration", "platform_usage", "other"}
VALID_PLATFORM_FEE_STATUSES = {
    "paid",
    "partially_refunded",
    "pending",
    "failed",
    "cancelled",
    "refunded",
    "reversed",
}


class SuperAdminService:
    def __init__(self, db: Session):
        self.db = db
        self.pharmacy_repo = PharmacyRepository(db)
        self.user_repo = UserRepository(db)
        self.ticket_repo = SupportTicketRepository(db)
        self.audit_repo = AuditRepository(db)

    @staticmethod
    def resolve_date_range(date_range: Optional[str] = "all_time") -> tuple[str, Optional[datetime]]:
        """Normalize date_range filter and return (normalized_key, start_datetime_utc_or_None)."""
        raw = (date_range or "all_time").strip().lower().replace(" ", "_")
        aliases = {
            "today": "today",
            "this_week": "this_week",
            "week": "this_week",
            "this_month": "this_month",
            "month": "this_month",
            "this_year": "this_year",
            "year": "this_year",
            "all_time": "all_time",
            "all": "all_time",
        }
        norm = aliases.get(raw, "all_time")
        if norm == "all_time":
            return norm, None

        now_local = datetime.now().astimezone()
        start_today = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
        if norm == "today":
            start_local = start_today
        elif norm == "this_week":
            start_local = start_today - timedelta(days=start_today.weekday())
        elif norm == "this_month":
            start_local = start_today.replace(day=1)
        elif norm == "this_year":
            start_local = start_today.replace(month=1, day=1)
        else:
            return "all_time", None
        return norm, start_local.astimezone(timezone.utc)

    @staticmethod
    def _net_platform_fee(tx: PlatformFeeTransaction) -> tuple[Decimal, Decimal]:
        """Return (net_collected, refunded_amount) for a PlatformFeeTransaction."""
        status = (tx.payment_status or "").strip().lower()
        amt = max(Decimal("0.00"), Decimal(str(tx.amount or 0)))
        ref_amt = min(amt, max(Decimal("0.00"), Decimal(str(tx.refunded_amount or 0))))

        if status in ("paid", "partially_refunded"):
            net = max(Decimal("0.00"), amt - ref_amt)
            return net, ref_amt
        if status == "refunded":
            full_ref = ref_amt if ref_amt > Decimal("0.00") else amt
            return Decimal("0.00"), full_ref
        return Decimal("0.00"), Decimal("0.00")

    def calculate_platform_revenue_metrics(self, start_dt: Optional[datetime] = None) -> Dict[str, Any]:
        """
        Calculate TQM System Revenue strictly from PlatformFeeTransaction records.
        Only confirmed paid / partially refunded net fees contribute to Total System Revenue.
        Pending, failed, cancelled, refunded, and reversed transactions are excluded from collected revenue.
        """
        q = self.db.query(PlatformFeeTransaction)
        if start_dt is not None:
            eff_ts = func.coalesce(PlatformFeeTransaction.paid_at, PlatformFeeTransaction.created_at)
            q = q.filter(eff_ts >= start_dt)
        txs = q.all()

        sub_fees = Decimal("0.00")
        reg_fees = Decimal("0.00")
        usage_fees = Decimal("0.00")
        other_fees = Decimal("0.00")
        pending_amt = Decimal("0.00")
        refunded_amt = Decimal("0.00")
        paid_cnt = 0
        pending_cnt = 0
        refunded_cnt = 0

        for tx in txs:
            status = (tx.payment_status or "").strip().lower()
            ftype = (tx.fee_type or "other").strip().lower()
            amt = max(Decimal("0.00"), Decimal(str(tx.amount or 0)))
            net, ref = self._net_platform_fee(tx)

            if status in ("paid", "partially_refunded"):
                if ftype == "subscription":
                    sub_fees += net
                elif ftype == "registration":
                    reg_fees += net
                elif ftype == "platform_usage":
                    usage_fees += net
                else:
                    other_fees += net
                if net > Decimal("0.00"):
                    paid_cnt += 1
                if ref > Decimal("0.00"):
                    refunded_amt += ref
                    refunded_cnt += 1
            elif status == "refunded":
                refunded_amt += ref
                refunded_cnt += 1
            elif status == "pending":
                pending_amt += amt
                pending_cnt += 1

        other_total = usage_fees + other_fees
        total_sys_rev = sub_fees + reg_fees + other_total

        return {
            "total_system_revenue": float(total_sys_rev),
            "subscription_fees": float(sub_fees),
            "registration_fees": float(reg_fees),
            "platform_usage_fees": float(usage_fees),
            "other_platform_fees": float(other_fees),
            "other_fees_total": float(other_total),
            "pending_platform_payments": float(pending_amt),
            "refunded_platform_fees": float(refunded_amt),
            "paid_transactions_count": paid_cnt,
            "pending_transactions_count": pending_cnt,
            "refunded_transactions_count": refunded_cnt,
        }

    def get_dashboard_metrics(self, date_range: Optional[str] = "all_time") -> Dict[str, Any]:
        norm_range, start_dt = self.resolve_date_range(date_range)

        total_pharmacies = self.pharmacy_repo.count_total()
        active_pharmacies = self.pharmacy_repo.count_active()
        suspended_pharmacies = self.pharmacy_repo.count_suspended()
        pending_pharmacies = self.db.query(Pharmacy).filter(Pharmacy.status == "pending").count()
        total_users = self.db.query(User).count()
        total_subscriptions = self.db.query(Subscription).count()
        open_tickets = self.ticket_repo.count_open()

        # TQM Platform Revenue (strictly platform fees collected by TQM — NEVER pharmacy medicine sales)
        platform_rev = self.calculate_platform_revenue_metrics(start_dt=start_dt)

        # Pharmacy Retail Sales (tracked separately, never mixed into System Revenue)
        sales_q = self.db.query(Sale)
        paid_sales_q = self.db.query(func.coalesce(func.sum(Sale.total_amount), Decimal("0.00"))).filter(
            Sale.payment_status == "Paid"
        )
        if start_dt is not None:
            sales_q = sales_q.filter(Sale.created_at >= start_dt)
            paid_sales_q = paid_sales_q.filter(Sale.created_at >= start_dt)
        total_transactions = sales_q.count()
        total_pharmacy_sales = paid_sales_q.scalar() or Decimal("0.00")

        total_medicines = self.db.query(Medicine).filter(Medicine.is_active == True).count()
        total_stock_units = (
            self.db.query(func.coalesce(func.sum(MedicineBatch.quantity), 0))
            .filter(MedicineBatch.is_active == True)
            .scalar() or 0
        )

        # Registration stats by plan
        plan_rows = (
            self.db.query(Pharmacy.subscription_plan, func.count(Pharmacy.id))
            .group_by(Pharmacy.subscription_plan)
            .all()
        )
        registration_stats = [{"plan": p, "count": c} for p, c in plan_rows]

        recent_logs = (
            self.db.query(AuditLog)
            .order_by(AuditLog.timestamp.desc())
            .limit(15)
            .all()
        )

        return {
            "date_range": norm_range,
            "total_registered_pharmacies": total_pharmacies,
            "active_pharmacies": active_pharmacies,
            "suspended_pharmacies": suspended_pharmacies,
            "pending_pharmacies": pending_pharmacies,
            "total_system_users": total_users,
            "total_active_subscriptions": total_subscriptions,
            "pending_support_tickets": open_tickets,
            "total_system_transactions": int(total_transactions),
            "total_system_revenue": platform_rev["total_system_revenue"],
            "system_wide_revenue": platform_rev["total_system_revenue"],
            "system_revenue_breakdown": platform_rev,
            "total_pharmacy_sales": float(total_pharmacy_sales),
            "total_system_medicines": int(total_medicines),
            "total_system_stock_units": int(total_stock_units),
            "registration_stats": registration_stats,
            "recent_audit_trail": [
                {
                    "timestamp": l.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                    "username": l.username,
                    "action": l.action,
                    "entity_type": l.entity_type,
                    "details": l.details
                }
                for l in recent_logs
            ]
        }

    def get_system_analytics(self, date_range: Optional[str] = "all_time") -> Dict[str, Any]:
        """System-wide platform fee telemetry & separate per-pharmacy sales performance."""
        norm_range, start_dt = self.resolve_date_range(date_range)
        pharmacies = self.pharmacy_repo.list_all()
        breakdown = []
        for p in pharmacies:
            sale_q = self.db.query(func.coalesce(func.sum(Sale.total_amount), Decimal("0.00"))).filter(
                Sale.pharmacy_id == p.id, Sale.payment_status == "Paid"
            )
            tx_q = self.db.query(Sale).filter(Sale.pharmacy_id == p.id)
            if start_dt is not None:
                sale_q = sale_q.filter(Sale.created_at >= start_dt)
                tx_q = tx_q.filter(Sale.created_at >= start_dt)

            rev = sale_q.scalar() or Decimal("0.00")
            tx_cnt = tx_q.count()
            med_cnt = self.db.query(Medicine).filter(Medicine.pharmacy_id == p.id, Medicine.is_active == True).count()
            user_cnt = self.db.query(User).filter(User.pharmacy_id == p.id).count()

            fee_q = self.db.query(PlatformFeeTransaction).filter(PlatformFeeTransaction.pharmacy_id == p.id)
            if start_dt is not None:
                eff_ts = func.coalesce(PlatformFeeTransaction.paid_at, PlatformFeeTransaction.created_at)
                fee_q = fee_q.filter(eff_ts >= start_dt)
            platform_fees_paid = sum((self._net_platform_fee(ft)[0] for ft in fee_q.all()), Decimal("0.00"))

            breakdown.append({
                "pharmacy_id": str(p.id),
                "name": p.name,
                "license_number": p.license_number,
                "status": p.status,
                "plan": p.subscription_plan,
                "pharmacy_sales": float(rev),
                "revenue": float(rev),
                "platform_fees_paid": float(platform_fees_paid),
                "transactions": int(tx_cnt),
                "medicines": int(med_cnt),
                "users": int(user_cnt),
            })

        # Monthly Pharmacy Registration Growth
        reg_buckets: Dict[str, int] = {}
        for p in pharmacies:
            if p.created_at:
                m = p.created_at.strftime("%Y-%m")
                reg_buckets[m] = reg_buckets.get(m, 0) + 1
        registration_growth = [{"month": k, "count": v} for k, v in sorted(reg_buckets.items())[-12:]]

        # Monthly TQM Platform Revenue Trend (strictly PlatformFeeTransaction, NOT pharmacy sales)
        rev_buckets: Dict[str, float] = {}
        fee_q_all = self.db.query(PlatformFeeTransaction).filter(
            PlatformFeeTransaction.payment_status.in_(["paid", "partially_refunded"])
        )
        if start_dt is not None:
            eff_ts = func.coalesce(PlatformFeeTransaction.paid_at, PlatformFeeTransaction.created_at)
            fee_q_all = fee_q_all.filter(eff_ts >= start_dt)
        for ft in fee_q_all.all():
            net, _ = self._net_platform_fee(ft)
            dt = ft.paid_at or ft.created_at
            if dt and net > Decimal("0.00"):
                m = dt.strftime("%Y-%m")
                rev_buckets[m] = rev_buckets.get(m, 0.0) + float(net)
        revenue_trend = [{"month": k, "revenue": v} for k, v in sorted(rev_buckets.items())[-12:]]

        # Monthly User Growth Analytics
        user_buckets: Dict[str, int] = {}
        for (dt,) in self.db.query(User.created_at).all():
            if dt:
                m = dt.strftime("%Y-%m")
                user_buckets[m] = user_buckets.get(m, 0) + 1
        user_growth = [{"month": k, "count": v} for k, v in sorted(user_buckets.items())[-12:]]

        recent_pharmacies = [
            {
                "id": str(p.id),
                "name": p.name,
                "owner_name": p.owner_name,
                "status": p.status,
                "subscription_plan": p.subscription_plan,
                "created_at": p.created_at.strftime("%Y-%m-%d") if p.created_at else "",
            }
            for p in sorted(pharmacies, key=lambda x: x.created_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)[:6]
        ]

        pending_approvals = [
            {
                "id": str(p.id),
                "name": p.name,
                "license_number": p.license_number,
                "owner_name": p.owner_name,
                "status": p.status,
                "subscription_plan": p.subscription_plan,
            }
            for p in pharmacies if (p.status or "").lower() == "pending"
        ]

        return {
            "date_range": norm_range,
            "pharmacy_performance": breakdown,
            "registration_growth": registration_growth,
            "revenue_trend": revenue_trend,
            "user_growth": user_growth,
            "recent_pharmacies": recent_pharmacies,
            "pending_approvals": pending_approvals,
            "summary": self.get_dashboard_metrics(date_range=norm_range)
        }

    def list_pharmacies(self) -> List[Dict[str, Any]]:
        pharmacies = self.pharmacy_repo.list_all()
        result = []
        for p in pharmacies:
            latest_sub = p.subscriptions[0] if p.subscriptions else None
            result.append({
                "id": str(p.id),
                "name": p.name,
                "license_number": p.license_number,
                "owner_name": p.owner_name,
                "phone": p.phone,
                "email": p.email,
                "address": p.address or "",
                "status": p.status,
                "subscription_plan": p.subscription_plan,
                "subscription_status": latest_sub.status if latest_sub else "N/A",
                "created_at": p.created_at.strftime("%Y-%m-%d")
            })
        return result

    def register_pharmacy(
        self,
        name: str,
        license_number: str,
        owner_name: str,
        phone: str,
        email: str,
        address: str,
        subscription_plan: str,
        owner_username: str,
        owner_password: str,
        actor_username: str = "superadmin",
        registration_fee: float = 0.0,
    ) -> Dict[str, Any]:
        existing_p = self.pharmacy_repo.get_by_license(license_number.strip())
        if existing_p:
            raise ValueError(f"Pharmacy with license '{license_number}' is already registered.")

        existing_user = self.user_repo.get_by_username(owner_username.strip())
        if existing_user:
            raise ValueError(f"Username '{owner_username}' already exists.")

        clean_phone = validate_indian_mobile(phone, required=True, field_label="Registered phone")
        clean_email = validate_email_address(email, required=True, field_label="Correspondence email")

        pharmacy = Pharmacy(
            name=name.strip(),
            license_number=license_number.strip(),
            owner_name=owner_name.strip(),
            phone=clean_phone,
            email=clean_email,
            address=address.strip(),
            status="active",
            subscription_plan=subscription_plan
        )
        created_pharmacy = self.pharmacy_repo.create(pharmacy)

        now = datetime.now(timezone.utc)
        sub_price = Decimal("299.00") if subscription_plan == "Enterprise" else Decimal("149.00")
        sub = Subscription(
            pharmacy_id=created_pharmacy.id,
            plan_name=subscription_plan,
            status="active",
            price=sub_price,
            billing_cycle="annual",
            start_date=now,
            end_date=now + timedelta(days=365)
        )
        created_sub = self.pharmacy_repo.create_subscription(sub)

        # Record initial subscription fee in PlatformFeeTransaction ledger
        sub_tx = PlatformFeeTransaction(
            pharmacy_id=created_pharmacy.id,
            subscription_id=created_sub.id,
            transaction_reference=f"PLT-SUB-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}",
            fee_type="subscription",
            amount=sub_price,
            refunded_amount=Decimal("0.00"),
            payment_status="paid",
            payment_method="Bank Transfer",
            description=f"Initial {subscription_plan} annual subscription fee",
            paid_at=now,
            created_at=now,
            recorded_by=actor_username,
        )
        self.db.add(sub_tx)
        if registration_fee and Decimal(str(registration_fee)) > Decimal("0.00"):
            reg_tx = PlatformFeeTransaction(
                pharmacy_id=created_pharmacy.id,
                subscription_id=created_sub.id,
                transaction_reference=f"PLT-REG-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}",
                fee_type="registration",
                amount=Decimal(str(registration_fee)),
                refunded_amount=Decimal("0.00"),
                payment_status="paid",
                payment_method="Bank Transfer",
                description="Pharmacy onboarding registration fee",
                paid_at=now,
                created_at=now,
                recorded_by=actor_username,
            )
            self.db.add(reg_tx)
        self.db.commit()

        owner_user = User(
            username=owner_username.strip(),
            hashed_password=hash_password(owner_password),
            full_name=owner_name.strip(),
            role="owner",
            pharmacy_id=created_pharmacy.id,
            email=clean_email,
            phone=clean_phone,
            is_active=True
        )
        self.user_repo.create(owner_user)

        self.audit_repo.log_action(
            actor_username,
            "REGISTER_PHARMACY",
            "Pharmacy",
            str(created_pharmacy.id),
            f"Onboarded pharmacy '{name}' with owner account '{owner_username}'",
            pharmacy_id=created_pharmacy.id
        )

        return {
            "pharmacy_id": str(created_pharmacy.id),
            "name": created_pharmacy.name,
            "license_number": created_pharmacy.license_number,
            "owner_username": owner_user.username,
            "status": created_pharmacy.status
        }

    def set_pharmacy_status(
        self,
        pharmacy_id: str,
        new_status: str,
        actor_username: str = "superadmin"
    ) -> Dict[str, Any]:
        p = self.pharmacy_repo.get_by_id(uuid.UUID(pharmacy_id))
        if not p:
            raise ValueError("Pharmacy not found.")

        allowed = {"active", "suspended", "rejected", "inactive", "pending"}
        clean_status = new_status.strip().lower()
        if clean_status not in allowed:
            raise ValueError(f"Invalid pharmacy status '{new_status}'.")

        p.status = clean_status
        updated = self.pharmacy_repo.update(p)

        is_active_flag = clean_status == "active"
        self.db.query(User).filter(User.pharmacy_id == p.id).update({"is_active": is_active_flag})
        if not is_active_flag:
            user_ids = [u.id for u in self.db.query(User).filter(User.pharmacy_id == p.id).all()]
            if user_ids:
                self.db.query(UserSession).filter(UserSession.user_id.in_(user_ids)).update(
                    {"is_revoked": True}, synchronize_session=False
                )
        self.db.commit()

        self.audit_repo.log_action(
            actor_username,
            "UPDATE_PHARMACY_STATUS",
            "Pharmacy",
            str(p.id),
            f"Pharmacy '{p.name}' status changed to {p.status}",
            pharmacy_id=p.id
        )
        return {"id": str(p.id), "name": p.name, "status": p.status}

    def toggle_pharmacy_status(self, pharmacy_id: str, actor_username: str = "superadmin") -> Dict[str, Any]:
        p = self.pharmacy_repo.get_by_id(uuid.UUID(pharmacy_id))
        if not p:
            raise ValueError("Pharmacy not found.")
        next_status = "suspended" if p.status == "active" else "active"
        return self.set_pharmacy_status(pharmacy_id, next_status, actor_username=actor_username)

    def list_subscriptions(self) -> List[Dict[str, Any]]:
        subs = self.pharmacy_repo.list_subscriptions()
        return [
            {
                "id": str(s.id),
                "pharmacy_id": str(s.pharmacy_id),
                "pharmacy_name": s.pharmacy.name if s.pharmacy else "Unknown",
                "license_number": s.pharmacy.license_number if s.pharmacy else "N/A",
                "plan_name": s.plan_name,
                "status": s.status,
                "price": float(s.price),
                "billing_cycle": s.billing_cycle,
                "start_date": s.start_date.strftime("%Y-%m-%d"),
                "end_date": s.end_date.strftime("%Y-%m-%d")
            }
            for s in subs
        ]

    def update_subscription(
        self,
        subscription_id: str,
        plan_name: Optional[str] = None,
        status: Optional[str] = None,
        billing_cycle: Optional[str] = None,
        price: Optional[float] = None,
        actor_username: str = "superadmin"
    ) -> Dict[str, Any]:
        sub = self.db.query(Subscription).filter(Subscription.id == uuid.UUID(subscription_id)).first()
        if not sub:
            raise ValueError("Subscription not found.")
        if plan_name:
            sub.plan_name = plan_name.strip()
            if sub.pharmacy:
                sub.pharmacy.subscription_plan = sub.plan_name
        if status:
            sub.status = status.strip().lower()
        if billing_cycle:
            sub.billing_cycle = billing_cycle.strip().lower()
        if price is not None:
            sub.price = Decimal(str(price))
        self.db.commit()
        self.audit_repo.log_action(
            actor_username,
            "UPDATE_SUBSCRIPTION",
            "Subscription",
            str(sub.id),
            f"Updated plan={sub.plan_name}, status={sub.status}",
            pharmacy_id=sub.pharmacy_id
        )
        return {
            "id": str(sub.id),
            "plan_name": sub.plan_name,
            "status": sub.status,
            "price": float(sub.price)
        }

    def list_support_tickets(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        tickets = self.ticket_repo.list_tickets(status=status)
        return [
            {
                "id": str(t.id),
                "ticket_number": t.ticket_number,
                "pharmacy_name": t.pharmacy.name if t.pharmacy else "Customer / General",
                "sender_name": t.sender_name,
                "sender_email": t.sender_email,
                "subject": t.subject,
                "message": t.message,
                "priority": t.priority,
                "status": t.status,
                "response": t.response or "",
                "created_at": t.created_at.strftime("%Y-%m-%d %H:%M")
            }
            for t in tickets
        ]

    def reply_support_ticket(
        self,
        ticket_id: str,
        response: str,
        status: str = "Resolved",
        actor_username: str = "superadmin"
    ) -> Dict[str, Any]:
        ticket = self.ticket_repo.get_by_id(uuid.UUID(ticket_id))
        if not ticket:
            raise ValueError("Ticket not found.")
        from app.models.pharmacy import SupportTicketMessage
        clean_resp = response.strip()
        ticket.response = clean_resp
        ticket.replied_by = actor_username
        ticket.replied_at = datetime.now(timezone.utc)
        ticket.status = status
        ticket.is_read_by_pharmacy = True
        ticket.is_read_by_customer = False
        self.db.add(
            SupportTicketMessage(
                ticket_id=ticket.id,
                sender_role="super_admin",
                sender_name=actor_username,
                sender_username=actor_username,
                body=clean_resp,
            )
        )
        updated = self.ticket_repo.update(ticket)
        self.audit_repo.log_action(
            actor_username,
            "REPLY_TICKET",
            "SupportTicket",
            str(ticket.id),
            f"Responded to ticket {ticket.ticket_number} (status={status})",
            pharmacy_id=ticket.pharmacy_id
        )
        return {"id": str(updated.id), "ticket_number": updated.ticket_number, "status": updated.status}

    def _serialize_platform_fee(self, tx: PlatformFeeTransaction, pharm_names: Optional[Dict[uuid.UUID, str]] = None) -> Dict[str, Any]:
        net, ref = self._net_platform_fee(tx)
        pname = "Unknown Pharmacy"
        if pharm_names is not None and tx.pharmacy_id in pharm_names:
            pname = pharm_names[tx.pharmacy_id]
        elif tx.pharmacy:
            pname = tx.pharmacy.name
        eff_dt = tx.paid_at or tx.created_at
        return {
            "id": str(tx.id),
            "pharmacy_id": str(tx.pharmacy_id),
            "pharmacy_name": pname,
            "subscription_id": str(tx.subscription_id) if tx.subscription_id else None,
            "transaction_reference": tx.transaction_reference,
            "fee_type": tx.fee_type,
            "amount": float(tx.amount),
            "refunded_amount": float(ref),
            "net_amount": float(net),
            "payment_status": tx.payment_status,
            "payment_method": tx.payment_method or "—",
            "description": tx.description or "",
            "paid_at": tx.paid_at.isoformat() if tx.paid_at else None,
            "created_at": tx.created_at.strftime("%Y-%m-%d %H:%M") if tx.created_at else "",
            "effective_date": eff_dt.strftime("%Y-%m-%d %H:%M") if eff_dt else "",
            "recorded_by": tx.recorded_by,
        }

    def list_platform_fees(
        self,
        date_range: Optional[str] = "all_time",
        status: Optional[str] = None,
        fee_type: Optional[str] = None,
        pharmacy_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        _, start_dt = self.resolve_date_range(date_range)
        q = self.db.query(PlatformFeeTransaction)
        if start_dt is not None:
            eff_ts = func.coalesce(PlatformFeeTransaction.paid_at, PlatformFeeTransaction.created_at)
            q = q.filter(eff_ts >= start_dt)
        if status and status.strip().lower() != "all":
            q = q.filter(func.lower(PlatformFeeTransaction.payment_status) == status.strip().lower())
        if fee_type and fee_type.strip().lower() != "all":
            q = q.filter(func.lower(PlatformFeeTransaction.fee_type) == fee_type.strip().lower())
        if pharmacy_id:
            q = q.filter(PlatformFeeTransaction.pharmacy_id == uuid.UUID(str(pharmacy_id)))

        txs = q.order_by(PlatformFeeTransaction.created_at.desc()).all()
        pharm_names = {p.id: p.name for p in self.db.query(Pharmacy).all()}
        return [self._serialize_platform_fee(tx, pharm_names=pharm_names) for tx in txs]

    def record_platform_fee(
        self,
        pharmacy_id: str,
        fee_type: str,
        amount: float,
        payment_status: str = "paid",
        payment_method: Optional[str] = "Bank Transfer",
        description: str = "",
        subscription_id: Optional[str] = None,
        paid_at: Optional[datetime] = None,
        actor_username: str = "superadmin",
    ) -> Dict[str, Any]:
        try:
            p_uuid = uuid.UUID(str(pharmacy_id))
        except ValueError:
            raise ValueError("Invalid pharmacy_id.")
        pharm = self.pharmacy_repo.get_by_id(p_uuid)
        if not pharm:
            raise ValueError("Pharmacy not found.")

        clean_type = (fee_type or "").strip().lower()
        if clean_type not in VALID_PLATFORM_FEE_TYPES:
            raise ValueError(f"Invalid fee_type '{fee_type}'. Allowed: {', '.join(sorted(VALID_PLATFORM_FEE_TYPES))}.")

        clean_status = (payment_status or "paid").strip().lower()
        if clean_status not in VALID_PLATFORM_FEE_STATUSES:
            raise ValueError(f"Invalid payment_status '{payment_status}'.")

        amt_dec = Decimal(str(amount))
        if amt_dec <= Decimal("0.00"):
            raise ValueError("Platform fee amount must be greater than zero.")

        sub_uuid = uuid.UUID(str(subscription_id)) if subscription_id else None
        now = datetime.now(timezone.utc)
        eff_paid_at = paid_at or (now if clean_status in ("paid", "partially_refunded") else None)
        ref_amt = amt_dec if clean_status == "refunded" else Decimal("0.00")

        tx = PlatformFeeTransaction(
            pharmacy_id=p_uuid,
            subscription_id=sub_uuid,
            transaction_reference=f"PLT-{clean_type[:3].upper()}-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}",
            fee_type=clean_type,
            amount=amt_dec,
            refunded_amount=ref_amt,
            payment_status=clean_status,
            payment_method=(payment_method or "").strip() or "Bank Transfer",
            description=(description or "").strip() or f"{clean_type.replace('_', ' ').title()} fee",
            paid_at=eff_paid_at,
            created_at=now,
            recorded_by=actor_username,
        )
        self.db.add(tx)
        self.db.commit()
        self.db.refresh(tx)

        self.audit_repo.log_action(
            actor_username,
            "RECORD_PLATFORM_FEE",
            "PlatformFeeTransaction",
            str(tx.id),
            f"Recorded {clean_type} fee ₹{amt_dec:.2f} ({clean_status}) for {pharm.name}",
            pharmacy_id=p_uuid,
        )
        return self._serialize_platform_fee(tx, pharm_names={p_uuid: pharm.name})

    def update_platform_fee_status(
        self,
        fee_id: str,
        payment_status: Optional[str] = None,
        refund_amount: Optional[float] = None,
        reason: str = "",
        actor_username: str = "superadmin",
    ) -> Dict[str, Any]:
        try:
            f_uuid = uuid.UUID(str(fee_id))
        except ValueError:
            raise ValueError("Invalid platform fee transaction ID.")
        tx = self.db.query(PlatformFeeTransaction).filter(PlatformFeeTransaction.id == f_uuid).first()
        if not tx:
            raise ValueError("Platform fee transaction not found.")

        now = datetime.now(timezone.utc)
        if refund_amount is not None:
            ref_dec = Decimal(str(refund_amount))
            if ref_dec <= Decimal("0.00"):
                raise ValueError("Refund amount must be greater than zero.")
            current_ref = Decimal(str(tx.refunded_amount or 0))
            new_ref = current_ref + ref_dec
            if new_ref > Decimal(str(tx.amount)):
                raise ValueError("Refund amount exceeds paid transaction amount.")
            tx.refunded_amount = new_ref
            tx.payment_status = "refunded" if new_ref >= Decimal(str(tx.amount)) else "partially_refunded"
            if reason:
                tx.description = f"{tx.description or ''} [Refund: {reason.strip()}]".strip()
        elif payment_status:
            clean_status = payment_status.strip().lower()
            if clean_status not in VALID_PLATFORM_FEE_STATUSES:
                raise ValueError(f"Invalid payment_status '{payment_status}'.")
            tx.payment_status = clean_status
            if clean_status == "paid" and tx.paid_at is None:
                tx.paid_at = now
            elif clean_status == "refunded" and Decimal(str(tx.refunded_amount or 0)) == Decimal("0.00"):
                tx.refunded_amount = Decimal(str(tx.amount))

        self.db.commit()
        self.db.refresh(tx)
        self.audit_repo.log_action(
            actor_username,
            "UPDATE_PLATFORM_FEE",
            "PlatformFeeTransaction",
            str(tx.id),
            f"Updated platform fee {tx.transaction_reference} -> status={tx.payment_status}, refunded=₹{tx.refunded_amount}",
            pharmacy_id=tx.pharmacy_id,
        )
        return self._serialize_platform_fee(tx)

    def get_system_audit_logs(self, limit: int = 100) -> List[Dict[str, Any]]:
        logs = self.db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(limit).all()
        return [
            {
                "id": str(l.id),
                "timestamp": l.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                "username": l.username,
                "action": l.action,
                "entity_type": l.entity_type,
                "entity_id": l.entity_id or "",
                "pharmacy_id": str(l.pharmacy_id) if l.pharmacy_id else "",
                "details": l.details or ""
            }
            for l in logs
        ]
