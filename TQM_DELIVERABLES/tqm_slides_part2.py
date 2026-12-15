"""
Slides 19–38 of Pharmacy_Management_System_Complete_TQM_Analysis.pptx:
- Section D: VOC, CTQ Tree, Visual House of Quality (QFD) & Calculations (Slides 19–23)
- Section E: 8 Core TQM Principles & PDCA Continuous Improvement Loop (Slides 24–26)
- Section F: Quality Tools, Fishbone RCA, 5-Whys, Pareto, FMEA & QA/QC (Slides 27–31)
- Section G: KPI Framework, Gap Analysis, Quality Assessment, Roadmap & Conclusion (Slides 32–38)
"""
from __future__ import annotations

from pptx.util import Inches

from tqm_slide_helpers import (
    C_AMBER_FG,
    C_BLUE_HDR,
    C_NAVY,
    C_RED_FG,
    C_TEAL,
    add_card,
    add_content_slide,
    add_kpi_tile,
    add_process_flow,
    add_styled_table,
)


def build_part2(prs, img_paths: dict) -> None:
    # =========================================================================
    # SLIDE 19: VOICE OF CUSTOMER (VOC)
    # =========================================================================
    s19 = add_content_slide(
        prs, 19, "4. Voice of Customer",
        "Voice of Customer (VOC) Expectations & Dissatisfaction Analysis",
        "Analytical VOC matrix (clearly distinguished from primary live survey telemetry, which is not yet collected)",
    )
    voc_rows = [
        ["Patients (SH-06)", "Safe non-expired drugs; exact MRP; quick Rx bills; allergy check; clear delivery updates; private history.", "403 login barriers (Solved), missing home delivery tracker, zero allergy warnings, long queue waits."],
        ["Pharmacists (SH-03)", "Complete Rx/doctor details; automated allergy & interaction flags; instant medication history; quarantine control.", "No automated CDSS screen; Cashiers can sell Rx-required items with warning-only audit log."],
        ["Inventory Mgrs (SH-04)", "Accurate lot counts; early low-stock triggers; fast atomic GRN; clear short-expiry rejection at dock.", "No auto-PO generation; notification_service empty; short-expiry (<60d) slips past GRN."],
        ["Cashiers (SH-05)", "Sub-second SKU lookup; duplicate-safe checkout; exact tax/change math; clear shift cash drawer totals.", "Daily Cash Closing Z-Report API not wired to UI; manual UPI verification without UTR ref."],
        ["Owners & Super Admin", "Zero theft/shrinkage; clean P&L; separated SaaS vs. store revenue; verified backups & SOP audit logs.", "Dedicated Khata credit payment UI absent; Z-Report disconnected in Reports UI."],
        ["Suppliers (SH-07)", "Clear digital POs; transparent dispatch confirmations; accurate invoice balance visibility.", "Supplier Portal ledger shows hardcoded 'Settled'; Purchase Return workflow missing."],
    ]
    add_styled_table(
        s19, 0.45, 1.12, 12.43, 4.40,
        ["Stakeholder Group", "Core Voice of Customer Expectations (Analytical)", "Key Dissatisfaction Triggers / Quality Friction"],
        voc_rows,
        col_widths_in=[2.15, 5.20, 5.08],
        font_size=9.2, hdr_size=9.8, hdr_color=C_NAVY,
    )
    add_card(
        s19, 0.45, 5.66, 12.43, 1.32,
        "Proposed VOC Validation & Feedback Mechanism (Replacing Analytical Assumptions With Live Data)",
        [
            ("Honesty Note", "Zero historical customer survey scores exist in the repository; all VOC ratings in QFD are analytical estimates derived from pharmacy domain risks."),
            ("Proposed Collection Loop", "1) 1-click post-invoice CSAT/NPS prompt on Patient Portal & PDF QR; 2) Categorized SupportTicket root tagging; 3) Monthly Pareto review of complaints inside TQMRecord."),
        ],
        header_color=C_TEAL, font_size=9.6, header_height=0.30,
    )

    # =========================================================================
    # SLIDE 20: CRITICAL TO QUALITY (CTQ) TREE
    # =========================================================================
    s20 = add_content_slide(
        prs, 20, "4. CTQ Decomposition",
        "Critical to Quality (CTQ) Tree: Customer Needs -> Measurable Specs",
        "Translates broad stakeholder expectations into 4 core quality drivers and 12 verifiable pharmacy specifications",
    )
    s20.shapes.add_picture(img_paths["ctq"], Inches(0.45), Inches(1.08), width=Inches(12.43))
    add_card(
        s20, 0.45, 6.26, 12.43, 0.72,
        "CTQ Governance Principle",
        ["Each CTQ leaf maps directly to a House of Quality (HOW) engineering characteristic and KPI metric, separating [Live] verified controls from [Proposed/Gap] enhancements."],
        header_color=C_NAVY, font_size=9.5, header_height=0.26,
    )

    # =========================================================================
    # SLIDE 21: HOUSE OF QUALITY (HOQ) VISUAL MATRIX
    # =========================================================================
    s21 = add_content_slide(
        prs, 21, "5. House of Quality",
        "Quality Function Deployment (QFD): Visual House of Quality Matrix",
        "Consistent with House_of_Quality_Pharmacy_TQM.xlsx: 16 WHATs × 16 HOWs | Roof Correlations | Unavailable Benchmark Column",
    )
    s21.shapes.add_picture(img_paths["hoq"], Inches(0.84), Inches(1.02), height=Inches(5.96))

    # =========================================================================
    # SLIDE 22: QFD MATHEMATICAL CALCULATIONS & PRIORITY RANKING
    # =========================================================================
    s22 = add_content_slide(
        prs, 22, "5. QFD Calculations",
        "QFD Mathematical Methodology & Complete Technical Priority Ranking",
        "Absolute Score = SUM(Importance_i × Rel_ij)  |  Relative Priority % = Abs_j / 1,207 Total Matrix Mass",
    )
    add_card(
        s22, 0.45, 1.08, 12.43, 0.88,
        "Worked Formula Example — TR-05 (Rank #1, Abs = 157, 13.0%) & TR-06 (Rank #2, Abs = 141, 11.7%)",
        [
            ("Formula Logic", "TR-05 = (CR02: 5×3) + (CR03: 5×1) + (CR04: 5×9) + (CR07: 4×1) + (CR09: 5×3) + (CR10: 4×1) + (CR11: 3×3) + (CR12: 5×9) + (CR14: 4×3) + (CR15: 3×1) = 157  |  157 / 1,207 = 13.0%."),
        ],
        header_color=C_TEAL, font_size=9.2, header_height=0.28,
    )
    qfd_rows = [
        ["TR-05", "Multi-Tenant RBAC, JWT Revocation & PBKDF2 Auth", "Existing Verified", "157", "13.0%", "#1"],
        ["TR-06", "ACID Stock Movement Ledger & Return Quarantine Flow", "Existing Verified", "141", "11.7%", "#2"],
        ["TR-12", "Financial Analytics, Z-Report Cash Closing & Audit Logs", "Partial - UI Disconnected", "93", "7.7%", "#3"],
        ["TR-02", "FEFO Batch Ordering & Override PIN/Audit Gate", "Partial - Soft Audit", "85", "7.0%", "#4"],
        ["TR-07", "POS Idempotency Key, MRP Ceiling & Cashier Price Lock", "Existing Verified", "81", "6.7%", "#5"],
        ["TR-08", "Atomic PO/GRN Validation & Short-Expiry Gate", "Partial - Basic Expiry", "75", "6.2%", "#6"],
        ["TR-14", "Portable DB Backup, Restore Verify & TQM CAPA/SOPs", "Existing Verified", "71", "5.9%", "#7"],
        ["TR-01", "Expired Batch Hard-Block & DB Non-Negative Stock", "Existing Verified", "69", "5.7%", "#8"],
        ["TR-13", "Digital Payment UTR Reference & Refund Reconciliation", "Partial - Manual Tender", "69", "5.7%", "#8"],
        ["TR-10", "Global 10-Digit Mobile Validator & Auto Customer Link", "Existing Verified", "66", "5.5%", "#10"],
        ["TR-03", "Rx Verification Gate & Mandatory POS Rx Hard-Stop", "Partial - Audit Only", "60", "5.0%", "#11"],
        ["TR-04", "Automated CDSS Engine (Allergy & DDI Screening)", "Proposed Improvement", "60", "5.0%", "#11"],
        ["TR-11", "Separated Platform Fee Ledger & Date-Filtered Revenue", "Existing Verified", "57", "4.7%", "#13"],
        ["TR-09", "Reorder Threshold Alerts & Auto-PO Replenishment", "Partial - Alert Only", "48", "4.0%", "#14"],
        ["TR-16", "Q12 Accessibility Engine (Scale, Contrast, Keyboard)", "Existing Verified", "48", "4.0%", "#14"],
        ["TR-15", "Outbound Customer Delivery Tracking & OTP Proof", "Proposed Improvement", "27", "2.2%", "#16"],
    ]
    add_styled_table(
        s22, 0.45, 2.06, 12.43, 4.92,
        ["TR ID", "Technical / Operational Characteristic (HOW)", "Maturity Status", "Abs. Score", "Rel. %", "Rank"],
        qfd_rows,
        col_widths_in=[0.95, 5.75, 2.48, 1.15, 1.05, 1.05],
        font_size=8.2, hdr_size=9.0, center_cols={0, 2, 3, 4, 5}, status_cols={2},
    )

    # =========================================================================
    # SLIDE 23: QFD ROOF TRADE-OFFS, SYNERGIES & REALISTIC TARGETS
    # =========================================================================
    s23 = add_content_slide(
        prs, 23, "5. QFD Trade-Offs",
        "HOQ Correlation Roof Analysis: Synergies, Trade-Offs & Targets",
        "Balancing clinical hard-stops against POS transaction speed and prioritizing partial-to-full engineering transitions",
    )
    add_card(
        s23, 0.45, 1.12, 6.10, 3.30,
        "Strong Positive Synergies (++) Identified in Roof",
        [
            ("TR-01 + TR-02 + TR-06", "Blocking expired lots + FEFO picking + quarantine return checks form a closed clinical shield against sub-potent medicine exposure."),
            ("TR-03 + TR-04", "Embedding automated CDSS allergy/DDI screening inside Pharmacist Rx verification creates layered patient safety before counter billing."),
            ("TR-05 + TR-11", "Strict tenant RBAC keeps retail pharmacy sales 100% isolated from Super Admin TQM platform fee reporting."),
            ("TR-12 + TR-14", "Tamper-evident AuditLogs, Z-Reports, backups & CAPA registries establish inspection-ready regulatory evidence."),
        ],
        header_color=C_TEAL, font_size=9.6,
    )
    add_card(
        s23, 6.78, 1.12, 6.10, 3.30,
        "Key Architectural Trade-Offs (-) Managed Carefully",
        [
            ("TR-03 / TR-04 vs. TR-07 (Safety vs. Speed)", "Strict Rx hard-stops and live CDSS clinical warnings add verification clicks/latency during rush counter billing; solved via pre-verified Rx queuing."),
            ("TR-16 vs. TR-07 (Accessibility vs. Density)", "High-contrast 1.25x Q12 font scaling tightens multi-column POS tables; mitigated by ResponsiveGrid & horizontal layout adaptation."),
            ("TR-15 vs. TR-05 (Delivery Surface vs. Security)", "Adding mobile delivery endpoints increases external exposure; requires scoped courier tokens and short-TTL 4-digit OTPs."),
        ],
        header_color=C_AMBER_FG, font_size=9.6,
    )
    add_card(
        s23, 0.45, 4.56, 12.43, 2.40,
        "Evidence-Based Engineering Targets (Zero Unverified 100% Live Claims)",
        [
            ("Competitive Assessment Transparency", "Competitor benchmark columns are explicitly marked Unavailable (no external store dataset exists in repository)."),
            ("Verified Live Targets vs. Improvement Targets", "TR-05 (13/13 RBAC isolation tests pass), TR-01 (0 expired batch intake/sale in regression suite), TR-10 (0 403 linking errors). Proposed hardening targets: TR-03 >=100% Schedule H Rx block, TR-02 >=98% FEFO adherence via supervisor PIN, TR-08 >=60d GRN shelf-life check, and TR-12 Z-Report drawer variance <=0.1% once UI is connected."),
        ],
        header_color=C_NAVY, font_size=9.8,
    )

    # =========================================================================
    # SLIDE 24: CORE TQM PRINCIPLES APPLIED (1 TO 4)
    # =========================================================================
    s24 = add_content_slide(
        prs, 24, "6. TQM Principles",
        "Eight TQM Principles Applied to Pharmacy Operations (Part 1: Principles 1–4)",
        "Meaning, dispensary importance, concrete codebase implementation & performance indicators",
    )
    p1_rows = [
        ["1. Customer Focus", "Align every process with patient health, affordability & convenience.", "Direct life/safety stakes in dosing, expiry & privacy.", "MRP lock, 10-digit onboarding, auto-linked Portal, return quarantine, Q12 UI.", "CSAT (Proposed); 0 Over-MRP Bills; 0% 403 Errors"],
        ["2. Leadership & Commitment", "Management sets quality vision, resources & governance.", "Owner & Platform Admin drive compliance & ethics.", "Super Admin governance, Owner CAPA/SOP modules, separated platform billing.", "CAPA Closure %; SOP Policy Review Compliance"],
        ["3. Employee Involvement", "Empower all staff within accountable roles.", "Pharmacists, Inventory & Cashiers act as frontline quality gates.", "7 least-privilege RBAC panels tailored per workflow; activity & audit accountability.", "Staff Error Rate; Verified Rx SLA; Shift Balance"],
        ["4. Process-Centered Approach", "Manage end-to-end activities as linked value streams.", "Prevents gaps between GRN, Storage, Rx & POS billing.", "Atomic GRN -> StockMovement -> Rx Verify -> POS Idempotency -> Quarantine loop.", "GRN Turnaround; FEFO Adherence %; Quarantine SLA"],
    ]
    add_styled_table(
        s24, 0.45, 1.12, 12.43, 5.78,
        ["TQM Principle", "Definition & Core Meaning", "Pharmacy Importance", "Concrete Project Application & Examples", "Quality Indicators"],
        p1_rows,
        col_widths_in=[1.85, 2.35, 2.25, 3.68, 2.30],
        font_size=9.2, hdr_size=9.8, hdr_color=C_NAVY,
    )

    # =========================================================================
    # SLIDE 25: CORE TQM PRINCIPLES APPLIED (5 TO 8)
    # =========================================================================
    s25 = add_content_slide(
        prs, 25, "6. TQM Principles",
        "Eight TQM Principles Applied to Pharmacy Operations (Part 2: Principles 5–8)",
        "Sustaining improvement through unfabricated metrics, supply partnerships & integrated risk defense",
    )
    p2_rows = [
        ["5. Continuous Improvement", "Ongoing incremental (Kaizen) & breakthrough PDCA cycles.", "Pharmacy regulations, pathogens & risks evolve constantly.", "TQMRecord CAPA registry, regression testing (90/91 pass), Phase-2 CDSS & Delivery roadmap.", "Monthly RPN Reduction; Recurring Defect Count"],
        ["6. Evidence-Based Decisions", "Use verified, unfabricated factual metrics.", "Guessing stock or revenue risks bankruptcy or harm.", "Unfabricated TQM KPIs, P&L expenses, AuditLog forensics, separated SaaS revenue dates.", "Inventory Accuracy %; Revenue Reconciliation %"],
        ["7. Relationship Management", "Build mutually beneficial supplier & patient trust.", "Distributors supply shelf-life; patients return for chronic care.", "Supplier Portal PO confirmations, loyalty points, clinical patient history & support tickets.", "Supplier OTIF %; Patient Repeat Retention Rate"],
        ["8. Integrated Quality Mgmt", "Unify financial, clinical, security & UX controls.", "Isolated modules fail when POS ignores Inventory or Rx.", "Unified 31-table multi-tenant DB: Batch constraints + RBAC + Billing + Reports + Backups.", "Overall TQM Maturity; End-to-End Audit Pass Rate"],
    ]
    add_styled_table(
        s25, 0.45, 1.12, 12.43, 5.78,
        ["TQM Principle", "Definition & Core Meaning", "Pharmacy Importance", "Concrete Project Application & Examples", "Quality Indicators"],
        p2_rows,
        col_widths_in=[1.85, 2.35, 2.25, 3.68, 2.30],
        font_size=9.2, hdr_size=9.8, hdr_color=C_TEAL,
    )

    # =========================================================================
    # SLIDE 26: PDCA CYCLE — CONTINUOUS IMPROVEMENT
    # =========================================================================
    s26 = add_content_slide(
        prs, 26, "7. PDCA Cycle",
        "PDCA Cycle for Continuous Quality Improvement in Pharmacy Operations",
        "Visual closed improvement loop illustrated through one solved defect cycle and one active clinical CAPA cycle",
    )
    s26.shapes.add_picture(img_paths["pdca"], Inches(0.42), Inches(1.18), width=Inches(5.45))

    add_card(
        s26, 6.08, 1.12, 6.80, 2.82,
        "Verified PDCA Loop 1 (Completed): Patient Portal 403 & Mobile Validation",
        [
            ("PLAN", "Identified unlinked patient accounts (403 errors), missing Save button, and invalid phone inputs."),
            ("DO", "Implemented ensure_user_customer_profile auto-linking, visible Save button & global MobileNumberEntry / ^\\d{10}$ validation."),
            ("CHECK", "Verified end-to-end via pytest (test_bugfixes_and_validation.py UI, API & duplicate-prevention tests passing)."),
            ("ACT", "Standardized MobileNumberEntry across all forms & committed verified checks to codebase."),
        ],
        header_color=C_TEAL, font_size=9.4,
    )
    add_card(
        s26, 6.08, 4.10, 6.80, 2.86,
        "Active PDCA Loop 2 (Planned Next Cycle): Clinical Safety & Z-Report Gaps",
        [
            ("PLAN", "FMEA prioritized FM-09 (No CDSS, RPN=400), FM-11 (POS Rx Warning-Only, RPN=270), FM-17 (Delivery Gap, RPN=280) & FM-21 (Z-Report UI)."),
            ("DO", "Build allergy/composition matcher, toggle strict POS Rx hard-stop, wire get_cash_closing_summary to CashierView & add delivery OTP."),
            ("CHECK", "Measure Rx unlinked rate (-> 0%), drawer variance (<= 0.1%), CSAT pilot & regression test pass rate."),
            ("ACT", "Update Schedule H & Cold-Chain SOP policies, retrain counter/clinical staff & start next Kaizen sprint."),
        ],
        header_color=C_NAVY, font_size=9.4,
    )

    # =========================================================================
    # SLIDE 27: QUALITY TOOLS AND TECHNIQUES
    # =========================================================================
    s27 = add_content_slide(
        prs, 27, "8. Quality Tools",
        "Classic TQM Quality Management Tools & Techniques Applied",
        "Honest distinction between actively computed project tools and proposed/illustrative analytical tools",
    )
    tools_rows = [
        ["Process Flowcharts", "Visual step-by-step workflow & gate mapping", "Applied to all 8 stakeholder workflows (Slides 10–18).", "Active — Analytical"],
        ["Check Sheets", "Structured tallying of daily compliance / inspection events", "Policy SOP checks (Cold Chain 2x daily temp check; GRN batch expiry/qty intake checklist).", "SOP Defined / GRN Partial"],
        ["Ishikawa (Fishbone)", "6M cause-and-effect categorization for systemic defects", "Analyzes Clinical/Rx/Inventory control gaps across People, Process, Tech, Policy, Data, Measurement.", "Applied (Slide 28)"],
        ["Five Whys RCA", "Iterative root-cause drilling beyond surface symptoms", "Drilled 403 Patient Sync issue (solved) and POS Unlinked Schedule H risk (active CAPA).", "Applied (Slide 29)"],
        ["Pareto Analysis (80/20)", "Focuses limited remediation budget on the vital-few high drivers", "Highlights top RPN domains (Clinical CDSS/Rx, GRN/Delivery, POS Controls).", "Analytical / Illustrative"],
        ["Process FMEA & Heatmap", "Quantifies Severity × Occurrence × Detection risk scores", "22-mode workflow FMEA + S×O & S×D COUNTIFS Heatmaps in Workbook 3.", "Applied (Workbook 3)"],
        ["Control Charts (SPC)", "Tracks daily metric stability (UCL/LCL) to detect process drift", "Proposed for daily billing variance %, near-expiry loss & API latency once live history accrues.", "Proposed Improvement"],
        ["Benchmarking & Kaizen", "External comparison + continuous small staff improvements", "Internal TQM CAPA log drives Kaizen; external competitor benchmarks marked Unavailable cleanly.", "Internal Live / Benchmark Gap"],
    ]
    add_styled_table(
        s27, 0.45, 1.12, 12.43, 5.78,
        ["Quality Tool", "Core Purpose in TQM", "Practical Pharmacy Application in Project", "Evidence Classification"],
        tools_rows,
        col_widths_in=[2.35, 3.15, 4.88, 2.05],
        font_size=9.1, hdr_size=9.8, center_cols={3}, status_cols={3},
    )

    # =========================================================================
    # SLIDE 28: ROOT CAUSE ANALYSIS — FISHBONE DIAGRAM
    # =========================================================================
    s28 = add_content_slide(
        prs, 28, "8. Root Cause Analysis",
        "Ishikawa (Fishbone) 6M Root Cause Analysis: Clinical & Control Gaps",
        "Dissecting root causes behind residual clinical dispensing, inventory verification & closing reconciliation gaps",
    )
    s28.shapes.add_picture(img_paths["fishbone"], Inches(0.45), Inches(1.06), width=Inches(12.43))
    add_card(
        s28, 0.45, 6.22, 12.43, 0.76,
        "Diagnostic Synthesis",
        ["Root causes cluster around Process Enforcement (soft audit warnings instead of hard stops), Automation Gaps (absent CDSS & Delivery OTP), and UI Wiring Disconnects (Z-Report endpoint)."],
        header_color=C_NAVY, font_size=9.6, header_height=0.26,
    )

    # =========================================================================
    # SLIDE 29: FIVE WHYS + ILLUSTRATIVE PARETO CHART
    # =========================================================================
    s29 = add_content_slide(
        prs, 29, "8. 5-Whys & Pareto",
        "Five Whys Root Cause Drill-Down & Analytical Pareto (80/20) Exposure",
        "Combining deep causal drilling with 80/20 prioritization (Pareto reflects analytical FMEA weights, not live telemetry)",
    )
    add_card(
        s29, 0.45, 1.12, 6.05, 2.80,
        "5-Whys Case A (SOLVED): Patient Portal 403 Login Lockout",
        [
            ("Why 1", "Patient login succeeded via /auth/login but Portal API returned HTTP 403."),
            ("Why 2", "User row had role='customer' with customer_id = NULL."),
            ("Why 3", "Users created via general admin API bypassed customer row creation."),
            ("Why 4", "No automatic account-to-customer lookup/healing ran on login or portal access."),
            ("Why 5 (Root Fix)", "Added duplicate-safe ensure_user_customer_profile + login Save modal (Verified passing)."),
        ],
        header_color=C_TEAL, font_size=9.3,
    )
    add_card(
        s29, 0.45, 4.06, 6.05, 2.88,
        "5-Whys Case B (ACTIVE CAPA): Schedule H POS Bypass Risk",
        [
            ("Why 1", "A cashier could sell prescription_required=True drug without Verified Rx."),
            ("Why 2", "BillingService.create_sale only emits RX_UNLINKED_WARNING in AuditLog."),
            ("Why 3", "Counter speed for walk-in OTC mixes originally avoided hard checkout blocks."),
            ("Why 4", "No configurable tenant setting enforces strict Schedule H POS hard-stop."),
            ("Why 5 (CAPA Action)", "Add mandatory Rx linkage gate when cart has prescription_required=True."),
        ],
        header_color=C_RED_FG, font_size=9.3,
    )
    s29.shapes.add_picture(img_paths["pareto"], Inches(6.65), Inches(1.22), width=Inches(6.23))

    # =========================================================================
    # SLIDE 30: PROCESS FMEA & RISK PRIORITY ASSESSMENT
    # =========================================================================
    s30 = add_content_slide(
        prs, 30, "9. FMEA Risk Governance",
        "Process FMEA Results: High-Risk Prioritization & Verified vs. Target RPN",
        "Analytical 1–10 S×O×D ratings (Workbook 3): Verified Residual RPN stays 112.6 until planned CAPAs are built",
    )
    fmea_top = [
        ["FM-09", "Missing CDSS Allergy / DDI Engine", "10", "5", "8", "400", "Critical", "Build allergy/composition matcher CAPA"],
        ["FM-17", "No Outbound Delivery / OTP Custody", "8", "5", "7", "280", "Critical", "Build courier RBAC, status & OTP verify"],
        ["FM-11", "POS Unlinked Rx Logs Warning Only", "9", "5", "6", "270", "Critical", "Enforce Verified prescription_id block"],
        ["FM-10", "LASA Wrong Strength / Dose Pickup", "9", "4", "5", "180", "High", "Tall-Man highlight & barcode SKU check"],
        ["FM-03", "Manual GRN Wrong Med/Qty Intake", "8", "4", "5", "160", "High", "GRN qty-vs-PO variance guard"],
        ["FM-21", "Z-Report Cash Closing UI Disconnected", "6", "4", "6", "144", "High", "Wire Cash Closing panel in CashierView"],
        ["FM-07", "Passive Reorder / Empty Notif. Svc", "7", "5", "4", "140", "High", "Implement notification_service + Auto-PO"],
        ["FM-16", "Manual UPI/Card Without UTR Verify", "7", "4", "5", "140", "High", "Add mandatory UTR ref & webhook check"],
    ]
    add_styled_table(
        s30, 0.45, 1.10, 6.45, 5.82,
        ["ID", "Top Failure Modes (Analytical S×O×D)", "S", "O", "D", "RPN", "Tier", "Recommended CAPA"],
        fmea_top,
        col_widths_in=[0.65, 1.95, 0.35, 0.35, 0.35, 0.50, 0.72, 1.58],
        font_size=8.0, hdr_size=8.5, center_cols={0, 2, 3, 4, 5, 6}, status_cols={6},
    )
    s30.shapes.add_picture(img_paths["fmea_comp"], Inches(7.02), Inches(1.12), width=Inches(5.86))
    add_card(
        s30, 7.02, 5.38, 5.86, 1.54,
        "Clinical High-Severity Override & Integrity Rule",
        [
            ("S >= 9 Flagged Separately", "8 clinical failure modes (incl. well-controlled FM-13 Expired Sale RPN=10, FM-18 Return Quarantine RPN=36) remain monitored regardless of low RPN."),
            ("No Artificial Reduction", "7 verified controls + 15 planned CAPAs keep Verified Residual Avg RPN = 112.6 honestly."),
        ],
        header_color=C_NAVY, font_size=8.8, header_height=0.28,
    )

    # =========================================================================
    # SLIDE 31: QUALITY ASSURANCE (QA) VS QUALITY CONTROL (QC)
    # =========================================================================
    s31 = add_content_slide(
        prs, 31, "10. QA vs. QC",
        "Quality Assurance (Process Prevention) vs. Quality Control (Verification)",
        "How proactive architectural design (QA) and runtime transaction gates (QC) work together in MediCare PMS",
    )
    qa_qc_rows = [
        ["Core Philosophy", "Proactive / Process-Oriented: prevent defects before work starts.", "Reactive-Detective / Product-Oriented: inspect transactions & catch defects before release."],
        ["SOP & Rules Design", "Standardized Policies (Cold Chain, FEFO, Schedule H, HIPAA in policies table).", "Pharmacist signature & dispensing notes verifying Rx against SOP rules."],
        ["Access & Training", "7-role RBAC permission matrix, DB tenancy isolation & Q12 Accessibility UI.", "Runtime JWT JTI session check & active pharmacy check on every HTTP call."],
        ["Database Safeguards", "Schema CheckConstraints (quantity>=0, price>=0) & Composite UniqueConstraints.", "Automated pytest API/DB validation suite checking boundary rejections."],
        ["Inventory & GRN", "All-or-nothing ACID GRN transaction design & unique batch indexing.", "Rejected expired consignment (<=today), expired POS block (<today), cycle adjust audit."],
        ["Billing & Returns", "Cashier unit price lock, idempotency_key schema, Quarantine holding state.", "MRP ceiling check (HTTP 400), Quarantine Inspect (Restock vs. Dispose), Z-Report check."],
        ["Continuous Loop", "CAPA TQMRecord governance workflow & regular SOP version updates.", "AuditLog inspection, FEFO_OVERRIDE / RX_UNLINKED_WARNING review & backup restore drills."],
    ]
    add_styled_table(
        s31, 0.45, 1.12, 12.43, 5.78,
        ["Dimension", "Quality Assurance (QA — Prevention System)", "Quality Control (QC — Inspection & Detection Gates)"],
        qa_qc_rows,
        col_widths_in=[2.25, 5.09, 5.09],
        font_size=9.4, hdr_size=10.0, hdr_color=C_NAVY,
    )

    # =========================================================================
    # SLIDE 32: KPI FRAMEWORK PART 1 (SAFETY, INVENTORY & BILLING)
    # =========================================================================
    s32 = add_content_slide(
        prs, 32, "11. KPI Framework",
        "Performance Measurement: Core Clinical, Inventory & Billing KPIs",
        "NOTE: Targets below are proposed operational benchmarks, not historical measured store telemetry",
    )
    kpi1_rows = [
        ["Billing Accuracy Rate", "(Bills Free of Pricing/Tax/Dup Error ÷ Total Bills) × 100", "AuditLog + Refund/Credit adjustments", "Cashier / Owner", ">= 99.8% (Proposed)"],
        ["Inventory Accuracy Rate", "(Matched Physical-to-System Lots ÷ Total Lots Checked) × 100", "Weekly physical cycle count vs. batches", "Inventory Mgr", ">= 99.5% (Proposed)"],
        ["Stock-Out Rate", "(Active SKUs with Qty = 0 ÷ Total Active Formulations) × 100", "Daily InventoryService alert snapshot", "Inventory Mgr", "<= 2.0% (Proposed)"],
        ["Medicine Expiry Wastage %", "(Cost Value of Expired Batches ÷ Total Inventory Cost) × 100", "get_inventory_valuation() monthly", "Inv Mgr / Owner", "<= 0.5% (Proposed)"],
        ["Purchase Processing Time", "Avg(GRN Received Timestamp − PO Creation Timestamp)", "PurchaseOrder order_date vs StockMovement", "Inv Mgr / Supplier", "<= 48 hrs (Proposed)"],
        ["Sales Return Inspection SLA", "Avg(Return Inspected Timestamp − Return Created Timestamp)", "SalesReturn created_at vs inspected_at", "Pharmacist", "<= 24 hrs (Proposed)"],
    ]
    add_styled_table(
        s32, 0.45, 1.12, 12.43, 5.78,
        ["KPI Name", "Mathematical Formula", "Measurement Method", "Owner", "Proposed Target"],
        kpi1_rows,
        col_widths_in=[2.25, 4.10, 2.65, 1.45, 1.98],
        font_size=9.2, hdr_size=9.8, center_cols={3, 4}, status_cols={4}, hdr_color=C_NAVY,
    )

    # =========================================================================
    # SLIDE 33: KPI FRAMEWORK PART 2 (SERVICE, DELIVERY & SYSTEM)
    # =========================================================================
    s33 = add_content_slide(
        prs, 33, "11. KPI Framework",
        "Performance Measurement: Service Quality, Delivery & Governance KPIs",
        "Monitors customer trust, complaint closure, last-mile reliability (Phase-2), productivity & platform availability",
    )
    kpi2_rows = [
        ["Customer Satisfaction (CSAT)", "(Positive Feedback Responses ÷ Total Responses) × 100", "Proposed post-invoice micro-survey", "Owner / Patient Care", ">= 90% (Proposed)"],
        ["Complaint Resolution Time", "Avg(Ticket Closed Timestamp − Ticket Submitted Timestamp)", "SupportTicket created vs resolved log", "Super Admin / Owner", "<= 24 hrs (Proposed)"],
        ["Delivery Success Rate (Gap)", "(OTP-Confirmed Timely Deliveries ÷ Dispatched Orders) × 100", "Requires Phase-2 Deliveries module", "Delivery / Owner", ">= 97% (Phase-2 Proposed)"],
        ["Employee Productivity", "Total Verified Rx / Invoices Processed ÷ Active Shift Hours", "Sale cashier_id & Pharmacist AuditLog", "Owner / Pharmacist", "Track Baseline Trend"],
        ["Transaction Error Rate", "(Blocked Expired/Over-MRP + FEFO Override Events ÷ Sales) × 100", "Billing exceptions & AuditLog tags", "Cashier / Pharmacist", "<= 0.5% (Proposed)"],
        ["System Health & Uptime", "(Successful API Health Checks ÷ Total Watchdog Polls) × 100", "MainWindow monitor + /health endpoint", "Super Admin", ">= 99.5% (Proposed)"],
    ]
    add_styled_table(
        s33, 0.45, 1.12, 12.43, 5.78,
        ["KPI Name", "Mathematical Formula", "Measurement Method", "Owner", "Proposed Target"],
        kpi2_rows,
        col_widths_in=[2.35, 4.00, 2.65, 1.55, 1.88],
        font_size=9.2, hdr_size=9.8, center_cols={3, 4}, status_cols={4}, hdr_color=C_TEAL,
    )

    # =========================================================================
    # SLIDE 34: GAP ANALYSIS MATRIX
    # =========================================================================
    s34 = add_content_slide(
        prs, 34, "12. Gap Analysis",
        "Comprehensive Gap Analysis: Current Verified State vs. Desired TQM State",
        "Distinguishes proven existing strengths from verified partial implementations and missing clinical/delivery gaps",
    )
    gap_rows = [
        ["RBAC, Expiry Block, Quarantine, Mobile, SaaS Fees", "Fully Implemented & Verified", "Continue regression CI; fix 1 test payload (₹100 vs ₹50 MRP)."],
        ["Outbound Customer Delivery & Courier OTP", "Partially Solved (Gap)", "B2B PO ETA exists; build deliveries table, courier role & 4-digit OTP proof."],
        ["Clinical Allergy & Interaction Decision Support", "Not Implemented (Critical)", "Build automated allergy/composition matcher & DDI alert modal before dispense."],
        ["POS Regulated Drug (Schedule H) Hard-Stop", "Partially Implemented", "Replace warning-only RX_UNLINKED_WARNING with strict Verified Rx requirement."],
        ["FEFO Enforcement & GRN Short-Expiry Threshold", "Partially Implemented", "Require supervisor PIN for FEFO override & enforce >=60-day GRN shelf-life check."],
        ["Daily Z-Report UI, Khata Credit Pay & Purchase Ret", "Partial / Not Implemented", "Wire Cash Closing UI card, add customer credit repayment & supplier debit returns."],
        ["Notifications Service, Digital UTR & Supplier Ledger", "Schema / Partial Gap", "Implement notification_service.py, capture UPI UTR ref & fix hardcoded 'Settled' status."],
    ]
    add_styled_table(
        s34, 0.45, 1.12, 12.43, 5.78,
        ["Domain / Functional Area", "Verified Current State", "TQM Remediation Needed to Reach Target Quality State"],
        gap_rows,
        col_widths_in=[3.60, 2.35, 6.48],
        font_size=9.3, hdr_size=9.8, center_cols={1}, status_cols={1}, hdr_color=C_NAVY,
    )

    # =========================================================================
    # SLIDE 35: OVERALL QUALITY ASSESSMENT MATRIX
    # =========================================================================
    s35 = add_content_slide(
        prs, 35, "13. Quality Assessment",
        "Overall System Quality Assessment Across 10 TQM Dimensions",
        "Objective maturity assessment (no unverified ISO/HIPAA certification claimed; grounded in verified codebase & tests)",
    )
    assess_rows = [
        ["Customer Focus & Portal Trust", "4 / 5 (Strong)", "10-digit mobile Poka-Yoke, 403 linking resolved, Q12 UX; needs CSAT loop & Delivery."],
        ["Stakeholder Satisfaction & Roles", "4 / 5 (Strong)", "7 dedicated RBAC panels cleanly scoped; Delivery courier role not yet built."],
        ["Process Efficiency & Speed", "4 / 5 (Strong)", "Idempotent POS checkout & atomic PO/GRN fast; FEFO & auto-PO can smooth reorders."],
        ["Operational & Billing Accuracy", "4.5 / 5 (High)", "DB non-negative checks, MRP ceiling, return quarantine & separated SaaS fees verified."],
        ["Employee Involvement & Access", "4 / 5 (Strong)", "Clear role boundaries & audit trail; missing Z-Report screen for Shift Cashiers."],
        ["Leadership & SaaS Governance", "4.5 / 5 (High)", "Super Admin platform billing separation & Owner P&L/SOP governance well structured."],
        ["Quality Assurance (Prevention)", "3.5 / 5 (Solid)", "Strong expiry/MRP/DB SOP controls; missing POS Schedule H hard-stop & GRN <60d rule."],
        ["Continuous Improvement Culture", "4 / 5 (Strong)", "Dedicated TQM CAPA module & 90/91 passing automated test base."],
        ["Clinical & Operational Risk Mgmt", "3 / 5 (Moderate)", "Strong financial/expiry gates offset by missing CDSS allergy/DDI (RPN=400)."],
        ["Last-Mile Service Quality (Delivery)", "2 / 5 (Partial)", "Inbound wholesale ETA works; outbound retail delivery tracking & OTP unbuilt."],
    ]
    add_styled_table(
        s35, 0.45, 1.12, 12.43, 5.78,
        ["TQM Evaluation Dimension", "Analytical Rating", "Evidence Justification & Honest Boundaries"],
        assess_rows,
        col_widths_in=[3.05, 1.75, 7.63],
        font_size=9.1, hdr_size=9.6, center_cols={1}, hdr_color=C_NAVY,
    )

    # =========================================================================
    # SLIDE 36: FUTURE SCOPE & CONTINUOUS IMPROVEMENT ROADMAP
    # =========================================================================
    s36 = add_content_slide(
        prs, 36, "14. Improvement Roadmap",
        "Future Scope & Prioritized 3-Horizon CAPA Recommendations",
        "Sequenced by FMEA Risk Priority Numbers and QFD Engineering Weights for maximum patient safety & ROI",
    )
    add_card(
        s36, 0.45, 1.14, 4.00, 5.76,
        "Horizon 1: Quick Compliance Wins",
        [
            ("Enforce POS Rx Hard-Stop", "Require Verified prescription_id on prescription_required=True POS sales (cuts FM-11 RPN 270 -> 18)."),
            ("Wire Daily Z-Report UI", "Connect CashierView & ReportsView to api_client.get_cash_closing_summary (cuts FM-21 RPN 144 -> 24)."),
            ("Fix Supplier Portal Ledger", "Bind get_payment_ledger to real Purchase.payment_status & balance_due instead of 'Settled'."),
            ("FEFO Override PIN & MRP Test", "Add supervisor reason modal on FEFO override; update Rs.100 revenue test fixture to respect MRP <= ₹50."),
        ],
        header_color=C_TEAL, font_size=9.6,
    )
    add_card(
        s36, 4.66, 1.14, 4.00, 5.76,
        "Horizon 2: Clinical & Supply CAPA",
        [
            ("Automated CDSS Engine", "Cross-check Customer.allergies against Medicine.composition & drug interactions at Rx verify & POS (cuts FM-09 RPN 400 -> 40)."),
            ("GRN >=60d Check & Purchase Ret.", "Block short-expiry (<60d) wholesale intake without Owner sign-off and add supplier Debit Note returns."),
            ("Auto-PO & Notification Engine", "Populate notification_service.py over notifications table and auto-draft low-stock POs."),
            ("Udhar Khata & UPI UTR Verify", "Dedicated lump-sum customer credit payment ledger + mandatory UTR/Txn Ref for non-Cash tenders."),
        ],
        header_color=C_NAVY, font_size=9.6,
    )
    add_card(
        s36, 8.87, 1.14, 4.01, 5.76,
        "Horizon 3: Service & Analytics",
        [
            ("Complete Home Delivery Module", "Add delivery_personnel RBAC role, deliveries tracking lifecycle, cold-chain transit checks & 4-digit OTP proof (closes FM-17 Partial gap)."),
            ("Customer VOC / CSAT Feedback", "Post-invoice micro-rating connected directly to TQMRecord dashboard & support ticket SLAs."),
            ("USB/GS1 Barcode & LASA UI", "Decode batch/expiry directly from GS1 barcodes at GRN/POS + Tall-Man strength warnings."),
            ("SPC Control Charts & Audits", "Live statistical control limits on shrinkage %, expiry wastage & scheduled quarterly Kaizen reviews."),
        ],
        header_color=C_BLUE_HDR, font_size=9.6,
    )

    # =========================================================================
    # SLIDE 37: CLOSED-LOOP QUALITY GOVERNANCE OPERATING MODEL
    # =========================================================================
    s37 = add_content_slide(
        prs, 37, "14. Quality Governance",
        "Closed-Loop TQM Governance & Stakeholder Communication Operating Model",
        "Sustaining operational excellence beyond initial deployment through recurring audits, feedback & accountability",
    )
    add_process_flow(
        s37, 1.14,
        [
            ("1. Daily QC Gates", "Expiry, MRP & Rx checks + Z-Report sign-off", "ok"),
            ("2. Customer VOC Loop", "Tickets & proposed post-bill CSAT score", "partial"),
            ("3. Weekly Kaizen Review", "Audit FEFO overrides, low stock & cycle counts", "ok"),
            ("4. Monthly TQM CAPA", "Log incidents, verify root causes & update RPNs", "ok"),
            ("5. SOP & Staff Retrain", "Version Policies & run pytest regression CI", "ok"),
        ],
    )
    add_card(
        s37, 0.45, 2.46, 6.10, 4.46,
        "Governance Cadence by Stakeholder Role",
        [
            ("Daily (Shift Frontline)", "Pharmacists clear Rx Queue & Inspect Quarantined returns; Cashiers lock pricing & close shift cash registers; Inventory Mgr clears 30-day expiry alerts."),
            ("Weekly (Store Management)", "Pharmacy Owner reviews P&L, FEFO_OVERRIDE / RX_UNLINKED_WARNING AuditLogs, and supplier OTIF performance."),
            ("Monthly (Platform & TQM Board)", "Super Admin reconciles PlatformFeeTransactions & SupportTickets; Pharmacy team tracks CAPA closure rates and tests DB backup restoration."),
        ],
        header_color=C_NAVY, font_size=10.0,
    )
    add_card(
        s37, 6.78, 2.46, 6.10, 4.46,
        "Why Continuous Monitoring Matters in Pharmacy Care",
        [
            ("Preventing Normalization of Deviance", "Without periodic audit of soft overrides (FEFO_OVERRIDE, RX_UNLINKED_WARNING), busy staff gradually normalize risky shortcuts."),
            ("Protecting Clinical Trust", "Patient retention and physician referrals depend on uninterrupted consistency—one expired dispensation erodes years of goodwill."),
            ("Living QFD & FMEA Governance", "Re-scoring FMEA Risk Priority Numbers strictly after code verification guarantees quality dashboards reflect reality rather than optimism."),
        ],
        header_color=C_TEAL, font_size=10.0,
    )

    # =========================================================================
    # SLIDE 38: FINAL CONCLUSION
    # =========================================================================
    s38 = add_content_slide(
        prs, 38, "15. Conclusion",
        "Conclusion: MediCare PMS as a Foundation for Pharmacy TQM Excellence",
        "Balancing verified error-proofing achievements with transparent accountability for incomplete delivery & clinical gaps",
    )
    add_kpi_tile(s38, 0.45, 1.12, 2.95, 1.05, "Verified Core", "Poka-Yoke Controls Live", "Expiry, MRP, Quarantine & RBAC", accent=C_TEAL)
    add_kpi_tile(s38, 3.60, 1.12, 2.95, 1.05, "10 Stakeholders", "Mapped End-to-End", "7 RBAC + 2 Ext + 1 Delivery Gap", accent=C_NAVY)
    add_kpi_tile(s38, 6.75, 1.12, 2.95, 1.05, "Partial Gap", "Delivery Needs Phase-2", "Wholesale ETA live; Patient OTP unbuilt", accent=C_AMBER_FG)
    add_kpi_tile(s38, 9.90, 1.12, 2.98, 1.05, "112.6 -> 26.8", "CAPA Risk Reduction Path", "Requires CDSS, Rx Hard-Stop & Delivery", accent=C_RED_FG)

    add_card(
        s38, 0.45, 2.34, 6.10, 4.62,
        "Summary of TQM Impact & Operational Improvements",
        [
            ("Operational Standardization", "Replaced error-prone manual pharmacy tracking with unified 7-role RBAC workflows, enforced SOP governance, and immutable movement/audit histories."),
            ("Proactive Error Prevention", "Eliminated major high-impact errors at runtime: expired drug intake/sale blocking, MRP ceiling protection, duplicate POS billing idempotency, global 10-digit mobile checks, and segregated Quarantine return inspections."),
            ("Financial & Stakeholder Clarity", "Separated SaaS TQM Platform Revenue cleanly from pharmacy retail turnover and eliminated Patient Portal 403 profile sync errors."),
        ],
        header_color=C_NAVY, font_size=10.2,
    )
    add_card(
        s38, 6.78, 2.34, 6.10, 4.62,
        "Honest Acknowledgment & Long-Term TQM Commitment",
        [
            ("Delivery Remains Partially Solved", "While inbound distributor PO dispatch dates exist, complete outbound retail home delivery (courier role, live tracking & OTP confirmation) remains to be implemented."),
            ("Top Safety Priorities Clear", "Integrating automated CDSS allergy/DDI screening (FM-09) and enforcing mandatory POS Schedule H Rx linkage (FM-11) represent the highest-return clinical quality investments."),
            ("Final Takeaway", "Software alone does not guarantee Total Quality—combining MediCare PMS's automated Poka-Yoke safeguards with continuous PDCA reviews, staff training, and verified KPI monitoring achieves sustainable pharmacy excellence."),
        ],
        header_color=C_TEAL, font_size=10.2,
    )
