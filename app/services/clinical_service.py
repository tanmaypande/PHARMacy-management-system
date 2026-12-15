"""
Clinical Decision Support System (CDSS) & Clinical Safety Governance Service.
Handles:
- Patient drug allergy cross-reactivity screening (composition, generic, brand)
- Drug-Drug Interaction (DDI) checking via validated DrugInteraction reference table
- LASA (Look-Alike Sound-Alike) & High-Alert medication warnings
- Pharmacist authorization validation for clinical overrides
- Immutable ClinicalSafetyLog & AuditLog audit trail
"""
import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from app.core.clinical_dataset import (
    ALLERGY_CLASS_MAP,
    HIGH_ALERT_DRUGS,
    LASA_GROUPS,
    VALIDATED_DDI_DATASET,
)
from app.core.permissions import normalize_role
from app.core.security import verify_password
from app.models.clinical import ClinicalSafetyLog, DrugInteraction
from app.models.customer import Customer
from app.models.medicine import Medicine
from app.models.prescription import Prescription
from app.models.sale import Sale, SaleItem
from app.models.store_setting import PharmacySetting
from app.models.user import User
from app.repositories.audit_repository import AuditRepository


def seed_drug_interactions(db: Session) -> int:
    """Idempotently populate DrugInteraction table from validated clinical dataset."""
    existing_pairs = {
        (row[0].strip().lower(), row[1].strip().lower())
        for row in db.query(DrugInteraction.ingredient_a, DrugInteraction.ingredient_b).all()
    }
    added = 0
    for ing_a, ing_b, sev, effect, mgmt, src in VALIDATED_DDI_DATASET:
        key = (ing_a.lower(), ing_b.lower())
        rev = (ing_b.lower(), ing_a.lower())
        if key in existing_pairs or rev in existing_pairs:
            continue
        db.add(
            DrugInteraction(
                ingredient_a=ing_a.lower(),
                ingredient_b=ing_b.lower(),
                severity=sev,
                clinical_effect=effect,
                management_recommendation=mgmt,
                evidence_source=src,
                is_active=True,
            )
        )
        existing_pairs.add(key)
        added += 1
    if added:
        db.commit()
    return added


def _extract_tokens(text: Optional[str]) -> Set[str]:
    if not text:
        return set()
    cleaned = re.sub(r"[^a-z0-9\s\-]", " ", text.lower())
    return {t for t in cleaned.split() if len(t) >= 3}


def _medicine_haystack(med_dict: Dict[str, Any]) -> str:
    parts = [
        str(med_dict.get("name") or ""),
        str(med_dict.get("generic_name") or ""),
        str(med_dict.get("composition") or ""),
        str(med_dict.get("strength") or ""),
    ]
    return " ".join(parts).lower()


