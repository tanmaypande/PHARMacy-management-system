"""
Role-Based & Tenant-Scoped In-App Notification Service.
Covers:
- Low-stock & near-expiry / expired alerts
- Purchase Order & supplier status updates
- Patient home-delivery & OTP lifecycle alerts
- Pending credit (Khata) & supplier payment alerts
- Prescription verification / rejection notifications
- Customer support ticket alerts
- Notification read/unread history & proactive sync
"""
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.permissions import normalize_role
from app.models.batch import MedicineBatch
from app.models.delivery import Delivery
from app.models.medicine import Medicine
from app.models.pharmacy import Notification, SupportTicket
from app.models.prescription import Prescription
from app.models.purchase import Purchase
from app.models.sale import Sale
from app.models.user import User


EXTERNAL_ROLES = {"customer", "supplier", "delivery_personnel"}


class NotificationService:
    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _serialize(n: Notification) -> Dict[str, Any]:
        return {
            "id": str(n.id),
            "pharmacy_id": str(n.pharmacy_id) if n.pharmacy_id else None,
            "user_id": str(n.user_id) if n.user_id else None,
            "recipient_role": n.recipient_role,
            "recipient_username": n.recipient_username,
            "category": getattr(n, "category", "system") or "system",
            "severity": getattr(n, "severity", "info") or "info",
            "entity_type": getattr(n, "entity_type", None),
            "entity_id": getattr(n, "entity_id", None),
            "title": n.title,
            "message": n.message,
            "is_read": bool(n.is_read),
            "read_at": n.read_at.isoformat() if getattr(n, "read_at", None) else None,
            "created_at": n.created_at.strftime("%Y-%m-%d %H:%M") if n.created_at else "",
        }

    def emit(
        self,
        *,
        pharmacy_id: Optional[uuid.UUID],
        title: str,
        message: str,
        category: str = "system",
        severity: str = "info",
        recipient_role: Optional[str] = None,
        recipient_username: Optional[str] = None,
        user_id: Optional[uuid.UUID] = None,
        entity_type: Optional[str] = None,
        entity_id: Optional[str] = None,
        dedupe_unread: bool = True,
        auto_commit: bool = True,
    ) -> Optional[Notification]:
        clean_title = (title or "Notification").strip()[:150]
        if dedupe_unread:
            q = self.db.query(Notification.id).filter(
                Notification.pharmacy_id == pharmacy_id,
                Notification.title == clean_title,
                Notification.is_read == False,
            )
            if recipient_role:
                q = q.filter(Notification.recipient_role == recipient_role)
            if recipient_username:
                q = q.filter(Notification.recipient_username == recipient_username)
            if user_id:
                q = q.filter(Notification.user_id == user_id)
            if q.first():
                return None

        notif = Notification(
            pharmacy_id=pharmacy_id,
            user_id=user_id,
            recipient_role=recipient_role,
            recipient_username=recipient_username,
            category=category,
            severity=severity,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id else None,
            title=clean_title,
            message=(message or "").strip(),
            is_read=False,
        )
        self.db.add(notif)
        if auto_commit:
            self.db.commit()
            self.db.refresh(notif)
        else:
            self.db.flush()
        return notif

    def _scoped_query(self, user: User):
        role = normalize_role(user.role)
        q = self.db.query(Notification)
        if role != "super_admin":
            if user.pharmacy_id:
                q = q.filter(or_(Notification.pharmacy_id == user.pharmacy_id, Notification.pharmacy_id.is_(None)))
            else:
                q = q.filter(Notification.pharmacy_id.is_(None))

            # Strict role/recipient matching: external roles NEVER see untargeted internal alerts
            filters = [
                Notification.user_id == user.id,
                Notification.recipient_username == user.username,
                Notification.recipient_role == role,
            ]
            if role not in EXTERNAL_ROLES:
                filters.append(
                    (Notification.user_id.is_(None))
                    & (Notification.recipient_username.is_(None))
                    & (Notification.recipient_role.is_(None))
                )
            q = q.filter(or_(*filters))
        return q

    def list_notifications(
        self,
        user: User,
        *,
        unread_only: bool = False,
        category: Optional[str] = None,
        limit: int = 80,
    ) -> List[Dict[str, Any]]:
        q = self._scoped_query(user)
        if unread_only:
            q = q.filter(Notification.is_read == False)
        if category and category.lower() != "all":
            q = q.filter(Notification.category == category.lower())
        rows = q.order_by(Notification.created_at.desc()).limit(min(limit, 200)).all()
        return [self._serialize(n) for n in rows]

    def unread_count(self, user: User) -> int:
        return int(self._scoped_query(user).filter(Notification.is_read == False).count())

    def mark_read(self, notification_id: str, user: User) -> Dict[str, Any]:
        nid = uuid.UUID(str(notification_id))
        n = self._scoped_query(user).filter(Notification.id == nid).first()
        if not n:
            raise ValueError("Notification not found or access denied.")
        if not n.is_read:
            n.is_read = True
            n.read_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(n)
        return self._serialize(n)

    def mark_all_read(self, user: User) -> int:
        now = datetime.now(timezone.utc)
        rows = self._scoped_query(user).filter(Notification.is_read == False).all()
        for n in rows:
            n.is_read = True
            n.read_at = now
        if rows:
            self.db.commit()
        return len(rows)

    def sync_proactive_alerts(self, pharmacy_id: Optional[uuid.UUID]) -> int:
        """Scans inventory, expiry, credit receivables, prescriptions, deliveries & tickets to create unread alerts."""
        if not pharmacy_id:
            return 0
        today = date.today()
        near_cutoff = today + timedelta(days=30)
        created = 0

        # 1. Low stock medicines -> inventory_manager + owner
        meds = self.db.query(Medicine).filter(Medicine.pharmacy_id == pharmacy_id, Medicine.is_active == True).all()
        for med in meds:
            reorder = int(med.reorder_level or 10)
            qty = (
                self.db.query(func.coalesce(func.sum(MedicineBatch.quantity), 0))
                .filter(
                    MedicineBatch.medicine_id == med.id,
                    MedicineBatch.pharmacy_id == pharmacy_id,
                    MedicineBatch.is_active == True,
                    MedicineBatch.expiry_date >= today,
                )
                .scalar()
                or 0
            )
            if int(qty) <= reorder:
                if self.emit(
                    pharmacy_id=pharmacy_id,
                    title=f"Low Stock Alert: {med.name} ({med.medicine_code})",
                    message=f"Stock at {int(qty)} units (reorder level: {reorder}).",
                    category="low_stock",
                    severity="warning" if int(qty) > 0 else "critical",
                    recipient_role="inventory_manager",
                    entity_type="Medicine",
                    entity_id=str(med.id),
                    dedupe_unread=True,
                    auto_commit=False,
                ):
                    created += 1

        # 2. Near-expiry / Expired stock batches -> pharmacist & inventory_manager
        exp_batches = (
            self.db.query(MedicineBatch)
            .filter(
                MedicineBatch.pharmacy_id == pharmacy_id,
                MedicineBatch.is_active == True,
                MedicineBatch.quantity > 0,
                MedicineBatch.expiry_date <= near_cutoff,
            )
            .order_by(MedicineBatch.expiry_date.desc())
            .limit(100)
            .all()
        )
        for b in exp_batches:
            med_name = b.medicine.name if b.medicine else "Batch"
            is_exp = b.expiry_date < today
            days_left = (b.expiry_date - today).days
            for r_target in ("inventory_manager", "pharmacist"):
                if self.emit(
                    pharmacy_id=pharmacy_id,
                    title=f"{'EXPIRED' if is_exp else 'Near-Expiry'}: {med_name} ({b.batch_number})",
                    message=f"Lot {b.batch_number} ({b.quantity}u) {'expired on' if is_exp else f'expires in {days_left}d on'} {b.expiry_date}.",
                    category="near_expiry",
                    severity="critical" if is_exp else "warning",
                    recipient_role=r_target,
                    entity_type="MedicineBatch",
                    entity_id=str(b.id),
                    dedupe_unread=True,
                    auto_commit=False,
                ):
                    created += 1

        # 3. Pending customer invoices & unpaid supplier bills -> cashier / owner
        unpaid_sales_cnt = (
            self.db.query(Sale.id)
            .filter(
                Sale.pharmacy_id == pharmacy_id,
                Sale.balance_due > Decimal("0.00"),
                ~Sale.payment_status.in_(["Refunded", "Cancelled"]),
            )
            .count()
        )
        if unpaid_sales_cnt > 0:
            if self.emit(
                pharmacy_id=pharmacy_id,
                title=f"Pending Credit Collections ({unpaid_sales_cnt} invoice(s))",
                message=f"There are {unpaid_sales_cnt} unpaid/partial customer Khata invoice(s) awaiting collection.",
                category="payment",
                severity="warning",
                recipient_role="cashier",
                dedupe_unread=True,
                auto_commit=False,
            ):
                created += 1

        unpaid_pur_cnt = (
            self.db.query(Purchase.id)
            .filter(Purchase.pharmacy_id == pharmacy_id, Purchase.payment_status.in_(["Unpaid", "Partial"]))
            .count()
        )
        if unpaid_pur_cnt > 0:
            if self.emit(
                pharmacy_id=pharmacy_id,
                title=f"Supplier Payables Pending ({unpaid_pur_cnt} bill(s))",
                message=f"{unpaid_pur_cnt} wholesale purchase invoice(s) have remaining supplier balance due.",
                category="payment",
                severity="info",
                recipient_role="owner",
                dedupe_unread=True,
                auto_commit=False,
            ):
                created += 1

        # 4. Pending Rx queue -> pharmacist
        pend_rx_cnt = (
            self.db.query(Prescription.id)
            .filter(Prescription.pharmacy_id == pharmacy_id, Prescription.status == "Pending")
            .count()
        )
        if pend_rx_cnt > 0:
            if self.emit(
                pharmacy_id=pharmacy_id,
                title=f"Pending Rx Queue ({pend_rx_cnt})",
                message=f"{pend_rx_cnt} patient prescription(s) awaiting pharmacist verification.",
                category="prescription",
                severity="info",
                recipient_role="pharmacist",
                dedupe_unread=True,
                auto_commit=False,
            ):
                created += 1

        # 5. Open customer support tickets -> owner & pharmacist
        open_tck_cnt = (
            self.db.query(SupportTicket.id)
            .filter(SupportTicket.pharmacy_id == pharmacy_id, SupportTicket.status == "Open")
            .count()
        )
        if open_tck_cnt > 0:
            if self.emit(
                pharmacy_id=pharmacy_id,
                title=f"Open Support Inquiries ({open_tck_cnt})",
                message=f"{open_tck_cnt} patient support ticket(s) are open and awaiting follow-up.",
                category="support",
                severity="info",
                recipient_role="owner",
                dedupe_unread=True,
                auto_commit=False,
            ):
                created += 1

        # 6. Pending assigned courier deliveries -> delivery_personnel
        active_dlv_rows = (
            self.db.query(Delivery)
            .filter(Delivery.pharmacy_id == pharmacy_id, Delivery.status.in_(["Assigned", "Dispatched", "Out for Delivery"]))
            .limit(20)
            .all()
        )
        for dlv in active_dlv_rows:
            if dlv.courier_id:
                if self.emit(
                    pharmacy_id=pharmacy_id,
                    user_id=dlv.courier_id,
                    recipient_role="delivery_personnel",
                    title=f"Active Delivery: {dlv.tracking_number}",
                    message=f"Status: {dlv.status} for {dlv.recipient_name}.",
                    category="delivery",
                    severity="info",
                    entity_type="Delivery",
                    entity_id=str(dlv.id),
                    dedupe_unread=True,
                    auto_commit=False,
                ):
                    created += 1

        if created:
            self.db.commit()
        return created
