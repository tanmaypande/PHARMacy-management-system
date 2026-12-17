"""
Database migration & Multi-Stakeholder Seeder for PostgreSQL.
Ensures tenant isolation columns, composite unique constraints, indexes,
and multi-pharmacy accounts exist without destroying existing data.
"""
import os
import uuid
from datetime import datetime, timezone, timedelta, date
from decimal import Decimal
from typing import Optional
from sqlalchemy import text
from app.core.database import engine, SessionLocal, Base
from app.models.pharmacy import Pharmacy, Subscription, PlatformFeeTransaction, Expense, SupportTicket, SupportTicketMessage
from app.models.role import Role, Permission, RolePermission
from app.models.user import User, AuditLog, UserSession
from app.models.supplier import Supplier
from app.models.customer import Customer
from app.models.medicine import Medicine, Category
from app.models.batch import MedicineBatch
from app.models.sale import Sale, SaleItem, SalesReturn, SalesReturnItem
from app.models.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.models.clinical import DrugInteraction, ClinicalSafetyLog
from app.models.delivery import Delivery, DeliveryEvent
from app.models.store_setting import PharmacySetting
from app.core.security import hash_password


def run_migrations():
    """Safely add tenant isolation columns, indexes, and composite constraints."""
    Base.metadata.create_all(bind=engine)
    migration_statements = [
        # Users table extensions
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS pharmacy_id UUID REFERENCES pharmacies(id) ON DELETE SET NULL;",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS supplier_id UUID REFERENCES suppliers(id) ON DELETE SET NULL;",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS customer_id UUID REFERENCES customers(id) ON DELETE SET NULL;",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS email VARCHAR(100);",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS phone VARCHAR(25);",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS address TEXT;",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS must_change_password BOOLEAN NOT NULL DEFAULT FALSE;",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS password_reset_at TIMESTAMPTZ;",
        "ALTER TABLE users ALTER COLUMN role TYPE VARCHAR(30);",

        # Audit logs extensions
        "ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS pharmacy_id UUID REFERENCES pharmacies(id) ON DELETE SET NULL;",

        # Domain tables tenant isolation
        "ALTER TABLE categories ADD COLUMN IF NOT EXISTS pharmacy_id UUID REFERENCES pharmacies(id) ON DELETE CASCADE;",
        "ALTER TABLE medicines ADD COLUMN IF NOT EXISTS pharmacy_id UUID REFERENCES pharmacies(id) ON DELETE CASCADE;",
        "ALTER TABLE medicines ADD COLUMN IF NOT EXISTS strength VARCHAR(80);",
        "ALTER TABLE medicines ADD COLUMN IF NOT EXISTS composition VARCHAR(255);",
        "ALTER TABLE medicines ADD COLUMN IF NOT EXISTS dosage_form VARCHAR(60);",
        "ALTER TABLE medicines ADD COLUMN IF NOT EXISTS hsn_code VARCHAR(30);",
        "ALTER TABLE medicines ADD COLUMN IF NOT EXISTS gst_rate NUMERIC(5, 2) NOT NULL DEFAULT 12.00;",
        "ALTER TABLE medicines ADD COLUMN IF NOT EXISTS mrp NUMERIC(10, 2);",
        "ALTER TABLE medicines ADD COLUMN IF NOT EXISTS storage_instructions VARCHAR(255);",
        "ALTER TABLE medicine_batches ADD COLUMN IF NOT EXISTS pharmacy_id UUID REFERENCES pharmacies(id) ON DELETE CASCADE;",
        "ALTER TABLE medicine_batches ADD COLUMN IF NOT EXISTS manufacturing_date DATE;",
        "ALTER TABLE medicine_batches ADD COLUMN IF NOT EXISTS purchase_reference VARCHAR(80);",
        "ALTER TABLE medicine_batches ADD COLUMN IF NOT EXISTS stock_entry_date DATE;",
        "ALTER TABLE medicine_batches ADD COLUMN IF NOT EXISTS notes VARCHAR(255);",
        "ALTER TABLE stock_movements ADD COLUMN IF NOT EXISTS previous_quantity INTEGER NOT NULL DEFAULT 0;",
        "ALTER TABLE stock_movements ADD COLUMN IF NOT EXISTS batch_number VARCHAR(50);",
        "ALTER TABLE stock_movements ADD COLUMN IF NOT EXISTS supplier_name VARCHAR(150);",
        "ALTER TABLE stock_movements ADD COLUMN IF NOT EXISTS reference_number VARCHAR(80);",
        "ALTER TABLE suppliers ADD COLUMN IF NOT EXISTS pharmacy_id UUID REFERENCES pharmacies(id) ON DELETE CASCADE;",
        "ALTER TABLE suppliers ADD COLUMN IF NOT EXISTS gstin VARCHAR(30);",
        "ALTER TABLE suppliers ADD COLUMN IF NOT EXISTS drug_license_number VARCHAR(60);",
        "ALTER TABLE customers ADD COLUMN IF NOT EXISTS pharmacy_id UUID REFERENCES pharmacies(id) ON DELETE CASCADE;",
        "ALTER TABLE customers ADD COLUMN IF NOT EXISTS loyalty_points INTEGER NOT NULL DEFAULT 0;",
        "ALTER TABLE customers ADD COLUMN IF NOT EXISTS patient_code VARCHAR(40);",
        "ALTER TABLE customers ADD COLUMN IF NOT EXISTS date_of_birth DATE;",
        "ALTER TABLE customers ADD COLUMN IF NOT EXISTS age INTEGER;",
        "ALTER TABLE customers ADD COLUMN IF NOT EXISTS gender VARCHAR(30);",
        "ALTER TABLE customers ADD COLUMN IF NOT EXISTS emergency_contact VARCHAR(100);",
        "ALTER TABLE customers ADD COLUMN IF NOT EXISTS medical_history TEXT;",
        "ALTER TABLE customers ADD COLUMN IF NOT EXISTS allergies TEXT;",
        "ALTER TABLE customers ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;",
        "ALTER TABLE purchases ADD COLUMN IF NOT EXISTS pharmacy_id UUID REFERENCES pharmacies(id) ON DELETE CASCADE;",
        "ALTER TABLE purchases ADD COLUMN IF NOT EXISTS payment_status VARCHAR(20) NOT NULL DEFAULT 'Paid';",
        "ALTER TABLE purchases ADD COLUMN IF NOT EXISTS amount_paid NUMERIC(12, 2) NOT NULL DEFAULT 0.00;",
        "ALTER TABLE purchases ADD COLUMN IF NOT EXISTS payment_reference VARCHAR(80);",
        "ALTER TABLE purchase_orders ADD COLUMN IF NOT EXISTS payment_status VARCHAR(20) NOT NULL DEFAULT 'Unpaid';",
        "ALTER TABLE purchase_orders ADD COLUMN IF NOT EXISTS amount_paid NUMERIC(12, 2) NOT NULL DEFAULT 0.00;",
        "ALTER TABLE purchase_orders ADD COLUMN IF NOT EXISTS actual_received_date TIMESTAMPTZ;",
        "ALTER TABLE sales ADD COLUMN IF NOT EXISTS pharmacy_id UUID REFERENCES pharmacies(id) ON DELETE CASCADE;",
        "ALTER TABLE sales ADD COLUMN IF NOT EXISTS cashier_id UUID REFERENCES users(id) ON DELETE SET NULL;",
        "ALTER TABLE sales ADD COLUMN IF NOT EXISTS amount_paid NUMERIC(10, 2) NOT NULL DEFAULT 0.00;",
        "ALTER TABLE sales ADD COLUMN IF NOT EXISTS balance_due NUMERIC(10, 2) NOT NULL DEFAULT 0.00;",
        "ALTER TABLE sales ADD COLUMN IF NOT EXISTS change_returned NUMERIC(10, 2) NOT NULL DEFAULT 0.00;",
        "ALTER TABLE sales ADD COLUMN IF NOT EXISTS idempotency_key VARCHAR(64);",
        "ALTER TABLE sales ADD COLUMN IF NOT EXISTS payment_reference VARCHAR(80);",
        "ALTER TABLE sales ADD COLUMN IF NOT EXISTS payment_verified BOOLEAN NOT NULL DEFAULT TRUE;",
        "ALTER TABLE sales ADD COLUMN IF NOT EXISTS payment_verified_by VARCHAR(60);",
        "ALTER TABLE sales ADD COLUMN IF NOT EXISTS payment_verified_at TIMESTAMPTZ;",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_sale_pharmacy_idempotency ON sales(pharmacy_id, idempotency_key) WHERE idempotency_key IS NOT NULL;",
        "ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS pharmacy_id UUID REFERENCES pharmacies(id) ON DELETE CASCADE;",
        "ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS prescription_number VARCHAR(50);",
        "ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS status VARCHAR(30) DEFAULT 'Pending';",
        "ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS verified_by VARCHAR(50);",
        "ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS dispensing_notes TEXT;",
        "ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS verified_at TIMESTAMPTZ;",
        "ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS medicine_name VARCHAR(150);",
        "ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS strength VARCHAR(80);",
        "ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS dosage_instructions VARCHAR(200);",
        "ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS frequency VARCHAR(80);",
        "ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS duration VARCHAR(80);",
        "ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS quantity_prescribed INTEGER;",
        "ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS refills_allowed INTEGER NOT NULL DEFAULT 0;",
        "ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS expiry_date DATE;",
        "ALTER TABLE tqm_records ADD COLUMN IF NOT EXISTS pharmacy_id UUID REFERENCES pharmacies(id) ON DELETE CASCADE;",
        "ALTER TABLE tqm_records ADD COLUMN IF NOT EXISTS process_stage VARCHAR(80);",
        "ALTER TABLE tqm_records ADD COLUMN IF NOT EXISTS root_cause TEXT;",
        "ALTER TABLE tqm_records ADD COLUMN IF NOT EXISTS five_whys_json TEXT;",
        "ALTER TABLE tqm_records ADD COLUMN IF NOT EXISTS defect_group VARCHAR(80);",
        "ALTER TABLE tqm_records ADD COLUMN IF NOT EXISTS failure_mode VARCHAR(200);",
        "ALTER TABLE tqm_records ADD COLUMN IF NOT EXISTS fmea_severity INTEGER;",
        "ALTER TABLE tqm_records ADD COLUMN IF NOT EXISTS fmea_occurrence INTEGER;",
        "ALTER TABLE tqm_records ADD COLUMN IF NOT EXISTS fmea_detection INTEGER;",
        "ALTER TABLE tqm_records ADD COLUMN IF NOT EXISTS fmea_rpn INTEGER;",
        "ALTER TABLE tqm_records ADD COLUMN IF NOT EXISTS residual_severity INTEGER;",
        "ALTER TABLE tqm_records ADD COLUMN IF NOT EXISTS residual_occurrence INTEGER;",
        "ALTER TABLE tqm_records ADD COLUMN IF NOT EXISTS residual_detection INTEGER;",
        "ALTER TABLE tqm_records ADD COLUMN IF NOT EXISTS residual_rpn INTEGER;",
        "ALTER TABLE tqm_records ADD COLUMN IF NOT EXISTS capa_verification_notes TEXT;",
        "ALTER TABLE policies ADD COLUMN IF NOT EXISTS pharmacy_id UUID REFERENCES pharmacies(id) ON DELETE CASCADE;",

        # Drop legacy global unique indexes & replace with per-pharmacy composite unique constraints
        "DROP INDEX IF EXISTS ix_categories_name;",
        "CREATE INDEX IF NOT EXISTS ix_categories_name ON categories(name);",
        "ALTER TABLE categories ADD CONSTRAINT uq_category_pharmacy_name UNIQUE (pharmacy_id, name);",

        "DROP INDEX IF EXISTS ix_medicines_medicine_code;",
        "CREATE INDEX IF NOT EXISTS ix_medicines_medicine_code ON medicines(medicine_code);",
        "ALTER TABLE medicines ADD CONSTRAINT uq_medicine_pharmacy_code UNIQUE (pharmacy_id, medicine_code);",

        "DROP INDEX IF EXISTS ix_suppliers_name;",
        "CREATE INDEX IF NOT EXISTS ix_suppliers_name ON suppliers(name);",
        "ALTER TABLE suppliers ADD CONSTRAINT uq_supplier_pharmacy_name UNIQUE (pharmacy_id, name);",

        "DROP INDEX IF EXISTS ix_purchases_invoice_number;",
        "CREATE INDEX IF NOT EXISTS ix_purchases_invoice_number ON purchases(invoice_number);",
        "ALTER TABLE purchases ADD CONSTRAINT uq_purchase_pharmacy_invoice UNIQUE (pharmacy_id, invoice_number);",

        "DROP INDEX IF EXISTS ix_sales_invoice_number;",
        "CREATE INDEX IF NOT EXISTS ix_sales_invoice_number ON sales(invoice_number);",
        "ALTER TABLE sales ADD CONSTRAINT uq_sale_pharmacy_invoice UNIQUE (pharmacy_id, invoice_number);",

        # Performance indexes for tenant filtering
        "CREATE INDEX IF NOT EXISTS ix_categories_pharmacy_id ON categories(pharmacy_id);",
        "CREATE INDEX IF NOT EXISTS ix_medicines_pharmacy_id ON medicines(pharmacy_id);",
        "CREATE INDEX IF NOT EXISTS ix_medicine_batches_pharmacy_id ON medicine_batches(pharmacy_id);",
        "CREATE INDEX IF NOT EXISTS ix_suppliers_pharmacy_id ON suppliers(pharmacy_id);",
        "CREATE INDEX IF NOT EXISTS ix_customers_pharmacy_id ON customers(pharmacy_id);",
        "CREATE INDEX IF NOT EXISTS ix_purchases_pharmacy_id ON purchases(pharmacy_id);",
        "CREATE INDEX IF NOT EXISTS ix_sales_pharmacy_id ON sales(pharmacy_id);",
        "CREATE INDEX IF NOT EXISTS ix_sales_cashier_id ON sales(cashier_id);",
        "CREATE INDEX IF NOT EXISTS ix_prescriptions_pharmacy_id ON prescriptions(pharmacy_id);",
        "CREATE INDEX IF NOT EXISTS ix_tqm_records_pharmacy_id ON tqm_records(pharmacy_id);",
        "CREATE INDEX IF NOT EXISTS ix_policies_pharmacy_id ON policies(pharmacy_id);",
        "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS user_id UUID REFERENCES users(id) ON DELETE CASCADE;",
        "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS category VARCHAR(40) NOT NULL DEFAULT 'system';",
        "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS severity VARCHAR(20) NOT NULL DEFAULT 'info';",
        "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS entity_type VARCHAR(40);",
        "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS entity_id VARCHAR(64);",
        "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS read_at TIMESTAMPTZ;",
        "CREATE INDEX IF NOT EXISTS ix_notifications_user_id ON notifications(user_id);",
        "CREATE INDEX IF NOT EXISTS ix_notifications_category ON notifications(category);",
        # Patient <-> Pharmacy support conversation extensions
        "ALTER TABLE support_tickets ADD COLUMN IF NOT EXISTS customer_id UUID REFERENCES customers(id) ON DELETE SET NULL;",
        "ALTER TABLE support_tickets ADD COLUMN IF NOT EXISTS replied_by VARCHAR(80);",
        "ALTER TABLE support_tickets ADD COLUMN IF NOT EXISTS replied_at TIMESTAMPTZ;",
        "ALTER TABLE support_tickets ADD COLUMN IF NOT EXISTS is_read_by_pharmacy BOOLEAN NOT NULL DEFAULT FALSE;",
        "ALTER TABLE support_tickets ADD COLUMN IF NOT EXISTS is_read_by_customer BOOLEAN NOT NULL DEFAULT TRUE;",
        "ALTER TABLE support_tickets ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW();",
        "CREATE INDEX IF NOT EXISTS ix_support_tickets_customer_id ON support_tickets(customer_id);",
        # Secure Delivery OTP patient-portal encryption & rate-limit tracking
        "ALTER TABLE deliveries ADD COLUMN IF NOT EXISTS otp_encrypted TEXT;",
        "ALTER TABLE deliveries ADD COLUMN IF NOT EXISTS otp_last_sent_at TIMESTAMPTZ;",
        "ALTER TABLE deliveries ADD COLUMN IF NOT EXISTS otp_resend_count INTEGER NOT NULL DEFAULT 0;",
        "ALTER TABLE deliveries ADD COLUMN IF NOT EXISTS otp_channel VARCHAR(50) NOT NULL DEFAULT 'Patient Portal';",
    ]

    for stmt in migration_statements:
        try:
            with engine.begin() as conn:
                conn.execute(text(stmt))
        except Exception:
            # Constraint/index might already exist
            pass


