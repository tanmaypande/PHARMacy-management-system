"""
End-to-End Integration & Security Verification Suite for:
1. Patient <-> Pharmacy Two-Way Messaging & Notifications
2. Secure Patient-Only Delivery OTP Generation, Channel Dispatch, Verification, Lockout & Replay Protection
3. UI Controls Verification for CustomerPortalView, OwnerView, PharmacistView & DeliveryTrackModal
"""
import os
import sys
import uuid
import pathlib
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import pytest

from app.main_api import app
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.batch import MedicineBatch
from app.models.customer import Customer
from app.models.delivery import Delivery
from app.models.medicine import Category, Medicine
from app.models.pharmacy import Notification, Pharmacy, SupportTicket
from app.models.user import User
from tests.auth_helpers import make_authed_client


@pytest.fixture
def msg_otp_env():
    db = SessionLocal()
    try:
        owner = db.query(User).filter(User.username == "owner").first()
        pid = owner.pharmacy_id
        pharm = db.query(Pharmacy).filter(Pharmacy.id == pid).first()

        tag = uuid.uuid4().hex[:5]
        pharmacist = User(
            username=f"pharm_{tag}",
            hashed_password=hash_password("pharm123"),
            full_name="Dr. Meera Clinical",
            role="pharmacist",
            pharmacy_id=pid,
            is_active=True,
        )
        db.add(pharmacist)

        courier = User(
            username=f"cour_{tag}",
            hashed_password=hash_password("cour123"),
            full_name="Rohan Courier",
            role="delivery_personnel",
            pharmacy_id=pid,
            phone="9876500001",
            is_active=True,
        )
        db.add(courier)

        # Patient A (primary test patient)
        cust_a = Customer(
            pharmacy_id=pid,
            patient_code=f"PAT-A-{tag.upper()}",
            name=f"Patient Alpha {tag}",
            phone=f"98111{int(uuid.uuid4().int % 90000 + 10000)}",
            email=f"alpha_{tag}@test.local",
            address="12 Park Street, Pune",
            is_active=True,
        )
        db.add(cust_a)
        db.flush()
        user_a = User(
            username=f"pat_a_{tag}",
            hashed_password=hash_password("patpass123"),
            full_name=cust_a.name,
            role="customer",
            pharmacy_id=pid,
            customer_id=cust_a.id,
            email=cust_a.email,
            phone=cust_a.phone,
            address=cust_a.address,
            is_active=True,
        )
        db.add(user_a)

        # Patient B (for strict cross-patient isolation tests)
        cust_b = Customer(
            pharmacy_id=pid,
            patient_code=f"PAT-B-{tag.upper()}",
            name=f"Patient Beta {tag}",
            phone=f"98222{int(uuid.uuid4().int % 90000 + 10000)}",
            email=f"beta_{tag}@test.local",
            address="99 Hill Road, Pune",
            is_active=True,
        )
        db.add(cust_b)
        db.flush()
        user_b = User(
            username=f"pat_b_{tag}",
            hashed_password=hash_password("patpass123"),
            full_name=cust_b.name,
            role="customer",
            pharmacy_id=pid,
            customer_id=cust_b.id,
            email=cust_b.email,
            phone=cust_b.phone,
            address=cust_b.address,
            is_active=True,
        )
        db.add(user_b)

        # Other active Pharmacy Owner (tenant isolation)
        other_p = db.query(Pharmacy).filter(Pharmacy.id != pid, Pharmacy.status == "active").first()
        if not other_p:
            other_p = Pharmacy(
                name=f"Iso Pharm {tag}",
                license_number=f"ISO-{tag}",
                owner_name="Other Owner",
                email=f"iso_{tag}@pharm.local",
                phone="9899999999",
                status="active",
            )
            db.add(other_p)
            db.flush()
        other_owner = User(
            username=f"other_own_{tag}",
            hashed_password=hash_password("other123"),
            full_name="Other Pharmacy Owner",
            role="owner",
            pharmacy_id=other_p.id,
            is_active=True,
        )
        db.add(other_owner)

        # Active OTC medicine batch for delivery tests
        cat = db.query(Category).filter(Category.pharmacy_id == pid).first()
        if not cat:
            cat = Category(name=f"General {tag}", pharmacy_id=pid)
            db.add(cat)
            db.flush()
        med = Medicine(
            name=f"Paracetamol 650mg {tag}",
            medicine_code=f"PCM-{tag.upper()}",
            generic_name="Paracetamol",
            category_id=cat.id,
            pharmacy_id=pid,
            prescription_required=False,
            reorder_level=5,
        )
        db.add(med)
        db.flush()
        batch = MedicineBatch(
            medicine_id=med.id,
            pharmacy_id=pid,
            batch_number=f"LOT-MSG-{tag.upper()}",
            expiry_date=date.today() + timedelta(days=300),
            cost_price=Decimal("10.00"),
            selling_price=Decimal("25.00"),
            quantity=50,
            is_active=True,
        )
        db.add(batch)
        db.commit()

        return {
            "pharmacy_id": str(pid),
            "pharmacy_name": pharm.name if pharm else "Pharmacy",
            "owner_username": owner.username,
            "pharmacist_username": pharmacist.username,
            "courier_id": str(courier.id),
            "courier_username": courier.username,
            "user_a_username": user_a.username,
            "customer_a_id": str(cust_a.id),
            "customer_a_phone": cust_a.phone,
            "user_b_username": user_b.username,
            "other_owner_username": other_owner.username,
            "batch_id": str(batch.id),
        }
    finally:
        db.close()


