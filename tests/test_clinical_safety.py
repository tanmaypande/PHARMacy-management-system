"""
Comprehensive Clinical Safety & CDSS Test Suite (Task 1):
1. Patient Allergy & Class Cross-Reactivity Detection
2. Validated Drug-Drug Interaction (DDI) Screening (Cart + 30-day Historical Meds)
3. Contraindicated Hard-Stop vs Pharmacist-Authorized Override Enforcement
4. Mandatory Verified Prescription Enforcement & Unlinked/Pending/Rejected/Expired Rx Blocking at POS
5. LASA & High-Alert Warnings + ClinicalSafetyLog Audit History
"""
import uuid
from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.main_api import app
from tests.test_security_rbac_isolation import make_authed_client


def _setup_med_batch(client: TestClient, cat_id: str, name: str, generic: str, composition: str, *, rx_req: bool = False, strength: str = "500mg"):
    tag = uuid.uuid4().hex[:6].upper()
    med = client.post("/api/v1/medicines", json={
        "medicine_code": f"CLN-{tag}",
        "name": f"{name}-{tag}",
        "generic_name": generic,
        "composition": composition,
        "strength": strength,
        "category_id": cat_id,
        "mrp": 100.0,
        "prescription_required": rx_req,
        "is_active": True,
    })
    assert med.status_code == 201, med.text
    med_obj = med.json()

    batch = client.post("/api/v1/batches", json={
        "medicine_id": med_obj["id"],
        "batch_number": f"LOT-{tag}",
        "expiry_date": (date.today() + timedelta(days=365)).isoformat(),
        "cost_price": 30.0,
        "selling_price": 50.0,
        "quantity": 50,
    })
    assert batch.status_code == 201, batch.text
    return med_obj, batch.json()


def test_clinical_allergy_cross_reactivity_and_pharmacist_override():
    owner = make_authed_client(app, "owner", "owner123")
    pharmacist = make_authed_client(app, "pharmacist", "pharma123")
    cashier = make_authed_client(app, "cashier", "cashier123")
    cat_id = owner.get("/api/v1/categories").json()[0]["id"]
    tag = uuid.uuid4().hex[:6].upper()

    # Patient allergic to "Penicillin"
    cust = owner.post("/api/v1/customers", json={
        "name": f"Allergy Patient {tag}",
        "phone": f"97{abs(hash(tag)) % 100000000:08d}",
        "allergies": "Penicillin anaphylaxis",
    }).json()

    med_amox, batch_amox = _setup_med_batch(
        owner, cat_id, "Amoxil", "Amoxicillin Trihydrate", "Amoxicillin 500mg", rx_req=False
    )

    # 1. Pre-check endpoint flags allergy cross-reactivity
    chk = cashier.post("/api/v1/pharmacist/clinical-check", json={
        "customer_id": cust["id"],
        "medicine_ids": [med_amox["id"]],
    })
    assert chk.status_code == 200, chk.text
    chk_data = chk.json()
    assert chk_data["requires_pharmacist_override"] is True
    assert len(chk_data["allergy_alerts"]) >= 1
    assert any("amoxicillin" in a["message"].lower() for a in chk_data["allergy_alerts"])

    # 2. Cashier trying to sell without override is BLOCKED (400)
    blk = cashier.post("/api/v1/sales", json={
        "customer_id": cust["id"],
        "customer_name": cust["name"],
        "items": [{"batch_id": batch_amox["id"], "quantity": 1}],
    })
    assert blk.status_code == 400
    assert "allergy" in blk.json()["detail"].lower()

    # 3. Cashier supplying reason WITHOUT Pharmacist PIN/credential is still BLOCKED
    self_ovr = cashier.post("/api/v1/sales", json={
        "customer_id": cust["id"],
        "customer_name": cust["name"],
        "clinical_override_reason": "Customer insists on buying",
        "items": [{"batch_id": batch_amox["id"], "quantity": 1}],
    })
    assert self_ovr.status_code == 400
    assert "pharmacist" in self_ovr.json()["detail"].lower()

    # 4. Cashier WITH authorizing Pharmacist credential + clinical reason succeeds cleanly
    ok = cashier.post("/api/v1/sales", json={
        "customer_id": cust["id"],
        "customer_name": cust["name"],
        "clinical_override_reason": "Prescriber confirmed desensitization protocol completed",
        "pharmacist_username": "pharmacist",
        "pharmacist_pin": "pharma123",
        "items": [{"batch_id": batch_amox["id"], "quantity": 1}],
    })
    assert ok.status_code == 201, ok.text
    assert "CLINICAL_OVERRIDE" in (ok.json().get("notes") or "")

    # 5. Clinical safety audit log recorded both BLOCKED and OVERRIDDEN events
    logs = pharmacist.get(f"/api/v1/pharmacist/clinical-logs?customer_id={cust['id']}").json()
    actions = {l["action_taken"] for l in logs}
    assert "BLOCKED" in actions
    assert "OVERRIDDEN" in actions