def ensure_standard_roles(db) -> None:
    """Idempotently ensure the 7 standard RBAC roles exist."""
    roles_spec = [
        ("super_admin", "Super Administrator", "Software owner controlling platform, all pharmacies & licenses"),
        ("owner", "Pharmacy Owner", "Proprietor with full operational, financial & staffing control of pharmacy"),
        ("pharmacist", "Registered Pharmacist", "Clinical prescription review, dispensing verification & safety notes"),
        ("cashier", "Cashier / POS Executive", "Counter sales billing, payment collection, receipts & returns"),
        ("inventory_manager", "Inventory Manager", "Stock batch management, physical adjustments & purchase orders"),
        ("supplier", "Supplier / Distributor", "Wholesale vendor portal to confirm POs, quotations & delivery"),
        ("customer", "Patient / Customer", "Patient portal to browse catalog, upload Rx, view invoices & orders"),
    ]
    for role_name, disp_name, desc in roles_spec:
        if not db.query(Role).filter(Role.name == role_name).first():
            db.add(Role(name=role_name, display_name=disp_name, description=desc))
    db.commit()


def repair_unlinked_customer_accounts() -> int:
    """Safely link any customer-role user missing customer_id to an existing or new Customer profile."""
    from app.services.customer_portal_service import ensure_user_customer_profile
    repaired = 0
    with SessionLocal() as db:
        unlinked = (
            db.query(User)
            .filter(User.role == "customer", User.customer_id.is_(None), User.pharmacy_id.isnot(None))
            .all()
        )
        for u in unlinked:
            if ensure_user_customer_profile(db, u, commit=True):
                repaired += 1
    return repaired


