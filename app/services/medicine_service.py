import csv
import io
import uuid
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from app.models.medicine import Medicine, Category
from app.repositories.medicine_repository import MedicineRepository
from app.repositories.category_repository import CategoryRepository
from app.api.schemas.medicine import (
    MedicineCreate,
    MedicineUpdate,
    MedicineResponse,
    BulkMedicineImportRequest,
    BulkMedicineImportResponse,
)


class MedicineService:
    def __init__(self, db: Session):
        self.repo = MedicineRepository(db)
        self.category_repo = CategoryRepository(db)

    def _assert_tenant(self, med: Optional[Medicine], pharmacy_id: Optional[uuid.UUID], medicine_id: uuid.UUID) -> Medicine:
        if not med:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Medicine with ID '{medicine_id}' was not found"
            )
        if pharmacy_id is not None and med.pharmacy_id != pharmacy_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: medicine belongs to a different pharmacy."
            )
        return med

    def _to_response(self, medicine: Medicine) -> MedicineResponse:
        total_stock = sum(b.quantity for b in medicine.batches if b.is_active) if medicine.batches else 0
        active_batches = sum(1 for b in medicine.batches if b.is_active and b.quantity > 0) if medicine.batches else 0
        cat_name = medicine.category.name if medicine.category else None

        return MedicineResponse(
            id=medicine.id,
            medicine_code=medicine.medicine_code,
            name=medicine.name,
            generic_name=medicine.generic_name,
            category_id=medicine.category_id,
            category_name=cat_name,
            manufacturer=medicine.manufacturer,
            strength=getattr(medicine, "strength", None),
            composition=getattr(medicine, "composition", None),
            dosage_form=getattr(medicine, "dosage_form", None),
            hsn_code=getattr(medicine, "hsn_code", None),
            gst_rate=getattr(medicine, "gst_rate", 12.0),
            mrp=getattr(medicine, "mrp", None),
            storage_instructions=getattr(medicine, "storage_instructions", None),
            unit_of_measurement=medicine.unit_of_measurement,
            reorder_level=medicine.reorder_level,
            prescription_required=medicine.prescription_required,
            is_active=medicine.is_active,
            created_at=medicine.created_at,
            updated_at=medicine.updated_at,
            total_stock=total_stock,
            active_batches_count=active_batches
        )

    def get_medicine(self, medicine_id: uuid.UUID, pharmacy_id: Optional[uuid.UUID] = None) -> MedicineResponse:
        med = self._assert_tenant(self.repo.get_by_id(medicine_id), pharmacy_id, medicine_id)
        return self._to_response(med)

    def list_medicines(
        self,
        skip: int = 0,
        limit: int = 100,
        search: Optional[str] = None,
        category_id: Optional[uuid.UUID] = None,
        is_active: Optional[bool] = None,
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> Tuple[List[MedicineResponse], int]:
        medicines, total = self.repo.list_all(
            skip=skip,
            limit=limit,
            search=search,
            category_id=category_id,
            is_active=is_active,
            pharmacy_id=pharmacy_id
        )
        return [self._to_response(m) for m in medicines], total

    def create_medicine(self, payload: MedicineCreate, pharmacy_id: Optional[uuid.UUID] = None) -> MedicineResponse:
        existing_code = self.repo.get_by_code(payload.medicine_code, pharmacy_id=pharmacy_id)
        if existing_code:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"A medicine with code '{payload.medicine_code}' already exists ({existing_code.name})"
            )

        category = self.category_repo.get_by_id(payload.category_id)
        if not category:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Parent category with ID '{payload.category_id}' does not exist"
            )
        if pharmacy_id is not None and category.pharmacy_id != pharmacy_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: cannot attach medicine to another pharmacy's category."
            )

        # Duplicate Brand + Strength check within the pharmacy
        from sqlalchemy import func as sa_func
        dup_q = self.repo.db.query(Medicine).filter(
            sa_func.lower(Medicine.name) == payload.name.strip().lower(),
        )
        if pharmacy_id is not None:
            dup_q = dup_q.filter(Medicine.pharmacy_id == pharmacy_id)
        target_strength = (payload.strength or "").strip().lower()
        for cand in dup_q.all():
            if ((getattr(cand, "strength", None) or "").strip().lower()) == target_strength and target_strength:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Duplicate formulation: '{payload.name.strip()} {payload.strength}' already exists ({cand.medicine_code})."
                )

        new_med = Medicine(
            pharmacy_id=pharmacy_id,
            medicine_code=payload.medicine_code.strip().upper(),
            name=payload.name.strip(),
            generic_name=payload.generic_name.strip() if payload.generic_name else None,
            category_id=payload.category_id,
            manufacturer=payload.manufacturer.strip() if payload.manufacturer else None,
            strength=payload.strength.strip() if payload.strength else None,
            composition=payload.composition.strip() if payload.composition else None,
            dosage_form=payload.dosage_form.strip() if payload.dosage_form else None,
            hsn_code=payload.hsn_code.strip() if payload.hsn_code else None,
            gst_rate=payload.gst_rate,
            mrp=payload.mrp,
            storage_instructions=payload.storage_instructions.strip() if payload.storage_instructions else None,
            unit_of_measurement=payload.unit_of_measurement.strip(),
            reorder_level=payload.reorder_level,
            prescription_required=payload.prescription_required,
            is_active=payload.is_active
        )
        saved = self.repo.create(new_med)
        reloaded = self.repo.get_by_id(saved.id)
        return self._to_response(reloaded or saved)

    def update_medicine(self, medicine_id: uuid.UUID, payload: MedicineUpdate, pharmacy_id: Optional[uuid.UUID] = None) -> MedicineResponse:
        med = self._assert_tenant(self.repo.get_by_id(medicine_id), pharmacy_id, medicine_id)

        if payload.medicine_code and payload.medicine_code.strip().lower() != med.medicine_code.lower():
            existing = self.repo.get_by_code(payload.medicine_code, pharmacy_id=med.pharmacy_id)
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Another medicine with code '{payload.medicine_code}' already exists"
                )

        if payload.category_id and payload.category_id != med.category_id:
            category = self.category_repo.get_by_id(payload.category_id)
            if not category:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Target category with ID '{payload.category_id}' does not exist"
                )
            if pharmacy_id is not None and category.pharmacy_id != pharmacy_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Target category belongs to a different pharmacy."
                )

        update_dict = payload.model_dump(exclude_unset=True)
        if "medicine_code" in update_dict and update_dict["medicine_code"]:
            update_dict["medicine_code"] = update_dict["medicine_code"].strip().upper()

        updated = self.repo.update(med, update_dict)
        return self._to_response(updated)

    def deactivate_medicine(self, medicine_id: uuid.UUID, pharmacy_id: Optional[uuid.UUID] = None) -> MedicineResponse:
        med = self._assert_tenant(self.repo.get_by_id(medicine_id), pharmacy_id, medicine_id)
        updated = self.repo.update(med, {"is_active": False})
        return self._to_response(updated)

    def delete_medicine(self, medicine_id: uuid.UUID, pharmacy_id: Optional[uuid.UUID] = None) -> dict:
        med = self._assert_tenant(self.repo.get_by_id(medicine_id), pharmacy_id, medicine_id)
        if med.batches and len(med.batches) > 0:
            self.repo.update(med, {"is_active": False})
            return {"message": "Product has inventory stock history; catalog status archived/deactivated.", "deleted": False}
        self.repo.delete(med)
        return {"message": "Product completely removed from pharmaceutical formulary.", "deleted": True}

    def bulk_import_medicines(
        self,
        payload: BulkMedicineImportRequest,
        pharmacy_id: Optional[uuid.UUID] = None,
    ) -> BulkMedicineImportResponse:
        created = updated = skipped = 0
        errors: List[str] = []
        for idx, row in enumerate(payload.rows, start=1):
            try:
                cat_name = row.category_name.strip() or "Tablets"
                cat = self.category_repo.get_by_name(cat_name, pharmacy_id=pharmacy_id)
                if not cat:
                    cat = self.category_repo.create(Category(name=cat_name, pharmacy_id=pharmacy_id))

                code = row.medicine_code.strip().upper()
                existing = self.repo.get_by_code(code, pharmacy_id=pharmacy_id)
                if existing:
                    self.repo.update(
                        existing,
                        {
                            "name": row.name.strip(),
                            "generic_name": row.generic_name.strip() if row.generic_name else existing.generic_name,
                            "category_id": cat.id,
                            "manufacturer": row.manufacturer.strip() if row.manufacturer else existing.manufacturer,
                            "unit_of_measurement": row.unit_of_measurement.strip() or existing.unit_of_measurement,
                            "reorder_level": row.reorder_level,
                            "prescription_required": row.prescription_required,
                        },
                    )
                    updated += 1
                else:
                    self.repo.create(
                        Medicine(
                            pharmacy_id=pharmacy_id,
                            medicine_code=code,
                            name=row.name.strip(),
                            generic_name=row.generic_name.strip() if row.generic_name else None,
                            category_id=cat.id,
                            manufacturer=row.manufacturer.strip() if row.manufacturer else None,
                            unit_of_measurement=row.unit_of_measurement.strip() or "Tablets",
                            reorder_level=row.reorder_level,
                            prescription_required=row.prescription_required,
                            is_active=True,
                        )
                    )
                    created += 1
            except Exception as exc:
                skipped += 1
                errors.append(f"Row {idx} ({row.medicine_code}): {exc}")
        return BulkMedicineImportResponse(created=created, updated=updated, skipped=skipped, errors=errors)

    def export_medicines_csv(self, pharmacy_id: Optional[uuid.UUID] = None) -> str:
        medicines, _ = self.list_medicines(limit=5000, pharmacy_id=pharmacy_id)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "medicine_code",
            "name",
            "generic_name",
            "category_name",
            "manufacturer",
            "unit_of_measurement",
            "reorder_level",
            "total_stock",
            "prescription_required",
            "is_active",
        ])
        for m in medicines:
            writer.writerow([
                m.medicine_code,
                m.name,
                m.generic_name or "",
                m.category_name or "",
                m.manufacturer or "",
                m.unit_of_measurement,
                m.reorder_level,
                m.total_stock,
                "true" if m.prescription_required else "false",
                "true" if m.is_active else "false",
            ])
        return buf.getvalue()

    def get_alternatives(self, medicine_id: uuid.UUID, pharmacy_id: Optional[uuid.UUID] = None) -> List[MedicineResponse]:
        """Finds active generic/composition alternatives within the same pharmacy."""
        base = self._assert_tenant(self.repo.get_by_id(medicine_id), pharmacy_id, medicine_id)
        salt_key = (base.generic_name or getattr(base, "composition", None) or "").strip()
        if not salt_key:
            return []
        from sqlalchemy import or_, func as sa_func
        q = self.repo.db.query(Medicine).filter(
            Medicine.id != base.id,
            Medicine.is_active.is_(True),
            or_(
                sa_func.lower(Medicine.generic_name) == salt_key.lower(),
                sa_func.lower(Medicine.composition) == salt_key.lower(),
            ),
        )
        eff_p = pharmacy_id or base.pharmacy_id
        if eff_p is not None:
            q = q.filter(Medicine.pharmacy_id == eff_p)
        return [self._to_response(m) for m in q.all()]
