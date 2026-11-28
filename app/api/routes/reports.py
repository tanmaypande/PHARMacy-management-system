from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import Dict
from app.core.database import get_db
from app.core.permissions import require_permission, require_roles, resolve_tenant_pharmacy_id
from app.models.user import User
from app.services.report_service import ReportService
from app.utils.backup import backup_database
from app.repositories.store_setting_repository import StoreSettingRepository
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1/reports", tags=["Reports & Analytics"])


@router.get("/sales-summary")
def get_sales_summary(
    days: int = 30,
    current_user: User = Depends(require_permission("reports:pharmacy_sales")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = ReportService(db)
    return svc.get_sales_summary(days=days, pharmacy_id=p_id)


@router.get("/inventory-valuation")
def get_inventory_valuation(
    current_user: User = Depends(require_permission("reports:inventory_valuation")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = ReportService(db)
    return svc.get_inventory_valuation(pharmacy_id=p_id)


@router.post("/export-sales-csv")
def export_sales_csv(
    days: int = 30,
    current_user: User = Depends(require_permission("reports:pharmacy_sales")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = ReportService(db)
    suffix = str(p_id)[:8] if p_id else "all"
    path = f"exports/sales_report_{suffix}_{days}days.csv"
    exported_file = svc.export_sales_csv(path, days=days, pharmacy_id=p_id)
    return {"status": "success", "file_path": exported_file}


@router.post("/backup")
def create_backup(
    current_user: User = Depends(require_roles("super_admin", "owner"))
):
    res = backup_database()
    return res


@router.get("/settings")
def get_store_settings(
    current_user: User = Depends(require_roles("super_admin", "owner")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    repo = StoreSettingRepository(db)
    return repo.get_all(pharmacy_id=p_id)


class SettingUpdate(BaseModel):
    settings: Dict[str, str]


@router.post("/settings")
def update_store_settings(
    req: SettingUpdate,
    current_user: User = Depends(require_roles("super_admin", "owner")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    repo = StoreSettingRepository(db)
    for k, v in req.settings.items():
        repo.set_value(k, str(v), pharmacy_id=p_id)
    return {"status": "success", "settings": repo.get_all(pharmacy_id=p_id)}
