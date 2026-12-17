import uuid
from typing import Optional
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.permissions import require_roles, normalize_role, resolve_tenant_pharmacy_id
from app.models.user import User
from app.models.pharmacy import Pharmacy
from app.services.customer_portal_service import CustomerPortalService, ensure_user_customer_profile

router = APIRouter(prefix="/api/v1/customer-portal", tags=["Customer Portal"])


class PatientRegisterRequest(BaseModel):
    name: str
    phone: str
    email: str
    address: str
    password: str
    pharmacy_id: Optional[str] = None


class UploadRxRequest(BaseModel):
    doctor_name: str
    doctor_registration: Optional[str] = None
    notes: str = ""
    customer_id: Optional[str] = None


class UpdateProfileRequest(BaseModel):
    name: str
    phone: str
    email: str
    address: str


class CustomerTicketRequest(BaseModel):
    sender_name: Optional[str] = None
    sender_email: Optional[str] = None
    subject: str = "Patient Inquiry"
    message: str
    customer_id: Optional[str] = None


class CustomerFollowupRequest(BaseModel):
    message: str
    customer_id: Optional[str] = None


def _resolve_customer_id(
    current_user: User,
    requested_customer_id: Optional[str] = None,
    db: Optional[Session] = None,
) -> uuid.UUID:
    if normalize_role(current_user.role) == "super_admin":
        if not requested_customer_id:
            raise HTTPException(status_code=400, detail="customer_id required for super_admin query.")
        return uuid.UUID(str(requested_customer_id))
    if not current_user.customer_id and db is not None and current_user.pharmacy_id:
        ensure_user_customer_profile(db, current_user)
    if not current_user.customer_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is not linked to a customer profile.")
    if requested_customer_id and str(requested_customer_id).strip() != str(current_user.customer_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: cannot view or modify another customer's records."
        )
    return current_user.customer_id


@router.get("/pharmacies-public")
def list_active_pharmacies_for_signup(db: Session = Depends(get_db)):
    pharmacies = db.query(Pharmacy).filter(Pharmacy.status == "active").all()
    return [{"id": str(p.id), "name": p.name, "address": p.address or ""} for p in pharmacies]


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_patient(req: PatientRegisterRequest, db: Session = Depends(get_db)):
    svc = CustomerPortalService(db)
    try:
        return svc.register_patient(
            name=req.name,
            phone=req.phone,
            email=req.email,
            address=req.address,
            password=req.password,
            pharmacy_id=req.pharmacy_id
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/dashboard")
def get_dashboard(
    customer_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db)
):
    c_id = _resolve_customer_id(current_user, customer_id, db=db)
    svc = CustomerPortalService(db)
    return svc.get_dashboard_metrics(str(c_id))


@router.get("/profile")
def get_my_profile(
    customer_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db)
):
    c_id = _resolve_customer_id(current_user, customer_id, db=db)
    svc = CustomerPortalService(db)
    try:
        return svc.get_my_profile(c_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/profile")
def update_my_profile(
    req: UpdateProfileRequest,
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db)
):
    c_id = _resolve_customer_id(current_user, db=db)
    svc = CustomerPortalService(db)
    try:
        return svc.update_my_profile(
            customer_id=c_id,
            user=current_user,
            name=req.name,
            phone=req.phone,
            email=req.email,
            address=req.address
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/catalog")
def get_catalog(
    search: Optional[str] = None,
    pharmacy_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user, pharmacy_id)
    svc = CustomerPortalService(db)
    return svc.get_available_catalog(search, pharmacy_id=p_id)


@router.post("/prescriptions", status_code=status.HTTP_201_CREATED)
def upload_prescription(
    req: UploadRxRequest,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db)
):
    c_id = _resolve_customer_id(current_user, req.customer_id, db=db)
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = CustomerPortalService(db)
    try:
        return svc.upload_prescription(
            customer_id=str(c_id),
            doctor_name=req.doctor_name,
            doctor_registration=req.doctor_registration,
            notes=req.notes,
            actor_username=current_user.username,
            pharmacy_id=p_id
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/prescriptions")
def list_my_prescriptions(
    customer_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db)
):
    c_id = _resolve_customer_id(current_user, customer_id, db=db)
    svc = CustomerPortalService(db)
    return svc.list_my_prescriptions(str(c_id))


@router.get("/orders")
def list_my_orders(
    customer_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db)
):
    c_id = _resolve_customer_id(current_user, customer_id, db=db)
    svc = CustomerPortalService(db)
    return svc.list_my_orders(str(c_id))


@router.get("/orders/{sale_id}")
def get_my_invoice_detail(
    sale_id: str,
    customer_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db)
):
    c_id = _resolve_customer_id(current_user, customer_id, db=db)
    svc = CustomerPortalService(db)
    try:
        return svc.get_my_invoice_detail(c_id, uuid.UUID(sale_id))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get("/deliveries")
def list_my_deliveries(
    customer_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db),
):
    c_id = _resolve_customer_id(current_user, customer_id, db=db)
    from app.services.delivery_service import DeliveryService
    return DeliveryService(db).get_customer_tracking(c_id)


@router.get("/orders/{sale_id}/delivery")
def track_my_order_delivery(
    sale_id: str,
    customer_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db),
):
    c_id = _resolve_customer_id(current_user, customer_id, db=db)
    from app.services.delivery_service import DeliveryService
    tracks = DeliveryService(db).get_customer_tracking(c_id, sale_id=sale_id)
    if not tracks:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No home delivery scheduled for this order.")
    return tracks[0]


