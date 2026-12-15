# TQM Deliverables — MediCare Pharmacy Management System

**Repository:** `d:\PHARMacy management system`  
**Analysis Baseline Date:** `2026-12-15`  
**Automated Test Baseline Run:** `90 passed, 1 failed` (`114.23s` via `.venv\Scripts\python.exe -m pytest -q`)  
> Note on the single failure: `tests/test_super_admin_system_revenue.py::test_pharmacy_sale_does_not_increase_system_revenue` submitted `unit_price=100.0` against a randomly selected seeded batch whose `Medicine.mrp` was `₹50.00`, triggering an intentional `HTTP 400 MRP Ceiling Violation` safety block (`app/services/billing_service.py:156`).

---

## 1. Deliverable Files Included

1. **`Stakeholder_Analysis_Pharmacy_TQM.xlsx`**
   - **`Executive_Dashboard`**: Formula-driven KPIs (`COUNTA`, `COUNTIF`, `AVERAGE`) and embedded BarCharts summarizing internal/external stakeholder counts, Power–Interest quadrant distribution, and requirement/feature implementation readiness.
   - **`Stakeholder_Identification`**: Verifies actual RBAC roles (`super_admin`, `owner` + `admin` alias, `pharmacist`, `inventory_manager`, `cashier`, `customer`, `supplier`), external non-user entities (`Prescribing Physician`, `Regulatory Authorities & Tax Auditor`), consolidated prompt roles (`Pharmacy Manager` -> merged into `owner`; `System Administrator` -> `super_admin` + `owner`), and unimplemented gap role (`Home Delivery / Logistics Courier`).
   - **`Stakeholder_Register`**: Full register (`SH-01`–`SH-10`) with 1–5 Power & Interest ratings, formula-driven Weighted Score (`P+I`), Priority Tier (`Critical/High/Medium/Low`), and Engagement Quadrant (`Manage Closely`, `Keep Satisfied`, `Keep Informed`, `Monitor`).
   - **`Layman_to_Tech_Mapping`**: 18 plain-voice stakeholder requirements translated step-by-step into business requirements, functional requirements, verified/gap technical controls, and test evidence.
   - **`SRS_Traceability_Matrix`**: End-to-end 22-row traceability matrix using newly assigned consistent project IDs (`PMS-REQ-01`–`PMS-REQ-22`) mapped cleanly to legacy `docs/SRS/srs.md` IDs, Stakeholders, HOQ WHATs (`CR-xx`), FMEA Risks (`FM-xx`), standardized modules, PostgreSQL tables, controls, automated tests, and honest 5-tier status.
   - **`Power_Interest_Matrix`**: Formula-linked 2×2 visual engagement grid, written quadrant justifications for every stakeholder, and native Excel `ScatterChart`.
   - **`Implementation_Inventory`**: Detailed 24-area code audit separating **Fully Implemented & Verified**, **Partially Implemented**, **Documented / Schema Only**, and **Not Implemented**.

2. **`House_of_Quality_Pharmacy_TQM.xlsx`**
   - **`HOQ_Dashboard`**: Executive QFD KPIs and Priority Ranking Chart dynamically linked to `Main_HOQ_Matrix` and `Technical_Targets_Benchmarks`.
   - **`Customer_Requirements`**: 16 Voice of Customer requirements (`CR-01`–`CR-16`) derived from `SH-01`–`SH-10` with justified 1–5 importance scores.
   - **`Technical_Requirements`**: 16 Engineering Characteristics (`TR-01`–`TR-16`) clearly distinguishing **`Existing Verified`**, **`Partial (Needs Hardening)`**, and **`Proposed Improvement`**.
   - **`Main_HOQ_Matrix`**: Complete WHAT-vs-HOW QFD matrix using `9 / 3 / 1 / 0` weights, live Excel formulas for `SUMPRODUCT` Absolute Priority, `%` Relative Technical Priority, `RANK`, Active coverage checks, engineering targets, and **`Unavailable`** competitive benchmark markers (never fabricated).
   - **`Relationship_Justifications`**: Explicit operational/clinical reason for every Strong (9), Medium (3), and Weak (1) cell relationship.
   - **`Roof_Correlation_Matrix`**: Upper-triangular symmetric Roof Matrix (`++`, `+`, `-`, `--`) plus Synergy & Trade-Off Register.
   - **`Technical_Targets_Benchmarks`** & **`Assumptions_Methodology`**: Realistic evidence-based targets (never claiming unverified 100% live compliance) and explicit methodology rules.

