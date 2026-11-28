from typing import Optional
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.permissions import require_roles, resolve_tenant_pharmacy_id
from app.models.user import User
from app.services.owner_service import OwnerService

router = APIRouter(prefix="/api/v1/owner", tags=["Pharmacy Owner Panel"])


class AddExpenseRequest(BaseModel):
    category: str
    amount: float
    description: str
    pharmacy_id: Optional[str] = None


class UpdateProfileRequest(BaseModel):
    name: str
    phone: str
    email: str
    address: str
    pharmacy_id: Optional[str] = None


@router.get("/dashboard")
def get_dashboard(
    pharmacy_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "owner")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user, pharmacy_id)
    svc = OwnerService(db)
    return svc.get_business_dashboard(str(p_id) if p_id else None)


@router.get("/employee-activity")
def get_employee_activity(
    pharmacy_id: Optional[str] = None,
    limit: int = 50,
    current_user: User = Depends(require_roles("super_admin", "owner")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user, pharmacy_id)
    svc = OwnerService(db)
    return svc.get_employee_activity(p_id, limit=limit)


@router.get("/expenses")
def list_expenses(
    pharmacy_id: Optional[str] = None,
    category: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "owner")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user, pharmacy_id)
    svc = OwnerService(db)
    return svc.list_expenses(str(p_id) if p_id else None, category)


@router.post("/expenses", status_code=status.HTTP_201_CREATED)
def add_expense(
    req: AddExpenseRequest,
    current_user: User = Depends(require_roles("super_admin", "owner")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user, req.pharmacy_id)
    svc = OwnerService(db)
    try:
        return svc.add_expense(
            pharmacy_id=str(p_id) if p_id else None,
            category=req.category,
            amount=req.amount,
            description=req.description,
            recorded_by=current_user.username
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/expenses/{expense_id}")
def delete_expense(
    expense_id: str,
    current_user: User = Depends(require_roles("super_admin", "owner")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = OwnerService(db)
    try:
        if not svc.delete_expense(expense_id, actor_username=current_user.username, pharmacy_id=p_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found.")
        return {"success": True}
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))


@router.get("/profit-loss")
def get_profit_and_loss(
    pharmacy_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "owner")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user, pharmacy_id)
    svc = OwnerService(db)
    return svc.get_profit_and_loss(str(p_id) if p_id else None)


@router.get("/profile")
def get_profile(
    pharmacy_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "owner")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user, pharmacy_id)
    svc = OwnerService(db)
    try:
        return svc.get_pharmacy_profile(str(p_id) if p_id else None)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.put("/profile")
def update_profile(
    req: UpdateProfileRequest,
    current_user: User = Depends(require_roles("super_admin", "owner")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user, req.pharmacy_id)
    svc = OwnerService(db)
    try:
        return svc.update_pharmacy_profile(
            pharmacy_id=str(p_id) if p_id else None,
            name=req.name,
            phone=req.phone,
            email=req.email,
            address=req.address,
            actor_username=current_user.username
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
