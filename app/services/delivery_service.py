"""
Outbound Retail Patient Home Delivery Management Service.
Strictly separate from inbound wholesale PurchaseOrder distributor tracking.
Handles:
- Marking eligible retail sales for home delivery
- Courier assignment & live status transitions (Packed -> Assigned -> Dispatched -> Out for Delivery -> Delivered | Failed | Returned)
- Secure 4-digit OTP generation (PBKDF2 hashed), expiry & brute-force attempt lock
- Cold-chain dispatch & doorstep handover checklist enforcement
- COD cash collection & Sale payment reconciliation
- Failed / cancelled delivery handling with automatic SalesReturn Quarantine on Returned medicines
- Customer-scoped live tracking & notifications
"""
import base64
import hashlib
import logging
import secrets
import smtplib
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from email.message import EmailMessage
from typing import Any, Dict, List, Optional

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.permissions import normalize_role
from app.core.security import hash_password, verify_password
from app.core.validators import validate_indian_mobile
from app.models.customer import Customer
from app.models.delivery import Delivery, DeliveryEvent
from app.models.pharmacy import Notification
from app.models.sale import Sale
from app.models.user import User
from app.repositories.audit_repository import AuditRepository


OTP_TTL_HOURS = 12
OTP_RESEND_COOLDOWN_SECONDS = 60
OTP_MAX_RESENDS = 5