class ClinicalSafetyService:
    def __init__(self, db: Session):
        self.db = db
        self.audit = AuditRepository(db)

    def _ensure_ddi_loaded(self) -> List[DrugInteraction]:
        rows = self.db.query(DrugInteraction).filter(DrugInteraction.is_active == True).all()
        if not rows:
            seed_drug_interactions(self.db)
            rows = self.db.query(DrugInteraction).filter(DrugInteraction.is_active == True).all()
        return rows

    def list_interactions(self) -> List[Dict[str, Any]]:
        rows = self._ensure_ddi_loaded()
        return [
            {
                "id": str(r.id),
                "ingredient_a": r.ingredient_a,
                "ingredient_b": r.ingredient_b,
                "severity": r.severity,
                "clinical_effect": r.clinical_effect,
                "management_recommendation": r.management_recommendation,
                "evidence_source": r.evidence_source,
            }
            for r in rows
        ]

    def verify_pharmacist_authorization(
        self,
        pharmacy_id: Optional[uuid.UUID],
        actor_user: Optional[User] = None,
        pharmacist_username: Optional[str] = None,
        pharmacist_pin: Optional[str] = None,
    ) -> str:
        """
        Enforces Pharmacist/Owner clinical override authorization.
        - A Pharmacist or Owner logged in directly OR supplying valid credentials/PIN is accepted.
        - Cashiers CANNOT self-override clinical safety blocks; they must provide a Pharmacist/Owner
          credential or configured pharmacy clinical override PIN.
        """
        actor_role = normalize_role(actor_user.role) if actor_user else ""
        pin = (pharmacist_pin or "").strip()

        # Case 1: Specific pharmacist username provided -> verify account belongs to tenant and password/PIN matches
        if pharmacist_username:
            auth_user = (
                self.db.query(User)
                .filter(User.username.ilike(pharmacist_username.strip()), User.is_active == True)
                .first()
            )
            if not auth_user:
                raise ValueError("Authorizing pharmacist account not found or inactive.")
            auth_role = normalize_role(auth_user.role)
            if auth_role not in ("pharmacist", "owner", "super_admin"):
                raise ValueError(f"Role '{auth_user.role}' is not authorized to approve clinical overrides.")
            if pharmacy_id is not None and auth_role != "super_admin" and auth_user.pharmacy_id != pharmacy_id:
                raise ValueError("Authorizing pharmacist belongs to a different pharmacy.")
            # If caller is different from auth_user, require password or pharmacy clinical PIN
            if not actor_user or str(auth_user.id) != str(actor_user.id):
                if not pin:
                    raise ValueError("Pharmacist authorization password or override PIN is required.")
                if not verify_password(pin, auth_user.hashed_password):
                    if not self._matches_pharmacy_pin(pharmacy_id, pin, key="supervisor_pin_hash"):
                        raise ValueError("Invalid pharmacist authorization PIN/password.")
            return auth_user.username

        # Case 2: No separate username, check caller role
        if actor_role in ("pharmacist", "owner", "super_admin"):
            if actor_user and pharmacy_id is not None and actor_role != "super_admin" and actor_user.pharmacy_id != pharmacy_id:
                raise ValueError("Cross-tenant pharmacist override rejected.")
            return actor_user.username if actor_user else "pharmacist"

        # Case 3: Cashier with pharmacy supervisor/clinical override PIN (if at least one active pharmacist/owner exists)
        if pin and self._matches_pharmacy_pin(pharmacy_id, pin, key="supervisor_pin_hash"):
            sup = (
                self.db.query(User)
                .filter(
                    User.pharmacy_id == pharmacy_id,
                    User.role.in_(["pharmacist", "owner", "admin"]),
                    User.is_active == True,
                )
                .first()
            )
            return sup.username if sup else "pharmacist_pin_verified"

        raise ValueError(
            "PHARMACIST AUTHORIZATION REQUIRED: Allergy or Major/Critical DDI blocks require licensed Pharmacist approval & PIN."
        )

    def _matches_pharmacy_pin(self, pharmacy_id: Optional[uuid.UUID], pin: str, key: str = "supervisor_pin_hash") -> bool:
        if not pharmacy_id or not pin:
            return False
        rec = (
            self.db.query(PharmacySetting)
            .filter(PharmacySetting.pharmacy_id == pharmacy_id, PharmacySetting.key == key)
            .first()
        )
        if rec and rec.value:
            return verify_password(pin, rec.value)
        return False

    def evaluate_clinical_safety(
        self,
        *,
        pharmacy_id: Optional[uuid.UUID],
        customer_id: Optional[uuid.UUID] = None,
        medicines: Optional[List[Medicine]] = None,
        extra_medicine_names: Optional[List[str]] = None,
        prescription: Optional[Prescription] = None,
    ) -> Dict[str, Any]:
        """
        Performs complete pre-dispensing clinical screening:
        1. Patient drug allergy matching (including cross-reactive classes)
        2. Drug-Drug Interactions (within current cart + patient's past 30-day dispenses)
        3. ISMP LASA & High-Alert warnings + missing strength alerts
        4. Prescription completeness / expiry checks
        """
        med_profiles: List[Dict[str, Any]] = []
        for m in medicines or []:
            med_profiles.append({
                "id": str(m.id),
                "name": m.name,
                "generic_name": m.generic_name,
                "composition": m.composition,
                "strength": m.strength,
                "prescription_required": bool(m.prescription_required),
            })
        for nm in extra_medicine_names or []:
            if nm and nm.strip():
                med_profiles.append({
                    "id": None,
                    "name": nm.strip(),
                    "generic_name": nm.strip(),
                    "composition": nm.strip(),
                    "strength": None,
                    "prescription_required": False,
                })

        allergy_alerts: List[Dict[str, Any]] = []
        ddi_alerts: List[Dict[str, Any]] = []
        lasa_warnings: List[Dict[str, Any]] = []
        rx_warnings: List[str] = []
        patient_obj: Optional[Customer] = None
        prior_med_names: List[str] = []

        if customer_id:
            patient_obj = self.db.get(Customer, customer_id)
            if patient_obj:
                if pharmacy_id is not None and patient_obj.pharmacy_id != pharmacy_id:
                    raise PermissionError("Access denied: customer belongs to another pharmacy.")

                # 1. Allergy Check
                raw_allergies = (patient_obj.allergies or "").strip()
                if raw_allergies and raw_allergies.lower() not in ("none", "n/a", "nil", "no known allergies"):
                    allergy_parts = [p.strip().lower() for p in re.split(r"[,;/\n]+", raw_allergies) if p.strip()]
                    for ap in allergy_parts:
                        if len(ap) < 3:
                            continue
                        terms_to_check = set(ALLERGY_CLASS_MAP.get(ap, [])) | {ap}
                        # Also check individual words in allergy string against class map
                        for tok in ap.split():
                            if tok in ALLERGY_CLASS_MAP:
                                terms_to_check |= set(ALLERGY_CLASS_MAP[tok])
                        for mp in med_profiles:
                            hay = _medicine_haystack(mp)
                            matched = [t for t in terms_to_check if re.search(rf"\b{re.escape(t)}", hay)]
                            if matched:
                                allergy_alerts.append({
                                    "severity": "Critical",
                                    "patient_allergy": ap,
                                    "medicine": mp["name"],
                                    "matched_terms": sorted(set(matched)),
                                    "message": f"ALLERGY CONTRAINDICATION: Patient allergic to '{ap}', matched '{mp['name']}' ({', '.join(sorted(set(matched)))}).",
                                })

                # Collect patient's last 30 days active dispensed items for longitudinal DDI check
                cutoff = datetime.now(timezone.utc) - timedelta(days=30)
                recent_sales = (
                    self.db.query(Sale)
                    .filter(Sale.customer_id == customer_id, Sale.created_at >= cutoff, Sale.payment_status != "Cancelled")
                    .all()
                )
                for s in recent_sales:
                    for item in s.items:
                        m_rel = item.medicine
                        prior_med_names.append(item.medicine_name)
                        if m_rel:
                            med_profiles.append({
                                "id": f"HIST:{m_rel.id}",
                                "name": f"{m_rel.name} (Recent Rx/Sale {s.created_at.strftime('%Y-%m-%d')})",
                                "generic_name": m_rel.generic_name,
                                "composition": m_rel.composition,
                                "strength": m_rel.strength,
                                "is_historical": True,
                            })
                        else:
                            med_profiles.append({
                                "id": f"HIST:{item.id}",
                                "name": f"{item.medicine_name} (Recent Sale {s.created_at.strftime('%Y-%m-%d')})",
                                "generic_name": item.medicine_name,
                                "composition": item.medicine_name,
                                "strength": None,
                                "is_historical": True,
                            })

        # 2. Drug-Drug Interaction (DDI) Check across current items + historical active meds
        interactions = self._ensure_ddi_loaded()
        seen_ddi: Set[Tuple[str, str, str]] = set()
        for i in range(len(med_profiles)):
            for j in range(i + 1, len(med_profiles)):
                m1 = med_profiles[i]
                m2 = med_profiles[j]
                if m1.get("is_historical") and m2.get("is_historical"):
                    continue  # only alert when current item interacts with current item or recent historical item
                h1 = _medicine_haystack(m1)
                h2 = _medicine_haystack(m2)
                for ddi in interactions:
                    a, b = ddi.ingredient_a.lower(), ddi.ingredient_b.lower()
                    match_fwd = bool(re.search(rf"\b{re.escape(a)}", h1) and re.search(rf"\b{re.escape(b)}", h2))
                    match_rev = bool(re.search(rf"\b{re.escape(b)}", h1) and re.search(rf"\b{re.escape(a)}", h2))
                    if match_fwd or match_rev:
                        sig = (min(m1["name"], m2["name"]), max(m1["name"], m2["name"]), ddi.severity)
                        if sig in seen_ddi:
                            continue
                        seen_ddi.add(sig)
                        ddi_alerts.append({
                            "severity": ddi.severity,
                            "drug_a": m1["name"],
                            "drug_b": m2["name"],
                            "ingredient_pair": f"{ddi.ingredient_a.title()} + {ddi.ingredient_b.title()}",
                            "clinical_effect": ddi.clinical_effect,
                            "management": ddi.management_recommendation,
                            "evidence_source": ddi.evidence_source,
                        })

        # 3. LASA & High-Alert Medicine Warnings (for non-historical cart/Rx items)
        seen_lasa: Set[str] = set()
        for mp in med_profiles:
            if mp.get("is_historical"):
                continue
            hay = _medicine_haystack(mp)
            for group_terms, msg in LASA_GROUPS:
                if any(re.search(rf"\b{re.escape(term)}", hay) for term in group_terms):
                    key = f"{mp['name']}:{msg}"
                    if key not in seen_lasa:
                        seen_lasa.add(key)
                        lasa_warnings.append({"type": "LASA", "medicine": mp["name"], "message": f"[{mp['name']}] {msg}"})
            for ha_drug, msg in HIGH_ALERT_DRUGS.items():
                if re.search(rf"\b{re.escape(ha_drug)}", hay):
                    key = f"{mp['name']}:{ha_drug}"
                    if key not in seen_lasa:
                        seen_lasa.add(key)
                        lasa_warnings.append({"type": "HIGH_ALERT", "medicine": mp["name"], "message": f"[{mp['name']}] {msg}"})
            if not mp.get("strength"):
                lasa_warnings.append({
                    "type": "STRENGTH_UNSPECIFIED",
                    "medicine": mp["name"],
                    "message": f"[{mp['name']}] Strength/dose concentration missing on catalog record — visually verify packaging mg/mL.",
                })

        # 4. Prescription Check summary
        if prescription:
            exp_dt = getattr(prescription, "expiry_date", None) or (prescription.prescription_date + timedelta(days=180))
            if exp_dt < datetime.now(timezone.utc).date():
                rx_warnings.append(f"Prescription {prescription.prescription_number} expired on {exp_dt}.")
            if prescription.status == "Rejected":
                rx_warnings.append(f"Prescription {prescription.prescription_number} was Rejected.")
            elif prescription.status != "Verified":
                rx_warnings.append(f"Prescription {prescription.prescription_number} status is '{prescription.status}' (must be Verified).")

        severe_ddi = [d for d in ddi_alerts if d["severity"] in ("Contraindicated", "Critical", "Major")]
        requires_override = bool(allergy_alerts or severe_ddi)
        contraindicated_block = any(d["severity"] == "Contraindicated" for d in ddi_alerts)

        return {
            "safe_to_dispense": not requires_override and not rx_warnings,
            "requires_pharmacist_override": requires_override,
            "contraindicated_hard_stop": contraindicated_block,
            "allergy_alerts": allergy_alerts,
            "ddi_alerts": ddi_alerts,
            "lasa_warnings": lasa_warnings,
            "rx_warnings": rx_warnings,
            "patient_allergies_recorded": patient_obj.allergies if patient_obj else None,
            "recent_patient_medications": list(dict.fromkeys(prior_med_names)),
        }

    def record_safety_event(
        self,
        *,
        pharmacy_id: Optional[uuid.UUID],
        check_context: str,
        alert_type: str,
        severity: str,
        summary: str,
        action_taken: str,
        actor_username: str,
        customer_id: Optional[uuid.UUID] = None,
        sale_id: Optional[uuid.UUID] = None,
        prescription_id: Optional[uuid.UUID] = None,
        authorizing_pharmacist: Optional[str] = None,
        override_reason: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        commit: bool = False,
    ) -> ClinicalSafetyLog:
        rec = ClinicalSafetyLog(
            pharmacy_id=pharmacy_id,
            customer_id=customer_id,
            sale_id=sale_id,
            prescription_id=prescription_id,
            check_context=check_context,
            alert_type=alert_type,
            severity=severity,
            summary=summary[:255],
            details_json=json.dumps(details, default=str) if details else None,
            action_taken=action_taken,
            actor_username=actor_username,
            authorizing_pharmacist=authorizing_pharmacist,
            override_reason=override_reason,
        )
        self.db.add(rec)
        if commit:
            self.db.commit()
            self.db.refresh(rec)
        return rec

    def list_clinical_logs(
        self,
        pharmacy_id: Optional[uuid.UUID] = None,
        customer_id: Optional[uuid.UUID] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        q = self.db.query(ClinicalSafetyLog)
        if pharmacy_id is not None:
            q = q.filter(ClinicalSafetyLog.pharmacy_id == pharmacy_id)
        if customer_id is not None:
            q = q.filter(ClinicalSafetyLog.customer_id == customer_id)
        rows = q.order_by(ClinicalSafetyLog.created_at.desc()).limit(limit).all()
        return [
            {
                "id": str(r.id),
                "check_context": r.check_context,
                "alert_type": r.alert_type,
                "severity": r.severity,
                "summary": r.summary,
                "action_taken": r.action_taken,
                "actor_username": r.actor_username,
                "authorizing_pharmacist": r.authorizing_pharmacist or "",
                "override_reason": r.override_reason or "",
                "created_at": r.created_at.strftime("%Y-%m-%d %H:%M"),
            }
            for r in rows
        ]
