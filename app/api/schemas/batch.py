import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class BatchBase(BaseModel):
    medicine_id: uuid.UUID = Field(..., description="Referenced Medicine ID")
    supplier_id: Optional[uuid.UUID] = Field(None, description="Optional Supplier ID")
    batch_number: str = Field(..., min_length=2, max_length=50, description="Manufacturer batch / lot number")
    expiry_date: date = Field(..., description="Expiration date (YYYY-MM-DD)")
    cost_price: Decimal = Field(Decimal("0.00"), ge=0, description="Procurement cost price")
    selling_price: Decimal = Field(Decimal("0.00"), ge=0, description="Retail selling price")
    quantity: int = Field(..., ge=0, description="Available stock quantity")
    manufacturing_date: Optional[date] = Field(None, description="Optional manufacturing date")
    purchase_reference: Optional[str] = Field(None, max_length=80, description="Invoice or purchase order reference")
    stock_entry_date: Optional[date] = Field(None, description="Date stock was entered")
    notes: Optional[str] = Field(None, max_length=255, description="Optional notes")
    is_active: bool = Field(True, description="Active status")


class BatchCreate(BatchBase):
    owner_exception_approval: bool = Field(False, description="Pharmacy Owner approval for < min shelf-life intake")
    exception_reason: Optional[str] = Field(None, max_length=255, description="Mandatory justification when Owner approves short shelf-life GRN")


class BatchUpdate(BaseModel):
    supplier_id: Optional[uuid.UUID] = None
    expiry_date: Optional[date] = None
    cost_price: Optional[Decimal] = Field(None, ge=0)
    selling_price: Optional[Decimal] = Field(None, ge=0)
    quantity: Optional[int] = Field(None, ge=0)
    manufacturing_date: Optional[date] = None
    purchase_reference: Optional[str] = None
    stock_entry_date: Optional[date] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None


class AddStockRequest(BaseModel):
    medicine_id: uuid.UUID
    batch_id: Optional[uuid.UUID] = None
    batch_number: Optional[str] = Field(None, min_length=2, max_length=50)
    quantity_to_add: int = Field(..., gt=0, description="Positive quantity to add to stock")
    cost_price: Decimal = Field(Decimal("0.00"), ge=0)
    selling_price: Optional[Decimal] = Field(None, ge=0)
    expiry_date: Optional[date] = None
    manufacturing_date: Optional[date] = None
    supplier_id: Optional[uuid.UUID] = None
    supplier_name: Optional[str] = Field(None, max_length=150)
    purchase_reference: Optional[str] = Field(None, max_length=80)
    stock_entry_date: Optional[date] = None
    notes: Optional[str] = Field(None, max_length=255)
    owner_exception_approval: bool = Field(False, description="Pharmacy Owner approval for < min shelf-life intake")
    exception_reason: Optional[str] = Field(None, max_length=255, description="Mandatory justification for short shelf-life GRN")


class ReduceStockRequest(BaseModel):
    batch_id: uuid.UUID
    quantity_to_reduce: int = Field(..., gt=0, description="Positive quantity to deduct")
    reason: str = Field(..., min_length=3, max_length=255)


class BatchResponse(BatchBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
    medicine_name: Optional[str] = None
    generic_name: Optional[str] = None
    medicine_code: Optional[str] = None
    category_name: Optional[str] = None
    manufacturer: Optional[str] = None
    reorder_level: int = 10
    prescription_required: bool = False
    supplier_name: Optional[str] = None
    is_expired: bool = False
    days_until_expiry: int = 0
    stock_status: str = "Healthy"

    model_config = ConfigDict(from_attributes=True)