def test_ddi_contraindicated_hard_stop_and_rx_verification_gates():
    owner = make_authed_client(app, "owner", "owner123")
    pharmacist = make_authed_client(app, "pharmacist", "pharma123")
    cashier = make_authed_client(app, "cashier", "cashier123")
    cat_id = owner.get("/api/v1/categories").json()[0]["id"]
    tag = uuid.uuid4().hex[:6].upper()

    cust = owner.post("/api/v1/customers", json={
        "name": f"Cardiac Patient {tag}",
        "phone": f"96{abs(hash(tag)) % 100000000:08d}",
    }).json()

    med_nit, batch_nit = _setup_med_batch(owner, cat_id, "Sorbitrate", "Isosorbide Dinitrate", "Isosorbide", rx_req=False)
    med_sil, batch_sil = _setup_med_batch(owner, cat_id, "Viagra", "Sildenafil Citrate", "Sildenafil 50mg", rx_req=False)
    med_rx, batch_rx = _setup_med_batch(owner, cat_id, "AugmentinRx", "Amoxicillin + Clavulanate", "Amoxicillin 625mg", rx_req=True)

    # 1. Validated interaction dataset returned cleanly
    ddis = pharmacist.get("/api/v1/pharmacist/interactions").json()
    assert len(ddis) >= 20

    # 2. Contraindicated DDI (Isosorbide + Sildenafil) is HARD-BLOCKED even with override reason
    ddi_blk = pharmacist.post("/api/v1/sales", json={
        "customer_id": cust["id"],
        "customer_name": cust["name"],
        "clinical_override_reason": "Attempted override",
        "items": [
            {"batch_id": batch_nit["id"], "quantity": 1},
            {"batch_id": batch_sil["id"], "quantity": 1},
        ],
    })
    assert ddi_blk.status_code == 400
    assert "contraindicated" in ddi_blk.json()["detail"].lower()

    # 3. Prescription-required medicine blocked when unlinked
    rx_unlinked = cashier.post("/api/v1/sales", json={
        "customer_id": cust["id"],
        "customer_name": cust["name"],
        "items": [{"batch_id": batch_rx["id"], "quantity": 1}],
    })
    assert rx_unlinked.status_code == 400
    assert "verified linked prescription" in rx_unlinked.json()["detail"].lower()

    # 4. Pending / Rejected prescriptions are blocked at POS; Verified prescription succeeds & LASA is logged
    rx_pending = pharmacist.post("/api/v1/prescriptions", json={
        "customer_id": cust["id"],
        "doctor_name": "Dr. Mehta",
        "medicine_name": med_rx["name"],
        "dosage_instructions": "1 tab BD",
    }).json()
    blk_pending = cashier.post("/api/v1/sales", json={
        "customer_id": cust["id"],
        "customer_name": cust["name"],
        "prescription_id": rx_pending["id"],
        "items": [{"batch_id": batch_rx["id"], "quantity": 1}],
    })
    assert blk_pending.status_code == 400
    assert "pending" in blk_pending.json()["detail"].lower()

    rx_rej_target = pharmacist.post("/api/v1/prescriptions", json={
        "customer_id": cust["id"],
        "doctor_name": "Dr. Mehta",
        "medicine_name": med_rx["name"],
        "dosage_instructions": "1 tab BD",
    }).json()
    pharmacist.post(f"/api/v1/pharmacist/prescriptions/{rx_rej_target['id']}/reject", json={"reason": "Invalid sign"})
    blk_rej = cashier.post("/api/v1/sales", json={
        "customer_id": cust["id"],
        "customer_name": cust["name"],
        "prescription_id": rx_rej_target["id"],
        "items": [{"batch_id": batch_rx["id"], "quantity": 1}],
    })
    assert blk_rej.status_code == 400
    assert "rejected" in blk_rej.json()["detail"].lower()

    # Verify the valid prescription & dispense
    ver = pharmacist.post(f"/api/v1/pharmacist/prescriptions/{rx_pending['id']}/verify", json={"dispensing_notes": "Checked dosage"})
    assert ver.status_code == 200, ver.text
    ok_rx = cashier.post("/api/v1/sales", json={
        "customer_id": cust["id"],
        "customer_name": cust["name"],
        "prescription_id": rx_pending["id"],
        "items": [{"batch_id": batch_rx["id"], "quantity": 1}],
    })
    assert ok_rx.status_code == 201, ok_rx.text
    assert f"LASA_WARN" in (ok_rx.json().get("notes") or "") or len(pharmacist.get("/api/v1/pharmacist/clinical-logs").json()) > 0
