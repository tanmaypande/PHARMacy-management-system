"""
Patient <-> Pharmacy Two-Way Messaging Service.
Enforces strict patient-level and pharmacy-tenant isolation, duplicate submission guards,
read/unread status tracking, full message history, and real-time in-app notifications.
"""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import desc, or_
from sqlalchemy.orm import Session, selectinload

from app.models.customer import Customer
from app.models.pharmacy import Notification, SupportTicket, SupportTicketMessage
from app.models.user import User
from app.repositories.audit_repository import AuditRepository
from app.services.notification_service import NotificationService


class SupportMessagingService:
    def __init__(self, db: Session):
        self.db = db
        self.audit = AuditRepository(db)
        self.notifs = NotificationService(db)

    def _serialize(self, t: SupportTicket, cust_map: Optional[Dict[uuid.UUID, Customer]] = None) -> Dict[str, Any]:
        cust = None
        if t.customer_id:
            cust = cust_map.get(t.customer_id) if cust_map is not None else self.db.get(Customer, t.customer_id)

        msgs: List[Dict[str, Any]] = []
        raw_msgs = sorted(t.messages or [], key=lambda m: m.created_at)
        if raw_msgs:
            for m in raw_msgs:
                msgs.append({
                    "id": str(m.id),
                    "sender_role": m.sender_role,
                    "sender_name": m.sender_name,
                    "sender_username": m.sender_username or "",
                    "body": m.body,
                    "created_at": m.created_at.strftime("%Y-%m-%d %H:%M") if m.created_at else "",
                })
        else:
            msgs.append({
                "id": f"init-{t.id}",
                "sender_role": "customer",
                "sender_name": t.sender_name,
                "sender_username": "",
                "body": t.message,
                "created_at": t.created_at.strftime("%Y-%m-%d %H:%M") if t.created_at else "",
            })
            if t.response:
                msgs.append({
                    "id": f"resp-{t.id}",
                    "sender_role": "pharmacy",
                    "sender_name": t.replied_by or "Pharmacy Staff",
                    "sender_username": "",
                    "body": t.response,
                    "created_at": t.replied_at.strftime("%Y-%m-%d %H:%M") if t.replied_at else "",
                })

        last_msg = msgs[-1] if msgs else {}
        return {
            "id": str(t.id),
            "ticket_number": t.ticket_number,
            "pharmacy_id": str(t.pharmacy_id) if t.pharmacy_id else None,
            "customer_id": str(t.customer_id) if t.customer_id else None,
            "customer_name": cust.name if cust else t.sender_name,
            "customer_phone": (cust.phone or "") if cust else "",
            "patient_code": (cust.patient_code or "") if cust else "",
            "sender_name": t.sender_name,
            "sender_email": t.sender_email,
            "subject": t.subject,
            "message": t.message,
            "priority": t.priority,
            "status": t.status,
            "response": t.response or "",
            "replied_by": t.replied_by or "",
            "replied_at": t.replied_at.strftime("%Y-%m-%d %H:%M") if t.replied_at else None,
            "is_read_by_pharmacy": bool(getattr(t, "is_read_by_pharmacy", False)),
            "is_read_by_customer": bool(getattr(t, "is_read_by_customer", True)),
            "messages_count": len(msgs),
            "last_message_preview": str(last_msg.get("body", t.message))[:100],
            "last_sender_role": last_msg.get("sender_role", "customer"),
            "messages": msgs,
            "created_at": t.created_at.strftime("%Y-%m-%d %H:%M") if t.created_at else "",
            "updated_at": (t.updated_at or t.created_at).strftime("%Y-%m-%d %H:%M") if (t.updated_at or t.created_at) else "",
        }

    def _notify_pharmacy_staff(self, pharmacy_id: Optional[uuid.UUID], ticket: SupportTicket, sender_name: str, summary: str):
        if not pharmacy_id:
            return
        for role_target in ("owner", "pharmacist"):
            self.notifs.emit(
                pharmacy_id=pharmacy_id,
                recipient_role=role_target,
                category="support",
                severity="info",
                entity_type="SupportTicket",
                entity_id=str(ticket.id),
                title=f"Patient Message: {ticket.subject[:65]}",
                message=f"From {sender_name} ({ticket.ticket_number}): {summary[:160]}",
                dedupe_unread=False,
                auto_commit=False,
            )

    def _notify_patient(self, ticket: SupportTicket, replier_name: str, reply_preview: str):
        patient_user: Optional[User] = None
        if ticket.customer_id:
            patient_user = (
                self.db.query(User)
                .filter(User.customer_id == ticket.customer_id, User.is_active == True)
                .first()
            )
        if not patient_user and ticket.user_id:
            patient_user = self.db.query(User).filter(User.id == ticket.user_id).first()

        if patient_user:
            self.notifs.emit(
                pharmacy_id=ticket.pharmacy_id,
                user_id=patient_user.id,
                recipient_role="customer",
                recipient_username=patient_user.username,
                category="support",
                severity="info",
                entity_type="SupportTicket",
                entity_id=str(ticket.id),
                title=f"Pharmacy Reply: {ticket.subject[:65]}",
                message=f"{replier_name} ({ticket.ticket_number}): {reply_preview[:160]}",
                dedupe_unread=False,
                auto_commit=False,
            )

    def create_patient_inquiry(
        self,
        *,
        customer_id: uuid.UUID,
        user: User,
        subject: str,
        message: str,
        sender_name: Optional[str] = None,
        sender_email: Optional[str] = None,
        pharmacy_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        clean_msg = (message or "").strip()
        if len(clean_msg) < 2:
            raise ValueError("Please enter a valid message before sending.")

        clean_subj = (subject or "").strip() or "Patient Inquiry"
        cust = self.db.get(Customer, customer_id)
        if not cust:
            raise ValueError("Customer profile not found.")
        if pharmacy_id and cust.pharmacy_id and cust.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: customer does not belong to this pharmacy.")

        p_id = pharmacy_id or cust.pharmacy_id or user.pharmacy_id
        clean_name = (sender_name or cust.name or user.full_name or user.username).strip()[:100]
        clean_email = (sender_email or cust.email or user.email or f"{user.username}@patient.local").strip()[:100]

        # Duplicate submission protection within 10 seconds
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=10)
        dup = (
            self.db.query(SupportTicket)
            .filter(
                SupportTicket.customer_id == customer_id,
                SupportTicket.subject == clean_subj[:200],
                SupportTicket.message == clean_msg,
                SupportTicket.created_at >= cutoff,
            )
            .first()
        )
        if dup:
            raise ValueError("Duplicate submission blocked: this message was just sent.")

        seq = self.db.query(SupportTicket).count() + 1
        tck_num = f"TCK-PAT-{seq:04d}-{uuid.uuid4().hex[:4].upper()}"
        now = datetime.now(timezone.utc)

        ticket = SupportTicket(
            ticket_number=tck_num,
            pharmacy_id=p_id,
            user_id=user.id,
            customer_id=customer_id,
            sender_name=clean_name,
            sender_email=clean_email,
            subject=clean_subj[:200],
            message=clean_msg,
            priority="Medium",
            status="Open",
            is_read_by_pharmacy=False,
            is_read_by_customer=True,
            updated_at=now,
        )
        self.db.add(ticket)
        self.db.flush()

        first_entry = SupportTicketMessage(
            ticket_id=ticket.id,
            sender_role="customer",
            sender_name=clean_name,
            sender_username=user.username,
            body=clean_msg,
        )
        self.db.add(first_entry)
        self._notify_pharmacy_staff(p_id, ticket, clean_name, clean_msg)
        self.db.commit()
        self.db.refresh(ticket)

        self.audit.log_action(
            user.username,
            "PATIENT_MESSAGE_SENT",
            "SupportTicket",
            str(ticket.id),
            f"Patient {clean_name} sent inquiry {tck_num}: {clean_subj[:60]}",
            pharmacy_id=p_id,
        )
        return self._serialize(ticket)

    def add_patient_followup(
        self,
        *,
        ticket_id: str,
        customer_id: uuid.UUID,
        user: User,
        message: str,
    ) -> Dict[str, Any]:
        clean_msg = (message or "").strip()
        if len(clean_msg) < 1:
            raise ValueError("Reply message cannot be empty.")

        tid = uuid.UUID(str(ticket_id))
        ticket = (
            self.db.query(SupportTicket)
            .options(selectinload(SupportTicket.messages))
            .filter(SupportTicket.id == tid)
            .first()
        )
        if not ticket:
            raise ValueError("Conversation not found.")
        if ticket.customer_id != customer_id:
            raise PermissionError("Access denied: cannot post to another patient's conversation.")

        cutoff = datetime.now(timezone.utc) - timedelta(seconds=10)
        dup = (
            self.db.query(SupportTicketMessage)
            .filter(
                SupportTicketMessage.ticket_id == ticket.id,
                SupportTicketMessage.sender_role == "customer",
                SupportTicketMessage.body == clean_msg,
                SupportTicketMessage.created_at >= cutoff,
            )
            .first()
        )
        if dup:
            raise ValueError("Duplicate reply blocked: identical follow-up was just sent.")

        sender_name = ticket.sender_name or user.full_name or user.username
        self.db.add(
            SupportTicketMessage(
                ticket_id=ticket.id,
                sender_role="customer",
                sender_name=sender_name,
                sender_username=user.username,
                body=clean_msg,
            )
        )
        ticket.status = "Open"
        ticket.is_read_by_pharmacy = False
        ticket.is_read_by_customer = True
        ticket.updated_at = datetime.now(timezone.utc)
        self._notify_pharmacy_staff(ticket.pharmacy_id, ticket, sender_name, clean_msg)
        self.db.commit()
        self.db.refresh(ticket)

        self.audit.log_action(
            user.username,
            "PATIENT_FOLLOWUP_SENT",
            "SupportTicket",
            str(ticket.id),
            f"Patient follow-up on {ticket.ticket_number}",
            pharmacy_id=ticket.pharmacy_id,
        )
        return self._serialize(ticket)

    def list_patient_messages(self, customer_id: uuid.UUID) -> List[Dict[str, Any]]:
        rows = (
            self.db.query(SupportTicket)
            .options(selectinload(SupportTicket.messages))
            .filter(SupportTicket.customer_id == customer_id)
            .order_by(desc(SupportTicket.updated_at), desc(SupportTicket.created_at))
            .all()
        )
        return [self._serialize(t) for t in rows]

    def patient_unread_count(self, customer_id: uuid.UUID) -> int:
        return int(
            self.db.query(SupportTicket.id)
            .filter(SupportTicket.customer_id == customer_id, SupportTicket.is_read_by_customer == False)
            .count()
        )

    def mark_patient_read(self, ticket_id: str, customer_id: uuid.UUID, actor_user: Optional[User] = None) -> Dict[str, Any]:
        tid = uuid.UUID(str(ticket_id))
        ticket = (
            self.db.query(SupportTicket)
            .options(selectinload(SupportTicket.messages))
            .filter(SupportTicket.id == tid)
            .first()
        )
        if not ticket:
            raise ValueError("Conversation not found.")
        if ticket.customer_id != customer_id:
            raise PermissionError("Access denied: cannot modify another patient's message.")
        ticket.is_read_by_customer = True
        if actor_user:
            self.db.query(Notification).filter(
                Notification.user_id == actor_user.id,
                Notification.entity_type == "SupportTicket",
                Notification.entity_id == str(ticket.id),
                Notification.is_read == False,
            ).update({"is_read": True, "read_at": datetime.now(timezone.utc)}, synchronize_session=False)
        self.db.commit()
        self.db.refresh(ticket)
        return self._serialize(ticket)

    def list_pharmacy_messages(
        self,
        *,
        pharmacy_id: Optional[uuid.UUID],
        status: Optional[str] = None,
        unread_only: bool = False,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        q = self.db.query(SupportTicket).options(selectinload(SupportTicket.messages))
        if pharmacy_id is not None:
            q = q.filter(SupportTicket.pharmacy_id == pharmacy_id)
        if status and status not in ("All", ""):
            if status == "Unread":
                q = q.filter(SupportTicket.is_read_by_pharmacy == False)
            else:
                q = q.filter(SupportTicket.status == status)
        if unread_only:
            q = q.filter(SupportTicket.is_read_by_pharmacy == False)

        rows = q.order_by(desc(SupportTicket.updated_at), desc(SupportTicket.created_at)).limit(limit).all()
        cust_ids = {t.customer_id for t in rows if t.customer_id}
        cust_map = {c.id: c for c in self.db.query(Customer).filter(Customer.id.in_(cust_ids)).all()} if cust_ids else {}
        return [self._serialize(t, cust_map=cust_map) for t in rows]

    def pharmacy_unread_count(self, pharmacy_id: Optional[uuid.UUID]) -> int:
        q = self.db.query(SupportTicket.id).filter(SupportTicket.is_read_by_pharmacy == False)
        if pharmacy_id is not None:
            q = q.filter(SupportTicket.pharmacy_id == pharmacy_id)
        return int(q.count())

    def mark_pharmacy_read(
        self,
        ticket_id: str,
        *,
        pharmacy_id: Optional[uuid.UUID],
        actor_user: Optional[User] = None,
    ) -> Dict[str, Any]:
        tid = uuid.UUID(str(ticket_id))
        ticket = (
            self.db.query(SupportTicket)
            .options(selectinload(SupportTicket.messages))
            .filter(SupportTicket.id == tid)
            .first()
        )
        if not ticket:
            raise ValueError("Patient inquiry not found.")
        if pharmacy_id is not None and ticket.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: inquiry belongs to another pharmacy.")

        ticket.is_read_by_pharmacy = True
        self.db.query(Notification).filter(
            Notification.pharmacy_id == ticket.pharmacy_id,
            Notification.entity_type == "SupportTicket",
            Notification.entity_id == str(ticket.id),
            or_(Notification.recipient_role.in_(["owner", "pharmacist"]), Notification.recipient_role.is_(None)),
            Notification.is_read == False,
        ).update({"is_read": True, "read_at": datetime.now(timezone.utc)}, synchronize_session=False)
        self.db.commit()
        self.db.refresh(ticket)
        if actor_user:
            self.audit.log_action(
                actor_user.username,
                "READ_PATIENT_MESSAGE",
                "SupportTicket",
                str(ticket.id),
                f"Marked patient inquiry {ticket.ticket_number} as read",
                pharmacy_id=ticket.pharmacy_id,
            )
        return self._serialize(ticket)

    def reply_to_patient_message(
        self,
        ticket_id: str,
        *,
        pharmacy_id: Optional[uuid.UUID],
        reply_body: str,
        status: str = "Answered",
        actor_user: User,
    ) -> Dict[str, Any]:
        clean_reply = (reply_body or "").strip()
        if len(clean_reply) < 2:
            raise ValueError("Reply message cannot be empty.")

        tid = uuid.UUID(str(ticket_id))
        ticket = (
            self.db.query(SupportTicket)
            .options(selectinload(SupportTicket.messages))
            .filter(SupportTicket.id == tid)
            .first()
        )
        if not ticket:
            raise ValueError("Patient inquiry not found.")
        if pharmacy_id is not None and ticket.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: inquiry belongs to another pharmacy.")

        replier_name = (actor_user.full_name or actor_user.username).strip()
        now = datetime.now(timezone.utc)
        target_status = (status or "Answered").strip()
        if target_status not in ("Answered", "Resolved", "Open"):
            target_status = "Answered"

        self.db.add(
            SupportTicketMessage(
                ticket_id=ticket.id,
                sender_role="pharmacy",
                sender_name=replier_name,
                sender_username=actor_user.username,
                body=clean_reply,
            )
        )
        ticket.response = clean_reply
        ticket.replied_by = replier_name
        ticket.replied_at = now
        ticket.status = target_status
        ticket.is_read_by_pharmacy = True
        ticket.is_read_by_customer = False
        ticket.updated_at = now

        # Clear staff unread notification for this ticket and notify the patient
        self.db.query(Notification).filter(
            Notification.pharmacy_id == ticket.pharmacy_id,
            Notification.entity_type == "SupportTicket",
            Notification.entity_id == str(ticket.id),
            Notification.recipient_role.in_(["owner", "pharmacist"]),
            Notification.is_read == False,
        ).update({"is_read": True, "read_at": now}, synchronize_session=False)

        self._notify_patient(ticket, replier_name, clean_reply)
        self.db.commit()
        self.db.refresh(ticket)

        self.audit.log_action(
            actor_user.username,
            "REPLY_PATIENT_MESSAGE",
            "SupportTicket",
            str(ticket.id),
            f"Pharmacy replied to {ticket.ticket_number} (status={target_status})",
            pharmacy_id=ticket.pharmacy_id,
        )
        return self._serialize(ticket)
