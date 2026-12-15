"""
Slides 1–18 of Pharmacy_Management_System_Complete_TQM_Analysis.pptx:
- Section A: Project Introduction, Problem Statement, Objectives & Reality Check (Slides 1–5)
- Section B: Stakeholder Ecosystem, Relationship Network & Power-Interest Analysis (Slides 6–9)
- Section C: Complete Stakeholder Workflows incl. Delivery Partial Status & Value Stream (Slides 10–18)
"""
from __future__ import annotations

from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from tqm_slide_helpers import (
    C_AMBER_FG,
    C_BLUE_HDR,
    C_MUTED,
    C_NAVY,
    C_RED_FG,
    C_TEAL,
    C_TEAL_LT,
    C_WHITE,
    add_card,
    add_content_slide,
    add_kpi_tile,
    add_process_flow,
    add_styled_table,
    add_workflow_slide,
)


def build_part1(prs, img_paths: dict) -> None:
    # =========================================================================
    # SLIDE 1: COVER PAGE
    # =========================================================================
    s1 = prs.slides.add_slide(prs.slide_layouts[6])
    bg = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(13.333), Inches(7.5))
    bg.fill.solid(); bg.fill.fore_color.rgb = C_NAVY; bg.line.fill.background()

    band = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.28), Inches(7.5))
    band.fill.solid(); band.fill.fore_color.rgb = C_TEAL; band.line.fill.background()

    accent = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.85), Inches(1.12), Inches(2.2), Inches(0.08))
    accent.fill.solid(); accent.fill.fore_color.rgb = C_TEAL; accent.line.fill.background()

    badge = s1.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.85), Inches(0.58), Inches(5.3), Inches(0.4))
    badge.fill.solid(); badge.fill.fore_color.rgb = C_BLUE_HDR; badge.line.color.rgb = C_TEAL
    btf = badge.text_frame; btf.vertical_anchor = MSO_ANCHOR.MIDDLE
    bp = btf.paragraphs[0]; bp.alignment = PP_ALIGN.CENTER
    bp.text = "TOTAL QUALITY MANAGEMENT (TQM) & OPERATIONAL EXCELLENCE REPORT"
    bp.font.name = "Calibri"; bp.font.size = Pt(10.5); bp.font.bold = True; bp.font.color.rgb = C_TEAL_LT

    tb = s1.shapes.add_textbox(Inches(0.85), Inches(1.38), Inches(11.6), Inches(2.55))
    tf = tb.text_frame; tf.word_wrap = True
    p1 = tf.paragraphs[0]
    p1.text = "MediCare Pharmacy Management System"
    p1.font.name = "Calibri"; p1.font.size = Pt(38); p1.font.bold = True; p1.font.color.rgb = C_WHITE
    p2 = tf.add_paragraph()
    p2.space_before = Pt(6)
    p2.text = "Complete Stakeholder, Process Workflow, QFD House of Quality, PDCA, Root Cause & FMEA Quality Assessment"
    p2.font.name = "Calibri"; p2.font.size = Pt(18); p2.font.color.rgb = C_TEAL_LT
    p3 = tf.add_paragraph()
    p3.space_before = Pt(14)
    p3.text = "Portfolio Emphasis: ~85% TQM Governance, Service Quality, Workflows, Risk & Continuous Improvement  |  ~15% Supporting Technical Controls"
    p3.font.name = "Calibri"; p3.font.size = Pt(12); p3.font.color.rgb = C_WHITE

    # 4 Summary Stat Pills at bottom
    cover_stats = [
        ("10", "Stakeholders Analyzed", "7 RBAC Roles + Physician + Regulator + Delivery Gap"),
        ("16 × 16", "House of Quality Matrix", "1,207 QFD Priority Mass | Top Control: RBAC & Ledger"),
        ("22 Modes", "Process FMEA Scope", "8 Clinical S>=9 Risks | Current Avg RPN 112.6"),
        ("90 / 91", "Baseline Pytest Pass", "Honest Audit (1 test blocked by live ₹50 MRP guard)"),
    ]
    for idx, (val, lbl, sub) in enumerate(cover_stats):
        x = 0.85 + idx * 2.98
        card = s1.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(4.55), Inches(2.78), Inches(1.42))
        card.adjustments[0] = 0.05
        card.fill.solid(); card.fill.fore_color.rgb = C_BLUE_HDR; card.line.color.rgb = C_TEAL; card.line.width = Pt(1.2)
        ctb = s1.shapes.add_textbox(Inches(x + 0.14), Inches(4.65), Inches(2.5), Inches(1.22))
        ctf = ctb.text_frame; ctf.word_wrap = True
        q1 = ctf.paragraphs[0]; q1.text = val; q1.font.name = "Calibri"; q1.font.size = Pt(22); q1.font.bold = True; q1.font.color.rgb = C_TEAL_LT
        q2 = ctf.add_paragraph(); q2.text = lbl; q2.font.name = "Calibri"; q2.font.size = Pt(11); q2.font.bold = True; q2.font.color.rgb = C_WHITE
        q3 = ctf.add_paragraph(); q3.text = sub; q3.font.name = "Calibri"; q3.font.size = Pt(9); q3.font.color.rgb = C_BORDER if False else C_TEAL_LT

    ft = s1.shapes.add_textbox(Inches(0.85), Inches(6.45), Inches(11.6), Inches(0.65))
    ftf = ft.text_frame; ftf.word_wrap = True
    fp = ftf.paragraphs[0]
    fp.text = "Audit Baseline: 2026-12-15  |  Verified Cross-Deliverable Traceability: Stakeholder_Analysis_Pharmacy_TQM.xlsx • House_of_Quality_Pharmacy_TQM.xlsx • FMEA_Pharmacy_TQM.xlsx"
    fp.font.name = "Calibri"; fp.font.size = Pt(10.5); fp.font.color.rgb = C_TEAL_LT

    # =========================================================================
    # SLIDE 2: PROJECT INTRODUCTION & TQM LENS
    # =========================================================================
    s2 = add_content_slide(
        prs, 2, "1. Introduction",
        "Project Overview Through a Total Quality Management (TQM) Lens",
        "MediCare Pharmacy Management System transforms fragmented dispensary operations into standardized, error-proofed care",
    )
    add_kpi_tile(s2, 0.45, 1.12, 2.95, 1.05, "7 + 2 + 1", "Verified Stakeholder Roles", "7 RBAC logins, 2 external, 1 delivery gap", accent=C_TEAL)
    add_kpi_tile(s2, 3.60, 1.12, 2.95, 1.05, "22 / 24", "Traced Reqs & Audit Areas", "13 Verified, 7 Partial, 1 Schema, 3 Gaps", accent=C_NAVY)
    add_kpi_tile(s2, 6.75, 1.12, 2.95, 1.05, "Zero-Defect", "Poka-Yoke Clinical Focus", "Expiry block, MRP ceiling, Quarantine returns", accent=C_TEAL)
    add_kpi_tile(s2, 9.90, 1.12, 2.98, 1.05, "85% TQM", "Presentation Discipline", "Quality workflows, risk & VOC/QFD priority", accent=C_BLUE_HDR)

    add_card(
        s2, 0.45, 2.32, 6.10, 4.62,
        "What Is the Pharmacy Management System (Quality Purpose)?",
        [
            ("Operational Mandate", "An integrated healthcare retail and clinical operations ERP governing procurement, batch lot custody, prescription review, counter billing, returns quarantine, and multi-tenant SaaS oversight."),
            ("Quality Philosophy", "Built around TQM's preventive core: stop defects at the source (Poka-Yoke) instead of discovering expired drugs, over-MRP pricing, or inventory shrinkage weeks later."),
            ("Service Quality Chain", "Unites Suppliers, Inventory Managers, Pharmacists, Cashiers, Store Owners, Patients, and Platform Admins inside one auditable ledger."),
            ("Evidence Discipline", "Distinguishes live verified safeguards from partial controls (POS Rx warning-only, Z-Report UI disconnect, partial delivery) and planned Phase-2 enhancements."),
        ],
        header_color=C_NAVY, font_size=10.5,
    )
    add_card(
        s2, 6.78, 2.32, 6.10, 4.62,
        "Supporting Architecture Context (15% Technical Foundation)",
        [
            ("3-Tier Architecture", "CustomTkinter accessible desktop client -> HTTP/JSON APIClient -> FastAPI REST backend -> Service/Repository layers -> PostgreSQL / SQLAlchemy (31 tables)."),
            ("Multi-Tenant Isolation", "Each pharmacy operates in an isolated tenant slice (pharmacy_id enforced server-side from database user records, never client claims)."),
            ("Security & Traceability", "PBKDF2-HMAC-SHA256 (310k iterations), JWT sessions tracked in user_sessions for instant logout revocation, plus AuditLog & StockMovement ledgers."),
            ("Dedicated TQM & Governance Modules", "Built-in TQMRecord audit/CAPA tracker, Policy SOP repository (Cold Chain, FEFO, Schedule H, HIPAA), and Q12 Accessibility Manager."),
        ],
        header_color=C_TEAL, font_size=10.5,
    )

    # =========================================================================
    # SLIDE 3: PROBLEM STATEMENT — TRADITIONAL PHARMACY CHALLENGES
    # =========================================================================
    s3 = add_content_slide(
        prs, 3, "1. Problem Statement",
        "Operational & Quality Failures in Traditional Manual Pharmacies",
        "Why unstructured registers, spreadsheets, and disconnected billing tools create unacceptable clinical and financial defects",
    )
    prob_rows = [
        ["Inventory & Expiry Mismanagement", "Untracked shelf lots lead to stock-outs on critical drugs, silent hoarding, and accidental sale of expired batches.", "Patient toxicity, regulatory license risk, working-capital expiry write-offs (FM-05, FM-07, FM-13)."],
        ["Clinical & Prescription Hazards", "Schedule H drugs dispensed casually over the counter; handwritten Rx illegible; patient drug allergies forgotten during busy rushes.", "Wrong strength (LASA), allergic reactions, non-compliance with Drugs & Cosmetics Act (FM-08, FM-09, FM-11)."],
        ["Billing, MRP & Cash Leakage", "Manual rate lookups risk charging above printed MRP, granting unauthorized staff discounts, or double-billing on glitches.", "Patient mistrust, statutory price-control penalties, un-reconciled register variances (FM-14, FM-15)."],
        ["Procurement & Supplier Chaos", "Verbal/paper purchase orders cause partial deliveries, unverified pricing, accepted short-expiry lots, and unpaid ledger disputes.", "Disputed distributor invoices and phantom inventory upon goods receipt (FM-01, FM-03, FM-04)."],
        ["Return & Service Contamination", "Returned strips placed straight back on saleable shelves; fragmented manual customer queues and ad-hoc credit books.", "Cross-contamination, compromised sub-potent stock resold, delayed dispute handling (FM-18)."],
        ["Zero Centralized Governance", "No cross-branch oversight, mixed platform vs. store accounting, weak role barriers, and zero disaster-recovery backups.", "Inability to measure quality KPIs or audit who altered stock/prices (FM-19, FM-20, FM-22)."],
    ]
    add_styled_table(
        s3, 0.45, 1.12, 12.43, 5.78,
        ["Quality Pathology Domain", "Traditional Manual Pharmacy Failure Pattern", "Cost of Poor Quality (COPQ) & FMEA Exposure"],
        prob_rows,
        col_widths_in=[3.0, 4.9, 4.53],
        font_size=10.0, hdr_size=10.5, hdr_color=C_NAVY,
    )

    # =========================================================================
    # SLIDE 4: PROJECT OBJECTIVES (TQM PERSPECTIVE)
    # =========================================================================
    s4 = add_content_slide(
        prs, 4, "1. Objectives",
        "Project Objectives Framed Around Total Quality Management (TQM)",
        "Nine operational quality goals aligning patient safety, zero-defect error prevention, and stakeholder trust",
    )
    objs = [
        ("1. Clinical Zero-Defect Safety", "Block expired batch intake/dispensing (<today), track 180-day Rx validity, and segregate returned stock in Quarantine before restock.", C_NAVY),
        ("2. Operational Accuracy & MRP Lock", "Enforce DB non-negative stock constraints, immutable StockMovement ledgers, idempotent invoices, MRP caps & Cashier price locks.", C_TEAL),
        ("3. Standardized Role Workflows", "Eliminate role ambiguity via 7 least-privilege RBAC roles and standardized SOP policies (Cold Chain, FEFO, Schedule H, HIPAA).", C_BLUE_HDR),
        ("4. Data Validation (Poka-Yoke)", "Enforce exact 10-digit Indian mobile numbers globally across UI keystrokes & APIs, plus duplicate-safe Patient Portal auto-linking.", C_TEAL),
        ("5. End-to-End Traceability", "Capture actor, entity, previous vs. after stock balance, FEFO override reason, and audit timestamps across critical transactions.", C_NAVY),
        ("6. Financial & SaaS Clarity", "Strictly isolate Super Admin TQM platform fee earnings from pharmacy retail sales; calculate itemized GST, P&L & net refunds.", C_BLUE_HDR),
        ("7. Stakeholder Coordination", "Synchronize suppliers (Distributor Portal PO confirmations) and patients (Portal Rx upload, orders & tickets) transparently.", C_NAVY),
        ("8. Accessibility & Inclusive UX", "Achieve Q12 accessibility via live font scaling, high-contrast Light/Dark palettes, explicit form labels & keyboard navigation.", C_TEAL),
        ("9. Continuous CQI Foundation", "Embed TQMRecord CAPA tracking, portable SQL/JSON backup verification, and honest gap analysis to drive ongoing PDCA cycles.", C_BLUE_HDR),
    ]
    for idx, (otitle, odesc, col) in enumerate(objs):
        r, c = divmod(idx, 3)
        add_card(s4, 0.45 + c * 4.22, 1.12 + r * 1.98, 4.00, 1.82, otitle, [odesc], header_color=col, font_size=9.8, header_height=0.34)

    # =========================================================================
    # SLIDE 5: EXISTING VS PROPOSED + ACTUAL VERIFIED IMPLEMENTATION STATUS
    # =========================================================================
    s5 = add_content_slide(
        prs, 5, "1. System Reality Audit",
        "Existing Manual Practices vs. MediCare PMS: Honest Verification Matrix",
        "Code-verified differentiation across Fully Implemented, Partially Implemented, Schema-Only, and Planned features",
    )
    comp_rows = [
        ["Expired Drug Control", "Manual visual shelf spot-check", "API + DB Expiry Block (<=today GRN, <today POS)", "Fully Implemented & Verified"],
        ["FEFO Stock Rotation", "Informal staff memory at counter", "Inventory FEFO sort + POS FEFO_OVERRIDE AuditLog (Soft audit, no PIN)", "Partially Implemented"],
        ["Schedule H / Rx Control", "Paper register lookup after sale", "180d Pharmacist Verify gate; POS logs RX_UNLINKED_WARNING (No hard block)", "Partially Implemented"],
        ["Allergy & DDI Screening (CDSS)", "Pharmacist memory / paper card", "Allergies text stored & hidden from Cashiers; NO runtime alert engine", "Not Implemented"],
        ["POS Billing, MRP & Returns", "Manual calculator; uninspected returns", "Idempotent POS, MRP cap, Cashier price lock, Quarantined return inspect", "Fully Implemented & Verified"],
        ["Customer Credit / Udhar Khata", "Informal handwritten khata notebook", "Per-sale balance_due & Patient outstanding balance view; NO lump-sum Khata pay ledger", "Partially Implemented"],
        ["Supplier Returns (Purchase Ret)", "Ad-hoc phone return notes", "Manual reduce_stock only; NO dedicated Purchase Return / Debit Note module", "Not Implemented"],
        ["Delivery Management", "Phone call updates to drivers", "Inbound wholesale PO dispatch/expected_delivery_date ONLY; NO patient OTP delivery", "Partially Implemented"],
        ["Financial Reports & Z-Report", "End-of-month manual tallying", "P&L, CSV & Revenue Separation live; Cash Closing Z-Report API exists but UI disconnected", "Partially Implemented"],
        ["Persistent Notification Center", "Verbal sticky-note reminders", "notifications table exists, but notification_service.py is 0 bytes (uses live metric poll)", "Schema Only"],
    ]
    add_styled_table(
        s5, 0.45, 1.10, 12.43, 5.82,
        ["Pharmacy Capability", "Traditional Manual State", "Current Codebase Verification (2026-12-15)", "Actual Status"],
        comp_rows,
        col_widths_in=[2.55, 2.75, 5.13, 2.00],
        font_size=9.0, hdr_size=9.5, center_cols={3}, status_cols={3},
    )

    # =========================================================================
    # SLIDE 6: STAKEHOLDER IDENTIFICATION (SH-01 .. SH-10)
    # =========================================================================
    s6 = add_content_slide(
        prs, 6, "2. Stakeholders",
        "Complete Stakeholder Identification & Role Verification Against Codebase",
        "Consistent SH-01..SH-10 taxonomy separating active RBAC users, consolidated roles, external non-users, and gaps",
    )
    id_rows = [
        ["SH-01", "Super Admin", "Internal System User", "super_admin", "Platform operator: pharmacies, SaaS licenses, separated platform revenue & system audit."],
        ["SH-02", "Pharmacy Owner", "Internal System User", "owner (alias admin)", "Store proprietor (absorbs Pharmacy Manager & Store SysAdmin): P&L, RBAC, SOPs, TQM & backups."],
        ["SH-03", "Registered Pharmacist", "Internal System User", "pharmacist", "Clinical gatekeeper: Rx verification/dispensing, patient history, allergies, return quarantine."],
        ["SH-04", "Inventory Manager", "Internal System User", "inventory_manager", "Supply controller: lots, expiry alerts, Purchase Orders, atomic GRN & stock adjustments."],
        ["SH-05", "Cashier / POS Staff", "Internal System User", "cashier", "Counter operator: POS billing, tenders, PDF receipts & personal shift transactions."],
        ["SH-06", "Patient / Customer", "External Portal User", "customer", "End recipient: login self-registration, profile, Rx upload, orders & support tickets."],
        ["SH-07", "Wholesale Supplier", "External Portal User", "supplier", "B2B distributor: PO acceptance/dispatch dates, supplied catalog & payment ledger."],
        ["SH-08", "Prescribing Physician", "External Non-User", "Referenced Entity", "Writes Rx (doctor_name, doctor_license stored on prescriptions); no system login."],
        ["SH-09", "Drug & Tax Regulator", "External Governance", "Compliance Body", "Audits Schedule H, MRP, expired quarantine, GST/HSN invoices & tamper-evident AuditLogs."],
        ["SH-10", "Home Delivery Courier", "Gap / Unimplemented", "NOT IMPLEMENTED", "No delivery_personnel role, deliveries table, or OTP handover exists (inbound PO tracking only)."],
    ]
    add_styled_table(
        s6, 0.45, 1.12, 12.43, 5.78,
        ["ID", "Stakeholder", "Classification", "Codebase RBAC Role", "Verified Scope & Role Consolidation Note"],
        id_rows,
        col_widths_in=[0.85, 2.25, 1.95, 1.85, 5.53],
        font_size=9.2, hdr_size=9.8, center_cols={0, 2, 3}, status_cols={2, 3},
    )

    # =========================================================================
    # SLIDE 7: STAKEHOLDER RELATIONSHIP DIAGRAM
    # =========================================================================
    s7 = add_content_slide(
        prs, 7, "2. Stakeholder Ecosystem",
        "Stakeholder Relationship Network & Mutual Quality Dependencies",
        "How operational actions in one stakeholder panel immediately govern clinical safety, stock accuracy, or trust in another",
    )
    s7.shapes.add_picture(img_paths["network"], Inches(1.42), Inches(1.02), height=Inches(4.94))
    add_card(
        s7, 0.45, 6.04, 12.43, 0.96,
        "Key Cross-Stakeholder Quality Interdependencies",
        [
            ("Upstream -> Downstream Quality", "Inventory Manager's GRN batch expiry discipline & Pharmacist's Rx verification directly safeguard Cashier checkout & Patient health; Owner RBAC locks prevent cross-role interference; missing B2C Delivery breaks last-mile visibility."),
        ],
        header_color=C_NAVY, font_size=9.5, header_height=0.28,
    )

    # =========================================================================
    # SLIDE 8: DETAILED STAKEHOLDER ANALYSIS PART 1 (INTERNAL SH-01..SH-05)
    # =========================================================================
    s8 = add_content_slide(
        prs, 8, "2. Stakeholder Matrix",
        "Detailed Stakeholder Analysis — Internal Operations (SH-01 to SH-05)",
        "Expectations, operational pain points, quality contribution, dissatisfaction risks & KPIs",
    )
    int_rows = [
        ["SH-01\nSuper Admin", "Multi-tenant governance, subscriptions & platform fees", "Clean tenant isolation; true SaaS revenue (not store sales)", "Historical sales-in-revenue mix (solved); demo clutter", "System Revenue Reconciliation Rate; Tenant Uptime"],
        ["SH-02\nPharmacy Owner", "P&L, staff RBAC, catalog, SOP policies & DB backups", "Profit clarity, zero theft/shrinkage, audit readiness", "Cash closing Z-Report not in UI; no dedicated Khata UI", "Net Profit Margin; Inventory Accuracy Rate; Audit Closure %"],
        ["SH-03\nPharmacist", "Rx verification, patient safety & return quarantine review", "Clear patient allergies & blocked unsafe Rx/batches", "No automated CDSS allergy/DDI; POS Rx log-only", "Rx Verification Turnaround; Clinical Intervention / Safety Block Rate"],
        ["SH-04\nInventory Mgr", "Batches, POs, GRN intake, FEFO & cycle-count adjusts", "Zero phantom stock, timely low-stock POs, <expiry waste", "Passive alerts (no auto-PO); no <60d GRN shelf gate", "Expiry Wastage %; Stock-Out Rate; GRN Discrepancy %"],
        ["SH-05\nCashier", "POS billing, discounts, tender capture & shift history", "Sub-second checkout, locked pricing, error-free receipts", "Cost/clinical fields hidden (intentional); no UI Z-Report", "Billing Accuracy Rate; Average Checkout Time; Drawer Variance"],
    ]
    add_styled_table(
        s8, 0.45, 1.12, 12.43, 5.78,
        ["Stakeholder", "Responsibilities & Contribution", "Quality Expectations & System Fulfillment", "Pain Points / Dissatisfaction Risks", "Measurement KPIs"],
        int_rows,
        col_widths_in=[1.45, 2.55, 3.05, 2.95, 2.43],
        font_size=9.2, hdr_size=9.8, hdr_color=C_NAVY,
    )

    # =========================================================================
    # SLIDE 9: EXTERNAL STAKEHOLDERS (SH-06..SH-10) + POWER-INTEREST SCATTER
    # =========================================================================
    s9 = add_content_slide(
        prs, 9, "2. Stakeholder Matrix",
        "External Stakeholder Analysis (SH-06 to SH-10) & Power–Interest Matrix",
        "Combining external stakeholder requirements with formula-verified Power (1–5) vs. Interest (1–5) prioritization",
    )
    ext_rows = [
        ["SH-06\nPatient", "Self-reg, Rx upload, orders & support; safe authentic drugs", "No live delivery tracker/OTP; no allergy popup", "CSAT; Complaint Time; 0% 403 Errors"],
        ["SH-07\nSupplier", "PO confirmations, delivery ETAs & invoice settlement tracking", "Portal ledger hardcodes 'Settled'; no Purchase Return", "PO Response SLA; On-Time GRN %"],
        ["SH-08\nPhysician", "Issued Rx executed faithfully with license traceability", "No e-prescribing portal; manual Rx transcription", "Incomplete Rx Flag %; Dispense Fidelity"],
        ["SH-09\nRegulator", "Expired quarantine, MRP compliance, GST & Schedule H logs", "POS allows unlinked Rx w/ warning; manual cold log", "Audit Findings; 0 Expired Sales"],
        ["SH-10\nDelivery (Gap)", "Clear drop address, 10-digit mobile & OTP proof (Proposed)", "Role, table, UI & OTP completely unimplemented", "Delivery Success % (Phase-2 Proposed)"],
    ]
    add_styled_table(
        s9, 0.45, 1.12, 6.75, 5.75,
        ["External", "Expectations & Value Role", "Current Friction / Gaps", "Quality KPIs"],
        ext_rows,
        col_widths_in=[1.15, 2.05, 2.05, 1.50],
        font_size=8.8, hdr_size=9.2, hdr_color=C_BLUE_HDR,
    )
    s9.shapes.add_picture(img_paths["power_interest"], Inches(7.32), Inches(1.22), width=Inches(5.55))

    # =========================================================================
    # SLIDE 10: WORKFLOW A — SUPER ADMIN (SH-01)
    # =========================================================================
    add_workflow_slide(
        prs, 10, "3. Workflows — SH-01",
        "Stakeholder Workflow A: Super Admin (Platform & SaaS Governance)",
        "End-to-end platform onboarding, subscription control, separated TQM revenue reconciliation & cross-tenant auditing",
        [
            ("1. Authenticate", "DB-verified super_admin JWT login + JTI session", "ok"),
            ("2. Dashboard KPI", "Filter Today/Week/Month/Year/All Time metrics", "ok"),
            ("3. Onboard / Status", "Register pharmacy & owner; toggle Active/Suspended", "ok"),
            ("4. Fee & License", "Track PlatformFeeTransaction (Paid/Pending/Refund)", "ok"),
            ("5. Tickets & Audit", "Reply to tenant tickets & inspect global AuditLog", "ok"),
        ],
        [
            ("Objective", "Govern all tenant pharmacies on the SaaS platform with strict billing integrity and zero cross-tenant data bleed."),
            ("Starting Point", "Super Admin authenticates via POST /api/v1/auth/login; global role resolved strictly from PostgreSQL."),
            ("Input -> Output", "Pharmacy onboarding details, license plans & fee entries -> Isolated pharmacy tenant, active owner credentials, net System Revenue & audit entries."),
            ("Quality Checkpoints", "10-digit mobile validation on owner phone; pharmacy status enforcement blocking suspended tenants on API requests; System Revenue strictly excludes pharmacy retail sales."),
            ("Expected Outcome", "Clean multi-tenant governance where TQM platform earnings match confirmed paid/refunded subscription/registration fees."),
        ],
        [
            ("Possible Errors", "Co-mingling retail medicine sales into SaaS revenue (recently resolved); accidental suspension of an active dispensary; demo/test tenant data distortion."),
            ("Key Risk Points", "FM-20 (SaaS financial misreporting, RPN=32 Controlled) & FM-22 (Data leakage/loss, RPN=18 Controlled). Test baseline noted 1 revenue test hit ₹50 MRP ceiling check."),
            ("Verification Evidence", "super_admin_service.py (calculate_platform_revenue_metrics), super_admin_view.py date filters & 3/4 tests in test_super_admin_system_revenue.py."),
            ("Improvement Opportunity", "Automate SaaS subscription invoice PDF receipts, automated renewal reminders via NotificationService, and keep Piyush Lala / prod DB cleanup automated."),
        ],
        right_hdr_color=C_NAVY,
    )

    # =========================================================================
    # SLIDE 11: WORKFLOW B — PHARMACY OWNER (SH-02)
    # =========================================================================
    add_workflow_slide(
        prs, 11, "3. Workflows — SH-02",
        "Stakeholder Workflow B: Pharmacy Owner / Store Admin (Business & Quality Control)",
        "Holistic retail P&L monitoring, employee RBAC management, SOP governance, TQM CAPA oversight & DB backups",
        [
            ("1. Executive P&L", "Inspect revenue, expenses, margin & staff log", "ok"),
            ("2. Staff & RBAC", "Create/toggle users across tenant roles cleanly", "ok"),
            ("3. Master Catalog", "Govern medicines (MRP/GST/Rx), suppliers & credit", "partial"),
            ("4. TQM & SOPs", "Create CAPA incidents & manage pharmacy Policies", "ok"),
            ("5. Backup/Verify", "Run pg_dump/JSON backup & test safe restore", "ok"),
        ],
        [
            ("Objective", "Operate a financially sustainable, legally compliant pharmacy with complete visibility over staff, inventory capital, and quality CAPAs."),
            ("Starting Point", "Owner signs in -> lands on Executive Business Dashboard (/api/v1/owner/dashboard) scoped to owner's pharmacy_id."),
            ("Input -> Output", "Operating expenses, employee onboarding forms, CAPA records, SOP edits & backup triggers -> Live P&L, RBAC accounts, Governance SOPs & verified DB backups."),
            ("Quality Checkpoints", "Strict tenant isolation (`resolve_tenant_pharmacy_id`); employee creation blocked from escalating to super_admin; mobile regex validation; verified non-destructive JSON restore."),
            ("Expected Outcome", "Transparent margin accountability, controlled staff privileges, up-to-date SOP compliance, and resilient disaster recovery."),
        ],
        [
            ("Possible Errors", "Over-permissive role assignments; unlogged manual expenses distorting P&L; stale SOP policies left unreviewed; failing to balance shift Z-Report cash."),
            ("Key Risk Points", "FM-19 (Unauthorized stock manipulation, RPN=42) & FM-21 (Shift Cash Closing Z-Report UI disconnect, RPN=144 High). Customer credit balance_due lacks lump-sum Khata settlement UI."),
            ("Improvement Opportunities", "1) Wire Daily Cash Closing Z-Report card into Owner/Reports UI; 2) Add Customer Udhar/Credit payment ledger; 3) Automate scheduled daily encrypted off-site backups."),
            ("Traceability Link", "PMS-REQ-17, PMS-REQ-19, PMS-REQ-20, PMS-REQ-21 (owner_service.py, backup.py, tqm_service.py, policy_service.py)."),
        ],
        right_hdr_color=C_TEAL,
    )

    # =========================================================================
    # SLIDE 12: WORKFLOW C — REGISTERED PHARMACIST (SH-03)
    # =========================================================================
    add_workflow_slide(
        prs, 12, "3. Workflows — SH-03",
        "Stakeholder Workflow C: Registered Pharmacist (Clinical Verification & Quarantine)",
        "Prescription validation lifecycle, patient clinical review, quarantine return inspection & clinical quality audits",
        [
            ("1. Rx Queue Review", "Inspect Pending Rx: doctor, license, diagnosis", "ok"),
            ("2. Safety & Allergy", "Review patient history (Manual allergy check only)", "gap"),
            ("3. Verify / Reject", "180-day expiry guard -> Verify or Reject w/ reason", "ok"),
            ("4. Clinical Dispense", "Release Verified Rx / link Rx to POS billing", "partial"),
            ("5. Quarantine Inspect", "Inspect SalesReturnItem -> Approve Restock/Dispose", "ok"),
        ],
        [
            ("Objective", "Guarantee every regulated medicine dispensed matches an unexpired, clinically safe prescription and prevent tainted returned stock reuse."),
            ("Starting Point", "Pharmacist opens Clinical Station -> loads Pending Prescriptions Queue & Patient Medication Profiles (allergies visible strictly to Pharmacist/Owner)."),
            ("Input -> Output", "Patient Rx, doctor registration, allergy text, or Quarantined return item -> Verified/Rejected/Dispensed status, restocked valid lot or Disposed loss movement + AuditLog."),
            ("Quality Checkpoints", "Hard block on verifying/dispensing expired (>180d) or Rejected Rx (pharmacist_service.py); Quarantine inspection hard-blocks restocking expired returned lots (billing_service.py:749)."),
            ("Expected Outcome", "Traceable pharmacist clinical sign-off and zero compromised returned medicines re-entering active shelves."),
        ],
        [
            ("Possible Errors", "Overlooking allergy notes in busy queue; transcribing LASA drug strengths wrongly; billing Rx-only drugs without linking Verified Rx ID."),
            ("Critical Clinical Gaps", "FM-09 (CRITICAL RPN=400, S=10): Automated CDSS Allergy & Drug-Drug Interaction alerts are NOT IMPLEMENTED. FM-11 (CRITICAL RPN=270, S=9): POS permits unlinked Rx sales with warning log only."),
            ("Additional Risk", "FM-08 (Expired/incomplete Rx, RPN=81) & FM-10 (LASA strength selection risk, RPN=180 High)."),
            ("CAPA Priority Action", "1) Build real-time CDSS allergy/ingredient matcher + DDI check; 2) Enforce mandatory Verified prescription_id hard-stop on prescription_required=True POS sales."),
        ],
        right_hdr_color=C_RED_FG,
    )

    # =========================================================================
    # SLIDE 13: WORKFLOW D — CASHIER / POS OPERATOR (SH-05)
    # =========================================================================
    add_workflow_slide(
        prs, 13, "3. Workflows — SH-05",
        "Stakeholder Workflow D: Cashier / POS Operator (Counter Billing & Settlement)",
        "Fast, idempotent retail checkout enforced by MRP ceilings, locked pricing & automated tax/loyalty arithmetic",
        [
            ("1. Patient Lookup", "Search walk-in / registered customer (10-digit mob)", "ok"),
            ("2. Cart & Batch Pick", "Lookup SKU & active lots (FEFO soft-detected)", "partial"),
            ("3. Price & MRP Check", "Cashier unit price locked; unit_price <= MRP enforced", "ok"),
            ("4. Tender & Idemp.", "Cash/Card/UPI/Partial math + idempotency_key", "partial"),
            ("5. Receipt & Closing", "Generate GST PDF receipt & shift history", "partial"),
        ],
        [
            ("Objective", "Execute rapid, accurate front-counter checkout without violating MRP price caps, billing expired drugs, or creating duplicate bills."),
            ("Starting Point", "Cashier signs in -> opens POS Register (/api/v1/sales/cashier/dashboard); patient clinical allergies/wholesale cost intentionally masked by RBAC."),
            ("Input -> Output", "Medicine batch IDs, qty, customer phone, discount % (if permitted), tender amount & idempotency_key -> Atomic Sale + SaleItems + StockMovement(-qty) + PDF receipt."),
            ("Quality Checkpoints", "Expired batch <today hard-blocked; Cashier cannot edit unit selling price; MRP ceiling enforced; idempotency_key prevents duplicate billing; loyalty points auto-awarded."),
            ("Expected Outcome", "Consistent itemized GST receipts and real-time counter inventory deduction."),
        ],
        [
            ("Possible Errors", "Double-clicking Checkout (blocked by idempotency_key & disabled UI button); picking newer batch over FEFO; marking failed UPI transfer as Paid."),
            ("Key Risk Points", "FM-12 (FEFO override logged not blocked, RPN=60), FM-16 (Manual UPI/Card tender without gateway/UTR verify, RPN=140 High), FM-21 (Z-Report UI disconnect, RPN=144 High)."),
            ("Verified Control Strength", "FM-13 (Expired Sale RPN=10, S=10), FM-14 (Dup Billing RPN=24) & FM-15 (MRP Lock RPN=28) verified passing in test_billing.py & Scenario 02–05."),
            ("Improvement Opportunity", "Surface Daily Cash Closing (Z-Report) view in CashierView, add mandatory UTR/reference field on digital tenders, and prompt Rx linkage before Rx checkout."),
        ],
        right_hdr_color=C_BLUE_HDR,
    )

    # =========================================================================
    # SLIDE 14: WORKFLOW E — INVENTORY MANAGER (SH-04)
    # =========================================================================
    add_workflow_slide(
        prs, 14, "3. Workflows — SH-04",
        "Stakeholder Workflow E: Inventory Manager (GRN Receiving, FEFO & Stock Control)",
        "Wholesale PO initiation, atomic batch consignment receiving, expiry monitoring & movement-logged cycle adjustments",
        [
            ("1. Monitor Health", "Review low-stock, 30-day expiring & dead stock KPIs", "partial"),
            ("2. Raise PO / Buy", "Create wholesale PurchaseOrder to Pharmacy Supplier", "ok"),
            ("3. Atomic GRN Intake", "Verify lot #, cost, sell price & future expiry (>today)", "partial"),
            ("4. FEFO Lot Sort", "Maintain active shelf batches sorted earliest-first", "ok"),
            ("5. Adjust & Audit", "Execute adjust_stock / reduce_stock w/ mandatory reason", "ok"),
        ],
        [
            ("Objective", "Maintain >=99.5% physical-to-system lot accuracy, eliminate expired stock wastage, and ensure zero essential medicine stock-outs."),
            ("Starting Point", "Inventory Manager opens Inventory Control Dashboard (/api/v1/purchase-orders/inventory/dashboard)."),
            ("Input -> Output", "PO items, distributor consignments, batch lot metadata & cycle count corrections -> Active MedicineBatches + immutable StockMovement & AuditLog entries."),
            ("Quality Checkpoints", "All-or-nothing GRN pre-validation (zero partial-commit corruption); expired consignment rejection (expiry <= today); unique (medicine_id, batch_number); CheckConstraint quantity >= 0."),
            ("Expected Outcome", "Reliable warehouse valuation, lot traceability by supplier invoice, and early near-expiry visibility."),
        ],
        [
            ("Possible Errors", "Manual GRN qty/strength mis-entry; accepting 20-day short-expiry supplier stock; delaying reorders due to passive alert badges."),
            ("Key Risk Points", "FM-03 (Manual GRN mismatch, RPN=160 High), FM-04 (Short-expiry accepted without <60d gate, RPN=120 High), FM-07 (Stock-out from empty notification_service & manual POs, RPN=140 High)."),
            ("Verified Functional Gap", "Purchase Returns (returning expired/damaged lots back to Suppliers with Debit Notes) are NOT IMPLEMENTED; adjust_stock/reduce_stock used manually instead."),
            ("Improvement Opportunity", "Add configurable >=60-day GRN shelf-life block, auto-PO draft generator at reorder_level, notification_service implementation, and Purchase Return workflow."),
        ],
        right_hdr_color=C_BLUE_HDR,
    )

    # =========================================================================
    # SLIDE 15: WORKFLOW F — CUSTOMER / PATIENT (SH-06)
    # =========================================================================
    add_workflow_slide(
        prs, 15, "3. Workflows — SH-06",
        "Stakeholder Workflow F: Patient / Customer (Self-Service Portal & Retail Care)",
        "Self-registration, duplicate-safe profile linking, private medical history, Rx upload, credit visibility & returns",
        [
            ("1. Self-Register", "Login modal Register Patient Save button (10-dig mob)", "ok"),
            ("2. Auto Profile Link", "Duplicate-safe link to customer_id (Zero 403 error)", "ok"),
            ("3. Browse & Upload Rx", "View pharmacy catalog & submit doctor Rx details", "ok"),
            ("4. Order / Pay / Return", "Counter checkout, partial credit view & return request", "partial"),
            ("5. Support / Track", "Raise support tickets (B2C Delivery tracker GAP)", "gap"),
        ],
        [
            ("Objective", "Deliver safe medicines, frictionless onboarding, transparent billing/loyalty, and strict HIPAA-aligned privacy of patient health records."),
            ("Starting Point", "Patient clicks Register Patient from LoginView or accesses Customer Portal (/api/v1/customer-portal/dashboard)."),
            ("Input -> Output", "Patient details, validated 10-digit Indian phone, uploaded prescriptions & support messages -> Isolated customer profile, personal Rx history, itemized PDF invoices & support responses."),
            ("Quality Checkpoints", "Visible Save button + in-flight double-submit lock; MobileNumberEntry keystroke validation; ensure_user_customer_profile auto-heals legacy unlinked users without duplicates; customer_id isolation."),
            ("Expected Outcome", "Zero 403 login failures, verified 10-digit patient contact records, and complete isolation from other patients' medical profiles."),
        ],
        [
            ("Possible Errors", "Submitting malformed mobile numbers (now blocked globally); attempting duplicate registration (blocked cleanly); expecting online home-delivery tracking."),
            ("Service Gaps Affecting Patient", "1) FM-17 (CRITICAL RPN=280): Outbound home delivery tracking & OTP confirmation unimplemented; 2) Credit/Udhar balance_due viewable, but online/Khata lump-sum repayment absent; 3) No CSAT rating popup."),
            ("Clinical Safety Gap", "FM-09: Patient allergies stored in Customer profile do not trigger automated checkout warnings yet."),
            ("Improvement Opportunity", "Introduce Home Delivery Tracking + OTP, automated post-invoice micro-CSAT survey, and allergy warning alerts during ordering/dispensing."),
        ],
        right_hdr_color=C_TEAL,
    )

    # =========================================================================
    # SLIDE 16: WORKFLOW G — WHOLESALE SUPPLIER / DISTRIBUTOR (SH-07)
    # =========================================================================
    add_workflow_slide(
        prs, 16, "3. Workflows — SH-07",
        "Stakeholder Workflow G: Wholesale Supplier (B2B PO Fulfillment & Ledger)",
        "Scoped Distributor Portal workflow from Purchase Order receipt and dispatch commitment to GRN & settlement",
        [
            ("1. Portal Sign-In", "Scoped strictly to vendor's supplier_id orders", "ok"),
            ("2. Review PO Lines", "Inspect ordered medicines, quantities & cost prices", "ok"),
            ("3. Confirm / Ship", "Respond Confirmed/Shipped/Rejected + expected ETA", "ok"),
            ("4. Physical Dispatch", "Deliver consignment w/ batch lots & expiry dates", "partial"),
            ("5. Ledger Check", "View supplied lots & payment settlement status", "partial"),
        ],
        [
            ("Objective", "Eliminate procurement ambiguity by giving wholesale distributors real-time PO visibility, structured dispatch commitments, and accurate ledger tracking."),
            ("Starting Point", "Distributor logs in -> Distributor Portal (/api/v1/supplier-portal/dashboard) loads assigned POs."),
            ("Input -> Output", "PO confirmation status (Confirmed/Shipped/Rejected), quotation notes & expected_delivery_date -> Updated PO lifecycle state, supplied batch view & invoice ledger."),
            ("Quality Checkpoints", "RBAC enforces supplier_id scoping preventing vendor A from seeing vendor B's pricing; PO cannot be re-received once Received/Cancelled/Rejected."),
            ("Expected Outcome", "Predictable inbound stock arrivals, clear wholesale audit trails, and validated vendor phone numbers."),
        ],
        [
            ("Possible Errors", "Shipping near-expiry lots; price discrepancies between PO unit_cost and invoice; relying on portal ledger displaying inaccurate settlement state."),
            ("Verified Code Gaps", "1) supplier_portal_service.py:107 hardcodes payment_status='Settled' in get_payment_ledger instead of reading Purchase.payment_status/balance_due; 2) Purchase Returns module absent (damaged/expired return-to-vendor not tracked formally)."),
            ("Risk Link", "FM-01 (Pricing/ledger mismatch, RPN=100 High) & FM-04 (Short-expiry delivery, RPN=120 High)."),
            ("Improvement Opportunity", "Bind get_payment_ledger to real Purchase.payment_status + amount_paid, add Purchase Return Debit Notes, and compute Supplier OTIF (On-Time In-Full) Vendor Scorecards."),
        ],
        right_hdr_color=C_BLUE_HDR,
    )

    # =========================================================================
    # SLIDE 17: WORKFLOW H — DELIVERY WORKFLOW (PARTIALLY SOLVED STATUS)
    # =========================================================================
    s17 = add_content_slide(
        prs, 17, "3. Delivery Status (Partial)",
        "Delivery Workflow Analysis: PARTIALLY SOLVED / PARTIALLY IMPLEMENTED",
        "Honest scope separation: Inbound wholesale PO dispatch exists, while outbound patient home delivery remains unbuilt",
    )
    add_process_flow(
        s17, 1.08,
        [
            ("Wholesale PO Dispatch", "Supplier sets Shipped & ETA [EXISTS]", "ok"),
            ("Inbound Pharmacy GRN", "Inventory Mgr receives stock [EXISTS]", "ok"),
            ("Patient Order Packed", "Counter sale created [NO DELIVERY FLAG]", "partial"),
            ("Courier Assignment", "delivery_personnel role [NOT IMPLEMENTED]", "gap"),
            ("Transit & OTP Proof", "Status track + 4-digit OTP [NOT IMPLEMENTED]", "gap"),
        ],
    )
    add_card(
        s17, 0.45, 2.34, 4.00, 4.62,
        "1. What Is Partially Available Today",
        [
            ("Inbound B2B Wholesale Tracking", "PurchaseOrder schema includes status ('Pending' -> 'Confirmed' -> 'Shipped' -> 'Received') and expected_delivery_date."),
            ("Supplier Portal Dispatch", "Wholesale distributors enter quotation notes and expected delivery dates cleanly in SupplierPortalView."),
            ("Customer Order History View", "Patients can view completed/counter invoice history in Patient Portal ('My Orders & Invoices'), but purely as billing history—not physical shipment tracking."),
        ],
        header_color=C_TEAL, font_size=9.8,
    )
    add_card(
        s17, 4.66, 2.34, 4.00, 4.62,
        "2. What Remains Incomplete (Verified Gap)",
        [
            ("No Delivery Role in RBAC", "permissions.py defines zero delivery_personnel or courier role; main_window.py has zero courier screen."),
            ("No Shipment Data Model", "No deliveries table exists to track Packed -> Dispatched -> Out for Delivery -> Delivered -> Failed/Returned."),
            ("Zero Last-Mile Custody Controls", "No cold-chain transit packaging verification, no GPS/timestamp proof-of-delivery, and zero customer OTP handover confirmation (FM-17, RPN=280 Critical)."),
        ],
        header_color=C_RED_FG, font_size=9.8,
    )
    add_card(
        s17, 8.87, 2.34, 4.01, 4.62,
        "3. Satisfaction Impact & TQM Action Plan",
        [
            ("CSAT Risk", "Home-bound/elderly patients lack visibility on critical medication arrival; wrong-address drop risks severe privacy breach & clinical harm."),
            ("Control Gap", "Cash-on-Delivery (COD) & failed-delivery re-quarantine accountability cannot be closed without courier handover logs."),
            ("Future TQM Controls", "Implement deliveries schema, scoped courier RBAC, cold-chain dispatch checklist, SMS ETA via validated 10-digit mobile, and mandatory 4-digit OTP confirmation."),
        ],
        header_color=C_NAVY, font_size=9.8,
    )

    # =========================================================================
    # SLIDE 18: MASTER CROSS-FUNCTIONAL PROCESS MAP
    # =========================================================================
    s18 = add_content_slide(
        prs, 18, "3. Master Process Map",
        "End-to-End Pharmacy Value Stream & Quality Checkpoint Map (14 Stages)",
        "Traces physical medicine custody, financial flows, green verified Poka-Yoke gates & red/amber improvement points",
    )
    map_rows = [
        ["1–2. Supplier & PO Plan", "SH-04 / SH-07", "PO -> Supplier Portal Confirm", "Role scoping + unique PO #", "Passive reorder alerts; no auto-PO; hardcoded 'Settled' view"],
        ["3–4. Inbound GRN & Batch", "SH-04 / SH-07", "Consignment -> MedicineBatch", "All-or-nothing ACID; Expired (<=today) blocked", "No <60d shelf-life block; manual qty entry (no barcode)"],
        ["5–6. Storage & Replenish", "SH-04 / SH-02", "Active lots -> Stock alerts", "quantity >= 0 constraint; FEFO sort", "NotificationService file empty; no scheduled cycle counts"],
        ["7–8. Rx Verify & CDSS", "SH-03 / SH-08", "Pending Rx -> Verified Rx", "180d expiry block; Pharmacist-only verify", "CDSS Allergy/DDI engine NOT IMPLEMENTED (RPN 400)"],
        ["9–10. POS Dispense & Pay", "SH-05 / SH-03", "Verified Lot -> Sale + PDF", "Expired (<today) hard-block; MRP lock; Idempotency", "Schedule H Rx warning-only (no block); manual UPI confirm"],
        ["11. Outbound Delivery", "SH-06 / SH-10", "Counter pickup ONLY today", "Wholesale PO ETA only", "B2C courier role, tracking & OTP NOT IMPLEMENTED (RPN 280)"],
        ["12. Returns & Quarantine", "SH-06 / SH-03", "SalesReturn -> Inspect", "Mandatory Quarantine; no over-return; expired no-restock", "Purchase Returns (return-to-supplier debit notes) absent"],
        ["13–14. Reports, SaaS & Audit", "SH-02 / SH-01", "P&L, System Rev, Backup", "Separated Platform Fees; AuditLog; JSON/SQL restore", "Z-Report cash closing API exists but disconnected from UI"],
    ]
    add_styled_table(
        s18, 0.45, 1.12, 12.43, 5.78,
        ["Value Chain Stages", "Owners", "Primary Transformation", "Verified Quality Gates (Live)", "Identified Control Gaps (CAPA)"],
        map_rows,
        col_widths_in=[2.15, 1.35, 2.30, 3.30, 3.33],
        font_size=8.9, hdr_size=9.5, hdr_color=C_NAVY,
    )