def _otp_fernet() -> Fernet:
    digest = hashlib.sha256(f"medicare-delivery-otp::{settings.SECRET_KEY}".encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _encrypt_otp_for_patient(raw_otp: str) -> str:
    return _otp_fernet().encrypt(raw_otp.encode("utf-8")).decode("utf-8")


def _decrypt_otp_for_patient(token: Optional[str]) -> Optional[str]:
    if not token:
        return None
    try:
        return _otp_fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except (InvalidToken, Exception):
        return None


def _external_gateway_status() -> Dict[str, Any]:
    smtp_ok = bool(settings.SMTP_HOST and (settings.SMTP_FROM or settings.SMTP_USER))
    sms_ok = bool(settings.SMS_PROVIDER and settings.SMS_API_KEY)
    return {
        "email_configured": smtp_ok,
        "sms_configured": sms_ok,
        "config_requirements": (
            "External SMS/Email gateways are not configured. Set SMTP_HOST, SMTP_PORT, SMTP_USER, "
            "SMTP_PASSWORD, SMTP_FROM and/or SMS_PROVIDER, SMS_API_KEY in .env to enable SMS/Email dispatch."
            if not (smtp_ok and sms_ok)
            else "External messaging gateways configured."
        ),
    }


DELIVERY_STATUSES = [
    "Packed",
    "Assigned",
    "Dispatched",
    "Out for Delivery",
    "Delivered",
    "Failed",
    "Cancelled",
    "Returned",
]

ALLOWED_TRANSITIONS = {
    "Packed": {"Assigned", "Dispatched", "Failed", "Cancelled", "Returned"},
    "Assigned": {"Packed", "Assigned", "Dispatched", "Out for Delivery", "Failed", "Cancelled", "Returned"},
    "Dispatched": {"Out for Delivery", "Assigned", "Failed", "Cancelled", "Returned"},
    "Out for Delivery": {"Delivered", "Assigned", "Failed", "Cancelled", "Returned"},
    "Failed": {"Packed", "Assigned", "Out for Delivery", "Cancelled", "Returned"},
    "Cancelled": {"Packed", "Assigned"},
    "Delivered": set(),
    "Returned": set(),
}


def _sale_requires_cold_chain(sale: Sale) -> bool:
    for item in sale.items or []:
        med = item.medicine
        instr = f"{(med.storage_instructions or '') if med else ''} {item.medicine_name}".lower()
        if any(k in instr for k in ("refrigerat", "2-8", "2°c", "cold", "insulin", "vaccine", "biologic")):
            return True
    return False


class DeliveryService:
    def __init__(self, db: Session):
        self.db = db
        self.audit = AuditRepository(db)

    def _emit_notification(
        self,
        pharmacy_id: uuid.UUID,
        title: str,
        message: str,
        *,
        level: str = "info",
        recipient_role: Optional[str] = None,
        recipient_username: Optional[str] = None,
        user_id: Optional[uuid.UUID] = None,
        entity_id: Optional[str] = None,
    ) -> None:
        self.db.add(
            Notification(
                pharmacy_id=pharmacy_id,
                user_id=user_id,
                recipient_role=recipient_role,
                recipient_username=recipient_username,
                category="delivery",
                severity=level,
                entity_type="Delivery",
                entity_id=entity_id,
                title=title[:150],
                message=message,
                is_read=False,
            )
        )

    @staticmethod
    def _compute_otp_status(d: Delivery) -> str:
        if d.otp_verified_at is not None or d.status == "Delivered":
            return "Verified"
        if d.status in ("Returned", "Cancelled"):
            return "Invalidated"
        if int(d.otp_attempts or 0) >= 5:
            return "Locked"
        if not d.otp_hash:
            return "Invalidated"
        if d.otp_expires_at:
            exp = d.otp_expires_at
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if exp < datetime.now(timezone.utc):
                return "Expired"
        return "Pending"

    def _find_patient_user(self, customer_id: Optional[uuid.UUID]) -> Optional[User]:
        if not customer_id:
            return None
        return (
            self.db.query(User)
            .filter(User.customer_id == customer_id, User.is_active == True)
            .first()
        )

    def _dispatch_otp_channels(
        self,
        delivery: Delivery,
        raw_otp: str,
        invoice_number: str,
        *,
        is_resend: bool = False,
    ) -> Dict[str, Any]:
        gw = _external_gateway_status()
        channels = ["Patient Portal (In-App)"]
        patient_user = self._find_patient_user(delivery.customer_id)
        cust = self.db.get(Customer, delivery.customer_id) if delivery.customer_id else None
        target_email = (patient_user.email if patient_user and patient_user.email else (cust.email if cust else None))

        if gw["email_configured"] and target_email:
            try:
                msg = EmailMessage()
                msg["Subject"] = f"MediCare Delivery Verification OTP ({delivery.tracking_number})"
                msg["From"] = settings.SMTP_FROM or settings.SMTP_USER
                msg["To"] = target_email
                msg.set_content(
                    f"Hello {delivery.recipient_name},\n\n"
                    f"Your verification OTP for delivery {delivery.tracking_number} "
                    f"(Invoice {invoice_number}) is: {raw_otp}\n\n"
                    f"Valid for {OTP_TTL_HOURS} hours. Share this OTP with the delivery courier "
                    f"ONLY after physically receiving your order."
                )
                with smtplib.SMTP(settings.SMTP_HOST, int(settings.SMTP_PORT), timeout=5) as server:
                    if settings.SMTP_USE_TLS:
                        server.starttls()
                    if settings.SMTP_USER and settings.SMTP_PASSWORD:
                        server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                    server.send_message(msg)
                channels.append("Email (SMTP)")
            except Exception as exc:
                logging.getLogger("pharmacy.delivery.otp").warning("SMTP OTP dispatch failed: %s", exc)

        delivery.otp_channel = " + ".join(channels)
        delivery.otp_last_sent_at = datetime.now(timezone.utc)

        if patient_user:
            action_lbl = "Refreshed" if is_resend else "Scheduled"
            self._emit_notification(
                delivery.pharmacy_id,
                f"Delivery {action_lbl}: {delivery.tracking_number}",
                (
                    f"Your order {invoice_number} ({delivery.tracking_number}) is {delivery.status}. "
                    f"Open My Orders -> Track Delivery in your Patient Portal to view your 4-digit handover OTP. "
                    f"Share ONLY with the courier when your order is handed over."
                ),
                level="info",
                recipient_role="customer",
                recipient_username=patient_user.username,
                user_id=patient_user.id,
                entity_id=str(delivery.id),
            )

        return {
            "otp_channel": delivery.otp_channel,
            "external_gateway_configured": gw["email_configured"] or gw["sms_configured"],
            "channel_notice": (
                gw["config_requirements"]
                if not (gw["email_configured"] and gw["sms_configured"])
                else "Dispatched via configured Email/SMS and In-App Patient Portal."
            ),
        }

    def _serialize(
        self,
        d: Delivery,
        include_events: bool = True,
        courier_map: Optional[Dict[Any, User]] = None,
        sale_map: Optional[Dict[Any, Sale]] = None,
    ) -> Dict[str, Any]:
        courier = courier_map.get(d.courier_id) if (courier_map and d.courier_id) else (self.db.get(User, d.courier_id) if d.courier_id else None)
        sale = sale_map.get(d.sale_id) if sale_map else self.db.get(Sale, d.sale_id)
        otp_status = self._compute_otp_status(d)
        ordered_events = sorted(d.events or [], key=lambda ev: ev.created_at) if include_events else []
        otp_history = [
            {
                "status": ev.status,
                "actor": ev.actor_username,
                "notes": ev.notes or "",
                "timestamp": ev.created_at.strftime("%Y-%m-%d %H:%M:%S") if ev.created_at else "",
            }
            for ev in ordered_events
            if "otp" in (ev.notes or "").lower() or ev.status in ("Packed", "Delivered")
        ]
        payload = {
            "id": str(d.id),
            "pharmacy_id": str(d.pharmacy_id),
            "sale_id": str(d.sale_id),
            "invoice_number": sale.invoice_number if sale else "",
            "invoice_date": sale.created_at.strftime("%Y-%m-%d %H:%M") if (sale and sale.created_at) else "",
            "subtotal": float(sale.subtotal or 0) if sale else 0.0,
            "discount_percent": float(sale.discount_percent or 0) if sale else 0.0,
            "discount_amount": float(sale.discount_amount or 0) if sale else 0.0,
            "tax_percent": float(sale.tax_percent or 0) if sale else 0.0,
            "tax_amount": float(sale.tax_amount or 0) if sale else 0.0,
            "order_amount": float(sale.total_amount or 0) if sale else 0.0,
            "amount_paid": float(sale.amount_paid or 0) if sale else 0.0,
            "balance_due": float(sale.balance_due or 0) if sale else 0.0,
            "payment_method": sale.payment_method if sale else d.payment_mode,
            "payment_status": sale.payment_status if sale else ("Paid" if d.payment_mode == "Prepaid" else "Pending"),
            "order_items": [
                {
                    "medicine_name": it.medicine_name,
                    "batch_number": it.batch_number,
                    "quantity": int(it.quantity),
                    "unit_price": float(it.unit_price or 0),
                    "subtotal": float(it.subtotal or 0),
                }
                for it in (sale.items or [])
            ] if sale else [],
            "items_count": len(sale.items or []) if sale else 0,
            "items_summary": ", ".join(
                f"{it.medicine_name} x{it.quantity}" for it in (sale.items or [])[:3]
            ) + (f" (+{len(sale.items) - 3} more)" if sale and len(sale.items or []) > 3 else "") if sale else "",
            "customer_id": str(d.customer_id) if d.customer_id else None,
            "courier_id": str(d.courier_id) if d.courier_id else None,
            "courier_name": courier.full_name if courier else "Unassigned",
            "courier_username": courier.username if courier else "",
            "courier_phone": (courier.phone or "") if courier else "",
            "tracking_number": d.tracking_number,
            "status": d.status,
            "recipient_name": d.recipient_name,
            "contact_phone": d.contact_phone,
            "delivery_address": d.delivery_address,
            "requires_cold_chain": bool(d.requires_cold_chain),
            "cold_chain_dispatch_checked": bool(d.cold_chain_dispatch_checked),
            "cold_chain_handover_checked": bool(d.cold_chain_handover_checked),
            "payment_mode": d.payment_mode,
            "cod_amount": float(d.cod_amount or 0),
            "cod_collected_amount": float(d.cod_collected_amount or 0),
            "cod_reconciled": bool(d.cod_reconciled),
            "otp_verified": otp_status == "Verified",
            "otp_status": otp_status,
            "otp_attempts": int(d.otp_attempts or 0),
            "otp_expires_at": d.otp_expires_at.strftime("%Y-%m-%d %H:%M") if d.otp_expires_at else None,
            "otp_verified_at": d.otp_verified_at.strftime("%Y-%m-%d %H:%M") if d.otp_verified_at else None,
            "otp_last_sent_at": d.otp_last_sent_at.strftime("%Y-%m-%d %H:%M") if getattr(d, "otp_last_sent_at", None) else None,
            "otp_resend_count": int(getattr(d, "otp_resend_count", 0) or 0),
            "otp_channel": getattr(d, "otp_channel", None) or "Patient Portal (In-App)",
            "otp_verification_history": otp_history,
            "proof_of_delivery_notes": d.proof_of_delivery_notes or "",
            "delivered_to_name": d.delivered_to_name or "",
            "failure_reason": d.failure_reason or "",
            "return_quarantine_id": str(d.return_quarantine_id) if d.return_quarantine_id else None,
            "assigned_at": d.assigned_at.isoformat() if d.assigned_at else None,
            "dispatched_at": d.dispatched_at.isoformat() if d.dispatched_at else None,
            "out_for_delivery_at": d.out_for_delivery_at.isoformat() if d.out_for_delivery_at else None,
            "delivered_at": d.delivered_at.isoformat() if d.delivered_at else None,
            "failed_at": d.failed_at.isoformat() if d.failed_at else None,
            "returned_at": d.returned_at.isoformat() if d.returned_at else None,
            "delivery_date": d.created_at.strftime("%Y-%m-%d") if d.created_at else "",
            "created_at": d.created_at.strftime("%Y-%m-%d %H:%M") if d.created_at else "",
        }
        if include_events:
            payload["events"] = [
                {
                    "status": ev.status,
                    "actor": ev.actor_username,
                    "notes": ev.notes or "",
                    "timestamp": ev.created_at.strftime("%Y-%m-%d %H:%M:%S") if ev.created_at else "",
                }
                for ev in ordered_events
            ]
        return payload

    def list_couriers(self, pharmacy_id: Optional[uuid.UUID] = None, include_inactive: bool = False) -> List[Dict[str, Any]]:
        q = self.db.query(User).filter(User.role == "delivery_personnel")
        if not include_inactive:
            q = q.filter(User.is_active == True)
        if pharmacy_id is not None:
            q = q.filter(User.pharmacy_id == pharmacy_id)
        couriers = q.order_by(User.full_name.asc()).all()
        if not couriers:
            return []

        courier_ids = [u.id for u in couriers]
        agg_q = (
            self.db.query(Delivery.courier_id, Delivery.status, func.count(Delivery.id))
            .filter(Delivery.courier_id.in_(courier_ids))
            .group_by(Delivery.courier_id, Delivery.status)
        )
        counts_map: Dict[uuid.UUID, Dict[str, int]] = {}
        for cid, st, cnt in agg_q.all():
            bucket = counts_map.setdefault(cid, {})
            bucket[st] = int(cnt or 0)

        out = []
        for u in couriers:
            st_map = counts_map.get(u.id, {})
            assigned = st_map.get("Assigned", 0) + st_map.get("Dispatched", 0)
            out_dlv = st_map.get("Out for Delivery", 0)
            delivered = st_map.get("Delivered", 0)
            failed = st_map.get("Failed", 0) + st_map.get("Cancelled", 0) + st_map.get("Returned", 0)
            total = sum(st_map.values())
            out.append(
                {
                    "id": str(u.id),
                    "username": u.username,
                    "full_name": u.full_name,
                    "email": u.email or "",
                    "phone": u.phone or "",
                    "address": u.address or "",
                    "is_active": bool(u.is_active),
                    "assigned_count": assigned,
                    "out_for_delivery_count": out_dlv,
                    "delivered_count": delivered,
                    "failed_count": failed,
                    "total_deliveries": total,
                }
            )
        return out

    def list_deliveries(
        self,
        *,
        pharmacy_id: Optional[uuid.UUID] = None,
        courier_id: Optional[uuid.UUID] = None,
        status: Optional[str] = None,
        filter_courier_id: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        q = self.db.query(Delivery).options(selectinload(Delivery.events))
        if pharmacy_id is not None:
            q = q.filter(Delivery.pharmacy_id == pharmacy_id)
        if courier_id is not None:
            q = q.filter(Delivery.courier_id == courier_id)
        elif filter_courier_id:
            q = q.filter(Delivery.courier_id == uuid.UUID(str(filter_courier_id)))

        if status and status != "All":
            st_norm = status.strip()
            if st_norm in ("Pending", "Pending Dispatch"):
                q = q.filter(Delivery.status == "Packed")
            elif st_norm in ("Failed / Cancelled", "Failed/Cancelled"):
                q = q.filter(Delivery.status.in_(["Failed", "Cancelled", "Returned"]))
            else:
                q = q.filter(Delivery.status == st_norm)

        if date_from:
            try:
                dt_from = datetime.strptime(date_from.strip(), "%Y-%m-%d").replace(tzinfo=timezone.utc)
                q = q.filter(Delivery.created_at >= dt_from)
            except ValueError:
                pass
        if date_to:
            try:
                dt_to = datetime.strptime(date_to.strip(), "%Y-%m-%d").replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
                q = q.filter(Delivery.created_at <= dt_to)
            except ValueError:
                pass

        rows = q.order_by(Delivery.created_at.desc()).all()
        if not rows:
            return []

        sale_ids = {r.sale_id for r in rows if r.sale_id}
        c_ids = {r.courier_id for r in rows if r.courier_id}
        sale_map = {
            s.id: s
            for s in self.db.query(Sale).options(selectinload(Sale.items)).filter(Sale.id.in_(sale_ids)).all()
        } if sale_ids else {}
        courier_map = {u.id: u for u in self.db.query(User).filter(User.id.in_(c_ids)).all()} if c_ids else {}
        return [self._serialize(d, include_events=True, courier_map=courier_map, sale_map=sale_map) for d in rows]

    def get_delivery_report(
        self,
        *,
        pharmacy_id: Optional[uuid.UUID] = None,
        courier_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        q = self.db.query(Delivery)
        if pharmacy_id is not None:
            q = q.filter(Delivery.pharmacy_id == pharmacy_id)
        if courier_id is not None:
            q = q.filter(Delivery.courier_id == courier_id)
        rows = q.all()

        total = len(rows)
        pending = sum(1 for r in rows if r.status == "Packed")
        assigned = sum(1 for r in rows if r.status in ("Assigned", "Dispatched"))
        out_dlv = sum(1 for r in rows if r.status == "Out for Delivery")
        delivered = sum(1 for r in rows if r.status == "Delivered")
        failed = sum(1 for r in rows if r.status == "Failed")
        cancelled = sum(1 for r in rows if r.status == "Cancelled")
        returned = sum(1 for r in rows if r.status == "Returned")
        cold_chain = sum(1 for r in rows if r.requires_cold_chain)
        cod_collected = round(sum(float(r.cod_collected_amount or 0) for r in rows), 2)
        cod_pending = round(
            sum(float(r.cod_amount or 0) for r in rows if r.payment_mode == "COD" and not r.cod_reconciled),
            2,
        )
        terminal = delivered + failed + cancelled + returned
        fulfillment_pct = round((delivered / terminal) * 100.0, 1) if terminal > 0 else 0.0

        couriers = self.list_couriers(pharmacy_id=pharmacy_id, include_inactive=True)
        if courier_id is not None:
            couriers = [c for c in couriers if c["id"] == str(courier_id)]
        for c in couriers:
            c_term = c["delivered_count"] + c["failed_count"]
            c["success_rate_pct"] = round((c["delivered_count"] / c_term) * 100.0, 1) if c_term > 0 else 0.0

        return {
            "total_deliveries": total,
            "pending_count": pending,
            "assigned_count": assigned,
            "out_for_delivery_count": out_dlv,
            "delivered_count": delivered,
            "failed_count": failed,
            "cancelled_count": cancelled,
            "returned_count": returned,
            "cold_chain_count": cold_chain,
            "cod_collected_total": cod_collected,
            "cod_pending_recon": cod_pending,
            "fulfillment_rate_pct": fulfillment_pct,
            "courier_performance": couriers,
        }

    @staticmethod
    def _serialize_sale_preview(s: Sale, cust: Optional[Customer] = None, existing_dlv: Optional[Delivery] = None) -> Dict[str, Any]:
        return {
            "id": str(s.id),
            "invoice_number": s.invoice_number,
            "customer_id": str(s.customer_id) if s.customer_id else None,
            "customer_name": (s.customer_name or (cust.name if cust else None) or "Walk-in Patient"),
            "customer_phone": (s.customer_phone or (cust.phone if cust else "") or "").strip(),
            "customer_address": (cust.address if cust and cust.address else "").strip(),
            "customer_email": (cust.email if cust and cust.email else "").strip(),
            "customer_code": (cust.patient_code if cust and cust.patient_code else ""),
            "subtotal": float(s.subtotal or 0),
            "discount_percent": float(s.discount_percent or 0),
            "discount_amount": float(s.discount_amount or 0),
            "tax_percent": float(s.tax_percent or 0),
            "tax_amount": float(s.tax_amount or 0),
            "total_amount": float(s.total_amount or 0),
            "amount_paid": float(s.amount_paid or 0),
            "balance_due": float(s.balance_due or 0),
            "payment_method": s.payment_method or "Cash",
            "payment_status": s.payment_status or "Paid",
            "requires_cold_chain": _sale_requires_cold_chain(s),
            "created_at": s.created_at.strftime("%Y-%m-%d %H:%M") if s.created_at else "",
            "already_scheduled": existing_dlv is not None,
            "existing_tracking_number": existing_dlv.tracking_number if existing_dlv else None,
            "items": [
                {
                    "medicine_name": it.medicine_name,
                    "batch_number": it.batch_number,
                    "quantity": int(it.quantity),
                    "unit_price": float(it.unit_price or 0),
                    "subtotal": float(it.subtotal or 0),
                }
                for it in (s.items or [])
            ],
        }

    def list_eligible_sales(
        self,
        *,
        pharmacy_id: Optional[uuid.UUID] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """List non-cancelled/non-refunded pharmacy bills not yet linked to an outbound Delivery, with full items & totals."""
        linked_ids = self.db.query(Delivery.sale_id)
        if pharmacy_id is not None:
            linked_ids = linked_ids.filter(Delivery.pharmacy_id == pharmacy_id)

        q = (
            self.db.query(Sale)
            .options(selectinload(Sale.items))
            .filter(
                ~Sale.payment_status.in_(["Cancelled", "Refunded"]),
                ~Sale.id.in_(linked_ids),
            )
        )
        if pharmacy_id is not None:
            q = q.filter(Sale.pharmacy_id == pharmacy_id)
        sales = q.order_by(Sale.created_at.desc()).limit(limit).all()
        if not sales:
            return []

        cust_ids = {s.customer_id for s in sales if s.customer_id}
        cust_map = {c.id: c for c in self.db.query(Customer).filter(Customer.id.in_(cust_ids)).all()} if cust_ids else {}
        return [
            self._serialize_sale_preview(s, cust=cust_map.get(s.customer_id) if s.customer_id else None)
            for s in sales
        ]

    def get_sale_delivery_preview(
        self,
        sale_id: str,
        *,
        pharmacy_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        sale = (
            self.db.query(Sale)
            .options(selectinload(Sale.items))
            .filter(Sale.id == uuid.UUID(str(sale_id)))
            .first()
        )
        if not sale:
            raise ValueError("Selected sales invoice was not found.")
        if pharmacy_id is not None and sale.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: invoice belongs to another pharmacy.")
        if sale.payment_status in ("Cancelled", "Refunded"):
            raise ValueError(f"Cannot schedule delivery for {sale.payment_status} invoice {sale.invoice_number}.")
        cust = self.db.get(Customer, sale.customer_id) if sale.customer_id else None
        existing = self.db.query(Delivery).filter(Delivery.sale_id == sale.id).first()
        return self._serialize_sale_preview(sale, cust=cust, existing_dlv=existing)

    def update_delivery_details(
        self,
        delivery_id: str,
        *,
        recipient_name: Optional[str] = None,
        contact_phone: Optional[str] = None,
        delivery_address: Optional[str] = None,
        notes: Optional[str] = None,
        pharmacy_id: Optional[uuid.UUID] = None,
        actor_username: str = "staff",
    ) -> Dict[str, Any]:
        d = self.db.get(Delivery, uuid.UUID(str(delivery_id)))
        if not d:
            raise ValueError("Delivery order not found.")
        if pharmacy_id is not None and d.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: delivery belongs to another pharmacy.")
        if d.status in ("Delivered", "Returned"):
            raise ValueError(f"Cannot edit a finalized ({d.status}) delivery.")

        changes = []
        if recipient_name is not None:
            clean_name = recipient_name.strip()
            if not clean_name:
                raise ValueError("Recipient name cannot be empty.")
            if clean_name != d.recipient_name:
                d.recipient_name = clean_name
                changes.append("recipient")
        if contact_phone is not None:
            clean_ph = validate_indian_mobile(contact_phone, required=True, field_label="Delivery contact phone")
            if clean_ph != d.contact_phone:
                d.contact_phone = clean_ph
                changes.append("phone")
        if delivery_address is not None:
            clean_addr = delivery_address.strip()
            if len(clean_addr) < 5:
                raise ValueError("A complete delivery address (min 5 chars) is required.")
            if clean_addr != d.delivery_address:
                d.delivery_address = clean_addr
                changes.append("address")

        note_txt = (notes or "").strip()
        if changes or note_txt:
            self.db.add(
                DeliveryEvent(
                    delivery_id=d.id,
                    status=d.status,
                    actor_username=actor_username,
                    notes=note_txt or f"Updated delivery fields ({', '.join(changes)}).",
                )
            )
            self.db.commit()
            self.db.refresh(d)
            self.audit.log_action(
                actor_username,
                "UPDATE_DELIVERY",
                "Delivery",
                str(d.id),
                f"Updated {d.tracking_number}: {', '.join(changes) or 'notes'}",
                pharmacy_id=d.pharmacy_id,
            )
        return self._serialize(d, include_events=True)

    def get_delivery(
        self,
        delivery_id: str,
        *,
        pharmacy_id: Optional[uuid.UUID] = None,
        actor_user: Optional[User] = None,
    ) -> Dict[str, Any]:
        d = self.db.get(Delivery, uuid.UUID(str(delivery_id)))
        if not d:
            raise ValueError("Delivery order not found.")
        if pharmacy_id is not None and d.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: delivery belongs to another pharmacy.")
        if actor_user:
            role = normalize_role(actor_user.role)
            if role == "delivery_personnel" and d.courier_id != actor_user.id:
                raise PermissionError("Access denied: delivery is not assigned to you.")
            if role == "customer" and d.customer_id != actor_user.customer_id:
                raise PermissionError("Access denied: cannot view another patient's delivery.")
        return self._serialize(d, include_events=True)

    def create_delivery_order(
        self,
        *,
        sale_id: str,
        delivery_address: str,
        contact_phone: Optional[str] = None,
        recipient_name: Optional[str] = None,
        courier_id: Optional[str] = None,
        requires_cold_chain: Optional[bool] = None,
        payment_mode: Optional[str] = None,
        delivery_notes: Optional[str] = None,
        pharmacy_id: Optional[uuid.UUID] = None,
        actor_username: str = "staff",
    ) -> Dict[str, Any]:
        sale = (
            self.db.query(Sale)
            .options(selectinload(Sale.items))
            .filter(Sale.id == uuid.UUID(str(sale_id)))
            .first()
        )
        if not sale:
            raise ValueError("Sale invoice not found.")
        if pharmacy_id is not None and sale.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: cannot dispatch an invoice from another pharmacy.")
        if sale.payment_status in ("Cancelled", "Refunded"):
            raise ValueError(f"Cannot mark {sale.payment_status} invoice {sale.invoice_number} for home delivery.")

        existing = self.db.query(Delivery).filter(Delivery.sale_id == sale.id).first()
        if existing:
            raise ValueError(f"Invoice {sale.invoice_number} is already registered for delivery ({existing.tracking_number}).")

        clean_addr = (delivery_address or "").strip()
        if not clean_addr and sale.customer_id:
            cust = self.db.get(Customer, sale.customer_id)
            if cust and cust.address:
                clean_addr = cust.address.strip()
        if len(clean_addr) < 5:
            raise ValueError("A complete delivery address (min 5 chars) is required.")

        raw_phone = contact_phone or sale.customer_phone
        if not raw_phone and sale.customer_id:
            cust = self.db.get(Customer, sale.customer_id)
            raw_phone = cust.phone if cust else None
        clean_phone = validate_indian_mobile(raw_phone, required=True, field_label="Delivery contact phone")

        resolved_p_id = pharmacy_id or sale.pharmacy_id
        cold_flag = bool(requires_cold_chain) if requires_cold_chain is not None else _sale_requires_cold_chain(sale)
        balance_due = Decimal(str(sale.balance_due or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        is_unpaid_bill = balance_due > Decimal("0.00") or str(sale.payment_status or "").lower() in ("pending", "unpaid", "partial")
        mode = (payment_mode or ("COD" if is_unpaid_bill else "Prepaid")).strip()
        if mode not in ("COD", "Prepaid"):
            mode = "COD" if is_unpaid_bill else "Prepaid"
        if is_unpaid_bill and mode == "Prepaid":
            # Keep delivery payment mode synchronized with actual outstanding invoice balance
            mode = "COD"
        cod_amt = (
            balance_due
            if balance_due > Decimal("0.00")
            else (
                Decimal(str(sale.total_amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                if mode == "COD" and str(sale.payment_status or "").lower() in ("pending", "unpaid")
                else Decimal("0.00")
            )
        )

        assigned_courier_uuid: Optional[uuid.UUID] = None
        init_status = "Packed"
        assigned_ts = None
        if courier_id:
            c_uuid = uuid.UUID(str(courier_id))
            courier = self.db.get(User, c_uuid)
            if not courier or normalize_role(courier.role) != "delivery_personnel" or not courier.is_active:
                raise ValueError("Selected courier must be an active Delivery Personnel account.")
            if resolved_p_id is not None and courier.pharmacy_id != resolved_p_id:
                raise PermissionError("Access denied: courier belongs to a different pharmacy.")
            assigned_courier_uuid = courier.id
            init_status = "Assigned"
            assigned_ts = datetime.now(timezone.utc)

        raw_otp = f"{secrets.randbelow(10000):04d}"
        tracking_no = f"DLV-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        now = datetime.now(timezone.utc)

        delivery = Delivery(
            pharmacy_id=resolved_p_id,
            sale_id=sale.id,
            customer_id=sale.customer_id,
            courier_id=assigned_courier_uuid,
            tracking_number=tracking_no,
            status=init_status,
            recipient_name=(recipient_name or sale.customer_name or "Patient").strip(),
            contact_phone=clean_phone,
            delivery_address=clean_addr,
            requires_cold_chain=cold_flag,
            payment_mode=mode,
            cod_amount=cod_amt,
            cod_reconciled=(mode == "Prepaid" and balance_due == Decimal("0.00")),
            otp_hash=hash_password(raw_otp),
            otp_encrypted=_encrypt_otp_for_patient(raw_otp),
            otp_expires_at=now + timedelta(hours=OTP_TTL_HOURS),
            otp_last_sent_at=now,
            otp_resend_count=0,
            assigned_at=assigned_ts,
        )
        self.db.add(delivery)
        self.db.flush()

        extra_note = f" Note: {delivery_notes.strip()}" if (delivery_notes or "").strip() else ""
        self.db.add(
            DeliveryEvent(
                delivery_id=delivery.id,
                status=init_status,
                actor_username=actor_username,
                notes=f"Order packed for {delivery.recipient_name}. Cold-chain={'YES' if cold_flag else 'NO'}. Payment={mode}.{extra_note} 4-digit OTP issued securely to patient.",
            )
        )
        chan_info = self._dispatch_otp_channels(delivery, raw_otp, sale.invoice_number, is_resend=False)
        self._emit_notification(
            resolved_p_id,
            f"Delivery Scheduled: {tracking_no}",
            f"Order {sale.invoice_number} for {delivery.recipient_name} is {init_status}. Handover OTP dispatched via {chan_info['otp_channel']}.",
            level="info",
            entity_id=str(delivery.id),
        )
        self.db.commit()
        self.db.refresh(delivery)

        self.audit.log_action(
            actor_username,
            "CREATE_DELIVERY",
            "Delivery",
            str(delivery.id),
            f"Scheduled delivery {tracking_no} for invoice {sale.invoice_number} ({init_status})",
            pharmacy_id=resolved_p_id,
        )
        res = self._serialize(delivery, include_events=True)
        res["otp_channel_notice"] = chan_info["channel_notice"]
        return res

    def assign_courier(
        self,
        delivery_id: str,
        courier_id: str,
        *,
        pharmacy_id: Optional[uuid.UUID] = None,
        actor_username: str = "staff",
    ) -> Dict[str, Any]:
        d = self.db.get(Delivery, uuid.UUID(str(delivery_id)))
        if not d:
            raise ValueError("Delivery order not found.")
        if pharmacy_id is not None and d.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: delivery belongs to another pharmacy.")
        if d.status in ("Delivered", "Returned"):
            raise ValueError(f"Cannot reassign a completed ({d.status}) delivery.")

        courier = self.db.get(User, uuid.UUID(str(courier_id)))
        if not courier or normalize_role(courier.role) != "delivery_personnel" or not courier.is_active:
            raise ValueError("Selected user is not an active Delivery Personnel courier.")
        if courier.pharmacy_id != d.pharmacy_id:
            raise PermissionError("Access denied: courier belongs to a different pharmacy.")

        prev_courier = self.db.get(User, d.courier_id) if d.courier_id else None
        d.courier_id = courier.id
        if d.status in ("Packed", "Failed", "Cancelled"):
            d.status = "Assigned"
            d.failed_at = None
        d.assigned_at = datetime.now(timezone.utc)
        ev_note = (
            f"Reassigned from {prev_courier.full_name} to {courier.full_name} ({courier.username})."
            if prev_courier and prev_courier.id != courier.id
            else f"Assigned to courier {courier.full_name} ({courier.username})."
        )
        self.db.add(
            DeliveryEvent(
                delivery_id=d.id,
                status="Assigned",
                actor_username=actor_username,
                notes=ev_note,
            )
        )
        self._emit_notification(
            d.pharmacy_id,
            f"Courier Assigned: {d.tracking_number}",
            f"Assigned to {courier.full_name} for {d.recipient_name} ({d.delivery_address}).",
        )
        self.db.commit()
        self.db.refresh(d)
        self.audit.log_action(
            actor_username, "ASSIGN_COURIER", "Delivery", str(d.id), f"Assigned {courier.username} to {d.tracking_number}", pharmacy_id=d.pharmacy_id
        )
        return self._serialize(d)

    def update_status(
        self,
        delivery_id: str,
        new_status: str,
        *,
        actor_user: User,
        pharmacy_id: Optional[uuid.UUID] = None,
        cold_chain_checked: bool = False,
        failure_reason: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        d = self.db.get(Delivery, uuid.UUID(str(delivery_id)))
        if not d:
            raise ValueError("Delivery order not found.")
        if pharmacy_id is not None and d.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: delivery belongs to another pharmacy.")

        role = normalize_role(actor_user.role)
        if role == "delivery_personnel" and d.courier_id != actor_user.id:
            raise PermissionError("Access denied: this delivery is not assigned to you.")

        target = (new_status or "").strip()
        if target == "Delivered":
            raise ValueError("Use OTP verification (/verify-otp) to mark a delivery as Delivered.")
        if target not in ALLOWED_TRANSITIONS.get(d.status, set()):
            raise ValueError(f"Invalid delivery status transition: {d.status} -> {target}.")

        now = datetime.now(timezone.utc)
        if target in ("Dispatched", "Out for Delivery"):
            if not d.courier_id:
                raise ValueError(f"Assign an active courier before marking {target}.")
            courier_chk = self.db.get(User, d.courier_id)
            if not courier_chk or not courier_chk.is_active:
                raise ValueError("Assigned courier is inactive; reassign to an active courier first.")
            if d.requires_cold_chain and not (cold_chain_checked or d.cold_chain_dispatch_checked):
                raise ValueError("COLD-CHAIN SAFETY CHECK REQUIRED: Confirm insulated gel-pack & 2–8°C packaging before dispatch.")
            if cold_chain_checked:
                d.cold_chain_dispatch_checked = True
            if target == "Dispatched":
                d.dispatched_at = now
            else:
                d.out_for_delivery_at = now

        if target in ("Packed", "Assigned"):
            d.failed_at = None

        if target in ("Failed", "Cancelled"):
            reason_txt = (failure_reason or notes or "").strip()
            if len(reason_txt) < 4:
                raise ValueError(f"{target} reason is required (min 4 characters).")
            d.failure_reason = reason_txt
            d.failed_at = now

        if target == "Returned":
            reason_txt = (failure_reason or notes or "Undelivered customer order returned to pharmacy").strip()
            d.failure_reason = reason_txt
            d.returned_at = now
            # Automatically place returned items into Quarantine (never directly restock saleable shelf)
            from app.services.billing_service import BillingService
            sale = self.db.get(Sale, d.sale_id)
            if sale and sale.payment_status not in ("Refunded", "Cancelled"):
                ret = BillingService.process_return(
                    self.db,
                    sale.id,
                    reason=f"Undelivered Home Delivery Return ({d.tracking_number}): {reason_txt}",
                    actor=actor_user.username,
                    pharmacy_id=d.pharmacy_id,
                    refund_method="Cash" if d.payment_mode == "COD" else sale.payment_method,
                )
                d.return_quarantine_id = uuid.UUID(ret["return_id"])

        d.status = target
        self.db.add(
            DeliveryEvent(
                delivery_id=d.id,
                status=target,
                actor_username=actor_user.username,
                notes=notes or failure_reason or f"Delivery status updated to {target}.",
            )
        )
        self._emit_notification(
            d.pharmacy_id,
            f"Delivery {target}: {d.tracking_number}",
            f"Order for {d.recipient_name} is now {target}.",
            level="warning" if target in ("Failed", "Cancelled", "Returned") else "info",
        )
        self.db.commit()
        self.db.refresh(d)
        self.audit.log_action(
            actor_user.username, "UPDATE_DELIVERY_STATUS", "Delivery", str(d.id), f"{d.tracking_number}: -> {target}", pharmacy_id=d.pharmacy_id
        )
        return self._serialize(d)

    def regenerate_otp(
        self,
        delivery_id: str,
        *,
        pharmacy_id: Optional[uuid.UUID] = None,
        actor_username: str = "staff",
    ) -> Dict[str, Any]:
        d = self.db.get(Delivery, uuid.UUID(str(delivery_id)))
        if not d:
            raise ValueError("Delivery order not found.")
        if pharmacy_id is not None and d.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied.")
        if d.status in ("Delivered", "Returned", "Cancelled"):
            raise ValueError(f"Cannot regenerate OTP for finalized ({d.status}) delivery.")
        now = datetime.now(timezone.utc)
        raw_otp = f"{secrets.randbelow(10000):04d}"
        d.otp_hash = hash_password(raw_otp)
        d.otp_encrypted = _encrypt_otp_for_patient(raw_otp)
        d.otp_expires_at = now + timedelta(hours=OTP_TTL_HOURS)
        d.otp_attempts = 0
        sale = self.db.get(Sale, d.sale_id)
        inv_no = sale.invoice_number if sale else ""
        chan_info = self._dispatch_otp_channels(d, raw_otp, inv_no, is_resend=True)
        self.db.add(
            DeliveryEvent(
                delivery_id=d.id,
                status=d.status,
                actor_username=actor_username,
                notes=f"New 4-digit delivery confirmation OTP generated by staff and dispatched via {chan_info['otp_channel']}.",
            )
        )
        self._emit_notification(
            d.pharmacy_id,
            f"Delivery OTP Reset: {d.tracking_number}",
            f"Handover OTP regenerated for {d.recipient_name} and sent to patient ({chan_info['otp_channel']}).",
            entity_id=str(d.id),
        )
        self.db.commit()
        self.db.refresh(d)
        res = self._serialize(d, include_events=True)
        res["otp_channel_notice"] = chan_info["channel_notice"]
        return res

    def verify_otp_and_deliver(
        self,
        delivery_id: str,
        otp_code: str,
        *,
        actor_user: User,
        pharmacy_id: Optional[uuid.UUID] = None,
        delivered_to_name: Optional[str] = None,
        cold_chain_handover_checked: bool = False,
        cod_collected_amount: Optional[Decimal] = None,
        proof_notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        d = self.db.get(Delivery, uuid.UUID(str(delivery_id)))
        if not d:
            raise ValueError("Delivery order not found.")
        if pharmacy_id is not None and d.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied.")

        role = normalize_role(actor_user.role)
        if role == "delivery_personnel" and d.courier_id != actor_user.id:
            raise PermissionError("Access denied: delivery is not assigned to you.")
        if d.status in ("Delivered", "Returned", "Cancelled") or d.otp_verified_at is not None:
            raise ValueError(f"Delivery {d.tracking_number} is already finalized ({d.status}); OTP cannot be reused.")
        if d.status not in ("Assigned", "Dispatched", "Out for Delivery", "Failed"):
            raise ValueError(f"Delivery must be Assigned/Out for Delivery before handover (currently {d.status}).")

        if d.requires_cold_chain and not cold_chain_handover_checked:
            raise ValueError("COLD-CHAIN HANDOVER CHECK REQUIRED: Confirm intact cold-chain delivery before finalizing OTP.")

        now = datetime.now(timezone.utc)
        if not d.otp_hash:
            raise ValueError("Delivery OTP is missing or already invalidated; patient or staff must generate a new OTP.")
        if d.otp_expires_at:
            exp = d.otp_expires_at if d.otp_expires_at.tzinfo else d.otp_expires_at.replace(tzinfo=timezone.utc)
            if exp < now:
                d.otp_encrypted = None
                self.db.commit()
                raise ValueError("Delivery OTP has expired; request a new OTP via Patient Portal or pharmacy staff.")
        if int(d.otp_attempts or 0) >= 5:
            raise ValueError("Maximum OTP attempts (5) exceeded. Staff or patient must generate a new delivery OTP.")

        clean_otp = (otp_code or "").strip()
        if not verify_password(clean_otp, d.otp_hash):
            d.otp_attempts = int(d.otp_attempts or 0) + 1
            self.db.add(
                DeliveryEvent(
                    delivery_id=d.id,
                    status=d.status,
                    actor_username=actor_user.username,
                    notes=f"OTP verification attempt failed ({d.otp_attempts}/5).",
                )
            )
            self.db.commit()
            raise ValueError(f"Invalid 4-digit customer delivery OTP (attempt {d.otp_attempts}/5).")

        # COD Payment Reconciliation
        sale = self.db.get(Sale, d.sale_id)
        if d.payment_mode == "COD" and Decimal(str(d.cod_amount or 0)) > Decimal("0.00"):
            collected = Decimal(str(cod_collected_amount if cod_collected_amount is not None else "0.00")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if collected < Decimal(str(d.cod_amount)):
                raise ValueError(f"COD amount collected (₹{collected:.2f}) is less than COD due (₹{float(d.cod_amount):.2f}).")
            d.cod_collected_amount = collected
            if sale:
                sale.amount_paid = (Decimal(str(sale.amount_paid or 0)) + collected).quantize(Decimal("0.01"))
                sale.balance_due = max(Decimal("0.00"), Decimal(str(sale.total_amount)) - sale.amount_paid)
                sale.payment_status = "Paid" if sale.balance_due == Decimal("0.00") else "Partial"

        d.status = "Delivered"
        d.otp_verified_at = now
        # Invalidate single-use OTP secrets permanently after verification
        d.otp_hash = None
        d.otp_encrypted = None
        d.delivered_at = now
        d.cold_chain_handover_checked = bool(cold_chain_handover_checked)
        d.delivered_to_name = (delivered_to_name or d.recipient_name).strip()
        d.proof_of_delivery_notes = (proof_notes or "Verified via 4-digit customer OTP").strip()
        self.db.add(
            DeliveryEvent(
                delivery_id=d.id,
                status="Delivered",
                actor_username=actor_user.username,
                notes=f"OTP Verified. Received by {d.delivered_to_name}. {d.proof_of_delivery_notes}",
            )
        )
        self._emit_notification(
            d.pharmacy_id,
            f"Delivered: {d.tracking_number}",
            f"Customer {d.recipient_name} OTP-confirmed handover of {sale.invoice_number if sale else ''}.",
            level="success",
            entity_id=str(d.id),
        )
        patient_user = self._find_patient_user(d.customer_id)
        if patient_user:
            self._emit_notification(
                d.pharmacy_id,
                f"Order Delivered: {d.tracking_number}",
                f"Your delivery {d.tracking_number} was verified via OTP and handed over to {d.delivered_to_name}.",
                level="success",
                recipient_role="customer",
                recipient_username=patient_user.username,
                user_id=patient_user.id,
                entity_id=str(d.id),
            )
        self.db.commit()
        self.db.refresh(d)
        self.audit.log_action(
            actor_user.username,
            "DELIVERY_OTP_CONFIRMED",
            "Delivery",
            str(d.id),
            f"{d.tracking_number} delivered & OTP verified by {d.delivered_to_name}",
            pharmacy_id=d.pharmacy_id,
        )
        return self._serialize(d)

    def reconcile_cod(
        self,
        delivery_id: str,
        *,
        pharmacy_id: Optional[uuid.UUID] = None,
        actor_username: str = "cashier",
    ) -> Dict[str, Any]:
        d = self.db.get(Delivery, uuid.UUID(str(delivery_id)))
        if not d:
            raise ValueError("Delivery order not found.")
        if pharmacy_id is not None and d.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied.")
        if d.status != "Delivered":
            raise ValueError("Only Completed ('Delivered') orders can undergo COD cash reconciliation.")
        d.cod_reconciled = True
        self.db.add(
            DeliveryEvent(
                delivery_id=d.id,
                status=d.status,
                actor_username=actor_username,
                notes=f"COD cash ₹{float(d.cod_collected_amount or 0):.2f} reconciled by {actor_username}.",
            )
        )
        self.db.commit()
        self.db.refresh(d)
        self.audit.log_action(
            actor_username, "RECONCILE_DELIVERY_COD", "Delivery", str(d.id), f"Reconciled COD ₹{float(d.cod_collected_amount or 0):.2f}", pharmacy_id=d.pharmacy_id
        )
        return self._serialize(d)

    def _serialize_customer_tracking(self, d: Delivery) -> Dict[str, Any]:
        payload = self._serialize(d, include_events=True)
        otp_status = payload["otp_status"]
        gw = _external_gateway_status()
        now = datetime.now(timezone.utc)
        cooldown_left = 0
        if getattr(d, "otp_last_sent_at", None):
            last_dt = d.otp_last_sent_at if d.otp_last_sent_at.tzinfo else d.otp_last_sent_at.replace(tzinfo=timezone.utc)
            elapsed = (now - last_dt).total_seconds()
            if elapsed < OTP_RESEND_COOLDOWN_SECONDS:
                cooldown_left = int(OTP_RESEND_COOLDOWN_SECONDS - elapsed)

        payload["customer_delivery_otp"] = (
            _decrypt_otp_for_patient(getattr(d, "otp_encrypted", None))
            if otp_status == "Pending"
            else None
        )
        payload["otp_cooldown_seconds_left"] = cooldown_left
        payload["otp_max_resends"] = OTP_MAX_RESENDS
        payload["external_gateway_configured"] = gw["email_configured"] or gw["sms_configured"]
        payload["otp_channel_notice"] = gw["config_requirements"]
        payload["otp_security_warning"] = (
            "Share this 4-digit OTP with your delivery courier ONLY after receiving and verifying your medicines."
        )
        return payload

    def get_customer_tracking(self, customer_id: uuid.UUID, sale_id: Optional[str] = None) -> List[Dict[str, Any]]:
        q = self.db.query(Delivery).options(selectinload(Delivery.events)).filter(Delivery.customer_id == customer_id)
        if sale_id:
            q = q.filter(Delivery.sale_id == uuid.UUID(str(sale_id)))
        rows = q.order_by(Delivery.created_at.desc()).all()
        return [self._serialize_customer_tracking(d) for d in rows]

    def resend_patient_otp(
        self,
        delivery_id: str,
        *,
        customer_id: uuid.UUID,
        actor_user: User,
    ) -> Dict[str, Any]:
        d = self.db.get(Delivery, uuid.UUID(str(delivery_id)))
        if not d:
            raise ValueError("Delivery order not found.")
        if d.customer_id != customer_id:
            raise PermissionError("Access denied: delivery belongs to another patient.")
        if d.status in ("Delivered", "Returned", "Cancelled") or d.otp_verified_at is not None:
            raise ValueError(f"Delivery {d.tracking_number} is already finalized ({d.status}); OTP cannot be resent.")

        now = datetime.now(timezone.utc)
        if getattr(d, "otp_last_sent_at", None):
            last_dt = d.otp_last_sent_at if d.otp_last_sent_at.tzinfo else d.otp_last_sent_at.replace(tzinfo=timezone.utc)
            elapsed = (now - last_dt).total_seconds()
            if elapsed < OTP_RESEND_COOLDOWN_SECONDS:
                wait_s = max(1, int(OTP_RESEND_COOLDOWN_SECONDS - elapsed))
                raise PermissionError(f"RATE_LIMIT: Please wait {wait_s}s before requesting another handover OTP.")

        cur_resends = int(getattr(d, "otp_resend_count", 0) or 0)
        if cur_resends >= OTP_MAX_RESENDS:
            raise PermissionError(
                f"RATE_LIMIT: Maximum OTP resend limit ({OTP_MAX_RESENDS}) reached for this delivery. Contact pharmacy staff."
            )

        raw_otp = f"{secrets.randbelow(10000):04d}"
        d.otp_hash = hash_password(raw_otp)
        d.otp_encrypted = _encrypt_otp_for_patient(raw_otp)
        d.otp_expires_at = now + timedelta(hours=OTP_TTL_HOURS)
        d.otp_attempts = 0
        d.otp_resend_count = cur_resends + 1

        sale = self.db.get(Sale, d.sale_id)
        inv_no = sale.invoice_number if sale else ""
        chan_info = self._dispatch_otp_channels(d, raw_otp, inv_no, is_resend=True)
        self.db.add(
            DeliveryEvent(
                delivery_id=d.id,
                status=d.status,
                actor_username=actor_user.username,
                notes=f"Patient requested fresh handover OTP ({d.otp_resend_count}/{OTP_MAX_RESENDS}) via {chan_info['otp_channel']}; previous OTP invalidated.",
            )
        )
        self.db.commit()
        self.db.refresh(d)
        self.audit.log_action(
            actor_user.username,
            "PATIENT_RESEND_DELIVERY_OTP",
            "Delivery",
            str(d.id),
            f"Patient resent OTP for {d.tracking_number} via {chan_info['otp_channel']}",
            pharmacy_id=d.pharmacy_id,
        )
        return self._serialize_customer_tracking(d)
