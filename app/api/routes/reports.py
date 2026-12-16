from datetime import date as date_type
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from typing import Dict, Optional
from app.core.database import get_db
from app.core.permissions import require_permission, require_roles, resolve_tenant_pharmacy_id, normalize_role
from app.core.validators import validate_indian_mobile
from app.models.user import User
from app.services.report_service import ReportService
from app.utils.backup import backup_database, list_backups, verify_or_restore_backup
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
    try:
        return backup_database()
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Backup failed: {e}")


@router.get("/backups")
def get_backups(
    current_user: User = Depends(require_roles("super_admin", "owner"))
):
    return list_backups()


class RestoreBackupRequest(BaseModel):
    filename: str
    apply_restore: bool = False


@router.post("/restore")
def restore_or_verify_backup(
    req: RestoreBackupRequest,
    current_user: User = Depends(require_roles("super_admin", "owner"))
):
    try:
        return verify_or_restore_backup(req.filename, apply_restore=req.apply_restore)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Restore failed: {e}")


@router.get("/cash-closing")
def get_cash_closing(
    target_date: Optional[str] = Query(None, description="YYYY-MM-DD (defaults to today)"),
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "cashier")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    c_id = current_user.id if normalize_role(current_user.role) == "cashier" else None
    parsed_date = date_type.fromisoformat(target_date) if target_date else None
    svc = ReportService(db)
    return svc.get_cash_closing_summary(target_date=parsed_date, pharmacy_id=p_id, cashier_id=c_id)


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
    if "store_phone" in req.settings and req.settings["store_phone"] != "":
        try:
            validate_indian_mobile(req.settings["store_phone"], required=False, field_label="Store contact phone")
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    for k, v in req.settings.items():
        if k == "supervisor_pin":
            clean_pin = str(v).strip()
            if clean_pin:
                if len(clean_pin) < 4:
                    raise HTTPException(status_code=400, detail="Supervisor PIN must be at least 4 characters.")
                from app.core.security import hash_password
                repo.set_value("supervisor_pin_hash", hash_password(clean_pin), pharmacy_id=p_id)
            continue
        if k == "min_shelf_life_days":
            try:
                days = int(str(v).strip())
                if days < 1 or days > 730:
                    raise ValueError
            except ValueError:
                raise HTTPException(status_code=400, detail="Minimum shelf-life days must be an integer between 1 and 730.")
        repo.set_value(k, str(v), pharmacy_id=p_id)
    return {"status": "success", "settings": {k: val for k, val in repo.get_all(pharmacy_id=p_id).items() if k != "supervisor_pin_hash"}}


class ZReportCloseRequest(BaseModel):
    target_date: Optional[str] = None
    opening_cash: float = 0.0
    actual_counted_cash: float = 0.0
    cash_expenses: Optional[float] = None
    notes: Optional[str] = None
    scope_to_cashier: bool = True


@router.get("/z-reports/preview")
def preview_z_report(
    target_date: Optional[str] = Query(None),
    opening_cash: float = Query(0.0, ge=0),
    cash_expenses: Optional[float] = Query(None, ge=0),
    scope_to_cashier: bool = Query(True),
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "cashier")),
    db: Session = Depends(get_db),
):
    from app.services.finance_service import ShiftClosingService
    p_id = resolve_tenant_pharmacy_id(current_user)
    is_cashier = normalize_role(current_user.role) == "cashier"
    c_id = current_user.id if (is_cashier or scope_to_cashier) else None
    parsed_date = date_type.fromisoformat(target_date) if target_date else None
    return ShiftClosingService(db).compute_shift_totals(
        target_date=parsed_date,
        opening_cash=opening_cash,
        cash_expenses_override=cash_expenses,
        pharmacy_id=p_id,
        cashier_id=c_id,
    )


@router.get("/z-reports")
def list_z_reports(
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "cashier")),
    db: Session = Depends(get_db),
):
    from app.services.finance_service import ShiftClosingService
    p_id = resolve_tenant_pharmacy_id(current_user)
    c_id = current_user.id if normalize_role(current_user.role) == "cashier" else None
    return ShiftClosingService(db).list_z_reports(pharmacy_id=p_id, cashier_id=c_id)


@router.post("/z-reports/close", status_code=status.HTTP_201_CREATED)
def close_shift_z_report(
    req: ZReportCloseRequest,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "cashier")),
    db: Session = Depends(get_db),
):
    from app.services.finance_service import ShiftClosingService
    p_id = resolve_tenant_pharmacy_id(current_user)
    if not p_id:
        raise HTTPException(status_code=400, detail="Pharmacy scope is required.")
    parsed_date = date_type.fromisoformat(req.target_date) if req.target_date else None
    is_cashier = normalize_role(current_user.role) == "cashier"
    try:
        return ShiftClosingService(db).close_shift_z_report(
            pharmacy_id=p_id,
            cashier_id=current_user.id,
            cashier_username=current_user.username,
            target_date=parsed_date,
            opening_cash=req.opening_cash,
            actual_counted_cash=req.actual_counted_cash,
            cash_expenses=req.cash_expenses,
            notes=req.notes,
            scope_to_cashier=(True if is_cashier else req.scope_to_cashier),
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/z-reports/{report_id}/verify")
def verify_z_report(
    report_id: str,
    current_user: User = Depends(require_roles("super_admin", "owner")),
    db: Session = Depends(get_db),
):
    from app.services.finance_service import ShiftClosingService
    p_id = resolve_tenant_pharmacy_id(current_user)
    try:
        return ShiftClosingService(db).verify_z_report(
            report_id, pharmacy_id=p_id, actor_username=current_user.username
        )
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