def test_e2e_patient_to_pharmacy_messaging_and_notifications(msg_otp_env):
    """Covers E2E Scenarios 1-7 & 17 (messaging)."""
    pat_a = make_authed_client(app, msg_otp_env["user_a_username"], "patpass123")
    pat_b = make_authed_client(app, msg_otp_env["user_b_username"], "patpass123")
    owner_c = make_authed_client(app, "owner", "owner123")
    pharm_c = make_authed_client(app, msg_otp_env["pharmacist_username"], "pharm123")
    other_own = make_authed_client(app, msg_otp_env["other_owner_username"], "other123")

    # 1. Empty message rejected
    r_empty = pat_a.post(
        "/api/v1/customer-portal/messages",
        json={"subject": "Dosing Question", "message": "   "},
    )
    assert r_empty.status_code == 400

    # 2. Patient sends valid message -> persisted in DB with customer_id + thread entry
    msg_text = f"Can I take Paracetamol after dinner? Ref-{uuid.uuid4().hex[:5]}"
    r_send = pat_a.post(
        "/api/v1/customer-portal/messages",
        json={"subject": "Dosage Timing Question", "message": msg_text},
    )
    assert r_send.status_code == 201, r_send.text
    ticket = r_send.json()
    tid = ticket["id"]
    assert ticket["is_read_by_pharmacy"] is False
    assert ticket["messages_count"] == 1
    assert ticket["messages"][0]["sender_role"] == "customer"

    # Duplicate rapid submission blocked
    r_dup = pat_a.post(
        "/api/v1/customer-portal/messages",
        json={"subject": "Dosage Timing Question", "message": msg_text},
    )
    assert r_dup.status_code == 400
    assert "duplicate" in r_dup.text.lower()

    # 3. Verify persisted in PostgreSQL
    db = SessionLocal()
    try:
        row = db.query(SupportTicket).filter(SupportTicket.id == uuid.UUID(tid)).first()
        assert row is not None
        assert row.message == msg_text
        assert str(row.customer_id) == msg_otp_env["customer_a_id"]
    finally:
        db.close()

    # 4. Pharmacy (Owner & Pharmacist) receive notification & unread badge
    own_notifs = owner_c.get("/api/v1/notifications?unread_only=true&category=support").json()
    assert any(str(n.get("entity_id")) == tid for n in own_notifs)
    assert pharm_c.get("/api/v1/messages/unread-count").json()["unread_count"] >= 1

    # 5. Pharmacy opens & marks message as read -> unread flag clears
    r_inbox = pharm_c.get("/api/v1/messages").json()
    assert any(m["id"] == tid and m["is_read_by_pharmacy"] is False for m in r_inbox)
    r_read = pharm_c.post(f"/api/v1/messages/{tid}/read")
    assert r_read.status_code == 200
    assert r_read.json()["is_read_by_pharmacy"] is True

    # 6. Pharmacy sends reply -> patient notified + unread reply flag set
    reply_txt = "Yes, take 1 tablet after food with a full glass of water."
    r_rep = pharm_c.post(
        f"/api/v1/messages/{tid}/reply",
        json={"reply": reply_txt, "status": "Answered"},
    )
    assert r_rep.status_code == 200, r_rep.text
    rep_data = r_rep.json()
    assert rep_data["status"] == "Answered"
    assert rep_data["messages_count"] == 2
    assert rep_data["is_read_by_customer"] is False

    # 7. Patient receives notification and sees reply in message history
    pat_notifs = pat_a.get("/api/v1/notifications?unread_only=true&category=support").json()
    assert any(str(n.get("entity_id")) == tid for n in pat_notifs)
    assert pat_a.get("/api/v1/customer-portal/messages/unread-count").json()["unread_count"] >= 1

    pat_msgs = pat_a.get("/api/v1/customer-portal/messages").json()
    thread = next(m for m in pat_msgs if m["id"] == tid)
    assert len(thread["messages"]) == 2
    assert thread["messages"][1]["sender_role"] == "pharmacy"
    assert thread["messages"][1]["body"] == reply_txt

    # Patient posts follow-up reply and marks read
    assert pat_a.post(f"/api/v1/customer-portal/messages/{tid}/read").status_code == 200
    r_fup = pat_a.post(
        f"/api/v1/customer-portal/messages/{tid}/reply",
        json={"message": "Thank you! Should I avoid coffee as well?"},
    )
    assert r_fup.status_code == 200
    assert r_fup.json()["messages_count"] == 3
    assert r_fup.json()["is_read_by_pharmacy"] is False

    # 17a. Unauthorized cross-patient and cross-pharmacy isolation checks
    assert pat_b.post(f"/api/v1/customer-portal/messages/{tid}/reply", json={"message": "Spy"}).status_code == 403
    assert pat_b.post(f"/api/v1/customer-portal/messages/{tid}/read").status_code == 403
    assert not any(m["id"] == tid for m in pat_b.get("/api/v1/customer-portal/messages").json())
    assert other_own.post(f"/api/v1/messages/{tid}/reply", json={"reply": "Cross tenant"}).status_code == 403