3. **`FMEA_Pharmacy_TQM.xlsx`**
   - **`Management_Dashboard`**: Executive risk KPIs, tier distribution BarChart, and Module Current vs Expected Post-CAPA RPN BarChart.
   - **`Process_FMEA`**: Complete 22-mode workflow FMEA (`FM-01`–`FM-22`) covering Supplier -> Purchase Planning -> PO -> GRN -> Batch/Expiry -> Inventory -> Replenishment -> Prescription -> Clinical Verification/CDSS -> Dispensing -> Billing -> Payment -> Delivery -> Returns/Quarantine -> Inventory Adjustments -> SaaS/Z-Reports/Audit -> Security/Backup.
   - **`SOD_Rating_Scale`**: 1–10 Pharmacy-specific Severity, Occurrence, and Detection criteria.
   - **`Risk_Classification_Thresholds`**: Transparent RPN thresholds (`>=200` Critical, `100–199` High, `40–99` Medium, `<40` Low) plus an independent **Clinical Severity Override Flag (`S >= 9`)** so high-severity patient safety controls (e.g., `FM-13`, `FM-18`, `FM-22`) remain monitored regardless of RPN.
   - **`CAPA_Action_Plan`**: Dynamic CAPA action tracker with expected reduction %.
   - **`Module_Risk_Summary`**: Formula-aggregated risk profile (`COUNTIF`, `COUNTIFS`, `AVERAGEIF`, `SUMIF`) across all standardized modules.
   - **`Risk_Heatmap`**: Live `COUNTIFS` 10×10 `Severity × Occurrence` and `Severity × Detection` heatmaps.
   - **`Assumptions_Methodology`**: Explains Current RPN vs Expected Residual RPN vs Verified Residual RPN (`=IF(Status="Verified & Implemented", Expected_RPN, Current_RPN)`).

---

## 2. How Core Formulas Work

- **Stakeholder Priority & Quadrant (`Stakeholder_Register`)**:
  - Combined Score: `=I5+J5`
  - Quadrant: `=IF(AND(I5>=4,J5>=4),"Manage Closely",IF(AND(I5>=4,J5<4),"Keep Satisfied",IF(AND(I5<4,J5>=4),"Keep Informed","Monitor")))`
- **House of Quality Priority (`Main_HOQ_Matrix`)**:
  - Absolute Technical Importance: `=SUMPRODUCT($E$9:$E$24, F9:F24)`
  - Relative Technical Priority (%): `=F26/SUM($F$26:$U$26)`
  - Technical Rank: `=RANK(F26, $F$26:$U$26)`
- **FMEA Risk Integrity (`Process_FMEA`)**:
  - Current / Initial RPN: `=K5*L5*M5`
  - Expected Post-CAPA Residual RPN: `=U5*V5*W5`
  - Verified Residual RPN (Strict Integrity): `=IF(T5="Verified & Implemented", X5, N5)` — prevents artificial RPN reduction for unimplemented recommendations.
  - Clinical Safety Flag: `=IF(K5>=9,"CLINICAL CRITICAL (S>=9)",IF(K5>=7,"ELEVATED CLINICAL (S>=7)","Standard"))`

---

## 3. Verified Findings vs. Assumptions vs. Proposed Improvements

