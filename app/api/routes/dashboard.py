from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.permissions import require_permission, resolve_tenant_pharmacy_id
from app.models.user import User
from app.services.inventory_service import InventoryService
from app.api.schemas.dashboard import DashboardMetrics

router = APIRouter(prefix="/api/v1/dashboard", tags=["Dashboard"])


@router.get("/metrics", response_model=DashboardMetrics)
def get_dashboard_metrics(
    current_user: User = Depends(require_permission("dashboard:view")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    service = InventoryService(db)
    return service.get_dashboard_metrics(pharmacy_id=p_id)