def test_e2e_delivery_otp_generation_patient_view_verification_expiry_reuse_and_isolation(msg_otp_env):
    """Covers E2E Scenarios 8-17 (Delivery OTP complete lifecycle & security)."""
    owner_c = make_authed_client(app, "owner", "owner123")
    courier_c = make_authed_client(app, msg_otp_env["courier_username"], "cour123")
    pat_a = make_authed_client(app, msg_otp_env["user_a_username"], "patpass123")
    pat_b = make_authed_client(app, msg_otp_env["user_b_username"], "patpass123")
    other_own = make_authed_client(app, msg_otp_env["other_owner_username"], "other123")

    # 8. Pharmacy creates bill & schedules home delivery
    sale_r = owner_c.post(
        "/api/v1/sales",
        json={
            "customer_id": msg_otp_env["customer_a_id"],
            "customer_name": "Patient Alpha",
            "customer_phone": msg_otp_env["customer_a_phone"],
            "payment_method": "Cash",
            "amount_paid": 25.00,
            "items": [{"batch_id": msg_otp_env["batch_id"], "quantity": 1}],
        },
    )
    assert sale_r.status_code == 201, sale_r.text
    sale_id = sale_r.json()["id"]

    dlv_r = owner_c.post(
        "/api/v1/deliveries",
        json={
            "sale_id": sale_id,
            "delivery_address": "12 Park Street, Pune",
            "contact_phone": msg_otp_env["customer_a_phone"],
            "courier_id": msg_otp_env["courier_id"],
            "payment_mode": "Prepaid",
        },
    )
    assert dlv_r.status_code == 201, dlv_r.text
    dlv = dlv_r.json()
    dlv_id = dlv["id"]

    # Pharmacy/Courier responses and notifications must NEVER leak raw OTP
    assert "delivery_otp_for_customer" not in dlv
    assert "customer_delivery_otp" not in dlv
    assert dlv["otp_status"] == "Pending"
    assert "otp_verification_history" in dlv
    own_dlv_notifs = owner_c.get("/api/v1/notifications?category=delivery").json()
    for n in own_dlv_notifs:
        if str(n.get("entity_id")) == dlv_id and n.get("recipient_role") != "customer":
            assert "Handover OTP:" not in (n.get("message") or "")

    # 9 & 10. Authorized Patient retrieves delivery + decrypted 4-digit OTP + real channel notice
    trk_r = pat_a.get(f"/api/v1/customer-portal/orders/{sale_id}/delivery")
    assert trk_r.status_code == 200, trk_r.text
    trk = trk_r.json()
    otp = trk["customer_delivery_otp"]
    assert otp and len(otp) == 4 and otp.isdigit()
    assert trk["otp_status"] == "Pending"
    assert "Patient Portal" in trk["otp_channel"]
    assert "only" in trk["otp_security_warning"].lower()
    assert "SMTP" in trk["otp_channel_notice"] or trk["external_gateway_configured"]

    # Unauthorized Patient B cannot see Patient A's delivery or OTP or resend OTP
    assert pat_b.get(f"/api/v1/customer-portal/orders/{sale_id}/delivery").status_code == 404
    assert pat_b.post(f"/api/v1/customer-portal/deliveries/{dlv_id}/resend-otp").status_code == 403
    # Unauthorized Pharmacy/Courier cannot access customer-portal endpoints, and cross-pharmacy owner gets 403
    assert other_own.get(f"/api/v1/deliveries/{dlv_id}").status_code == 403
    assert pat_a.post(f"/api/v1/deliveries/{dlv_id}/verify-otp", json={"otp_code": otp}).status_code == 403

    # Rate limit check on immediate patient resend (< 60s -> 429)
    r_rl = pat_a.post(f"/api/v1/customer-portal/deliveries/{dlv_id}/resend-otp")
    assert r_rl.status_code == 429

    # Move delivery to Out for Delivery
    assert courier_c.post(f"/api/v1/deliveries/{dlv_id}/status", json={"status": "Out for Delivery"}).status_code == 200

    # 14. Incorrect OTP rejected + attempt count incremented
    wrong_otp = "0000" if otp != "0000" else "9999"
    r_bad = courier_c.post(
        f"/api/v1/deliveries/{dlv_id}/verify-otp",
        json={"otp_code": wrong_otp, "cold_chain_handover_checked": True},
    )
    assert r_bad.status_code == 400
    assert "attempt 1/5" in r_bad.text

    # 15. Expired OTP rejected (simulate expiry directly in DB & verify rejection)
    db = SessionLocal()
    try:
        row = db.query(Delivery).filter(Delivery.id == uuid.UUID(dlv_id)).first()
        row.otp_expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        row.otp_last_sent_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()
    finally:
        db.close()

    assert owner_c.get(f"/api/v1/deliveries/{dlv_id}").json()["otp_status"] == "Expired"
    r_exp = courier_c.post(
        f"/api/v1/deliveries/{dlv_id}/verify-otp",
        json={"otp_code": otp, "cold_chain_handover_checked": True},
    )
    assert r_exp.status_code == 400
    assert "expired" in r_exp.text.lower()

    # Patient requests fresh OTP after cooldown -> old OTP rejected, new OTP issued
    r_resend = pat_a.post(f"/api/v1/customer-portal/deliveries/{dlv_id}/resend-otp")
    assert r_resend.status_code == 200, r_resend.text
    new_otp = r_resend.json()["customer_delivery_otp"]
    assert new_otp and len(new_otp) == 4 and new_otp.isdigit()
    if new_otp != otp:
        assert courier_c.post(f"/api/v1/deliveries/{dlv_id}/verify-otp", json={"otp_code": otp}).status_code == 400

    # 11-13. Patient gives new OTP to courier -> Delivery marked Delivered & OTP permanently invalidated
    r_done = courier_c.post(
        f"/api/v1/deliveries/{dlv_id}/verify-otp",
        json={"otp_code": new_otp, "delivered_to_name": "Patient Alpha", "cold_chain_handover_checked": True},
    )
    assert r_done.status_code == 200, r_done.text
    done = r_done.json()
    assert done["status"] == "Delivered"
    assert done["otp_status"] == "Verified"
    assert done["otp_verified"] is True

    # Pharmacy Panel shows Verified OTP status & history without exposing OTP plaintext
    pharm_view_dlv = owner_c.get(f"/api/v1/deliveries/{dlv_id}").json()
    assert pharm_view_dlv["otp_status"] == "Verified"
    assert len(pharm_view_dlv["otp_verification_history"]) >= 2
    assert "customer_delivery_otp" not in pharm_view_dlv

    # 16. Reused OTP is rejected + DB plaintext/hash invalidated + Patient OTP no longer shown
    r_reuse = courier_c.post(
        f"/api/v1/deliveries/{dlv_id}/verify-otp",
        json={"otp_code": new_otp, "cold_chain_handover_checked": True},
    )
    assert r_reuse.status_code == 400
    assert pat_a.get(f"/api/v1/customer-portal/orders/{sale_id}/delivery").json()["customer_delivery_otp"] is None

    db = SessionLocal()
    try:
        d_fin = db.query(Delivery).filter(Delivery.id == uuid.UUID(dlv_id)).first()
        assert d_fin.otp_hash is None
        assert d_fin.otp_encrypted is None
    finally:
        db.close()


