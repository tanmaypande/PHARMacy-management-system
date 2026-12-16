"""
Test Suite for Task 7 — Complete TQM Governance, 5-Whys RCA, FMEA RPN,
SPC Control Charts, Quality Reports (Daily/Weekly/Monthly), and SOP Version History.
"""
import uuid
import pytest

from app.main_api import app
from tests.auth_helpers import make_authed_client


def test_tqm_capa_fmea_5whys_spc_and_reports():
    owner = make_authed_client(app, "owner", "owner123")
    pharmacist = make_authed_client(app, "pharmacist", "pharma123")
    tag = uuid.uuid4().hex[:6].upper()
    defect_grp = f"ShelfLife-{tag}"

    # 1. Invalid FMEA score > 10 rejected cleanly
    r_bad = pharmacist.post(
        "/api/v1/tqm/records",
        json={
            "title": f"Bad FMEA {tag}",
            "category": "FMEA Risk",
            "description": "Invalid SOD range check",
            "fmea_severity": 15,
            "fmea_occurrence": 3,
            "fmea_detection": 4,
        },
    )
    assert r_bad.status_code == 400

    # 2. Create two CAPA/FMEA records sharing defect_group with 5-Whys RCA
    r1 = pharmacist.post(
        "/api/v1/tqm/records",
        json={
            "title": f"Short Expiry Intake {tag}",
            "category": "CAPA",
            "severity": "High",
            "status": "Open",
            "description": "Batch received with <60d shelf life during peak hours.",
            "process_stage": "GRN Receiving",
            "defect_group": defect_grp,
            "root_cause": "Missing automated expiry check in GRN modal",
            "five_whys": [
                "Why 1: Near-expiry box was shelved",
                "Why 2: Receiver skipped manual date calculation",
                "Why 3: No hard system gate at 60 days",
            ],
            "failure_mode": "Short-expiry stock accepted without owner sign-off",
            "fmea_severity": 8,
            "fmea_occurrence": 4,
            "fmea_detection": 5,
            "action_plan": "Enabled mandatory 60-day GRN gate requiring Owner exception PIN",
        },
    )
    assert r1.status_code == 200, r1.text
    rec1 = r1.json()
    assert rec1["fmea_rpn"] == 160  # 8 * 4 * 5
    assert rec1["fmea_risk_tier"] == "High"
    assert len(rec1["five_whys"]) == 3

    # Update with verified residual risk & Resolve CAPA
    r_upd = owner.put(
        f"/api/v1/tqm/records/{rec1['id']}",
        json={
            "title": rec1["title"],
            "category": "CAPA",
            "severity": "High",
            "status": "Resolved",
            "description": rec1["description"],
            "residual_severity": 8,
            "residual_occurrence": 1,
            "residual_detection": 2,
            "capa_verification_notes": "Verified GRN block rejects <60d batches automatically.",
        },
    )
    assert r_upd.status_code == 200, r_upd.text
    upd = r_upd.json()
    assert upd["status"] == "Resolved"
    assert upd["residual_rpn"] == 16  # 8 * 1 * 2

    # Log a second occurrence in the same defect_group to test recurring defect tracking
    r2 = pharmacist.post(
        "/api/v1/tqm/records",
        json={
            "title": f"Recurring Shelf-Life Check {tag}",
            "category": "Incident",
            "severity": "Medium",
            "description": "Second observation of vendor short-dated pallet.",
            "defect_group": defect_grp,
            "fmea_severity": 6,
            "fmea_occurrence": 3,
            "fmea_detection": 4,
        },
    )
    assert r2.status_code == 200
    assert r2.json()["fmea_rpn"] == 72

    # 3. Daily / Weekly / Monthly Quality Reports
    for period in ("daily", "weekly", "monthly"):
        rep = owner.get(f"/api/v1/tqm/reports?period={period}")
        assert rep.status_code == 200, rep.text
        rj = rep.json()
        assert rj["period"] == period
        assert any(d["defect_group"] == defect_grp and d["occurrences"] == 2 for d in rj["recurring_defects"])
        assert rj["fmea_items_count"] >= 2

    # 4. SPC Control Charts for refund_rate & clinical_events
    for metric in ("refund_rate", "clinical_events"):
        spc = owner.get(f"/api/v1/tqm/spc?metric={metric}&days=14")
        assert spc.status_code == 200, spc.text
        sj = spc.json()
        assert sj["metric"] == metric
        assert len(sj["points"]) == 14
        assert sj["ucl"] >= sj["x_bar"] >= sj["lcl"] >= 0.0


def test_sop_policy_version_history():
    owner = make_authed_client(app, "owner", "owner123")
    tag = uuid.uuid4().hex[:6].upper()

    # Create SOP v1.0
    r_cr = owner.post(
        "/api/v1/policies",
        json={
            "title": f"GS1 Cold Chain SOP {tag}",
            "category": "Medicine Storage & Cold Chain",
            "version": "1.0",
            "responsible_role": "Pharmacist",
            "content": "Maintain 2C to 8C cold chain.",
        },
    )
    assert r_cr.status_code == 200, r_cr.text
    pol_id = r_cr.json()["id"]

    # Update SOP to v1.1 & v2.0 -> each creates immutable version snapshot
    assert (
        owner.put(
            f"/api/v1/policies/{pol_id}",
            json={
                "title": f"GS1 Cold Chain SOP {tag}",
                "category": "Medicine Storage & Cold Chain",
                "version": "1.1",
                "responsible_role": "Pharmacist",
                "content": "Maintain 2C to 8C cold chain + dispatch checklist.",
                "change_summary": "Added courier dispatch cold-chain check",
            },
        ).status_code
        == 200
    )
    assert (
        owner.put(
            f"/api/v1/policies/{pol_id}",
            json={
                "title": f"GS1 Cold Chain SOP {tag}",
                "category": "Medicine Storage & Cold Chain",
                "version": "2.0",
                "responsible_role": "Pharmacist",
                "content": "Maintain 2C to 8C + dispatch + doorstep OTP handover checklist.",
                "change_summary": "Added OTP handover verification requirement",
            },
        ).status_code
        == 200
    )

    hist = owner.get(f"/api/v1/policies/{pol_id}/history")
    assert hist.status_code == 200, hist.text
    versions = [h["version"] for h in hist.json()]
    assert "1.0" in versions and "1.1" in versions and "2.0" in versions