@router.post("/deliveries/{delivery_id}/resend-otp")
def resend_my_delivery_otp(
    delivery_id: str,
    customer_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db),
):
    c_id = _resolve_customer_id(current_user, customer_id, db=db)
    from app.services.delivery_service import DeliveryService
    try:
        return DeliveryService(db).resend_patient_otp(
            delivery_id, customer_id=c_id, actor_user=current_user
        )
    except PermissionError as e:
        msg = str(e)
        if msg.startswith("RATE_LIMIT:"):
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=msg.replace("RATE_LIMIT:", "").strip())
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=msg)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


class CustomerSelfCreditPayRequest(BaseModel):
    amount: float
    payment_method: str = "UPI"
    payment_reference: Optional[str] = None
    sale_id: Optional[str] = None
    notes: Optional[str] = None
    customer_id: Optional[str] = None


@router.get("/credit-ledger")
def get_my_credit_ledger(
    customer_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db),
):
    from app.services.finance_service import KhataService
    c_id = _resolve_customer_id(current_user, customer_id, db=db)
    return KhataService(db).get_customer_credit_ledger(c_id)


@router.post("/credit-payments", status_code=status.HTTP_201_CREATED)
def pay_my_credit_balance(
    req: CustomerSelfCreditPayRequest,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db),
):
    from app.services.finance_service import KhataService
    c_id = _resolve_customer_id(current_user, req.customer_id, db=db)
    try:
        return KhataService(db).record_credit_payment(
            customer_id=c_id,
            amount=req.amount,
            payment_method=req.payment_method,
            payment_reference=req.payment_reference,
            sale_id=req.sale_id,
            notes=req.notes,
            actor_username=current_user.username,
            require_utr_on_digital=True,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


class CustomerFeedbackRequest(BaseModel):
    sale_id: Optional[str] = None
    overall_rating: int
    billing_rating: Optional[int] = None
    dispensing_rating: Optional[int] = None
    delivery_rating: Optional[int] = None
    category: str = "Service"
    comment: Optional[str] = None
    customer_id: Optional[str] = None


@router.get("/feedback")
def list_my_feedback(
    customer_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db),
):
    from app.services.feedback_service import FeedbackService
    c_id = _resolve_customer_id(current_user, customer_id, db=db)
    return FeedbackService(db).list_feedback(customer_id=c_id)


@router.post("/feedback", status_code=status.HTTP_201_CREATED)
def submit_my_feedback(
    req: CustomerFeedbackRequest,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db),
):
    from app.services.feedback_service import FeedbackService
    c_id = _resolve_customer_id(current_user, req.customer_id, db=db)
    try:
        return FeedbackService(db).submit_feedback(
            customer_id=c_id,
            overall_rating=req.overall_rating,
            billing_rating=req.billing_rating,
            dispensing_rating=req.dispensing_rating,
            delivery_rating=req.delivery_rating,
            category=req.category,
            comment=req.comment,
            sale_id=req.sale_id,
            actor_username=current_user.username,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/messages")
def list_my_messages(
    customer_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db),
):
    c_id = _resolve_customer_id(current_user, customer_id, db=db)
    from app.services.support_messaging_service import SupportMessagingService
    return SupportMessagingService(db).list_patient_messages(c_id)


@router.get("/messages/unread-count")
def get_my_unread_messages_count(
    customer_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db),
):
    c_id = _resolve_customer_id(current_user, customer_id, db=db)
    from app.services.support_messaging_service import SupportMessagingService
    return {"unread_count": SupportMessagingService(db).patient_unread_count(c_id)}


@router.post("/messages", status_code=status.HTTP_201_CREATED)
def send_message_to_pharmacy(
    req: CustomerTicketRequest,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db),
):
    c_id = _resolve_customer_id(current_user, req.customer_id, db=db)
    p_id = resolve_tenant_pharmacy_id(current_user)
    from app.services.support_messaging_service import SupportMessagingService
    try:
        return SupportMessagingService(db).create_patient_inquiry(
            customer_id=c_id,
            user=current_user,
            subject=req.subject,
            message=req.message,
            sender_name=req.sender_name,
            sender_email=req.sender_email,
            pharmacy_id=p_id,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/messages/{ticket_id}/reply")
def reply_my_message_thread(
    ticket_id: str,
    req: CustomerFollowupRequest,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db),
):
    c_id = _resolve_customer_id(current_user, req.customer_id, db=db)
    from app.services.support_messaging_service import SupportMessagingService
    try:
        return SupportMessagingService(db).add_patient_followup(
            ticket_id=ticket_id,
            customer_id=c_id,
            user=current_user,
            message=req.message,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/messages/{ticket_id}/read")
def mark_my_message_read(
    ticket_id: str,
    customer_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db),
):
    c_id = _resolve_customer_id(current_user, customer_id, db=db)
    from app.services.support_messaging_service import SupportMessagingService
    try:
        return SupportMessagingService(db).mark_patient_read(ticket_id, c_id, actor_user=current_user)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post("/support", status_code=status.HTTP_201_CREATED)
def submit_support_ticket(
    req: CustomerTicketRequest,
    current_user: User = Depends(require_roles("super_admin", "customer")),
    db: Session = Depends(get_db)
):
    c_id = _resolve_customer_id(current_user, req.customer_id, db=db)
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = CustomerPortalService(db)
    try:
        return svc.submit_support_ticket(
            sender_name=req.sender_name,
            sender_email=req.sender_email,
            subject=req.subject,
            message=req.message,
            customer_id=str(c_id),
            pharmacy_id=p_id,
            user=current_user,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
