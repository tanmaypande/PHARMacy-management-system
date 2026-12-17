# MediCare Pharmacy Management System

A multi-tenant, role-based **Pharmacy ERP & Total Quality Management (TQM)** application built with **FastAPI**, **PostgreSQL / SQLAlchemy 2.0**, and a **CustomTkinter** desktop interface.

---

## Key Capabilities

### 1. Multi-Stakeholder RBAC & Tenant Isolation
Every operation enforces strict pharmacy-level tenant isolation and role-based permissions across **8 specialized panels**:
- **Super Admin** (`super_admin`): Multi-pharmacy onboarding/suspension, subscriptions & platform fee revenue tracking (strictly separated from pharmacy retail sales), system audit logs, and support oversight.
- **Pharmacy Owner** (`owner`): Executive KPIs, Matplotlib revenue/category analytics, P&L statement, operating expenses ledger, employee activity, delivery courier creation, and Patient Messages inbox.
- **Pharmacist** (`pharmacist`): Clinical station with prescription verification/rejection, **CDSS screening** (patient allergies, drug-drug interactions, LASA warnings, pharmacist override logs), medicine availability & expiry alerts, and Patient Messages inbox.
- **Cashier / POS Executive** (`cashier`): High-speed counter checkout, paginated pooled catalog grid, category filter, GS1-128 barcode scanning, discounts/GST/partial/change calculations, UPI/Card UTR verification, receipt preview/PDF export, shift closing & Z-Reports.
- **Inventory Manager** (`inventory_manager`): Master formulary, therapeutic categories, batch lot traceability, FEFO enforcement, near-expiry/low-stock proactive alerts, automated PO drafts, GRN shelf-life validation, cycle counts, purchase returns, and supplier debit notes.
- **Supplier / Distributor Portal** (`supplier`): Purchase order confirmations, shipment status updates, and settlement/debit-note visibility.
- **Patient / Customer Portal** (`customer`): Medicine catalog availability, prescription upload & review tracking, digital invoices & PDF download, Udhar Khata self-repayment, CSAT ratings, live **Home Delivery & 4-Digit Handover OTP** tracking/resend, and two-way **Patient ↔ Pharmacy Messaging**.
- **Delivery Personnel** (`delivery_personnel`): Route console (`Assigned`, `Out for Delivery`, `Delivered`, `Failed / Cancelled`), itemized order & bill summary view, cold-chain 2–8 °C dispatch/handover checks, COD collection reconciliation, and **4-digit OTP handover confirmation**.

---

### 2. Core Workflows & Recent Enhancements

- **High-Speed POS & Billing**:
  - 20-row reusable UI catalog pool with debounced search, category dropdown, pagination, and eligible-first FEFO sorting (ensuring `+ Add` never clips on long medicine names).
  - Atomic row-locked checkout (`SELECT ... FOR UPDATE`), duplicate bill prevention via `idempotency_key`, immutable `stock_movements` ledger entries, and incremental post-sale KPI/table updates.
- **Structured Schedule Patient Delivery**:
  - Selecting any eligible bill via `/api/v1/deliveries/eligible-sales` or `/api/v1/deliveries/bill-preview/{sale_id}` automatically fetches the **Selected Bill**, **Customer Details**, itemized **Order Items** (medicine, batch, qty, unit price, subtotal), **Payment Summary** (subtotal, discount, tax/GST, total, paid, COD balance due), and **Delivery Information**.
  - Removes manual Sale UUID and redundant customer/phone inputs when present on the invoice (revealing missing fields automatically or via non-destructive delivery-only overrides).
  - Automatically synchronizes `COD` mode and exact due amounts across Paid, Unpaid/Pending, and Partially Paid bills, and shares order items and delivery notes directly with assigned couriers.
- **Secure Delivery OTP Workflow**:
  - Generates a cryptographically random 4-digit OTP stored hashed (`otp_hash` via PBKDF2-HMAC-SHA256) and Fernet-encrypted (`otp_encrypted` readable **only** by the owning authenticated patient; zero OTP disclosure in pharmacy/courier endpoints or staff notifications).
  - Supports 12-hour TTL, 5-attempt lockout, 60-second patient resend cooldown (`429 Too Many Requests`), permanent OTP invalidation after handover (`Delivered`), and optional real SMTP email dispatch when configured.
- **Patient ↔ Pharmacy Two-Way Messaging & Real-Time Notifications**:
  - Patients send inquiries with duplicate-submission protection, read pharmacy replies, and post follow-ups in `Contact Pharmacy`.
  - Pharmacy Owners and Pharmacists manage incoming patient inquiries, unread counters, mark-as-read actions, and replies inside the **Patient Messages & Inquiries** tab.
  - Real-time unread notification badge polling in `TopHeader` across all authenticated roles via `/api/v1/notifications`.