def seed_multi_stakeholder_data(force_demo: bool = False):
    """
    Seeds demo multi-stakeholder pharmacies and accounts ONLY when the database is empty
    (or when force_demo=True / SEED_DEMO_DATA=1 for automated test environments).
    """
    with SessionLocal() as db:
        ensure_standard_roles(db)

        if not force_demo and os.getenv("SEED_DEMO_DATA", "0") != "1":
            if db.query(Pharmacy).count() > 0 or db.query(User).count() > 0:
                return

        now = datetime.now(timezone.utc)

        # 1. Default Pharmacy A
        pharmacy = db.query(Pharmacy).filter(Pharmacy.license_number == "DL-2026-MEDICARE-01").first()
        if not pharmacy:
            pharmacy = db.query(Pharmacy).first()
        if not pharmacy:
            pharmacy = Pharmacy(
                name="MediCare Central Pharmacy",
                license_number="DL-2026-MEDICARE-01",
                owner_name="Dr. Rajesh Varma",
                phone="9876543210",
                email="owner@medicare.com",
                address="Suite 104, Medical Square, Healthcare Blvd",
                status="active",
                subscription_plan="Enterprise"
            )
            db.add(pharmacy)
            db.flush()

            sub = Subscription(
                pharmacy_id=pharmacy.id,
                plan_name="Enterprise Platinum",
                status="active",
                price=Decimal("299.00"),
                billing_cycle="annual",
                start_date=now,
                end_date=now + timedelta(days=365)
            )
            db.add(sub)
            db.flush()

        # Backfill any NULL pharmacy_id on legacy domain records -> Pharmacy A
        backfill_tables = [
            "categories", "medicines", "medicine_batches", "suppliers",
            "customers", "purchases", "sales", "prescriptions",
            "tqm_records", "policies"
        ]
        for tbl in backfill_tables:
            try:
                db.execute(text(f"UPDATE {tbl} SET pharmacy_id = :pid WHERE pharmacy_id IS NULL"), {"pid": pharmacy.id})
            except Exception:
                db.rollback()
        try:
            db.execute(
                text("UPDATE users SET pharmacy_id = :pid WHERE pharmacy_id IS NULL AND role != 'super_admin'"),
                {"pid": pharmacy.id}
            )
            db.commit()
        except Exception:
            db.rollback()

        # 2. Seed Pharmacy B (for immediate multi-pharmacy isolation verification)
        pharmacy_b = db.query(Pharmacy).filter(Pharmacy.license_number == "DL-2026-SUNRISE-02").first()
        if not pharmacy_b:
            pharmacy_b = Pharmacy(
                name="Sunrise Health Pharmacy",
                license_number="DL-2026-SUNRISE-02",
                owner_name="Dr. Meera Iyer",
                phone="9822211000",
                email="owner@sunrisehealth.com",
                address="22 Lakeview Plaza, East District",
                status="active",
                subscription_plan="Professional"
            )
            db.add(pharmacy_b)
            db.flush()

            db.add(Subscription(
                pharmacy_id=pharmacy_b.id,
                plan_name="Professional",
                status="active",
                price=Decimal("149.00"),
                billing_cycle="annual",
                start_date=now,
                end_date=now + timedelta(days=365)
            ))
            db.flush()

        # 3. Seed Standard Roles
        roles_spec = [
            ("super_admin", "Super Administrator", "Software owner controlling platform, all pharmacies & licenses"),
            ("owner", "Pharmacy Owner", "Proprietor with full operational, financial & staffing control of pharmacy"),
            ("pharmacist", "Registered Pharmacist", "Clinical prescription review, dispensing verification & safety notes"),
            ("cashier", "Cashier / POS Executive", "Counter sales billing, payment collection, receipts & returns"),
            ("inventory_manager", "Inventory Manager", "Stock batch management, physical adjustments & purchase orders"),
            ("supplier", "Supplier / Distributor", "Wholesale vendor portal to confirm POs, quotations & delivery"),
            ("delivery_personnel", "Delivery Personnel / Courier", "Assigned outbound home deliveries, cold-chain checks, COD & OTP proof"),
            ("customer", "Patient / Customer", "Patient portal to browse catalog, upload Rx, view invoices & orders"),
        ]
        for role_name, disp_name, desc in roles_spec:
            if not db.query(Role).filter(Role.name == role_name).first():
                db.add(Role(name=role_name, display_name=disp_name, description=desc))
        db.commit()

        # 4. Supplier & Customer profiles for Pharmacy A
        demo_supplier = db.query(Supplier).filter(Supplier.pharmacy_id == pharmacy.id).first()
        if not demo_supplier:
            demo_supplier = Supplier(
                name="Apex Pharma Distributors",
                contact_person="Ramesh Patel",
                phone="9123456789",
                email="supplier@apexpharma.com",
                address="Warehouse B, Logistics Park",
                pharmacy_id=pharmacy.id
            )
            db.add(demo_supplier)
            db.flush()

        demo_customer = db.query(Customer).filter(Customer.pharmacy_id == pharmacy.id).first()
        if not demo_customer:
            demo_customer = Customer(
                name="Amit Sharma",
                phone="9988776655",
                email="patient.amit@gmail.com",
                address="12B Sunrise Apartments",
                loyalty_points=120,
                pharmacy_id=pharmacy.id
            )
            db.add(demo_customer)
            db.flush()

        # Customer profile for Pharmacy B
        demo_customer_b = db.query(Customer).filter(Customer.pharmacy_id == pharmacy_b.id).first()
        if not demo_customer_b:
            demo_customer_b = Customer(
                name="Neha Kulkarni",
                phone="9777788899",
                email="neha.k@sunrise.com",
                address="45 Riverfront Residency",
                loyalty_points=40,
                pharmacy_id=pharmacy_b.id
            )
            db.add(demo_customer_b)
            db.flush()

        # 5. Seed Stakeholder Accounts (Pharmacy A + Super Admin + Pharmacy B)
        stakeholders_accounts = [
            {
                "username": "superadmin",
                "password": hash_password("super123"),
                "full_name": "Antigravity SuperAdmin",
                "role": "super_admin",
                "pharmacy_id": None,
                "email": "superadmin@antigravitypms.io",
                "phone": "9000000001"
            },
            {
                "username": "owner",
                "password": hash_password("owner123"),
                "full_name": "Dr. Rajesh Varma (Proprietor)",
                "role": "owner",
                "pharmacy_id": pharmacy.id,
                "email": "owner@medicare.com",
                "phone": "9876543210"
            },
            {
                "username": "pharmacist",
                "password": hash_password("pharma123"),
                "full_name": "Pooja Deshmukh, M.Pharm",
                "role": "pharmacist",
                "pharmacy_id": pharmacy.id,
                "email": "pharmacist@medicare.com",
                "phone": "9876543211"
            },
            {
                "username": "cashier",
                "password": hash_password("cashier123"),
                "full_name": "Suresh Kumar (Cashier)",
                "role": "cashier",
                "pharmacy_id": pharmacy.id,
                "email": "cashier@medicare.com",
                "phone": "9876543212"
            },
            {
                "username": "inventory",
                "password": hash_password("stock123"),
                "full_name": "Vikram Singh (Inventory Lead)",
                "role": "inventory_manager",
                "pharmacy_id": pharmacy.id,
                "email": "inventory@medicare.com",
                "phone": "9876543213"
            },
            {
                "username": "supplier",
                "password": hash_password("vendor123"),
                "full_name": "Ramesh Patel (Apex Distributors)",
                "role": "supplier",
                "pharmacy_id": pharmacy.id,
                "supplier_id": demo_supplier.id,
                "email": "supplier@apexpharma.com",
                "phone": "9123456789"
            },
            {
                "username": "customer",
                "password": hash_password("patient123"),
                "full_name": "Amit Sharma (Patient)",
                "role": "customer",
                "pharmacy_id": pharmacy.id,
                "customer_id": demo_customer.id,
                "email": "patient.amit@gmail.com",
                "phone": "9988776655"
            },
            # Pharmacy B Owner & Customer
            {
                "username": "owner_b",
                "password": hash_password("owner123"),
                "full_name": "Dr. Meera Iyer (Sunrise Owner)",
                "role": "owner",
                "pharmacy_id": pharmacy_b.id,
                "email": "owner@sunrisehealth.com",
                "phone": "9822211000"
            },
            {
                "username": "customer_b",
                "password": hash_password("patient123"),
                "full_name": "Neha Kulkarni (Sunrise Patient)",
                "role": "customer",
                "pharmacy_id": pharmacy_b.id,
                "customer_id": demo_customer_b.id,
                "email": "neha.k@sunrise.com",
                "phone": "9777788899"
            },
        ]

        for acc in stakeholders_accounts:
            existing = db.query(User).filter(User.username == acc["username"]).first()
            if not existing:
                db.add(User(
                    username=acc["username"],
                    hashed_password=acc["password"],
                    full_name=acc["full_name"],
                    role=acc["role"],
                    pharmacy_id=acc.get("pharmacy_id"),
                    supplier_id=acc.get("supplier_id"),
                    customer_id=acc.get("customer_id"),
                    email=acc.get("email"),
                    phone=acc.get("phone"),
                    is_active=True
                ))
        db.commit()

        # 6. Seed distinct catalog/stock/sale for Pharmacy B if Pharmacy B has 0 medicines
        if db.query(Medicine).filter(Medicine.pharmacy_id == pharmacy_b.id).count() == 0:
            cat_b = Category(
                pharmacy_id=pharmacy_b.id,
                name="Sunrise Cardiac Care",
                description="Cardiology formulary for Sunrise Health Pharmacy"
            )
            db.add(cat_b)
            db.flush()

            med_b = Medicine(
                pharmacy_id=pharmacy_b.id,
                medicine_code="SUN-CARD-01",
                name="Atorvastatin 20mg Sunrise",
                generic_name="Atorvastatin Calcium",
                category_id=cat_b.id,
                manufacturer="Sunrise Biopharma",
                unit_of_measurement="Tablets",
                reorder_level=20,
                prescription_required=True,
                is_active=True
            )
            db.add(med_b)
            db.flush()

            batch_b = MedicineBatch(
                pharmacy_id=pharmacy_b.id,
                medicine_id=med_b.id,
                batch_number="SUN-LOT-101",
                expiry_date=date.today() + timedelta(days=240),
                cost_price=Decimal("45.00"),
                selling_price=Decimal("85.00"),
                quantity=150,
                is_active=True
            )
            db.add(batch_b)
            db.flush()

            sale_b = Sale(
                pharmacy_id=pharmacy_b.id,
                invoice_number="INV-SUN-0001",
                customer_id=demo_customer_b.id,
                customer_name=demo_customer_b.name,
                customer_phone=demo_customer_b.phone,
                subtotal=Decimal("850.00"),
                discount_percent=Decimal("0.00"),
                discount_amount=Decimal("0.00"),
                tax_percent=Decimal("5.00"),
                tax_amount=Decimal("42.50"),
                total_amount=Decimal("892.50"),
                payment_method="UPI",
                payment_status="Paid",
                cashier_name="Dr. Meera Iyer"
            )
            db.add(sale_b)
            db.flush()

            db.add(SaleItem(
                sale_id=sale_b.id,
                medicine_id=med_b.id,
                medicine_name=med_b.name,
                medicine_code=med_b.medicine_code,
                batch_id=batch_b.id,
                batch_number=batch_b.batch_number,
                expiry_date=batch_b.expiry_date,
                quantity=10,
                unit_price=Decimal("85.00"),
                subtotal=Decimal("850.00")
            ))

            db.add(Expense(
                pharmacy_id=pharmacy_b.id,
                category="Rent",
                amount=Decimal("18000.00"),
                description="Sunrise Health Plaza Monthly Rent",
                recorded_by="owner_b"
            ))

        # 7. Sample Expenses for Pharmacy A
        if db.query(Expense).filter(Expense.pharmacy_id == pharmacy.id).count() == 0:
            sample_expenses = [
                ("Rent", Decimal("25000.00"), "Monthly dispensary premises rental"),
                ("Utilities", Decimal("4500.00"), "Electricity and refrigerated storage cooling bill"),
                ("Salaries", Decimal("85000.00"), "Staff payroll for current month"),
                ("Supplies", Decimal("3200.00"), "Dispensing envelopes, barcode thermal paper rolls"),
            ]
            for cat, amt, desc in sample_expenses:
                db.add(Expense(
                    pharmacy_id=pharmacy.id,
                    category=cat,
                    amount=amt,
                    description=desc,
                    recorded_by="owner"
                ))

        # 8. Standard Pharmaceutical Shelf Categories (seed idempotently per active pharmacy)
        standard_categories = [
            ("Tablets", "Oral compressed tablets, chewables, and dispersibles"),
            ("Capsules", "Hard and soft gelatin capsule formulations"),
            ("Syrups", "Oral liquid syrups, suspensions, and pediatric elixirs"),
            ("Injections", "Sterile parenterals, vials, ampoules, and infusions"),
            ("Creams & Ointments", "Topical creams, ointments, gels, and dermatologicals"),
            ("Drops", "Ophthalmic, otic, and nasal sterile drops"),
            ("Medical Devices", "Glucometers, thermometers, nebulizers, syringes & surgicals"),
        ]
        all_pharms = db.query(Pharmacy).filter(Pharmacy.status == "active").all()
        for p in all_pharms:
            for cname, cdesc in standard_categories:
                exists = db.query(Category).filter(
                    Category.pharmacy_id == p.id,
                    Category.name.ilike(cname),
                ).first()
                if not exists:
                    db.add(Category(name=cname, description=cdesc, pharmacy_id=p.id))

        # 9. Sample Support Ticket
        if db.query(SupportTicket).count() == 0:
            db.add(SupportTicket(
                ticket_number="TCK-2026-001",
                pharmacy_id=pharmacy.id,
                sender_name="Dr. Rajesh Varma",
                sender_email="owner@medicare.com",
                subject="Request to increase user seats for weekend shifts",
                message="We are onboarding two part-time dispensing pharmacists for weekend shifts. Please verify seat allowance.",
                priority="Medium",
                status="Open"
            ))

        db.commit()