### Verified Controls (Code + Tests Observed)
- **Authentication, Session Revocation & Multi-Tenant RBAC**: PBKDF2-HMAC-SHA256 (310k iterations), JWT `jti` revocation via `user_sessions`, 7-role RBAC across 31 ORM tables (`test_security_rbac_isolation.py`: 13/13 pass).
- **Expired Medicine Hard-Block & MRP Lock**: `InventoryService.create_batch` (expiry <= today HTTP 400) & `BillingService.create_sale` (expiry < today block, MRP ceiling block, Cashier selling price lock, `idempotency_key`).
- **Return Quarantine Inspection**: `SalesReturn` & `SalesReturnItem` quarantine customer returns until `inspect_returned_item` approves or disposes (`test_scenario_06` passes).
- **Patient Registration, Account Linking & Global Mobile Validation**: Visible Save button in `RegisterPatientModal`, duplicate-safe `ensure_user_customer_profile`, `MobileNumberEntry` + `^\d{10}$` backend validator (`test_bugfixes_and_validation.py` passes).
- **Super Admin Separated System Revenue**: Dedicated `platform_fee_transactions` ledger excluding pharmacy retail sales, handling refunds and 5 date ranges.
- **Database Backup, Recovery & Q12 Accessibility**: `pg_dump`/JSON snapshot + non-destructive `verify_or_restore_backup`, TQM/SOP modules, and `AccessibilityManager`.

### Verified Partial / Disconnected Implementations
1. **POS Prescription Verification Gate**: `BillingService.create_sale` (`app/services/billing_service.py:280-344`) blocks `Rejected` Rx IDs and logs `RX_UNLINKED_WARNING`, **but does NOT block checkout** when a `prescription_required=True` drug lacks a linked Verified prescription.
2. **FEFO Enforcement**: Sorting (`expiry_fefo`) and override detection/logging (`FEFO_OVERRIDE` in `Sale.notes` & `AuditLog`) work cleanly, but manual out-of-sequence batch selection is soft-audited rather than supervisor-PIN blocked.
3. **GRN Short-Expiry Threshold**: Inbound GRN (`purchase_order_service.py`) rejects `expiry_date <= today`, without blocking short remaining shelf life (e.g. `<60 days`).
4. **Daily Cash Closing (Z-Report)**: `ReportService.get_cash_closing_summary`, `GET /api/v1/reports/cash-closing`, and `APIClient.get_cash_closing_summary` exist, **but no desktop UI screen calls them**.
5. **Supplier Portal Ledger Status**: `SupplierPortalService.get_payment_ledger` (`supplier_portal_service.py:107`) returns hardcoded `"Settled"` instead of `Purchase.payment_status`.
6. **Replenishment & Persistent Notifications**: `notifications` ORM table exists, but `app/services/notification_service.py` is **0 bytes (empty)**; reorder alerts rely on live metric polling without auto-PO generation.
7. **Payment Verification**: Supports Cash/Card/UPI math & partial settlement, but digital transfers lack external gateway / UTR reference verification.

### Verified Not Implemented Capabilities
1. **Automated CDSS (Allergy & Drug-Drug Interaction Checking)**: `customers.allergies` and `medicines.composition` are stored and displayed statically; no runtime cross-check engine exists.
2. **Outbound Patient Delivery & Delivery Personnel Role**: No `delivery_personnel` RBAC role, `deliveries` table, dispatch tracking UI, or OTP recipient handover exists.
3. **Hardware Barcode / GS1 Scanning**: `medicine_code` acts as a keyboard SKU/barcode lookup field without camera/GS1 parser integration.

### Key Assumptions & Analysis Limitations
- Formal SRS IDs in `docs/SRS/srs.md` reflect the original 3-role single-tenant design; therefore `PMS-REQ-01`–`PMS-REQ-22` were newly assigned and mapped alongside legacy SRS IDs.
- Competitor performance and market benchmark data are absent from the repository and marked **`Unavailable`** across the House of Quality rather than invented.
- UI panels and desktop runtime workflows were verified through code inspection and headless pytest widget integration tests (`test_all_panels_ui_integration.py`, `test_ui_theme.py`), without live manual multi-hour store stress benchmarking.
