from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from app.models.customer import Customer
from app.repositories.customer_repository import CustomerRepository
from app.repositories.audit_repository import AuditRepository
import uuid


class CustomerService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = CustomerRepository(db)
        self.audit = AuditRepository(db)

    def list_customers(
        self,
        search: Optional[str] = None,
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> List[Dict[str, Any]]:
        customers = self.repo.list_customers(search=search, pharmacy_id=pharmacy_id)
        return [
            {
                "id": str(c.id),
                "name": c.name,
                "phone": c.phone,
                "email": c.email,
                "address": c.address,
                "loyalty_points": getattr(c, "loyalty_points", 0) or 0,
                "created_at": c.created_at.isoformat()
            }
            for c in customers
        ]

    def create_customer(
        self,
        data: Dict[str, Any],
        actor: str = "system",
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> Dict[str, Any]:
        name = data.get("name", "").strip()
        if not name:
            raise ValueError("Customer / Patient name is required.")

        customer = Customer(
            pharmacy_id=pharmacy_id,
            name=name,
            phone=data.get("phone"),
            email=data.get("email"),
            address=data.get("address")
        )
        created = self.repo.create(customer)
        self.audit.log_action(
            actor,
            "CREATE_CUSTOMER",
            "Customer",
            str(created.id),
            f"Enrolled patient {created.name}",
            pharmacy_id=pharmacy_id
        )
        return {
            "id": str(created.id),
            "name": created.name,
            "phone": created.phone,
            "email": created.email,
            "address": created.address,
            "loyalty_points": getattr(created, "loyalty_points", 0) or 0
        }

    def update_customer(
        self,
        customer_id: str,
        data: Dict[str, Any],
        actor: str = "system",
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> Dict[str, Any]:
        c = self.repo.get_by_id(uuid.UUID(customer_id))
        if not c:
            raise ValueError("Customer not found.")
        if pharmacy_id is not None and c.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: customer belongs to a different pharmacy.")

        if "name" in data and data["name"].strip():
            c.name = data["name"].strip()
        if "phone" in data:
            c.phone = data["phone"]
        if "email" in data:
            c.email = data["email"]
        if "address" in data:
            c.address = data["address"]

        updated = self.repo.update(c)
        self.audit.log_action(
            actor,
            "UPDATE_CUSTOMER",
            "Customer",
            str(updated.id),
            f"Updated patient {updated.name}",
            pharmacy_id=updated.pharmacy_id
        )
        return {
            "id": str(updated.id),
            "name": updated.name,
            "phone": updated.phone,
            "email": updated.email,
            "address": updated.address,
            "loyalty_points": getattr(updated, "loyalty_points", 0) or 0
        }

    def delete_customer(
        self,
        customer_id: str,
        actor: str = "system",
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> None:
        c = self.repo.get_by_id(uuid.UUID(customer_id))
        if not c:
            raise ValueError("Customer not found.")
        if pharmacy_id is not None and c.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: customer belongs to a different pharmacy.")

        from app.models.sale import Sale
        from app.models.prescription import Prescription
        from sqlalchemy import select

        has_sales = self.db.scalar(select(Sale.id).where(Sale.customer_id == c.id).limit(1))
        has_rx = self.db.scalar(select(Prescription.id).where(Prescription.customer_id == c.id).limit(1))

        if has_sales:
            raise ValueError(f"Cannot delete patient '{c.name}' because billing invoices exist in audit records.")

        if has_rx:
            self.db.query(Prescription).filter(Prescription.customer_id == c.id).delete()

        p_id = c.pharmacy_id
        name = c.name
        self.repo.delete(c)
        self.audit.log_action(actor, "DELETE_CUSTOMER", "Customer", customer_id, f"Deleted patient {name}", pharmacy_id=p_id)