def backfill_subscription_platform_fees() -> int:
    """
    Idempotently create confirmed PlatformFeeTransaction records for any existing active
    Subscription that has no platform fee ledger entry yet.
    """
    created = 0
    with SessionLocal() as db:
        active_subs = db.query(Subscription).filter(Subscription.status == "active").all()
        for sub in active_subs:
            if not sub.price or Decimal(str(sub.price)) <= Decimal("0.00"):
                continue
            exists = (
                db.query(PlatformFeeTransaction.id)
                .filter(PlatformFeeTransaction.subscription_id == sub.id)
                .first()
            )
            if exists:
                continue
            ts = sub.start_date or datetime.now(timezone.utc)
            tx = PlatformFeeTransaction(
                pharmacy_id=sub.pharmacy_id,
                subscription_id=sub.id,
                transaction_reference=f"PLT-SUB-{str(sub.id).replace('-', '')[:10].upper()}",
                fee_type="subscription",
                amount=Decimal(str(sub.price)),
                refunded_amount=Decimal("0.00"),
                payment_status="paid",
                payment_method="Bank Transfer",
                description=f"{sub.plan_name} ({sub.billing_cycle}) subscription fee",
                paid_at=ts,
                created_at=ts,
                recorded_by="system_backfill",
            )
            db.add(tx)
            created += 1
        if created:
            db.commit()
    return created


