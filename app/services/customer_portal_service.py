import uuid
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone, date
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.models.customer import Customer
from app.models.user import User
from app.models.prescription import Prescription
from app.models.sale import Sale, SaleItem
from app.models.medicine import Medicine
from app.models.pharmacy import SupportTicket, Pharmacy
from app.core.security import hash_password
from app.core.validators import (
    validate_indian_mobile,
    validate_email_address,
    sanitize_mobile_digits,
)
from app.core.permissions import normalize_role
from app.repositories.audit_repository import AuditRepository


def ensure_user_customer_profile(db: Session, user: User, *, commit: bool = True) -> Optional[uuid.UUID]:
    """
    Safely ensure a user with role 'customer' is linked to a single tenant-isolated Customer profile.
    Reuses an existing unclaimed Customer profile in the same pharmacy (matching email or mobile)
    to avoid duplicates, or creates one if absent. Never links across pharmacies or to a profile
    already owned by another User account.
    """
    if not user or normalize_role(user.role) != "customer":
        return None

    if user.customer_id:
        existing_cust = db.query(Customer).filter(Customer.id == user.customer_id).first()
        if existing_cust and (user.pharmacy_id is None or existing_cust.pharmacy_id == user.pharmacy_id):
            return existing_cust.id
        user.customer_id = None

    if not user.pharmacy_id:
        return None

    claimed_ids = {
        row[0]
        for row in db.query(User.customer_id)
        .filter(User.customer_id.isnot(None), User.id != user.id)
        .all()
    }

    candidate: Optional[Customer] = None
    clean_email = user.email.strip().lower() if user.email and user.email.strip() else None
    clean_phone = user.phone.strip() if user.phone and user.phone.strip() else None

    if clean_email:
        matches = (
            db.query(Customer)
            .filter(
                Customer.pharmacy_id == user.pharmacy_id,
                func.lower(Customer.email) == clean_email,
            )
            .order_by(Customer.created_at.asc())
            .all()
        )
        candidate = next((c for c in matches if c.id not in claimed_ids), None)

    if candidate is None and clean_phone:
        phone_digits = sanitize_mobile_digits(clean_phone)
        matches = (
            db.query(Customer)
            .filter(Customer.pharmacy_id == user.pharmacy_id)
            .order_by(Customer.created_at.asc())
            .all()
        )
        for c in matches:
            if c.id in claimed_ids:
                continue
            if (c.phone or "").strip() == clean_phone or (
                phone_digits and len(phone_digits) == 10 and sanitize_mobile_digits(c.phone) == phone_digits
            ):
                candidate = c
                break

    if candidate is None:
        candidate = Customer(
            pharmacy_id=user.pharmacy_id,
            patient_code=f"PAT-{date.today().year}-{uuid.uuid4().hex[:4].upper()}",
            name=(user.full_name or user.username).strip(),
            phone=clean_phone,
            email=clean_email,
            address=user.address.strip() if getattr(user, "address", None) and user.address.strip() else None,
            loyalty_points=0,
            is_active=True,
        )
        db.add(candidate)
        db.flush()
    else:
        if not candidate.email and clean_email:
            candidate.email = clean_email
        if not candidate.phone and clean_phone:
            candidate.phone = clean_phone
        if not candidate.address and getattr(user, "address", None) and user.address.strip():
            candidate.address = user.address.strip()

    user.customer_id = candidate.id
    if commit:
        db.commit()
        db.refresh(user)
    else:
        db.flush()
    return candidate.id


