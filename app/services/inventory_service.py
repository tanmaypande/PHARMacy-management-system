import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import select, func
from fastapi import HTTPException, status
from app.models.medicine import Medicine, Category
from app.models.batch import MedicineBatch
from app.models.supplier import Supplier
from app.models.purchase_order import PurchaseOrder
from app.repositories.batch_repository import BatchRepository
from app.repositories.medicine_repository import MedicineRepository
from app.api.schemas.batch import BatchCreate, BatchUpdate, BatchResponse, AddStockRequest, ReduceStockRequest
from app.api.schemas.dashboard import DashboardMetrics


class InventoryService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = BatchRepository(db)
        self.med_repo = MedicineRepository(db)

    def _to_response(self, batch: MedicineBatch) -> BatchResponse:
        today = date.today()
        is_exp = batch.expiry_date < today
        days_left = (batch.expiry_date - today).days
        med = batch.medicine
        cat_name = med.category.name if med and med.category else None
        mfg = med.manufacturer if med else None
        reorder = int(med.reorder_level or 10) if med else 10
        overstock_limit = max(reorder * 10, 300)

        if is_exp:
            stock_status = "Expired"
        elif batch.quantity <= 0:
            stock_status = "Out-of-Stock"
        elif days_left <= 30:
            stock_status = "Near-Expiry"
        elif batch.quantity <= reorder:
            stock_status = "Low Stock"
        elif batch.quantity >= overstock_limit:
            stock_status = "Overstock"
        else:
            stock_status = "Healthy"

        return BatchResponse(
            id=batch.id,
            medicine_id=batch.medicine_id,
            medicine_name=med.name if med else None,
            generic_name=med.generic_name if med else None,
            medicine_code=med.medicine_code if med else None,
            category_name=cat_name,
            manufacturer=mfg,
            reorder_level=reorder,
            prescription_required=bool(med.prescription_required) if med else False,
            supplier_id=batch.supplier_id,
            supplier_name=batch.supplier.name if batch.supplier else None,
            batch_number=batch.batch_number,
            expiry_date=batch.expiry_date,
            cost_price=batch.cost_price,
            selling_price=batch.selling_price,
            quantity=batch.quantity,
            manufacturing_date=getattr(batch, "manufacturing_date", None),
            purchase_reference=getattr(batch, "purchase_reference", None),
            stock_entry_date=getattr(batch, "stock_entry_date", None),
            notes=getattr(batch, "notes", None),
            is_active=batch.is_active,
            is_expired=is_exp,
            days_until_expiry=days_left,
            stock_status=stock_status,
            created_at=batch.created_at,
            updated_at=batch.updated_at,
        )

    def create_batch(
        self,
        payload: BatchCreate,
        pharmacy_id: Optional[uuid.UUID] = None,
        performed_by: str = "system",
        actor_role: str = "inventory_manager",
    ) -> BatchResponse:
        medicine = self.med_repo.get_by_id(payload.medicine_id)
        if not medicine:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Medicine with ID '{payload.medicine_id}' was not found"
            )
        if pharmacy_id is not None and medicine.pharmacy_id != pharmacy_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: cannot add batch to another pharmacy's medicine."
            )

        resolved_pharmacy_id = pharmacy_id or medicine.pharmacy_id
        from app.services.procurement_service import validate_grn_shelf_life
        try:
            validate_grn_shelf_life(
                self.db,
                pharmacy_id=resolved_pharmacy_id,
                expiry_date=payload.expiry_date,
                batch_label=f"{medicine.name} ({payload.batch_number})",
                actor_role=actor_role,
                actor_username=performed_by,
                owner_exception_approval=bool(getattr(payload, "owner_exception_approval", False)),
                exception_reason=getattr(payload, "exception_reason", None),
            )
        except ValueError as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

        existing = self.repo.get_by_medicine_and_batch_number(payload.medicine_id, payload.batch_number)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Batch number '{payload.batch_number}' already exists for medicine '{medicine.name}'"
            )

        new_batch = MedicineBatch(
            pharmacy_id=resolved_pharmacy_id,
            medicine_id=payload.medicine_id,
            supplier_id=payload.supplier_id,
            batch_number=payload.batch_number.strip().upper(),
            expiry_date=payload.expiry_date,
            cost_price=payload.cost_price,
            selling_price=payload.selling_price,
            quantity=payload.quantity,
            manufacturing_date=payload.manufacturing_date,
            purchase_reference=payload.purchase_reference.strip() if payload.purchase_reference else None,
            stock_entry_date=payload.stock_entry_date or date.today(),
            notes=payload.notes.strip() if payload.notes else None,
            is_active=payload.is_active
        )
        saved = self.repo.create(new_batch)
        if saved.quantity > 0:
            from app.repositories.stock_movement_repository import StockMovementRepository
            supp = self.db.get(Supplier, saved.supplier_id) if saved.supplier_id else None
            StockMovementRepository(self.db).record_movement(
                batch_id=saved.id,
                movement_type="STOCK_IN",
                quantity_change=int(saved.quantity),
                balance_after=int(saved.quantity),
                previous_quantity=0,
                batch_number=saved.batch_number,
                supplier_name=supp.name if supp else None,
                reference_number=saved.purchase_reference,
                reason=saved.notes or "Initial batch stock entry",
                performed_by=performed_by,
                pharmacy_id=resolved_pharmacy_id,
            )
        reloaded = self.repo.get_by_id(saved.id)
        return self._to_response(reloaded or saved)

    @staticmethod
    def _sort_responses(items: List[BatchResponse], sort_by: Optional[str]) -> List[BatchResponse]:
        key_map = {
            "alpha_asc": lambda r: (r.medicine_name or "").lower(),
            "alpha_desc": lambda r: (r.medicine_name or "").lower(),
            "category": lambda r: ((r.category_name or "zzz").lower(), (r.medicine_name or "").lower()),
            "brand": lambda r: ((r.manufacturer or "zzz").lower(), (r.medicine_name or "").lower()),
            "batch": lambda r: (r.batch_number or "").lower(),
            "expiry_fefo": lambda r: (r.expiry_date, (r.medicine_name or "").lower()),
            "qty_asc": lambda r: (r.quantity, (r.medicine_name or "").lower()),
            "qty_desc": lambda r: (r.quantity, (r.medicine_name or "").lower()),
            "supplier": lambda r: ((r.supplier_name or "zzz").lower(), (r.medicine_name or "").lower()),
        }
        if not sort_by or sort_by not in key_map:
            return items
        return sorted(items, key=key_map[sort_by], reverse=sort_by in ("alpha_desc", "qty_desc"))

    @staticmethod
    def _matches_alert(r: BatchResponse, alert_type: Optional[str]) -> bool:
        if not alert_type or alert_type == "all":
            return True
        if alert_type == "low_stock":
            return (not r.is_expired) and (0 < r.quantity <= r.reorder_level)
        if alert_type == "out_of_stock":
            return r.quantity <= 0
        if alert_type == "near_expiry":
            return (not r.is_expired) and (0 < r.days_until_expiry <= 30) and r.quantity > 0
        if alert_type == "expired":
            return r.is_expired or r.days_until_expiry <= 0
        if alert_type == "overstock":
            return (not r.is_expired) and r.quantity >= max(r.reorder_level * 10, 300)
        return True

    def list_batches(
        self,
        medicine_id: Optional[uuid.UUID] = None,
        active_only: bool = True,
        pharmacy_id: Optional[uuid.UUID] = None,
        sort_by: Optional[str] = None,
        alert_type: Optional[str] = None,
        category_name: Optional[str] = None,
        include_cost: bool = True,
    ) -> List[BatchResponse]:
        if medicine_id:
            batches = self.repo.list_by_medicine(medicine_id, active_only=active_only, pharmacy_id=pharmacy_id)
        else:
            batches = self.repo.list_all(active_only=active_only, pharmacy_id=pharmacy_id)
        items = [self._to_response(b) for b in batches]
        if not include_cost:
            for r in items:
                r.cost_price = Decimal("0.00")
        if category_name and category_name.lower() != "all categories":
            items = [r for r in items if (r.category_name or "").lower() == category_name.lower()]
        if alert_type:
            items = [r for r in items if self._matches_alert(r, alert_type)]
        return self._sort_responses(items, sort_by)

    def list_inventory_register(
        self,
        pharmacy_id: Optional[uuid.UUID] = None,
        sort_by: Optional[str] = None,
        alert_type: Optional[str] = None,
        category_name: Optional[str] = None,
        include_cost: bool = True,
    ) -> List[Dict[str, Any]]:
        """Unified Inventory Register: all active batches PLUS any active medicine with 0 batches."""
        batches = self.repo.list_all(active_only=True, pharmacy_id=pharmacy_id)
        rows = [
            {
                **self._to_response(b).model_dump(mode="json"),
                **({} if include_cost else {"cost_price": "0.00"}),
                "has_batch": True,
                "unit_of_measurement": b.medicine.unit_of_measurement if b.medicine else "Units",
            }
            for b in batches
        ]
        batched_med_ids = {str(b.medicine_id) for b in batches}

        meds, _ = self.med_repo.list_all(limit=2000, is_active=True, pharmacy_id=pharmacy_id)
        for m in meds:
            if str(m.id) not in batched_med_ids:
                rows.append({
                    "id": None,
                    "has_batch": False,
                    "medicine_id": str(m.id),
                    "medicine_name": m.name,
                    "medicine_code": m.medicine_code,
                    "category_name": m.category.name if m.category else None,
                    "manufacturer": m.manufacturer,
                    "unit_of_measurement": m.unit_of_measurement,
                    "reorder_level": int(m.reorder_level or 10),
                    "supplier_id": None,
                    "supplier_name": "Awaiting Stock Entry",
                    "batch_number": "UNSTOCKED (0u)",
                    "expiry_date": "9999-12-31",
                    "cost_price": "0.00",
                    "selling_price": "0.00",
                    "quantity": 0,
                    "is_active": True,
                    "is_expired": False,
                    "days_until_expiry": 999,
                    "stock_status": "Out-of-Stock",
                })

        if category_name and category_name.lower() != "all categories":
            rows = [r for r in rows if (r.get("category_name") or "").lower() == category_name.lower()]
        if alert_type and alert_type != "all":
            if alert_type == "out_of_stock":
                rows = [r for r in rows if int(r.get("quantity", 0) or 0) <= 0]
            elif alert_type == "low_stock":
                rows = [
                    r for r in rows
                    if (not r.get("is_expired")) and (0 < int(r.get("quantity", 0) or 0) <= int(r.get("reorder_level", 10) or 10))
                ]
            elif alert_type == "near_expiry":
                rows = [
                    r for r in rows
                    if r.get("has_batch") and (not r.get("is_expired")) and (0 < int(r.get("days_until_expiry", 999) or 999) <= 30) and int(r.get("quantity", 0) or 0) > 0
                ]
            elif alert_type == "expired":
                rows = [r for r in rows if r.get("has_batch") and (r.get("is_expired") or int(r.get("days_until_expiry", 999) or 999) <= 0)]
            elif alert_type == "overstock":
                rows = [
                    r for r in rows
                    if (not r.get("is_expired")) and int(r.get("quantity", 0) or 0) >= max(int(r.get("reorder_level", 10) or 10) * 10, 300)
                ]

        sort_map = {
            "alpha_asc": lambda r: (r.get("medicine_name") or "").lower(),
            "alpha_desc": lambda r: (r.get("medicine_name") or "").lower(),
            "category": lambda r: ((r.get("category_name") or "zzz").lower(), (r.get("medicine_name") or "").lower()),
            "brand": lambda r: ((r.get("manufacturer") or "zzz").lower(), (r.get("medicine_name") or "").lower()),
            "batch": lambda r: (r.get("batch_number") or "").lower(),
            "expiry_fefo": lambda r: (str(r.get("expiry_date") or "9999-12-31"), (r.get("medicine_name") or "").lower()),
            "qty_asc": lambda r: (int(r.get("quantity", 0) or 0), (r.get("medicine_name") or "").lower()),
            "qty_desc": lambda r: (int(r.get("quantity", 0) or 0), (r.get("medicine_name") or "").lower()),
            "supplier": lambda r: ((r.get("supplier_name") or "zzz").lower(), (r.get("medicine_name") or "").lower()),
        }
        if sort_by and sort_by in sort_map:
            rows.sort(key=sort_map[sort_by], reverse=sort_by in ("alpha_desc", "qty_desc"))
        return rows

    def get_smart_alerts(self, pharmacy_id: Optional[uuid.UUID] = None) -> Dict[str, Any]:
        items = self.list_batches(active_only=True, pharmacy_id=pharmacy_id)
        buckets = {
            "low_stock": [r for r in items if self._matches_alert(r, "low_stock")],
            "out_of_stock": [r for r in items if self._matches_alert(r, "out_of_stock")],
            "near_expiry": [r for r in items if self._matches_alert(r, "near_expiry")],
            "expired": [r for r in items if self._matches_alert(r, "expired")],
            "overstock": [r for r in items if self._matches_alert(r, "overstock")],
        }
        return {
            **buckets,
            "counts": {k: len(v) for k, v in buckets.items()},
        }

    def list_expiring_soon(self, days: int = 30, pharmacy_id: Optional[uuid.UUID] = None) -> List[BatchResponse]:
        batches = self.repo.list_expiring_soon(days=days, pharmacy_id=pharmacy_id)
        return [self._to_response(b) for b in batches]

    def list_expired(self, pharmacy_id: Optional[uuid.UUID] = None) -> List[BatchResponse]:
        batches = self.repo.list_expired(pharmacy_id=pharmacy_id)
        return [self._to_response(b) for b in batches]

    def get_dashboard_metrics(self, pharmacy_id: Optional[uuid.UUID] = None) -> DashboardMetrics:
        today = date.today()
        threshold = today + timedelta(days=30)

        med_q = select(func.count(Medicine.id))
        active_med_q = select(func.count(Medicine.id)).where(Medicine.is_active == True)
        cat_q = select(func.count(Category.id))
        batch_q = select(func.count(MedicineBatch.id)).where(MedicineBatch.is_active == True)
        stock_q = select(func.coalesce(func.sum(MedicineBatch.quantity), 0)).where(MedicineBatch.is_active == True)
        exp_q = select(func.count(MedicineBatch.id)).where(MedicineBatch.is_active == True, MedicineBatch.expiry_date < today)
        soon_q = select(func.count(MedicineBatch.id)).where(
            MedicineBatch.is_active == True,
            MedicineBatch.quantity > 0,
            MedicineBatch.expiry_date >= today,
            MedicineBatch.expiry_date <= threshold
        )

        if pharmacy_id is not None:
            med_q = med_q.where(Medicine.pharmacy_id == pharmacy_id)
            active_med_q = active_med_q.where(Medicine.pharmacy_id == pharmacy_id)
            cat_q = cat_q.where(Category.pharmacy_id == pharmacy_id)
            batch_q = batch_q.where(MedicineBatch.pharmacy_id == pharmacy_id)
            stock_q = stock_q.where(MedicineBatch.pharmacy_id == pharmacy_id)
            exp_q = exp_q.where(MedicineBatch.pharmacy_id == pharmacy_id)
            soon_q = soon_q.where(MedicineBatch.pharmacy_id == pharmacy_id)

        total_meds = self.db.execute(med_q).scalar() or 0
        active_meds = self.db.execute(active_med_q).scalar() or 0
        total_cats = self.db.execute(cat_q).scalar() or 0
        total_batches = self.db.execute(batch_q).scalar() or 0
        total_stock = self.db.execute(stock_q).scalar() or 0
        expired = self.db.execute(exp_q).scalar() or 0
        expiring_soon = self.db.execute(soon_q).scalar() or 0

        all_meds = self.med_repo.list_all(limit=1000, pharmacy_id=pharmacy_id)[0]
        low_stock_count = 0
        for m in all_meds:
            stock = sum(b.quantity for b in m.batches if b.is_active and b.expiry_date >= today)
            if stock <= m.reorder_level:
                low_stock_count += 1

        return DashboardMetrics(
            total_medicines=total_meds,
            active_medicines=active_meds,
            total_categories=total_cats,
            total_batches=total_batches,
            total_stock_units=int(total_stock),
            low_stock_medicines=low_stock_count,
            expiring_soon_batches=expiring_soon,
            expired_batches=expired
        )

    def get_inventory_manager_dashboard(self, pharmacy_id: Optional[uuid.UUID] = None) -> Dict[str, Any]:
        """Dedicated Inventory Manager Dashboard metrics (tenant isolated)."""
        metrics = self.get_dashboard_metrics(pharmacy_id=pharmacy_id)
        po_q = self.db.query(PurchaseOrder).filter(PurchaseOrder.status.in_(["Pending", "Confirmed", "Shipped"]))
        sup_q = self.db.query(Supplier).filter(Supplier.is_active == True)
        if pharmacy_id is not None:
            po_q = po_q.filter(PurchaseOrder.pharmacy_id == pharmacy_id)
            sup_q = sup_q.filter(Supplier.pharmacy_id == pharmacy_id)

        recent_movements = self.list_movements(pharmacy_id=pharmacy_id, limit=10)
        today = date.today()
        threshold = today + timedelta(days=30)
        exp_q = self.db.query(MedicineBatch).filter(
            MedicineBatch.is_active == True,
            MedicineBatch.quantity > 0,
            MedicineBatch.expiry_date <= threshold,
        )
        if pharmacy_id is not None:
            exp_q = exp_q.filter(MedicineBatch.pharmacy_id == pharmacy_id)
        expiry_alerts = [
            {
                "medicine_name": b.medicine.name if b.medicine else "Medicine",
                "batch_number": b.batch_number,
                "expiry_date": b.expiry_date.strftime("%Y-%m-%d"),
                "quantity": int(b.quantity or 0),
                "status": "Expired" if b.expiry_date < today else "Expiring",
            }
            for b in exp_q.order_by(MedicineBatch.expiry_date.asc()).limit(8).all()
        ]
        healthy_batches = max(0, metrics.total_batches - metrics.expiring_soon_batches - metrics.expired_batches)

        return {
            "total_inventory_items": metrics.active_medicines,
            "total_stock_units": metrics.total_stock_units,
            "total_batches": metrics.total_batches,
            "low_stock_products": metrics.low_stock_medicines,
            "expiring_products": metrics.expiring_soon_batches,
            "expired_batches": metrics.expired_batches,
            "pending_purchase_orders": po_q.count(),
            "active_suppliers": sup_q.count(),
            "stock_health": {
                "healthy": int(healthy_batches),
                "low_stock": int(metrics.low_stock_medicines),
                "expiring": int(metrics.expiring_soon_batches),
                "expired": int(metrics.expired_batches),
            },
            "expiry_alerts": expiry_alerts,
            "recent_movements": recent_movements,
        }

    def add_stock(
        self,
        payload: AddStockRequest,
        performed_by: str = "inventory",
        pharmacy_id: Optional[uuid.UUID] = None,
        actor_role: str = "inventory_manager",
    ) -> BatchResponse:
        if payload.quantity_to_add <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Quantity to add must be strictly greater than zero.",
            )

        medicine = self.med_repo.get_by_id(payload.medicine_id)
        if not medicine:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Medicine '{payload.medicine_id}' was not found.",
            )
        if pharmacy_id is not None and medicine.pharmacy_id != pharmacy_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: cannot add stock to another pharmacy's medicine.",
            )

        resolved_p_id = pharmacy_id or medicine.pharmacy_id
        resolved_supp_id = payload.supplier_id
        supp_name = (payload.supplier_name or "").strip() or None
        if resolved_supp_id:
            supp_obj = self.db.get(Supplier, resolved_supp_id)
            if supp_obj:
                if pharmacy_id is not None and supp_obj.pharmacy_id != pharmacy_id:
                    raise HTTPException(status_code=403, detail="Access denied: supplier belongs to another pharmacy.")
                supp_name = supp_obj.name
        elif supp_name:
            supp_match = self.db.query(Supplier).filter(
                Supplier.pharmacy_id == resolved_p_id,
                Supplier.name.ilike(supp_name),
            ).first()
            if supp_match:
                resolved_supp_id = supp_match.id

        batch: Optional[MedicineBatch] = None
        if payload.batch_id:
            batch = self.db.execute(
                select(MedicineBatch).where(MedicineBatch.id == payload.batch_id).with_for_update()
            ).scalar_one_or_none()
            if not batch:
                raise HTTPException(status_code=404, detail="Selected batch lot was not found.")
            if pharmacy_id is not None and batch.pharmacy_id != pharmacy_id:
                raise HTTPException(status_code=403, detail="Access denied: batch belongs to another pharmacy.")
            if batch.medicine_id != medicine.id:
                raise HTTPException(status_code=400, detail="Batch does not belong to selected medicine.")
        elif payload.batch_number:
            clean_bn = payload.batch_number.strip().upper()
            batch = self.db.execute(
                select(MedicineBatch)
                .where(
                    MedicineBatch.medicine_id == medicine.id,
                    func.lower(MedicineBatch.batch_number) == clean_bn.lower(),
                )
                .with_for_update()
            ).scalar_one_or_none()

        from app.repositories.stock_movement_repository import StockMovementRepository
        from app.repositories.audit_repository import AuditRepository
        stock_repo = StockMovementRepository(self.db)
        audit_repo = AuditRepository(self.db)

        if batch is not None:
            if payload.expiry_date and payload.expiry_date <= date.today():
                raise HTTPException(status_code=400, detail="Expiry date must be in the future.")
            prev_qty = int(batch.quantity or 0)
            batch.quantity = prev_qty + int(payload.quantity_to_add)
            if payload.cost_price is not None and payload.cost_price > Decimal("0"):
                batch.cost_price = payload.cost_price
            if payload.selling_price is not None and payload.selling_price > Decimal("0"):
                batch.selling_price = payload.selling_price
            if payload.expiry_date:
                batch.expiry_date = payload.expiry_date
            if payload.manufacturing_date:
                batch.manufacturing_date = payload.manufacturing_date
            if resolved_supp_id:
                batch.supplier_id = resolved_supp_id
            if payload.purchase_reference:
                batch.purchase_reference = payload.purchase_reference.strip()
            if payload.stock_entry_date:
                batch.stock_entry_date = payload.stock_entry_date
            if payload.notes:
                batch.notes = payload.notes.strip()
            batch.is_active = True
            self.db.flush()

            stock_repo.record_movement(
                batch_id=batch.id,
                movement_type="STOCK_IN",
                quantity_change=int(payload.quantity_to_add),
                balance_after=int(batch.quantity),
                previous_quantity=prev_qty,
                batch_number=batch.batch_number,
                supplier_name=supp_name or (batch.supplier.name if batch.supplier else None),
                reference_number=payload.purchase_reference,
                reason=payload.notes or f"Increased stock for batch {batch.batch_number}",
                performed_by=performed_by,
                pharmacy_id=resolved_p_id,
                auto_commit=False,
            )
            audit_repo.log_action(
                performed_by,
                "ADD_STOCK",
                "MedicineBatch",
                str(batch.id),
                f"Increased {medicine.name} ({batch.batch_number}): {prev_qty} -> {batch.quantity} (+{payload.quantity_to_add})",
                pharmacy_id=resolved_p_id,
            )
            self.db.commit()
            reloaded = self.repo.get_by_id(batch.id)
            return self._to_response(reloaded or batch)

        # New Batch Creation via Add Stock
        if not payload.batch_number or not payload.expiry_date:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Batch number and expiry date are required when adding a new batch.",
            )
        from app.services.procurement_service import validate_grn_shelf_life
        try:
            validate_grn_shelf_life(
                self.db,
                pharmacy_id=resolved_p_id,
                expiry_date=payload.expiry_date,
                batch_label=f"{medicine.name} ({payload.batch_number})",
                actor_role=actor_role,
                actor_username=performed_by,
                owner_exception_approval=bool(getattr(payload, "owner_exception_approval", False)),
                exception_reason=getattr(payload, "exception_reason", None),
            )
        except ValueError as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
        sell_p = payload.selling_price if payload.selling_price is not None else payload.cost_price
        new_batch = MedicineBatch(
            pharmacy_id=resolved_p_id,
            medicine_id=medicine.id,
            supplier_id=resolved_supp_id,
            batch_number=payload.batch_number.strip().upper(),
            expiry_date=payload.expiry_date,
            cost_price=payload.cost_price,
            selling_price=sell_p,
            quantity=int(payload.quantity_to_add),
            manufacturing_date=payload.manufacturing_date,
            purchase_reference=payload.purchase_reference.strip() if payload.purchase_reference else None,
            stock_entry_date=payload.stock_entry_date or date.today(),
            notes=payload.notes.strip() if payload.notes else None,
            is_active=True,
        )
        self.db.add(new_batch)
        self.db.flush()

        stock_repo.record_movement(
            batch_id=new_batch.id,
            movement_type="STOCK_IN",
            quantity_change=int(payload.quantity_to_add),
            balance_after=int(new_batch.quantity),
            previous_quantity=0,
            batch_number=new_batch.batch_number,
            supplier_name=supp_name,
            reference_number=payload.purchase_reference,
            reason=payload.notes or f"New batch stock received ({new_batch.batch_number})",
            performed_by=performed_by,
            pharmacy_id=resolved_p_id,
            auto_commit=False,
        )
        audit_repo.log_action(
            performed_by,
            "ADD_STOCK",
            "MedicineBatch",
            str(new_batch.id),
            f"Added new batch {new_batch.batch_number} for {medicine.name}: +{payload.quantity_to_add} units",
            pharmacy_id=resolved_p_id,
        )
        self.db.commit()
        reloaded = self.repo.get_by_id(new_batch.id)
        return self._to_response(reloaded or new_batch)

    def reduce_stock(
        self,
        payload: ReduceStockRequest,
        performed_by: str = "inventory",
        pharmacy_id: Optional[uuid.UUID] = None,
    ) -> dict:
        batch = self.db.execute(
            select(MedicineBatch).where(MedicineBatch.id == payload.batch_id).with_for_update()
        ).scalar_one_or_none()
        if not batch:
            raise HTTPException(status_code=404, detail="Batch not found.")
        if pharmacy_id is not None and batch.pharmacy_id != pharmacy_id:
            raise HTTPException(status_code=403, detail="Access denied: batch belongs to another pharmacy.")

        prev_qty = int(batch.quantity or 0)
        if payload.quantity_to_reduce > prev_qty:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot reduce {payload.quantity_to_reduce} units; only {prev_qty} units in batch {batch.batch_number}.",
            )

        batch.quantity = prev_qty - int(payload.quantity_to_reduce)
        from app.repositories.stock_movement_repository import StockMovementRepository
        from app.repositories.audit_repository import AuditRepository
        resolved_p_id = pharmacy_id or batch.pharmacy_id
        movement = StockMovementRepository(self.db).record_movement(
            batch_id=batch.id,
            movement_type="STOCK_OUT",
            quantity_change=-int(payload.quantity_to_reduce),
            balance_after=int(batch.quantity),
            previous_quantity=prev_qty,
            batch_number=batch.batch_number,
            supplier_name=batch.supplier.name if batch.supplier else None,
            reason=payload.reason.strip(),
            performed_by=performed_by,
            pharmacy_id=resolved_p_id,
            auto_commit=False,
        )
        AuditRepository(self.db).log_action(
            performed_by,
            "REDUCE_STOCK",
            "MedicineBatch",
            str(batch.id),
            f"Reduced batch {batch.batch_number}: {prev_qty} -> {batch.quantity} (-{payload.quantity_to_reduce}). Reason: {payload.reason}",
            pharmacy_id=resolved_p_id,
        )
        from app.services.procurement_service import check_and_notify_low_stock
        check_and_notify_low_stock(self.db, medicine_id=batch.medicine_id, pharmacy_id=resolved_p_id, auto_commit=False)
        self.db.commit()
        return {
            "batch_id": str(batch.id),
            "batch_number": batch.batch_number,
            "previous_stock": prev_qty,
            "new_stock": int(batch.quantity),
            "movement_id": str(movement.id),
        }

    def adjust_stock(
        self,
        batch_id: uuid.UUID,
        new_quantity: int,
        reason: str,
        performed_by: str = "inventory",
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> dict:
        if new_quantity < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="TQM Error Prevention: Stock quantity cannot be negative."
            )

        batch = self.repo.get_by_id(batch_id)
        if not batch:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Batch with ID '{batch_id}' was not found"
            )
        if pharmacy_id is not None and batch.pharmacy_id != pharmacy_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: cannot adjust stock of another pharmacy."
            )

        old_qty = batch.current_stock
        diff = new_quantity - old_qty
        batch.current_stock = new_quantity
        self.db.commit()

        from app.repositories.stock_movement_repository import StockMovementRepository
        from app.repositories.audit_repository import AuditRepository
        stock_repo = StockMovementRepository(self.db)
        audit_repo = AuditRepository(self.db)

        resolved_p_id = pharmacy_id or batch.pharmacy_id
        movement = stock_repo.record_movement(
            batch_id=batch.id,
            movement_type="ADJUSTMENT",
            quantity_change=diff,
            balance_after=new_quantity,
            previous_quantity=old_qty,
            batch_number=batch.batch_number,
            supplier_name=batch.supplier.name if batch.supplier else None,
            reason=reason.strip(),
            performed_by=performed_by,
            pharmacy_id=resolved_p_id
        )

        audit_repo.log_action(
            performed_by,
            "ADJUST_STOCK",
            "MedicineBatch",
            str(batch.id),
            f"Physical adjustment on batch {batch.batch_number}: {old_qty} -> {new_quantity}. Reason: {reason}",
            pharmacy_id=resolved_p_id
        )
        from app.services.procurement_service import check_and_notify_low_stock
        check_and_notify_low_stock(self.db, medicine_id=batch.medicine_id, pharmacy_id=resolved_p_id, auto_commit=True)

        return {
            "batch_id": str(batch.id),
            "batch_number": batch.batch_number,
            "previous_stock": old_qty,
            "new_stock": batch.current_stock,
            "movement_id": str(movement.id)
        }

    def list_movements(
        self,
        pharmacy_id: Optional[uuid.UUID] = None,
        batch_id: Optional[uuid.UUID] = None,
        limit: int = 100
    ) -> List[dict]:
        from app.repositories.stock_movement_repository import StockMovementRepository
        stock_repo = StockMovementRepository(self.db)
        movements = stock_repo.list_movements(pharmacy_id=pharmacy_id, batch_id=batch_id, limit=limit)
        batch_ids = {m.batch_id for m in movements if m.batch_id}
        batch_map: Dict[uuid.UUID, MedicineBatch] = {}
        if batch_ids:
            preloaded = (
                self.db.query(MedicineBatch)
                .options(joinedload(MedicineBatch.medicine), joinedload(MedicineBatch.supplier))
                .filter(MedicineBatch.id.in_(list(batch_ids)))
                .all()
            )
            batch_map = {b.id: b for b in preloaded}

        result = []
        for m in movements:
            batch = batch_map.get(m.batch_id)
            med_name = batch.medicine.name if batch and batch.medicine else "Medicine Batch"
            batch_num = batch.batch_number if batch else "LOT"
            result.append({
                "id": str(m.id),
                "timestamp": m.created_at.strftime("%Y-%m-%d %H:%M"),
                "medicine_name": med_name,
                "batch_number": getattr(m, "batch_number", None) or batch_num,
                "movement_type": m.movement_type,
                "previous_quantity": int(getattr(m, "previous_quantity", 0) or max(0, m.balance_after - m.quantity_change)),
                "quantity_change": m.quantity_change,
                "balance_after": m.balance_after,
                "supplier_name": getattr(m, "supplier_name", None) or (batch.supplier.name if batch and batch.supplier else "—"),
                "reference_number": getattr(m, "reference_number", None) or "—",
                "supplier_or_ref": " / ".join(x for x in [getattr(m, "supplier_name", None), getattr(m, "reference_number", None)] if x) or "—",
                "reason": m.reason,
                "performed_by": m.performed_by
            })
        return result