def test_ui_patient_pharmacy_messaging_and_otp_widgets():
    """Verify actual UI widgets render cleanly in CustomerPortalView, OwnerView & PharmacistView."""
    import customtkinter as ctk
    from app.ui.customer.customer_portal_view import CustomerPortalView, CustomerDeliveryTrackModal
    from app.ui.owner.owner_view import OwnerView
    from app.ui.pharmacist.pharmacist_view import PharmacistView

    base_prefix = pathlib.Path(sys.base_prefix)
    for var, sub in (("TCL_LIBRARY", "tcl8.6"), ("TK_LIBRARY", "tk8.6")):
        p = base_prefix / "tcl" / sub
        if p.exists() and var not in os.environ:
            os.environ[var] = str(p)

    class _StubClient:
        auth_token = "tok"
        current_user = {"id": "u1", "username": "pat", "full_name": "Patient Alpha", "role": "customer", "pharmacy_name": "MediCare", "permissions": ["*"]}
        def get_customer_dashboard(self): return {}
        def get_customer_profile(self): return {"name": "Patient Alpha", "phone": "9876543210", "email": "p@test.local", "address": "Pune"}
        def get_customer_catalog(self, **kw): return []
        def list_my_prescriptions(self): return []
        def list_my_orders(self): return []
        def list_my_deliveries(self): return [{
            "id": "d1", "tracking_number": "DLV-UI-001", "invoice_number": "INV-1", "status": "Out for Delivery",
            "courier_name": "Rohan", "delivery_address": "Pune", "otp_status": "Pending",
            "customer_delivery_otp": "4829", "otp_expires_at": "2026-12-18 10:00",
            "otp_channel": "Patient Portal (In-App)", "otp_channel_notice": "External SMS/SMTP gateway not configured.",
            "otp_security_warning": "Share OTP only upon order receipt.", "events": [],
        }]
        def list_my_messages(self): return [{
            "id": "m1", "ticket_number": "TCK-UI-1", "subject": "Refill", "status": "Answered",
            "is_read_by_customer": False, "last_message_preview": "Ready", "messages": [
                {"sender_role": "customer", "sender_name": "Patient Alpha", "body": "Ready?", "created_at": "2026-12-17 10:00"},
                {"sender_role": "pharmacy", "sender_name": "Pharmacist", "body": "Ready for pickup.", "created_at": "2026-12-17 10:05"},
            ],
        }]
        def get_owner_dashboard(self): return {}
        def get_profit_and_loss(self): return {}
        def list_expenses(self): return []
        def get_pharmacy_profile(self): return {}
        def list_pharmacy_messages(self, **kw): return self.list_my_messages()
        def get_pharmacist_dashboard(self): return {}
        def list_pharmacist_prescriptions(self, **kw): return []
        def list_drug_interactions(self): return []
        def list_clinical_safety_logs(self, **kw): return []
        def list_notifications(self, **kw): return []

    root = ctk.CTk()
    root.geometry("1200x800")
    root.withdraw()
    try:
        stub = _StubClient()
        pat_view = CustomerPortalView(root, stub)
        pat_view.pack(fill="both", expand=True)
        pat_view._render_patient_deliveries(stub.list_my_deliveries())
        pat_view._render_patient_messages(stub.list_my_messages())
        root.update_idletasks()
        assert pat_view.btn_send_message.cget("text") == "Send Message"
        assert pat_view.btn_send_followup.cget("text") == "Send Reply"
        # Empty message validation inline check
        pat_view.txt_contact_msg.delete("1.0", "end")
        pat_view._submit_contact_ticket()
        assert "enter both" in pat_view.lbl_contact_res.cget("text").lower()

        trk_modal = CustomerDeliveryTrackModal(root, stub.list_my_deliveries()[0], api_client=stub)
        root.update_idletasks()
        assert "4829" in trk_modal.lbl_modal_otp.cget("text")
        trk_modal.destroy()

        own_view = OwnerView(root, stub)
        pharm_view = PharmacistView(root, stub)
        own_view.messages_panel.set_threads(stub.list_pharmacy_messages())
        pharm_view.messages_panel.set_threads(stub.list_pharmacy_messages())
        root.update_idletasks()
        assert own_view.messages_panel.btn_send_reply.cget("text") == "Send Reply"
        assert pharm_view.messages_panel.btn_send_reply.cget("text") == "Send Reply"
    finally:
        root.destroy()