def seed_clinical_and_pharmacy_defaults() -> None:
    """Seed validated DrugInteraction dataset and default hashed security/GRN/courier settings."""
    from app.services.clinical_service import seed_drug_interactions
    from app.models.role import Role
    with SessionLocal() as db:
        seed_drug_interactions(db)
        if not db.query(Role).filter(Role.name == "delivery_personnel").first():
            db.add(Role(
                name="delivery_personnel",
                display_name="Delivery Personnel / Courier",
                description="Assigned outbound home deliveries, cold-chain checks, COD & OTP proof",
            ))
        owner_u = db.query(User).filter(User.username == "owner").first()
        medicare = (
            db.query(Pharmacy).filter(Pharmacy.license_number == "DL-2026-MEDICARE-01").first()
            or (db.get(Pharmacy, owner_u.pharmacy_id) if owner_u and owner_u.pharmacy_id else None)
            or db.query(Pharmacy).first()
        )
        if medicare and not db.query(User).filter(User.username == "delivery").first():
            db.add(User(
                username="delivery",
                hashed_password=hash_password("delivery123"),
                full_name="Arjun Verma (Home Delivery Courier)",
                role="delivery_personnel",
                pharmacy_id=medicare.id,
                email="delivery@medicare.com",
                phone="9876543214",
                is_active=True,
            ))
        pharms = db.query(Pharmacy).all()
        added = 0
        for p in pharms:
            defaults = {
                "supervisor_pin_hash": hash_password("1234"),
                "min_shelf_life_days": "60",
            }
            for k, v in defaults.items():
                exists = db.query(PharmacySetting).filter(
                    PharmacySetting.pharmacy_id == p.id,
                    PharmacySetting.key == k,
                ).first()
                if not exists:
                    db.add(PharmacySetting(pharmacy_id=p.id, key=k, value=v))
                    added += 1
        if added:
            db.commit()


def init_db_and_seed(seed_demo: Optional[bool] = None):
    """Entry point for full database setup, schema migration, and safe seeding."""
    Base.metadata.create_all(bind=engine)
    run_migrations()
    seed_multi_stakeholder_data(force_demo=bool(seed_demo))
    backfill_subscription_platform_fees()
    repair_unlinked_customer_accounts()
    seed_clinical_and_pharmacy_defaults()
