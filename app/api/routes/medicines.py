import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.permissions import require_permission, resolve_tenant_pharmacy_id
from app.models.user import User
from app.services.medicine_service import MedicineService
from app.services.procurement_service import scan_barcode_lookup
from app.api.schemas.medicine import (
    MedicineCreate,
    MedicineUpdate,
    MedicineResponse,
    BulkMedicineImportRequest,
    BulkMedicineImportResponse,
)

router = APIRouter(prefix="/api/v1/medicines", tags=["Medicines"])


@router.post("", response_model=MedicineResponse, status_code=status.HTTP_201_CREATED)
def create_medicine(
    payload: MedicineCreate,
    current_user: User = Depends(require_permission("medicines:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    service = MedicineService(db)
    return service.create_medicine(payload, pharmacy_id=p_id)


@router.get("", response_model=List[MedicineResponse])
def list_medicines(
    skip: int = Query(0, ge=0),
    limit: int = Query(500, ge=1, le=5000),
    search: Optional[str] = Query(None, description="Search by name, code, or generic name"),
    category_id: Optional[uuid.UUID] = Query(None, description="Filter by Category"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    pharmacy_id: Optional[str] = Query(None, description="Optional pharmacy filter (super_admin only)"),
    current_user: User = Depends(require_permission("medicines:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user, pharmacy_id)
    service = MedicineService(db)
    medicines, _ = service.list_medicines(
        skip=skip,
        limit=limit,
        search=search,
        category_id=category_id,
        is_active=is_active,
        pharmacy_id=p_id
    )
    return medicines


@router.get("/export-csv", response_class=PlainTextResponse)
def export_medicines_csv(
    current_user: User = Depends(require_permission("medicines:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    service = MedicineService(db)
    csv_text = service.export_medicines_csv(pharmacy_id=p_id)
    return PlainTextResponse(content=csv_text, media_type="text/csv")


@router.post("/bulk-import", response_model=BulkMedicineImportResponse, status_code=status.HTTP_200_OK)
def bulk_import_medicines(
    payload: BulkMedicineImportRequest,
    current_user: User = Depends(require_permission("medicines:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    service = MedicineService(db)
    return service.bulk_import_medicines(payload, pharmacy_id=p_id)


class BarcodeScanRequest(BaseModel):
    barcode: str


@router.post("/scan-barcode")
def scan_barcode(
    req: BarcodeScanRequest,
    current_user: User = Depends(require_permission("medicines:read")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    try:
        return scan_barcode_lookup(db, req.barcode, pharmacy_id=p_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/{medicine_id}", response_model=MedicineResponse)
def get_medicine(
    medicine_id: uuid.UUID,
    current_user: User = Depends(require_permission("medicines:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    service = MedicineService(db)
    return service.get_medicine(medicine_id, pharmacy_id=p_id)


@router.get("/{medicine_id}/alternatives", response_model=List[MedicineResponse])
def get_medicine_alternatives(
    medicine_id: uuid.UUID,
    current_user: User = Depends(require_permission("medicines:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    service = MedicineService(db)
    return service.get_alternatives(medicine_id, pharmacy_id=p_id)


@router.put("/{medicine_id}", response_model=MedicineResponse)
def update_medicine(
    medicine_id: uuid.UUID,
    payload: MedicineUpdate,
    current_user: User = Depends(require_permission("medicines:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    service = MedicineService(db)
    return service.update_medicine(medicine_id, payload, pharmacy_id=p_id)


@router.delete("/{medicine_id}", response_model=MedicineResponse)
def deactivate_medicine(
    medicine_id: uuid.UUID,
    current_user: User = Depends(require_permission("medicines:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    service = MedicineService(db)
    return service.deactivate_medicine(medicine_id, pharmacy_id=p_id)


@router.delete("/{medicine_id}/hard", status_code=status.HTTP_200_OK)
def hard_delete_medicine(
    medicine_id: uuid.UUID,
    current_user: User = Depends(require_permission("medicines:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    service = MedicineService(db)
    return service.delete_medicine(medicine_id, pharmacy_id=p_id)
