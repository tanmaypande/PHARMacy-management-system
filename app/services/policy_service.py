from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from app.models.policy import Policy, PolicyVersionHistory
from app.repositories.policy_repository import PolicyRepository
from app.repositories.audit_repository import AuditRepository
import uuid


class PolicyService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = PolicyRepository(db)
        self.audit = AuditRepository(db)

    def seed_standard_policies_if_empty(self, pharmacy_id: Optional[uuid.UUID] = None) -> None:
        """Seeds initial healthcare SOPs and regulatory governance protocols if empty."""
        existing = self.repo.list_policies(limit=1, pharmacy_id=pharmacy_id)
        if existing:
            return

        standards = [
            {
                "title": "Cold Chain Vaccine & Biological Storage SOP",
                "category": "Medicine Storage & Cold Chain",
                "version": "1.0",
                "responsible_role": "Pharmacist",
                "content": "All temperature-sensitive biopharmaceuticals, insulins, and vaccines must be continuously monitored between +2°C and +8°C. Thermometers must be calibrated monthly, and temperature logbooks signed twice daily."
            },
            {
                "title": "Zero-Expired Drug Dispensation Policy (FEFO)",
                "category": "Expiry & Quarantine",
                "version": "1.0",
                "responsible_role": "Cashier",
                "content": "Medicines must strictly be dispensed using First-Expiry-First-Out (FEFO). Any batch expiring within 30 days must be flagged for return to vendor or clinical prioritization. Expired medications are automatically quarantined."
            },
            {
                "title": "Schedule H & H1 Controlled Drug Dispensing Compliance",
                "category": "Prescription Verification",
                "version": "1.0",
                "responsible_role": "Pharmacist",
                "content": "No Schedule H, H1, or X formulation may be dispensed without a valid registered medical practitioner prescription containing doctor license number, patient identity, date, and dosage instructions."
            },
            {
                "title": "Patient Health Information Privacy & Data Security",
                "category": "Data Security & HIPAA",
                "version": "1.0",
                "responsible_role": "All Staff",
                "content": "Patient contact details, medication profiles, and clinical histories are confidential personal health data. Passwords must never be shared, and terminals must be locked when unattended."
            }
        ]

        for s in standards:
            pol = Policy(
                pharmacy_id=pharmacy_id,
                title=s["title"],
                category=s["category"],
                version=s["version"],
                responsible_role=s["responsible_role"],
                content=s["content"],
                is_active=True
            )
            self.repo.create(pol)

    def list_policies(
        self,
        search: Optional[str] = None,
        category: Optional[str] = None,
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> List[Dict[str, Any]]:
        self.seed_standard_policies_if_empty(pharmacy_id=pharmacy_id)
        policies = self.repo.list_policies(search=search, category=category, pharmacy_id=pharmacy_id)
        return [
            {
                "id": str(p.id),
                "title": p.title,
                "category": p.category,
                "version": p.version,
                "content": p.content,
                "responsible_role": p.responsible_role,
                "is_active": p.is_active,
                "created_at": p.created_at.strftime("%Y-%m-%d"),
                "updated_at": p.updated_at.strftime("%Y-%m-%d")
            }
            for p in policies
        ]

    def create_policy(
        self,
        data: Dict[str, Any],
        actor: str = "Administrator",
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> Dict[str, Any]:
        title = data.get("title", "").strip()
        content = data.get("content", "").strip()
        if not title:
            raise ValueError("Policy title is required.")
        if not content:
            raise ValueError("Policy content / SOP text is required.")

        policy = Policy(
            pharmacy_id=pharmacy_id,
            title=title,
            category=data.get("category", "Store Governance"),
            version=data.get("version", "1.0"),
            responsible_role=data.get("responsible_role", "All Staff"),
            content=content,
            is_active=data.get("is_active", True)
        )
        created = self.repo.create(policy)
        self.db.add(
            PolicyVersionHistory(
                policy_id=created.id,
                pharmacy_id=created.pharmacy_id,
                version=created.version,
                title=created.title,
                category=created.category,
                responsible_role=created.responsible_role,
                content=created.content,
                change_summary="Initial SOP version created",
                changed_by=actor,
            )
        )
        self.db.commit()
        self.audit.log_action(
            actor,
            "CREATE_POLICY",
            "Policy",
            str(created.id),
            f"Created SOP policy: {created.title}",
            pharmacy_id=pharmacy_id
        )
        return {"id": str(created.id), "title": created.title}

    def update_policy(
        self,
        policy_id: str,
        data: Dict[str, Any],
        actor: str = "Administrator",
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> Dict[str, Any]:
        p = self.repo.get_by_id(uuid.UUID(policy_id))
        if not p:
            raise ValueError("Policy not found.")
        if pharmacy_id is not None and p.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: policy belongs to a different pharmacy.")

        if "title" in data and data["title"].strip():
            p.title = data["title"].strip()
        if "category" in data:
            p.category = data["category"]
        if "version" in data:
            p.version = data["version"]
        if "responsible_role" in data:
            p.responsible_role = data["responsible_role"]
        if "content" in data and data["content"].strip():
            p.content = data["content"].strip()
        if "is_active" in data:
            p.is_active = bool(data["is_active"])

        updated = self.repo.update(p)
        self.db.add(
            PolicyVersionHistory(
                policy_id=updated.id,
                pharmacy_id=updated.pharmacy_id,
                version=updated.version,
                title=updated.title,
                category=updated.category,
                responsible_role=updated.responsible_role,
                content=updated.content,
                change_summary=(data.get("change_summary") or f"Updated SOP to v{updated.version}").strip(),
                changed_by=actor,
            )
        )
        self.db.commit()
        self.audit.log_action(actor, "UPDATE_POLICY", "Policy", str(updated.id), f"Updated policy: {updated.title}", pharmacy_id=updated.pharmacy_id)
        return {"id": str(updated.id), "title": updated.title, "version": updated.version}

    def list_policy_history(
        self,
        policy_id: str,
        pharmacy_id: Optional[uuid.UUID] = None,
    ) -> List[Dict[str, Any]]:
        p = self.repo.get_by_id(uuid.UUID(policy_id))
        if not p:
            raise ValueError("Policy not found.")
        if pharmacy_id is not None and p.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: policy belongs to a different pharmacy.")

        rows = (
            self.db.query(PolicyVersionHistory)
            .filter(PolicyVersionHistory.policy_id == p.id)
            .order_by(PolicyVersionHistory.changed_at.desc())
            .all()
        )
        if not rows:
            # Backfill initial baseline snapshot if legacy policy pre-dated history tracking
            rows = [
                PolicyVersionHistory(
                    policy_id=p.id,
                    pharmacy_id=p.pharmacy_id,
                    version=p.version,
                    title=p.title,
                    category=p.category,
                    responsible_role=p.responsible_role,
                    content=p.content,
                    change_summary="Baseline active SOP version",
                    changed_by="system",
                    changed_at=p.updated_at or p.created_at,
                )
            ]
        return [
            {
                "id": str(getattr(r, "id", p.id)),
                "policy_id": str(p.id),
                "version": r.version,
                "title": r.title,
                "category": r.category,
                "responsible_role": r.responsible_role,
                "content": r.content,
                "change_summary": r.change_summary or "",
                "changed_by": r.changed_by,
                "changed_at": r.changed_at.strftime("%Y-%m-%d %H:%M") if r.changed_at else "",
            }
            for r in rows
        ]

    def delete_policy(
        self,
        policy_id: str,
        actor: str = "Administrator",
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> None:
        p = self.repo.get_by_id(uuid.UUID(policy_id))
        if not p:
            raise ValueError("Policy not found.")
        if pharmacy_id is not None and p.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: policy belongs to a different pharmacy.")
        p_id = p.pharmacy_id
        title = p.title
        self.repo.delete(p)
        self.audit.log_action(actor, "DELETE_POLICY", "Policy", policy_id, f"Deleted policy: {title}", pharmacy_id=p_id)
