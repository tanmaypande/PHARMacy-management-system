import uuid
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.models.pharmacy import Pharmacy, Subscription, SupportTicket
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


class SuperAdminService:
    def __init__(self, db: Session):
        self.db = db
        self.pharmacy_repo = PharmacyRepository(db)
        self.user_repo = UserRepository(db)
        self.ticket_repo = SupportTicketRepository(db)
        self.audit_repo = AuditRepository(db)

    def get_dashboard_metrics(self) -> Dict[str, Any]:
        total_pharmacies = self.pharmacy_repo.count_total()
        active_pharmacies = self.pharmacy_repo.count_active()
        suspended_pharmacies = self.pharmacy_repo.count_suspended()
        pending_pharmacies = self.db.query(Pharmacy).filter(Pharmacy.status == "pending").count()
        total_users = self.db.query(User).count()
        total_subscriptions = self.db.query(Subscription).count()
        open_tickets = self.ticket_repo.count_open()

        total_transactions = self.db.query(Sale).count()
        system_revenue = (
            self.db.query(func.coalesce(func.sum(Sale.total_amount), Decimal("0.00")))
            .filter(Sale.payment_status == "Paid")
            .scalar() or Decimal("0.00")
        )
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
            "total_registered_pharmacies": total_pharmacies,
            "active_pharmacies": active_pharmacies,
            "suspended_pharmacies": suspended_pharmacies,
            "pending_pharmacies": pending_pharmacies,
            "total_system_users": total_users,
            "total_active_subscriptions": total_subscriptions,
            "pending_support_tickets": open_tickets,
            "total_system_transactions": int(total_transactions),
            "system_wide_revenue": float(system_revenue),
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

    def get_system_analytics(self) -> Dict[str, Any]:
        """System-wide pharmacy performance, time-series trends & approvals for Super Admin analytics."""
        pharmacies = self.pharmacy_repo.list_all()
        breakdown = []
        for p in pharmacies:
            rev = (
                self.db.query(func.coalesce(func.sum(Sale.total_amount), Decimal("0.00")))
                .filter(Sale.pharmacy_id == p.id, Sale.payment_status == "Paid")
                .scalar() or Decimal("0.00")
            )
            tx_cnt = self.db.query(Sale).filter(Sale.pharmacy_id == p.id).count()
            med_cnt = self.db.query(Medicine).filter(Medicine.pharmacy_id == p.id, Medicine.is_active == True).count()
            user_cnt = self.db.query(User).filter(User.pharmacy_id == p.id).count()
            breakdown.append({
                "pharmacy_id": str(p.id),
                "name": p.name,
                "license_number": p.license_number,
                "status": p.status,
                "plan": p.subscription_plan,
                "revenue": float(rev),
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

        # Monthly System-Wide Revenue Trend
        rev_buckets: Dict[str, float] = {}
        paid_sales = self.db.query(Sale.created_at, Sale.total_amount).filter(Sale.payment_status == "Paid").all()
        for dt, amt in paid_sales:
            if dt:
                m = dt.strftime("%Y-%m")
                rev_buckets[m] = rev_buckets.get(m, 0.0) + float(amt or 0)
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
            "pharmacy_performance": breakdown,
            "registration_growth": registration_growth,
            "revenue_trend": revenue_trend,
            "user_growth": user_growth,
            "recent_pharmacies": recent_pharmacies,
            "pending_approvals": pending_approvals,
            "summary": self.get_dashboard_metrics()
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
        actor_username: str = "superadmin"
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
        sub = Subscription(
            pharmacy_id=created_pharmacy.id,
            plan_name=subscription_plan,
            status="active",
            price=Decimal("299.00") if subscription_plan == "Enterprise" else Decimal("149.00"),
            billing_cycle="annual",
            start_date=now,
            end_date=now + timedelta(days=365)
        )
        self.pharmacy_repo.create_subscription(sub)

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
        ticket.response = response.strip()
        ticket.status = status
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
