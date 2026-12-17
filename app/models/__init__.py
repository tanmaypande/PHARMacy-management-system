"""
SQLAlchemy Domain Models for Pharmacy Management System.
Exposes all database entity models so they attach to Base.metadata for migrations and table creation.
"""
from app.models.medicine import Category, Medicine
from app.models.supplier import Supplier
from app.models.batch import MedicineBatch
from app.models.customer import Customer
from app.models.sale import Sale, SaleItem, SalesReturn, SalesReturnItem
from app.models.clinical import DrugInteraction, ClinicalSafetyLog
from app.models.delivery import Delivery, DeliveryEvent
from app.models.procurement import CycleCount, CycleCountItem, PurchaseReturn, PurchaseReturnItem, SupplierDebitNote
from app.models.finance import CustomerCreditPayment, ShiftClosing
from app.models.feedback import CustomerFeedback
from app.models.user import User, AuditLog, UserSession
from app.models.purchase import Purchase, PurchaseItem
from app.models.prescription import Prescription
from app.models.store_setting import StoreSetting, PharmacySetting
from app.models.tqm import TQMRecord
from app.models.policy import Policy, PolicyVersionHistory
from app.models.pharmacy import (
    Pharmacy,
    Subscription,
    PlatformFeeTransaction,
    Expense,
    StockMovement,
    SupportTicket,
    SupportTicketMessage,
    Notification
)
from app.models.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.models.role import Role, Permission, RolePermission

__all__ = [
    "Category",
    "Medicine",
    "Supplier",
    "MedicineBatch",
    "Customer",
    "Sale",
    "SaleItem",
    "SalesReturn",
    "SalesReturnItem",
    "DrugInteraction",
    "ClinicalSafetyLog",
    "Delivery",
    "DeliveryEvent",
    "CycleCount",
    "CycleCountItem",
    "PurchaseReturn",
    "PurchaseReturnItem",
    "SupplierDebitNote",
    "CustomerCreditPayment",
    "ShiftClosing",
    "CustomerFeedback",
    "User",
    "AuditLog",
    "UserSession",
    "Purchase",
    "PurchaseItem",
    "Prescription",
    "StoreSetting",
    "PharmacySetting",
    "TQMRecord",
    "Policy",
    "PolicyVersionHistory",
    "Pharmacy",
    "Subscription",
    "PlatformFeeTransaction",
    "Expense",
    "StockMovement",
    "SupportTicket",
    "SupportTicketMessage",
    "Notification",
    "PurchaseOrder",
    "PurchaseOrderItem",
    "Role",
    "Permission",
    "RolePermission",
]