class CustomerPortalService:
    def __init__(self, db: Session):
        self.db = db
        self.audit_repo = AuditRepository(db)

    def register_patient(
        self,
        name: str,
        phone: str,
        email: str,
        address: str,
        password: str,
        pharmacy_id: Optional[str] = None
    ) -> Dict[str, Any]:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Full name is required.")

        clean_phone = validate_indian_mobile(phone, required=True, field_label="Mobile number")
        clean_email = validate_email_address(email, required=True, field_label="Email address").lower()
        clean_addr = (address or "").strip()
        pw = (password or "").strip()
        if len(pw) < 6:
            raise ValueError("Password must be at least 6 characters long.")

        existing_user = (
            self.db.query(User)
            .filter(
                (func.lower(User.username) == clean_email)
                | (func.lower(User.email) == clean_email)
            )
            .first()
        )
        if existing_user:
            raise ValueError(f"An account with email '{clean_email}' already exists.")

        if pharmacy_id:
            try:
                pharm_uuid = uuid.UUID(str(pharmacy_id))
            except ValueError:
                raise ValueError("Selected pharmacy ID is invalid.")
            pharm = (
                self.db.query(Pharmacy)
                .filter(Pharmacy.id == pharm_uuid, Pharmacy.status == "active")
                .first()
            )
            if not pharm:
                raise ValueError("Selected pharmacy is not valid or active.")
            p_id = pharm.id
        else:
            default_p = self.db.query(Pharmacy).filter(Pharmacy.status == "active").first()
            if not default_p:
                raise ValueError("No active pharmacy is available for patient registration.")
            p_id = default_p.id

        dup_phone_user = (
            self.db.query(User)
            .filter(
                User.pharmacy_id == p_id,
                func.lower(User.role) == "customer",
                User.phone == clean_phone,
            )
            .first()
        )
        if dup_phone_user:
            raise ValueError(f"A patient account with mobile number '{clean_phone}' is already registered.")

        # Reuse an unlinked walk-in Customer profile in the same pharmacy if one matches email/phone
        claimed_ids = {
            row[0]
            for row in self.db.query(User.customer_id)
            .filter(User.customer_id.isnot(None))
            .all()
        }
        matching_custs = (
            self.db.query(Customer)
            .filter(
                Customer.pharmacy_id == p_id,
                (func.lower(Customer.email) == clean_email) | (Customer.phone == clean_phone),
            )
            .order_by(Customer.created_at.asc())
            .all()
        )
        if any(c.id in claimed_ids for c in matching_custs):
            raise ValueError("A patient portal account already exists for this profile. Please sign in.")

        customer = matching_custs[0] if matching_custs else None
        try:
            if customer is None:
                customer = Customer(
                    name=clean_name,
                    phone=clean_phone,
                    email=clean_email,
                    address=clean_addr,
                    patient_code=f"PAT-{date.today().year}-{uuid.uuid4().hex[:4].upper()}",
                    loyalty_points=0,
                    pharmacy_id=p_id,
                    is_active=True,
                )
                self.db.add(customer)
                self.db.flush()
            else:
                customer.name = clean_name
                customer.phone = clean_phone
                customer.email = clean_email
                if clean_addr:
                    customer.address = clean_addr
                customer.is_active = True
                self.db.flush()

            user = User(
                username=clean_email,
                hashed_password=hash_password(pw),
                full_name=clean_name,
                role="customer",
                pharmacy_id=p_id,
                customer_id=customer.id,
                email=clean_email,
                phone=clean_phone,
                address=clean_addr or None,
                is_active=True,
            )
            self.db.add(user)
            self.db.commit()
            self.db.refresh(customer)
            self.db.refresh(user)
        except Exception:
            self.db.rollback()
            raise

        self.audit_repo.log_action(
            user.username,
            "PATIENT_REGISTRATION",
            "Customer",
            str(customer.id),
            f"New patient self-registered: {clean_name}",
            pharmacy_id=p_id,
        )
        return {
            "customer_id": str(customer.id),
            "user_id": str(user.id),
            "username": user.username,
            "name": customer.name,
            "email": customer.email,
            "phone": customer.phone,
            "pharmacy_id": str(p_id),
        }

    def get_dashboard_metrics(self, customer_id: Optional[str] = None) -> Dict[str, Any]:
        if not customer_id:
            return {
                "active_prescriptions": 0,
                "completed_orders": 0,
                "total_spent": 0.0,
                "loyalty_points": 0,
                "recent_orders": [],
                "recent_prescriptions": []
            }

        c_id = uuid.UUID(str(customer_id))
        cust = self.db.query(Customer).filter(Customer.id == c_id).first()
        loyalty_pts = (cust.loyalty_points or 0) if cust else 0

        rxs = (
            self.db.query(Prescription)
            .filter(Prescription.customer_id == c_id)
            .order_by(Prescription.created_at.desc())
            .all()
        )
        sales = (
            self.db.query(Sale)
            .filter(Sale.customer_id == c_id)
            .order_by(Sale.created_at.desc())
            .all()
        )
        total_spent = sum(float(s.total_amount) for s in sales)

        return {
            "active_prescriptions": len(rxs),
            "completed_orders": len(sales),
            "total_spent": round(total_spent, 2),
            "loyalty_points": loyalty_pts,
            "recent_orders": [
                {
                    "id": str(s.id),
                    "invoice_number": s.invoice_number,
                    "sale_date": s.created_at.strftime("%Y-%m-%d %H:%M"),
                    "total_amount": float(s.total_amount),
                    "payment_status": s.payment_status,
                }
                for s in sales[:5]
            ],
            "recent_prescriptions": [
                {
                    "id": str(r.id),
                    "rx_number": r.prescription_number,
                    "doctor_name": r.doctor_name,
                    "status": r.status or "Pending",
                    "created_at": r.created_at.strftime("%Y-%m-%d"),
                }
                for r in rxs[:5]
            ]
        }

    def get_my_profile(self, customer_id: uuid.UUID) -> Dict[str, Any]:
        cust = self.db.query(Customer).filter(Customer.id == customer_id).first()
        if not cust:
            raise ValueError("Customer profile not found.")
        pharm = self.db.query(Pharmacy).filter(Pharmacy.id == cust.pharmacy_id).first() if cust.pharmacy_id else None
        return {
            "customer_id": str(cust.id),
            "name": cust.name,
            "phone": cust.phone or "",
            "email": cust.email or "",
            "address": cust.address or "",
            "loyalty_points": cust.loyalty_points or 0,
            "pharmacy_name": pharm.name if pharm else "MediCare Pharmacy",
            "member_since": cust.created_at.strftime("%Y-%m-%d")
        }

    def update_my_profile(
        self,
        customer_id: uuid.UUID,
        user: User,
        name: str,
        phone: str,
        email: str,
        address: str
    ) -> Dict[str, Any]:
        cust = self.db.query(Customer).filter(Customer.id == customer_id).first()
        if not cust:
            raise ValueError("Customer profile not found.")
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Full name is required.")
        clean_phone = validate_indian_mobile(phone, required=True, field_label="Mobile number")
        clean_email = validate_email_address(email, required=True, field_label="Email address").lower()
        dup_email_user = (
            self.db.query(User)
            .filter(func.lower(User.email) == clean_email, User.id != user.id)
            .first()
        )
        if dup_email_user:
            raise ValueError(f"Email '{clean_email}' is already linked to another account.")

        cust.name = clean_name
        cust.phone = clean_phone
        cust.email = clean_email
        cust.address = (address or "").strip()

        user.full_name = clean_name
        user.phone = clean_phone
        user.email = clean_email
        user.address = cust.address or None
        self.db.commit()

        self.audit_repo.log_action(
            user.username,
            "UPDATE_MY_PROFILE",
            "Customer",
            str(cust.id),
            "Customer updated personal profile details",
            pharmacy_id=cust.pharmacy_id
        )
        return self.get_my_profile(customer_id)

    def get_available_catalog(
        self,
        search: Optional[str] = None,
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> List[Dict[str, Any]]:
        query = self.db.query(Medicine).filter(Medicine.is_active == True)
        if pharmacy_id is not None:
            query = query.filter(Medicine.pharmacy_id == pharmacy_id)
        if search:
            s = f"%{search.strip()}%"
            query = query.filter((Medicine.name.ilike(s)) | (Medicine.generic_name.ilike(s)))

        meds = query.limit(50).all()
        result = []
        for m in meds:
            avail_stock = sum(b.current_stock for b in m.batches if b.is_active and b.current_stock > 0)
            in_stock = avail_stock > 0
            price = float(m.batches[0].selling_price) if m.batches else 0.0

            result.append({
                "id": str(m.id),
                "name": m.name,
                "generic_name": m.generic_name or "N/A",
                "category": m.category.name if m.category else "General",
                "unit": m.unit or "Unit",
                "prescription_required": m.prescription_required,
                "in_stock": in_stock,
                "available_stock": avail_stock,
                "price": price
            })
        return result

    def upload_prescription(
        self,
        customer_id: Optional[str],
        doctor_name: str,
        doctor_registration: Optional[str],
        notes: str,
        actor_username: str = "customer",
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> Dict[str, Any]:
        if not customer_id:
            raise ValueError("Patient profile is required to upload a prescription.")
        c_id = uuid.UUID(str(customer_id))
        cust = self.db.query(Customer).filter(Customer.id == c_id).first()
        if not cust:
            raise ValueError("Patient profile not found.")

        p_id = pharmacy_id or cust.pharmacy_id
        seq = self.db.query(Prescription).count() + 1
        rx_number = f"RX-WEB-{datetime.now(timezone.utc).year}-{seq:04d}-{uuid.uuid4().hex[:4].upper()}"

        rx = Prescription(
            prescription_number=rx_number,
            customer_id=c_id,
            pharmacy_id=p_id,
            doctor_name=doctor_name.strip(),
            doctor_registration=doctor_registration.strip() if doctor_registration else None,
            prescription_date=datetime.now(timezone.utc).date(),
            notes=notes.strip(),
            status="Pending"
        )
        self.db.add(rx)
        self.db.commit()
        self.db.refresh(rx)

        self.audit_repo.log_action(
            actor_username,
            "UPLOAD_PRESCRIPTION",
            "Prescription",
            str(rx.id),
            f"Patient uploaded prescription {rx.prescription_number} for clinical review",
            pharmacy_id=p_id
        )
        return {
            "id": str(rx.id),
            "rx_number": rx.prescription_number,
            "status": rx.status,
            "doctor_name": rx.doctor_name
        }

    def list_my_prescriptions(self, customer_id: Optional[str] = None) -> List[Dict[str, Any]]:
        if not customer_id:
            return []
        c_id = uuid.UUID(str(customer_id))

        rxs = (
            self.db.query(Prescription)
            .filter(Prescription.customer_id == c_id)
            .order_by(Prescription.created_at.desc())
            .all()
        )
        return [
            {
                "id": str(r.id),
                "rx_number": r.prescription_number or f"RX-{str(r.id)[:8].upper()}",
                "doctor_name": r.doctor_name,
                "status": r.status or "Pending",
                "notes": r.notes or "",
                "dispensing_notes": getattr(r, "dispensing_notes", "") or "",
                "created_at": r.created_at.strftime("%Y-%m-%d %H:%M")
            }
            for r in rxs
        ]

    def list_my_orders(self, customer_id: Optional[str] = None) -> List[Dict[str, Any]]:
        if not customer_id:
            return []
        c_id = uuid.UUID(str(customer_id))

        sales = (
            self.db.query(Sale)
            .filter(Sale.customer_id == c_id)
            .order_by(Sale.created_at.desc())
            .all()
        )
        return [
            {
                "id": str(s.id),
                "invoice_number": s.invoice_number,
                "sale_date": s.created_at.strftime("%Y-%m-%d %H:%M"),
                "total_amount": float(s.total_amount),
                "payment_status": s.payment_status,
                "payment_method": s.payment_method,
                "items_count": len(s.items)
            }
            for s in sales
        ]

    def get_my_invoice_detail(self, customer_id: uuid.UUID, sale_id: uuid.UUID) -> Dict[str, Any]:
        sale = self.db.query(Sale).filter(Sale.id == sale_id, Sale.customer_id == customer_id).first()
        if not sale:
            raise ValueError("Invoice not found or access denied.")
        return {
            "id": str(sale.id),
            "invoice_number": sale.invoice_number,
            "customer_name": sale.customer_name,
            "customer_phone": sale.customer_phone,
            "subtotal": float(sale.subtotal),
            "discount_percent": float(sale.discount_percent),
            "discount_amount": float(sale.discount_amount),
            "tax_percent": float(sale.tax_percent),
            "tax_amount": float(sale.tax_amount),
            "total_amount": float(sale.total_amount),
            "payment_method": sale.payment_method,
            "payment_status": sale.payment_status,
            "cashier_name": sale.cashier_name,
            "created_at": sale.created_at.isoformat(),
            "items": [
                {
                    "medicine_name": it.medicine_name,
                    "batch_number": it.batch_number,
                    "quantity": it.quantity,
                    "unit_price": float(it.unit_price),
                    "subtotal": float(it.subtotal),
                }
                for it in sale.items
            ]
        }

    def submit_support_ticket(
        self,
        sender_name: Optional[str],
        sender_email: Optional[str],
        subject: str,
        message: str,
        customer_id: Optional[str] = None,
        pharmacy_id: Optional[uuid.UUID] = None,
        user: Optional[User] = None,
    ) -> Dict[str, Any]:
        clean_msg = (message or "").strip()
        if len(clean_msg) < 2:
            raise ValueError("Message cannot be empty.")
        if user is not None and customer_id:
            from app.services.support_messaging_service import SupportMessagingService
            return SupportMessagingService(self.db).create_patient_inquiry(
                customer_id=uuid.UUID(str(customer_id)),
                user=user,
                subject=subject,
                message=clean_msg,
                sender_name=sender_name,
                sender_email=sender_email,
                pharmacy_id=pharmacy_id,
            )

        p_id = pharmacy_id
        cust_uuid = uuid.UUID(str(customer_id)) if customer_id else None
        if not p_id and cust_uuid:
            cust = self.db.query(Customer).filter(Customer.id == cust_uuid).first()
            p_id = cust.pharmacy_id if cust else None

        seq = self.db.query(SupportTicket).count() + 1
        tck_num = f"TCK-PAT-{seq:04d}-{uuid.uuid4().hex[:4].upper()}"

        clean_name = (sender_name or "Patient").strip()
        clean_email = (sender_email or "patient@local").strip()
        clean_subj = (subject or "").strip() or "Patient Inquiry"
        ticket = SupportTicket(
            ticket_number=tck_num,
            pharmacy_id=p_id,
            customer_id=cust_uuid,
            sender_name=clean_name,
            sender_email=clean_email,
            subject=clean_subj,
            message=clean_msg,
            priority="Medium",
            status="Open",
            is_read_by_pharmacy=False,
            is_read_by_customer=True,
        )
        self.db.add(ticket)
        self.db.flush()
        from app.models.pharmacy import SupportTicketMessage
        self.db.add(
            SupportTicketMessage(
                ticket_id=ticket.id,
                sender_role="customer",
                sender_name=clean_name,
                body=clean_msg,
            )
        )
        if p_id:
            from app.services.notification_service import NotificationService
            for r_role in ("owner", "pharmacist"):
                NotificationService(self.db).emit(
                    pharmacy_id=p_id,
                    recipient_role=r_role,
                    category="support",
                    severity="info",
                    entity_type="SupportTicket",
                    entity_id=str(ticket.id),
                    title=f"Patient Message: {clean_subj[:65]}",
                    message=f"From {clean_name} ({tck_num}): {clean_msg[:160]}",
                    dedupe_unread=False,
                    auto_commit=False,
                )
        self.db.commit()
        self.db.refresh(ticket)
        return {"id": str(ticket.id), "ticket_number": ticket.ticket_number, "status": ticket.status}
