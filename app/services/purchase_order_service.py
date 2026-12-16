import uuid
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone, date
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.models.batch import MedicineBatch
from app.models.medicine import Medicine
from app.models.supplier import Supplier
from app.repositories.purchase_order_repository import PurchaseOrderRepository
from app.repositories.stock_movement_repository import StockMovementRepository
from app.repositories.audit_repository import AuditRepository


class PurchaseOrderService:
    def __init__(self, db: Session):
        self.db = db
        self.po_repo = PurchaseOrderRepository(db)
        self.stock_repo = StockMovementRepository(db)
        self.audit_repo = AuditRepository(db)

    def create_purchase_order(
        self,
        supplier_id: str,
        items: List[Dict[str, Any]],
        notes: Optional[str] = None,
        pharmacy_id: Optional[str] = None,
        created_by: str = "inventory"
    ) -> Dict[str, Any]:
        p_id = uuid.UUID(str(pharmacy_id)) if pharmacy_id else None
        s_id = uuid.UUID(str(supplier_id))

        supp = self.db.query(Supplier).filter(Supplier.id == s_id).first()
        if not supp:
            raise ValueError("Supplier not found.")
        if p_id is not None and supp.pharmacy_id != p_id:
            raise PermissionError("Access denied: supplier belongs to a different pharmacy.")

        seq = self.po_repo.count_orders() + 1
        po_number = f"PO-{datetime.now(timezone.utc).year}-{seq:04d}-{uuid.uuid4().hex[:4].upper()}"

        total_amount = Decimal("0.00")
        po_items = []
        for item in items:
            med_id = uuid.UUID(item["medicine_id"])
            med = self.db.query(Medicine).filter(Medicine.id == med_id).first()
            if not med:
                raise ValueError(f"Medicine {med_id} not found.")
            if p_id is not None and med.pharmacy_id != p_id:
                raise PermissionError("Access denied: medicine belongs to a different pharmacy.")
            qty = int(item["quantity"])
            cost = Decimal(str(item["unit_cost_price"]))
            subtotal = cost * qty
            total_amount += subtotal

            po_items.append(
                PurchaseOrderItem(
                    medicine_id=med_id,
                    quantity_ordered=qty,
                    quantity_received=0,
                    unit_cost_price=cost,
                    subtotal=subtotal
                )
            )

        po = PurchaseOrder(
            po_number=po_number,
            pharmacy_id=p_id or supp.pharmacy_id,
            supplier_id=s_id,
            status="Pending",
            total_amount=total_amount,
            notes=notes,
            created_by=created_by,
            items=po_items
        )
        created = self.po_repo.create(po)
        if created.pharmacy_id:
            from app.services.notification_service import NotificationService
            NotificationService(self.db).emit(
                pharmacy_id=created.pharmacy_id,
                recipient_role="supplier",
                category="purchase",
                severity="info",
                entity_type="PurchaseOrder",
                entity_id=str(created.id),
                title=f"New Wholesale PO: {created.po_number}",
                message=f"Pharmacy issued {created.po_number} (Total ₹{total_amount:.2f}) awaiting confirmation.",
                dedupe_unread=False,
                auto_commit=True,
            )
        self.audit_repo.log_action(
            created_by,
            "CREATE_PURCHASE_ORDER",
            "PurchaseOrder",
            str(created.id),
            f"Created wholesale order {created.po_number} to supplier (Total ₹{total_amount:.2f})",
            pharmacy_id=created.pharmacy_id
        )
        return {
            "id": str(created.id),
            "po_number": created.po_number,
            "status": created.status,
            "total_amount": float(created.total_amount)
        }

    def list_orders(
        self,
        pharmacy_id: Optional[str] = None,
        supplier_id: Optional[str] = None,
        status: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        p_id = uuid.UUID(str(pharmacy_id)) if pharmacy_id else None
        s_id = uuid.UUID(str(supplier_id)) if supplier_id else None
        orders = self.po_repo.list_orders(pharmacy_id=p_id, supplier_id=s_id, status=status)

        result = []
        for o in orders:
            supp = self.db.query(Supplier).filter(Supplier.id == o.supplier_id).first()
            supp_name = supp.name if supp else "Wholesale Supplier"

            result.append({
                "id": str(o.id),
                "po_number": o.po_number,
                "supplier_name": supp_name,
                "supplier_id": str(o.supplier_id),
                "order_date": o.order_date.strftime("%Y-%m-%d"),
                "status": o.status,
                "total_amount": float(o.total_amount),
                "items_count": len(o.items),
                "notes": o.notes or "",
                "supplier_notes": o.supplier_quotation_notes or ""
            })
        return result

    def get_order_details(
        self,
        po_id: str,
        pharmacy_id: Optional[uuid.UUID] = None,
        supplier_id: Optional[uuid.UUID] = None
    ) -> Dict[str, Any]:
        po = self.po_repo.get_by_id(uuid.UUID(po_id))
        if not po:
            raise ValueError("Purchase Order not found.")
        if pharmacy_id is not None and po.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: purchase order belongs to a different pharmacy.")
        if supplier_id is not None and po.supplier_id != supplier_id:
            raise PermissionError("Access denied: purchase order belongs to a different supplier.")

        items_data = []
        for item in po.items:
            med = self.db.query(Medicine).filter(Medicine.id == item.medicine_id).first()
            items_data.append({
                "id": str(item.id),
                "medicine_id": str(item.medicine_id),
                "medicine_name": med.name if med else "Medicine Item",
                "quantity_ordered": item.quantity_ordered,
                "quantity_received": item.quantity_received,
                "unit_cost_price": float(item.unit_cost_price),
                "subtotal": float(item.subtotal)
            })

        supp = self.db.query(Supplier).filter(Supplier.id == po.supplier_id).first()
        return {
            "id": str(po.id),
            "po_number": po.po_number,
            "supplier_name": supp.name if supp else "Vendor",
            "supplier_phone": supp.phone if supp else "",
            "supplier_email": supp.email if supp else "",
            "order_date": po.order_date.strftime("%Y-%m-%d"),
            "expected_delivery_date": po.expected_delivery_date.strftime("%Y-%m-%d") if po.expected_delivery_date else "",
            "status": po.status,
            "total_amount": float(po.total_amount),
            "notes": po.notes or "",
            "supplier_notes": po.supplier_quotation_notes or "",
            "items": items_data
        }

    def supplier_respond_order(
        self,
        po_id: str,
        status: str,
        quotation_notes: str,
        actor_username: str = "supplier",
        supplier_id: Optional[uuid.UUID] = None
    ) -> Dict[str, Any]:
        po = self.po_repo.get_by_id(uuid.UUID(po_id))
        if not po:
            raise ValueError("Purchase Order not found.")
        if supplier_id is not None and po.supplier_id != supplier_id:
            raise PermissionError("Access denied: cannot respond to another supplier's order.")

        valid_statuses = ["Confirmed", "Rejected", "Shipped"]
        if status not in valid_statuses:
            raise ValueError(f"Invalid response status. Must be one of {valid_statuses}")

        po.status = status
        po.supplier_quotation_notes = quotation_notes.strip()
        updated = self.po_repo.update(po)
        if po.pharmacy_id:
            from app.services.notification_service import NotificationService
            NotificationService(self.db).emit(
                pharmacy_id=po.pharmacy_id,
                recipient_role="inventory_manager",
                category="purchase",
                severity="warning" if status == "Rejected" else "info",
                entity_type="PurchaseOrder",
                entity_id=str(po.id),
                title=f"Supplier PO {status}: {po.po_number}",
                message=f"{status} by supplier: {quotation_notes.strip() or 'Updated'}",
                dedupe_unread=False,
                auto_commit=True,
            )

        self.audit_repo.log_action(
            actor_username,
            "SUPPLIER_RESPOND_PO",
            "PurchaseOrder",
            str(po.id),
            f"Supplier responded to {po.po_number}: status={status}, notes={quotation_notes}",
            pharmacy_id=po.pharmacy_id
        )
        return {
            "id": str(updated.id),
            "po_number": updated.po_number,
            "status": updated.status,
            "supplier_notes": updated.supplier_quotation_notes
        }

    def generate_auto_po_drafts(
        self,
        *,
        pharmacy_id: uuid.UUID,
        actor_username: str = "inventory",
    ) -> List[Dict[str, Any]]:
        """Scans low/out-of-stock active medicines and groups them into Draft POs per supplier."""
        from sqlalchemy import func
        from app.models.purchase import Purchase
        from app.models.pharmacy import Notification

        today = date.today()
        meds = (
            self.db.query(Medicine)
            .filter(Medicine.pharmacy_id == pharmacy_id, Medicine.is_active == True)
            .all()
        )
        fallback_supp = (
            self.db.query(Supplier)
            .filter(Supplier.pharmacy_id == pharmacy_id, Supplier.is_active == True)
            .first()
        )
        if not fallback_supp:
            raise ValueError("Cannot generate auto-PO drafts without at least one active Supplier.")

        grouped: Dict[uuid.UUID, List[Dict[str, Any]]] = {}
        for med in meds:
            total_qty = (
                self.db.query(func.coalesce(func.sum(MedicineBatch.quantity), 0))
                .filter(
                    MedicineBatch.medicine_id == med.id,
                    MedicineBatch.pharmacy_id == pharmacy_id,
                    MedicineBatch.is_active == True,
                    MedicineBatch.expiry_date >= today,
                )
                .scalar()
                or 0
            )
            reorder = int(med.reorder_level or 10)
            if int(total_qty) > reorder:
                continue

            # Skip if already present in an open Draft / Pending PO for this pharmacy
            open_po_exists = (
                self.db.query(PurchaseOrderItem.id)
                .join(PurchaseOrder, PurchaseOrderItem.purchase_order_id == PurchaseOrder.id)
                .filter(
                    PurchaseOrder.pharmacy_id == pharmacy_id,
                    PurchaseOrder.status.in_(["Draft", "Pending", "Confirmed"]),
                    PurchaseOrderItem.medicine_id == med.id,
                )
                .first()
            )
            if open_po_exists:
                continue

            last_batch = (
                self.db.query(MedicineBatch)
                .filter(MedicineBatch.medicine_id == med.id, MedicineBatch.pharmacy_id == pharmacy_id)
                .order_by(MedicineBatch.created_at.desc())
                .first()
            )
            supp_id = (last_batch.supplier_id if last_batch and last_batch.supplier_id else None) or fallback_supp.id
            unit_cost = (
                last_batch.cost_price
                if last_batch and last_batch.cost_price and last_batch.cost_price > 0
                else (med.mrp * Decimal("0.70") if med.mrp else Decimal("25.00"))
            )
            order_qty = max(reorder * 2 - int(total_qty), reorder, 10)
            grouped.setdefault(supp_id, []).append({
                "medicine": med,
                "quantity": int(order_qty),
                "unit_cost": Decimal(str(unit_cost)).quantize(Decimal("0.01")),
            })

        created_drafts: List[Dict[str, Any]] = []
        for supp_id, lines in grouped.items():
            seq = self.po_repo.count_orders() + 1
            po_num = f"PO-DRAFT-{datetime.now(timezone.utc).year}-{seq:04d}-{uuid.uuid4().hex[:4].upper()}"
            total_amt = sum(l["unit_cost"] * l["quantity"] for l in lines)
            po_items = [
                PurchaseOrderItem(
                    medicine_id=l["medicine"].id,
                    quantity_ordered=l["quantity"],
                    quantity_received=0,
                    unit_cost_price=l["unit_cost"],
                    subtotal=l["unit_cost"] * l["quantity"],
                )
                for l in lines
            ]
            po = PurchaseOrder(
                po_number=po_num,
                pharmacy_id=pharmacy_id,
                supplier_id=supp_id,
                status="Draft",
                total_amount=total_amt,
                notes=f"[AUTO-DRAFT] Generated from reorder levels ({len(lines)} low-stock items)",
                created_by=actor_username,
                items=po_items,
            )
            self.db.add(po)
            self.db.flush()
            created_drafts.append({
                "id": str(po.id),
                "po_number": po.po_number,
                "supplier_id": str(supp_id),
                "status": po.status,
                "items_count": len(lines),
                "total_amount": float(total_amt),
            })

        if created_drafts:
            self.db.add(
                Notification(
                    pharmacy_id=pharmacy_id,
                    recipient_role="inventory_manager",
                    title=f"Auto-PO Drafts Ready ({len(created_drafts)})",
                    message=f"Generated {len(created_drafts)} draft Purchase Order(s) for medicines below reorder threshold.",
                    is_read=False,
                )
            )
            self.db.commit()
            self.audit_repo.log_action(
                actor_username,
                "AUTO_DRAFT_PO",
                "PurchaseOrder",
                "batch",
                f"Generated {len(created_drafts)} auto-PO drafts from low-stock items",
                pharmacy_id=pharmacy_id,
            )
        return created_drafts

    def submit_draft_order(
        self,
        po_id: str,
        *,
        pharmacy_id: Optional[uuid.UUID] = None,
        actor_username: str = "inventory",
    ) -> Dict[str, Any]:
        po = self.po_repo.get_by_id(uuid.UUID(str(po_id)))
        if not po:
            raise ValueError("Purchase Order not found.")
        if pharmacy_id is not None and po.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied.")
        if po.status != "Draft":
            raise ValueError(f"Only 'Draft' orders can be submitted (current status: {po.status}).")
        po.status = "Pending"
        self.db.commit()
        self.audit_repo.log_action(
            actor_username, "SUBMIT_PO_DRAFT", "PurchaseOrder", str(po.id), f"Submitted {po.po_number} to supplier", pharmacy_id=po.pharmacy_id
        )
        return {"id": str(po.id), "po_number": po.po_number, "status": po.status}

    def receive_order_goods(
        self,
        po_id: str,
        received_batches: List[Dict[str, Any]],
        actor_username: str = "inventory",
        pharmacy_id: Optional[uuid.UUID] = None,
        actor_role: str = "inventory_manager",
        owner_exception_approval: bool = False,
        exception_reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        po = self.db.execute(
            select(PurchaseOrder)
            .where(PurchaseOrder.id == uuid.UUID(po_id))
            .with_for_update()
        ).scalar_one_or_none()
        if not po:
            raise ValueError("Purchase Order not found.")
        if pharmacy_id is not None and po.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: purchase order belongs to a different pharmacy.")
        if po.status in ("Received", "Cancelled", "Rejected"):
            raise ValueError(f"Purchase Order {po.po_number} is already '{po.status}' and cannot be received again.")
        if not received_batches:
            raise ValueError("At least one received batch line is required.")

        resolved_p_id = pharmacy_id or po.pharmacy_id
        today = date.today()
        supp = self.db.query(Supplier).filter(Supplier.id == po.supplier_id).first()
        supp_name = supp.name if supp else None

        # Pre-validate ALL batches before mutating any database state (all-or-nothing atomicity)
        validated_rows: List[Dict[str, Any]] = []
        for idx, b_info in enumerate(received_batches, 1):
            med_id = uuid.UUID(str(b_info["medicine_id"]))
            med = self.db.get(Medicine, med_id)
            if not med:
                raise ValueError(f"Line {idx}: Medicine {med_id} not found.")
            if resolved_p_id is not None and med.pharmacy_id != resolved_p_id:
                raise PermissionError(f"Line {idx}: Access denied for medicine outside your pharmacy.")
            qty = int(b_info["quantity"])
            if qty <= 0:
                raise ValueError(f"Line {idx}: Received quantity for {med.name} must be greater than zero.")
            cost = Decimal(str(b_info.get("cost_price", 10.00)))
            selling = Decimal(str(b_info.get("selling_price", cost * Decimal("1.25"))))
            if cost < 0 or selling < 0:
                raise ValueError(f"Line {idx}: Prices for {med.name} cannot be negative.")
            exp_date = datetime.strptime(b_info.get("expiry_date") or "2027-12-31", "%Y-%m-%d").date()
            from app.services.procurement_service import validate_grn_shelf_life
            validate_grn_shelf_life(
                self.db,
                pharmacy_id=resolved_p_id,
                expiry_date=exp_date,
                batch_label=f"Line {idx}: {med.name}",
                actor_role=actor_role,
                actor_username=actor_username,
                owner_exception_approval=owner_exception_approval,
                exception_reason=exception_reason,
            )
            batch_num = (b_info.get("batch_number") or f"LOT-{datetime.now(timezone.utc).strftime('%m%d%H%M')}").strip()
            validated_rows.append({
                "med_id": med_id,
                "med_name": med.name,
                "batch_num": batch_num,
                "qty": qty,
                "cost": cost,
                "selling": selling,
                "exp_date": exp_date,
            })

        po_item_by_med = {item.medicine_id: item for item in po.items}

        # Execute inside single ACID transaction (auto_commit=False on movement logging)
        for row in validated_rows:
            batch = self.db.execute(
                select(MedicineBatch)
                .where(
                    MedicineBatch.medicine_id == row["med_id"],
                    MedicineBatch.batch_number == row["batch_num"],
                    MedicineBatch.pharmacy_id == resolved_p_id,
                )
                .with_for_update()
            ).scalar_one_or_none()

            if batch:
                prev_qty = batch.quantity
                batch.quantity += row["qty"]
                batch.cost_price = row["cost"]
                batch.selling_price = row["selling"]
                batch.expiry_date = row["exp_date"]
                batch.is_active = True
                self.db.add(batch)
            else:
                prev_qty = 0
                batch = MedicineBatch(
                    pharmacy_id=resolved_p_id,
                    medicine_id=row["med_id"],
                    batch_number=row["batch_num"],
                    quantity=row["qty"],
                    cost_price=row["cost"],
                    selling_price=row["selling"],
                    expiry_date=row["exp_date"],
                    supplier_id=po.supplier_id,
                    purchase_reference=po.po_number,
                    stock_entry_date=today,
                    is_active=True,
                )
                self.db.add(batch)
                self.db.flush()

            if row["med_id"] in po_item_by_med:
                po_item_by_med[row["med_id"]].quantity_received += row["qty"]
                self.db.add(po_item_by_med[row["med_id"]])

            self.stock_repo.record_movement(
                batch_id=batch.id,
                movement_type="PURCHASE",
                quantity_change=row["qty"],
                previous_quantity=prev_qty,
                balance_after=batch.quantity,
                batch_number=batch.batch_number,
                supplier_name=supp_name,
                reference_number=po.po_number,
                reason=f"Received against wholesale {po.po_number}",
                performed_by=actor_username,
                pharmacy_id=resolved_p_id,
                auto_commit=False,
            )

        po.status = "Received"
        po.actual_received_date = datetime.now(timezone.utc)
        self.db.add(po)
        self.db.commit()

        self.audit_repo.log_action(
            actor_username,
            "RECEIVE_PO_GOODS",
            "PurchaseOrder",
            str(po.id),
            f"Received stock delivery for {po.po_number}. Inventory replenished atomically.",
            pharmacy_id=resolved_p_id
        )
        return {
            "id": str(po.id),
            "po_number": po.po_number,
            "status": po.status
        }
