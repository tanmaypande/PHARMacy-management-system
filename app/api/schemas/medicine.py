import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional, List
from pydantic import BaseModel, ConfigDict, Field


class MedicineBase(BaseModel):
    medicine_code: str = Field(..., min_length=2, max_length=50, description="Unique SKU or Barcode")
    name: str = Field(..., min_length=2, max_length=150, description="Trade / Brand name")
    generic_name: Optional[str] = Field(None, max_length=150, description="Active chemical / generic compound")
    category_id: uuid.UUID = Field(..., description="ID of the parent Category")
    manufacturer: Optional[str] = Field(None, max_length=150, description="Manufacturer company")
    strength: Optional[str] = Field(None, max_length=80, description="Dosage strength (e.g. 500mg)")
    composition: Optional[str] = Field(None, max_length=255, description="Active salt composition formula")
    dosage_form: Optional[str] = Field(None, max_length=60, description="Tablet, Capsule, Syrup, Injection, Cream")
    hsn_code: Optional[str] = Field(None, max_length=30, description="HSN Tax Classification Code")
    gst_rate: Decimal = Field(Decimal("12.00"), ge=0, le=100, description="Standard GST % rate")
    mrp: Optional[Decimal] = Field(None, ge=0, description="Maximum Retail Price ceiling per unit")
    storage_instructions: Optional[str] = Field(None, max_length=255, description="Storage guidelines")
    unit_of_measurement: str = Field("Tablets", max_length=30, description="Dispensing unit (e.g. Tablets, Syrup, Strip)")
    reorder_level: int = Field(10, ge=0, description="Low stock alert threshold")
    prescription_required: bool = Field(False, description="Whether doctor prescription is legally required")
    is_active: bool = Field(True, description="Active status")


class MedicineCreate(MedicineBase):
    pass


class MedicineUpdate(BaseModel):
    medicine_code: Optional[str] = Field(None, min_length=2, max_length=50)
    name: Optional[str] = Field(None, min_length=2, max_length=150)
    generic_name: Optional[str] = Field(None, max_length=150)
    category_id: Optional[uuid.UUID] = None
    manufacturer: Optional[str] = Field(None, max_length=150)
    strength: Optional[str] = Field(None, max_length=80)
    composition: Optional[str] = Field(None, max_length=255)
    dosage_form: Optional[str] = Field(None, max_length=60)
    hsn_code: Optional[str] = Field(None, max_length=30)
    gst_rate: Optional[Decimal] = Field(None, ge=0, le=100)
    mrp: Optional[Decimal] = Field(None, ge=0)
    storage_instructions: Optional[str] = Field(None, max_length=255)
    unit_of_measurement: Optional[str] = Field(None, max_length=30)
    reorder_level: Optional[int] = Field(None, ge=0)
    prescription_required: Optional[bool] = None
    is_active: Optional[bool] = None


class MedicineResponse(MedicineBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
    category_name: Optional[str] = None
    total_stock: int = 0
    active_batches_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class BulkMedicineRow(BaseModel):
    medicine_code: str = Field(..., min_length=2, max_length=50)
    name: str = Field(..., min_length=2, max_length=150)
    generic_name: Optional[str] = None
    category_name: str = Field("Tablets", min_length=1, max_length=100)
    manufacturer: Optional[str] = None
    unit_of_measurement: str = Field("Tablets", max_length=30)
    reorder_level: int = Field(10, ge=0)
    prescription_required: bool = False


class BulkMedicineImportRequest(BaseModel):
    rows: List[BulkMedicineRow]


class BulkMedicineImportResponse(BaseModel):
    created: int
    updated: int
    skipped: int
    errors: List[str] = Field(default_factory=list)