- **Total Quality Management (TQM) & Analytics**:
  - Built-in Incident/CAPA tracking, Root Cause / Five Whys, FMEA RPN risk scoring, SPC control charts, SOP governance with version history, and customer CSAT escalation.
  - Accompanying TQM academic analysis workbooks (`TQM_DELIVERABLES/`) and presentation (`Pharmacy_Management_System_Complete_TQM_Analysis.pptx`).

---

## Technology Stack

- **Backend**: Python 3.12, FastAPI, Uvicorn, Pydantic v2, Pydantic-Settings
- **Database / ORM**: PostgreSQL 18 (`psycopg` v3), SQLAlchemy 2.0, Alembic
- **Security**: `passlib` / `pbkdf2_sha256`, JWT (`python-jose`), Fernet symmetric encryption (`cryptography`), Indian 10-digit mobile validation, multi-tenant + patient-level RBAC guards
- **Desktop UI**: CustomTkinter, Matplotlib, Pandas
- **Testing**: Pytest, Starlette `TestClient` / `httpx`

---

## Project Structure

```text
├── app/
│   ├── api/                 # FastAPI routers & Pydantic schemas
│   │   └── routes/          # auth, sales, deliveries, customer_portal, messages, notifications, owner, pharmacist, ...
│   ├── client/              # APIClient wrapper for desktop UI -> FastAPI
│   ├── core/                # config, database engine, JWT auth, RBAC permissions, validators, db_migration
│   ├── models/              # SQLAlchemy ORM models (pharmacy, user, medicine, batch, sale, delivery, clinical, tqm, ...)
│   ├── repositories/        # Data access repositories with eager loading
│   ├── reports/             # Invoice text receipt, expiry & inventory reports
│   ├── services/            # Business logic (billing, delivery OTP, customer portal, messaging, clinical CDSS, notifications, ...)
│   ├── ui/                  # CustomTkinter views (main_window, billing, delivery, customer, owner, pharmacist, cashier, ...)
│   ├── utils/               # PDF generation, backup/restore, barcode parsing, logging
│   ├── main.py              # Unified launcher (spawns FastAPI backend + CustomTkinter UI)
│   ├── main_api.py          # FastAPI entrypoint & health check
│   └── main_ui.py           # Standalone CustomTkinter UI entrypoint
├── tests/                   # Automated API, security, concurrency & UI integration test suite
├── TQM_DELIVERABLES/        # Project-specific Stakeholder Analysis, House of Quality & FMEA Excel workbooks
├── alembic/                 # Database migration configuration
├── requirements.txt         # Python dependencies
├── run_app.bat              # Windows one-click launcher
├── start_backend.bat        # Start FastAPI backend only
└── start_ui.bat             # Start desktop UI only
```

---

## Setup & Installation

### 1. Prerequisites
- **Python 3.12+**
- **PostgreSQL** (e.g., PostgreSQL 18 running locally with a target database created)

### 2. Virtual Environment & Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Environment Configuration
Copy `.env.example` to `.env` and set your database URL and secret key:

```env
API_HOST=127.0.0.1
API_PORT=8000
ENVIRONMENT=development

DATABASE_URL=postgresql+psycopg://postgres:your_postgres_password@localhost:5432/pharmacy_management
SECRET_KEY=replace_with_a_strong_random_secret_key
ACCESS_TOKEN_EXPIRE_MINUTES=480
```

#### Optional External OTP / Notification Gateways
By default, delivery OTPs and replies are delivered securely through the authenticated **In-App Patient Portal**. To enable real outbound email delivery (no mocked gateways are used when unset), configure SMTP settings in `.env`:

```env
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USER=notifications@example.com
SMTP_PASSWORD=your_smtp_password
SMTP_FROM=notifications@example.com
SMTP_USE_TLS=true
```

---

## Running the Application

- **Combined Launcher (Backend + Desktop UI)**:
  ```powershell
  .\run_app.bat
  ```
  Or directly via Python:
  ```powershell
  .\.venv\Scripts\python.exe -m app.main
  ```
- **Run Separately**:
  - Backend API (`http://127.0.0.1:8000`, Swagger UI at `/docs`, Health at `/health`): `.\start_backend.bat`
  - Desktop UI: `.\start_ui.bat`

---

## Running Tests

Run the full automated suite (API, security/RBAC isolation, concurrency locking, billing, messaging, delivery OTP lifecycle, and UI integration checks):

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Verified passing status on current `main`: **120 passed** across `tests/`.
