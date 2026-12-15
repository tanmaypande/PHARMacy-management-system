"""
High-DPI TQM Visual Diagram & Chart Generators for:
Pharmacy_Management_System_Complete_TQM_Analysis.pptx

Generates crisp, publication-grade 300 DPI PNG diagrams using Matplotlib:
1. Stakeholder Ecosystem Relationship Diagram
2. Power-Interest 2x2 Scatter Map
3. Critical-to-Quality (CTQ) Tree Diagram
4. True Visual House of Quality (HOQ) Matrix with Angled Roof
5. PDCA Continuous Improvement Wheel
6. Ishikawa (Fishbone) 6M Diagram
7. Illustrative Pareto 80/20 Exposure Chart
8. FMEA Current/Verified vs. Expected Post-CAPA Risk Comparison Chart
"""
from __future__ import annotations

import math
import os
from typing import Dict, List, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon, Wedge
import numpy as np

NAVY = "#142D4E"
TEAL = "#0D9488"
TEAL_LT = "#CCFBF1"
BLUE = "#1D4ED8"
BLUE_LT = "#DBEAFE"
AMBER = "#B45309"
AMBER_LT = "#FEF3C7"
RED = "#B91C1C"
RED_LT = "#FEE2E2"
GREEN = "#15803D"
GREEN_LT = "#DCFCE7"
SLATE = "#475569"
SLATE_LT = "#F1F5F9"
BORDER = "#CBD5E1"
WHITE = "#FFFFFF"


def render_stakeholder_network(out_path: str) -> str:
    fig, ax = plt.subplots(figsize=(11.5, 5.4), dpi=300)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 60)
    ax.axis("off")
    fig.patch.set_facecolor(WHITE)

    def box(cx, cy, w, h, title, sub, bg, edge, tc=NAVY):
        p = FancyBboxPatch(
            (cx - w / 2, cy - h / 2), w, h,
            boxstyle="round,pad=0.6,rounding_size=1.8",
            facecolor=bg, edgecolor=edge, linewidth=1.8, zorder=4
        )
        ax.add_patch(p)
        ax.text(cx, cy + h * 0.16, title, ha="center", va="center", fontsize=9.5, fontweight="bold", color=tc, zorder=5)
        ax.text(cx, cy - h * 0.2, sub, ha="center", va="center", fontsize=7.5, color=SLATE if tc != WHITE else "#E2E8F0", zorder=5)

    def arrow(x1, y1, x2, y2, label="", color=SLATE, ls="-", rad=0.0, lx_off=0, ly_off=0):
        arr = FancyArrowPatch(
            (x1, y1), (x2, y2),
            connectionstyle=f"arc3,rad={rad}",
            arrowstyle="-|>,head_length=5,head_width=3",
            linestyle=ls, linewidth=1.5, color=color, zorder=3
        )
        ax.add_patch(arr)
        if label:
            mx, my = (x1 + x2) / 2 + lx_off, (y1 + y2) / 2 + ly_off
            ax.text(
                mx, my, label, ha="center", va="center", fontsize=7, fontweight="bold", color=color,
                bbox=dict(boxstyle="round,pad=0.22", facecolor=WHITE, edgecolor=color, linewidth=0.6, alpha=0.95),
                zorder=6
            )

    # Center Platform Hub
    box(50, 30, 24, 12, "MediCare PMS Core", "FastAPI + PostgreSQL (31 Tables)\nRBAC, FEFO, Audit & Billing", NAVY, TEAL, WHITE)

    # Top Governance
    box(25, 52, 21, 8.5, "SH-01: Super Admin", "SaaS Tenants, Licenses & Platform Fees", TEAL_LT, TEAL)
    box(75, 52, 22, 8.5, "SH-09: Drug & GST Regulator", "Schedule H SOPs, MRP, Expiry & Audit Logs", AMBER_LT, AMBER)
    box(50, 52, 20, 8.5, "SH-02: Pharmacy Owner", "P&L, Staff RBAC, Policies, Backup", BLUE_LT, BLUE)

    # Mid Operational Staff
    box(14, 30, 20, 9.5, "SH-04: Inventory Mgr", "POs, Atomic GRN & Lots", GREEN_LT, GREEN)
    box(86, 30, 20, 9.5, "SH-03: Pharmacist", "Rx Verify, Dispense, Quarantine", GREEN_LT, GREEN)

    # Bottom Frontline & External
    box(20, 9, 20, 8.5, "SH-07: Wholesale Supplier", "Portal PO Dispatch & Supply", SLATE_LT, SLATE)
    box(44, 9, 19, 8.5, "SH-05: Cashier (POS)", "Billing, Tender & Receipts", BLUE_LT, BLUE)
    box(68, 9, 20, 8.5, "SH-06: Patient / Customer", "Self-Reg, Rx Upload, Orders", TEAL_LT, TEAL)
    box(90, 9, 18, 8.5, "SH-10: Delivery (GAP)", "Outbound Courier & OTP\n(NOT IMPLEMENTED)", RED_LT, RED, RED)

    box(86, 42, 19, 6.5, "SH-08: Physician", "External Rx Directive", SLATE_LT, BORDER)

    # Connections
    arrow(36, 52, 40, 52, "SaaS Governance", TEAL)
    arrow(50, 47.5, 50, 36.2, "Store Policies & KPIs", BLUE, lx_off=-7)
    arrow(64, 52, 60, 36, "Compliance Inspection", AMBER, rad=-0.1, lx_off=7, ly_off=2)
    arrow(24.5, 30, 37.8, 30, "Batch Lots & Alerts", GREEN)
    arrow(75.5, 30, 62.2, 30, "Verified Rx & CAPA", GREEN)
    arrow(86, 38.5, 86, 35, "Written Rx", SLATE)
    arrow(20, 13.5, 14, 25, "Wholesale GRN", SLATE, lx_off=-4)
    arrow(44, 13.5, 47, 23.8, "POS Invoices / Returns", BLUE, lx_off=-5)
    arrow(68, 13.5, 55, 23.8, "Portal Orders / Bills", TEAL, lx_off=5)
    arrow(78.2, 9, 80.8, 9, "GAP", RED, ls="--", ly_off=2.5)
    arrow(54, 9, 58, 9, "Receipts", BLUE, ly_off=-2.5)

    plt.tight_layout(pad=0.2)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out_path


def render_power_interest_chart(out_path: str) -> str:
    pts = [
        ("SH-01 Super Admin", 5, 5, RED),
        ("SH-02 Owner", 5, 4.82, RED),
        ("SH-03 Pharmacist", 5, 4, RED),
        ("SH-09 Regulator", 3, 5, AMBER),
        ("SH-04 Inventory Mgr", 5, 3, BLUE),
        ("SH-06 Patient", 4.85, 2.85, BLUE),
        ("SH-05 Cashier", 4, 2, BLUE),
        ("SH-07 Supplier", 3, 3, SLATE),
        ("SH-08 Physician", 2, 2, SLATE),
        ("SH-10 Delivery (Gap)", 2, 1, "#94A3B8"),
    ]
    fig, ax = plt.subplots(figsize=(6.0, 4.5), dpi=300)
    fig.patch.set_facecolor(WHITE)
    ax.set_xlim(0.5, 5.5)
    ax.set_ylim(0.5, 5.5)

    # Quadrant backgrounds
    ax.add_patch(mpatches.Rectangle((0.5, 3.5), 3.0, 2.0, facecolor=AMBER_LT, alpha=0.55, zorder=0))
    ax.add_patch(mpatches.Rectangle((3.5, 3.5), 2.0, 2.0, facecolor=RED_LT, alpha=0.55, zorder=0))
    ax.add_patch(mpatches.Rectangle((0.5, 0.5), 3.0, 3.0, facecolor=SLATE_LT, alpha=0.75, zorder=0))
    ax.add_patch(mpatches.Rectangle((3.5, 0.5), 2.0, 3.0, facecolor=BLUE_LT, alpha=0.55, zorder=0))

    ax.axvline(3.5, color=NAVY, linestyle="--", linewidth=1.2)
    ax.axhline(3.5, color=NAVY, linestyle="--", linewidth=1.2)

    ax.text(2.0, 5.42, "KEEP SATISFIED", ha="center", va="top", fontsize=9, fontweight="bold", color=AMBER)
    ax.text(4.5, 5.42, "MANAGE CLOSELY", ha="center", va="top", fontsize=9, fontweight="bold", color=RED)
    ax.text(2.0, 0.58, "MONITOR", ha="center", va="bottom", fontsize=9, fontweight="bold", color=SLATE)
    ax.text(4.5, 0.58, "KEEP INFORMED", ha="center", va="bottom", fontsize=9, fontweight="bold", color=BLUE)

    offsets = {
        "SH-01 Super Admin": (-1.18, -0.02),
        "SH-02 Owner": (-0.95, -0.22),
        "SH-03 Pharmacist": (-1.12, 0.08),
        "SH-09 Regulator": (0.12, -0.18),
        "SH-04 Inventory Mgr": (-1.20, 0.12),
        "SH-06 Patient": (-0.98, -0.24),
        "SH-05 Cashier": (-0.42, -0.26),
        "SH-07 Supplier": (-1.02, 0.14),
        "SH-08 Physician": (0.12, 0.08),
        "SH-10 Delivery (Gap)": (0.12, 0.08),
    }

    for lbl, x, y, col in pts:
        ax.scatter([x], [y], s=110, color=col, edgecolors=NAVY, linewidth=1.2, zorder=5)
        dx, dy = offsets[lbl]
        ax.text(x + dx, y + dy, lbl, fontsize=7.8, fontweight="bold", color=NAVY, zorder=6)

    ax.set_xlabel("Stakeholder Interest Score (1–5)", fontsize=9.5, fontweight="bold", color=NAVY)
    ax.set_ylabel("Power / Influence Score (1–5)", fontsize=9.5, fontweight="bold", color=NAVY)
    ax.set_title("Power–Interest Engagement Matrix (SH-01 .. SH-10)", fontsize=10.5, fontweight="bold", color=NAVY, pad=8)
    ax.set_xticks([1, 2, 3, 4, 5])
    ax.set_yticks([1, 2, 3, 4, 5])
    ax.grid(True, linestyle=":", alpha=0.5)
    plt.tight_layout(pad=0.3)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out_path


def render_ctq_tree(out_path: str) -> str:
    fig, ax = plt.subplots(figsize=(11.8, 5.2), dpi=300)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 60)
    ax.axis("off")
    fig.patch.set_facecolor(WHITE)

    def node(x, y, w, h, txt, bg, edge, tc=NAVY, fs=8.5, bold=True):
        p = FancyBboxPatch((x, y - h / 2), w, h, boxstyle="round,pad=0.3,rounding_size=1.0", facecolor=bg, edgecolor=edge, linewidth=1.5, zorder=4)
        ax.add_patch(p)
        ax.text(x + w / 2, y, txt, ha="center", va="center", fontsize=fs, fontweight="bold" if bold else "normal", color=tc, zorder=5)

    def link(x1, y1, x2, y2, col=SLATE):
        ax.plot([x1, (x1 + x2) / 2, (x1 + x2) / 2, x2], [y1, y1, y2, y2], color=col, linewidth=1.3, zorder=2)

    # Level 1: Primary Goal
    node(1.5, 30, 17, 13, "Customer Need:\nSafe, Fast & Reliable\nPharmacy Care", NAVY, TEAL, WHITE, 9.2)

    drivers = [
        ("Clinical & Drug Safety", TEAL_LT, TEAL, [
            "0% Expired Stock Entered or Sold [Live]",
            "100% Schedule H Linked to Verified Rx [Gap]",
            "Allergy & DDI Alert Before Dispense [Proposed]",
        ]),
        ("Inventory & Supply Integrity", BLUE_LT, BLUE, [
            ">= 98% FEFO Picking Adherence [Soft Audit]",
            "<= 0.5% Physical Cycle-Count Variance",
            "0 Ghost Receipts (Atomic GRN + >=60d Shelf-Life)",
        ]),
        ("Financial & Billing Precision", GREEN_LT, GREEN, [
            "0% Over-MRP Invoices & 0 Duplicate Bills [Live]",
            "100% Separation: Platform Fees vs Store Sales [Live]",
            "Z-Report Cash Variance <= 0.1% [API Ready]",
        ]),
        ("Patient Access & Service Trust", AMBER_LT, AMBER, [
            "0% 403 Profile Link Failures; 100% 10-Digit Phones [Live]",
            "100% Quarantined Returns Inspected Before Restock [Live]",
            "OTP Home Delivery Verification [Phase-2 Partial Gap]",
        ]),
    ]

    dy_centers = [51, 37, 23, 9]
    for (d_title, bg, edge, ctqs), yc in zip(drivers, dy_centers):
        node(25, yc, 22, 8.5, d_title, bg, edge, NAVY, 9)
        link(18.5, 30, 25, yc, edge)
        sub_ys = [yc + 3.6, yc, yc - 3.6]
        for s_txt, sy in zip(ctqs, sub_ys):
            node(54, sy, 44, 3.0, s_txt, WHITE if "[Live]" not in s_txt else "#F0FDF4", edge, NAVY, 7.8, bold=False)
            link(47, yc, 54, sy, edge)

    plt.tight_layout(pad=0.2)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out_path


def render_hoq_diagram(out_path: str) -> str:
    """Renders the True Visual House of Quality (Roof + 16x16 Matrix + Ranked Floor) matching Workbook 2 exactly."""
    whats = [
        ("CR-01 Zero expired / uninspected meds", 5),
        ("CR-02 Valid Rx & Schedule H control", 5),
        ("CR-03 Allergy & DDI CDSS alerts", 5),
        ("CR-04 Patient & tenant data privacy", 5),
        ("CR-05 Exact batch stock & FEFO flow", 4),
        ("CR-06 Proactive low-stock replenish", 4),
        ("CR-07 Reliable POs & atomic GRN", 4),
        ("CR-08 Fast dup-free POS & GST bill", 4),
        ("CR-09 MRP lock & tender reconciliation", 5),
        ("CR-10 Hygienic return quarantine", 4),
        ("CR-11 Seamless portal & 10-digit mob", 3),
        ("CR-12 SaaS fees vs pharmacy sales", 5),
        ("CR-13 P&L, Z-Report & audit logs", 4),
        ("CR-14 DB backup & TQM/SOP rules", 4),
        ("CR-15 Tracked delivery & OTP (Gap)", 3),
        ("CR-16 Q12 readable accessible UI", 3),
    ]
    hows = [
        ("TR-01", "Expiry Hard-Block"), ("TR-02", "FEFO & Override"), ("TR-03", "Rx Gate & Hard-Stop"),
        ("TR-04", "CDSS Allergy/DDI"), ("TR-05", "RBAC & Session Rev."), ("TR-06", "Ledger & Quarantine"),
        ("TR-07", "POS Idemp. & MRP"), ("TR-08", "Atomic PO & GRN"), ("TR-09", "Reorder & Auto-PO"),
        ("TR-10", "Mobile & Portal Link"), ("TR-11", "Platform Fee Ledger"), ("TR-12", "Reports & Audit Log"),
        ("TR-13", "Payment / UTR Check"), ("TR-14", "Backup & TQM/SOP"), ("TR-15", "Delivery OTP (Gap)"),
        ("TR-16", "Q12 Accessibility"),
    ]
    rels: Dict[Tuple[int, int], int] = {
        (0,0):9,(0,1):9,(0,5):9,(0,7):3,(0,13):1,
        (1,2):9,(1,4):3,(1,3):3,(1,13):3,
        (2,3):9,(2,2):3,(2,4):1,
        (3,4):9,(3,9):3,(3,11):3,(3,13):3,
        (4,5):9,(4,1):9,(4,0):3,(4,7):3,
        (5,8):9,(5,7):3,(5,5):3,
        (6,7):9,(6,8):3,(6,9):3,(6,4):1,
        (7,6):9,(7,15):3,(7,12):3,(7,1):1,
        (8,6):9,(8,12):9,(8,4):3,(8,11):3,
        (9,5):9,(9,0):3,(9,12):3,(9,4):1,
        (10,9):9,(10,4):3,(10,15):3,
        (11,10):9,(11,4):9,(11,11):3,
        (12,11):9,(12,5):3,(12,10):3,
        (13,13):9,(13,11):3,(13,4):3,
        (14,14):9,(14,9):3,(14,4):1,
        (15,15):9,(15,9):1,
    }
    roof_pairs = {
        (0,1):"++",(0,5):"++",(0,7):"++",(1,8):"+",(2,3):"++",(2,6):"-",(3,6):"-",
        (4,9):"+",(4,10):"++",(4,11):"+",(5,7):"++",(5,11):"+",(6,12):"+",(6,15):"-",
        (7,8):"+",(9,14):"+",(10,13):"+",(11,13):"++",(12,11):"+",(4,14):"-"
    }
    abs_scores = [sum(whats[i][1] * rels.get((i, j), 0) for i in range(16)) for j in range(16)]
    total_mass = sum(abs_scores)

    fig, ax = plt.subplots(figsize=(12.2, 6.4), dpi=300)
    fig.patch.set_facecolor(WHITE)
    ax.set_xlim(-14.5, 20.5)
    ax.set_ylim(-4.6, 27.6)
    ax.axis("off")

    # Matrix body: rows 15 down to 0 -> y = 0..15; cols 0..15 -> x = 0..15
    for i in range(16):
        y = 15 - i
        # WHAT label + importance
        bg_r = SLATE_LT if i % 2 else WHITE
        ax.add_patch(mpatches.Rectangle((-14.2, y), 12.2, 1.0, facecolor=bg_r, edgecolor=BORDER, linewidth=0.6))
        ax.text(-13.9, y + 0.5, whats[i][0], ha="left", va="center", fontsize=6.7, color=NAVY, fontweight="bold")
        ax.add_patch(mpatches.Rectangle((-2.0, y), 2.0, 1.0, facecolor=TEAL_LT, edgecolor=BORDER, linewidth=0.6))
        ax.text(-1.0, y + 0.5, str(whats[i][1]), ha="center", va="center", fontsize=7.5, color=NAVY, fontweight="bold")

        # Competitor Unavailable Marker
        ax.add_patch(mpatches.Rectangle((16.1, y), 4.1, 1.0, facecolor="#F1F5F9", edgecolor=BORDER, linewidth=0.6))
        ax.text(18.15, y + 0.5, "Unavailable", ha="center", va="center", fontsize=6.3, color=SLATE, style="italic")

        for j in range(16):
            val = rels.get((i, j), 0)
            cbg = TEAL if val == 9 else (BLUE_LT if val == 3 else (SLATE_LT if val == 1 else WHITE))
            ax.add_patch(mpatches.Rectangle((j, y), 1.0, 1.0, facecolor=cbg, edgecolor=BORDER, linewidth=0.5))
            if val > 0:
                sym = "● (9)" if val == 9 else ("○ (3)" if val == 3 else "△ (1)")
                tc = WHITE if val == 9 else (BLUE if val == 3 else SLATE)
                ax.text(j + 0.5, y + 0.5, sym if val == 9 else str(val), ha="center", va="center", fontsize=6.3, fontweight="bold", color=tc)

    # Headers (taller 5.2 band so vertical HOW titles stay 100% inside box)
    hdr_h = 5.2
    ax.add_patch(mpatches.Rectangle((-14.2, 16), 12.2, hdr_h, facecolor=NAVY, edgecolor=WHITE, linewidth=0.8))
    ax.text(-8.1, 16 + hdr_h / 2, "VOICE OF CUSTOMER (WHATs)\n16 Requirements (SH-01 .. SH-10)", ha="center", va="center", fontsize=8.2, fontweight="bold", color=WHITE)
    ax.add_patch(mpatches.Rectangle((-2.0, 16), 2.0, hdr_h, facecolor=TEAL, edgecolor=WHITE, linewidth=0.8))
    ax.text(-1.0, 16 + hdr_h / 2, "Imp\n(1-5)", ha="center", va="center", fontsize=7, fontweight="bold", color=WHITE)
    ax.add_patch(mpatches.Rectangle((16.1, 16), 4.1, hdr_h, facecolor=SLATE, edgecolor=WHITE, linewidth=0.8))
    ax.text(18.15, 16 + hdr_h / 2, "External\nBenchmark\n(Honest Gap)", ha="center", va="center", fontsize=6.8, fontweight="bold", color=WHITE)

    # HOW vertical columns
    for j, (tid, tname) in enumerate(hows):
        ax.add_patch(mpatches.Rectangle((j, 16), 1.0, hdr_h, facecolor="#1E3A5F", edgecolor=WHITE, linewidth=0.6))
        ax.text(j + 0.5, 16.25, f"{tid}: {tname}", ha="center", va="bottom", fontsize=5.8, fontweight="bold", color=WHITE, rotation=90)

    # Angled Roof Triangle over x=0..16, y=21.2 -> apex (8.0, 26.8)
    roof_y0 = 16 + hdr_h
    for i in range(16):
        for j in range(i + 1, 16):
            cx = (i + j + 1) / 2.0
            cy = roof_y0 + (j - i) * 0.35
            dx, dy = 0.5, 0.35
            sym = roof_pairs.get((i, j), "")
            if sym == "++":
                fcol, tcol = GREEN_LT, GREEN
            elif sym == "+":
                fcol, tcol = TEAL_LT, TEAL
            elif sym == "-":
                fcol, tcol = AMBER_LT, AMBER
            else:
                fcol, tcol = WHITE, SLATE
            poly = Polygon([(cx, cy + dy), (cx + dx, cy), (cx, cy - dy), (cx - dx, cy)], facecolor=fcol, edgecolor=BORDER, linewidth=0.5)
            ax.add_patch(poly)
            if sym:
                ax.text(cx, cy, sym, ha="center", va="center", fontsize=5.6, fontweight="bold", color=tcol)

    ax.text(8.0, roof_y0 + 5.7, "ROOF CORRELATIONS  (++ Strong Synergy   + Synergy   - Trade-Off)", ha="center", va="bottom", fontsize=7.5, fontweight="bold", color=NAVY)

    # Bottom Floor: Absolute, Relative %, Rank
    ranks = [sorted(abs_scores, reverse=True).index(v) + 1 for v in abs_scores]
    floor_labels = [(-1.3, "Absolute Score"), (-2.6, "Rel. Priority (%)"), (-3.9, "Technical Rank")]
    for fy, flbl in floor_labels:
        ax.add_patch(mpatches.Rectangle((-14.2, fy), 14.2, 1.3, facecolor=NAVY if fy == -3.9 else SLATE_LT, edgecolor=BORDER, linewidth=0.6))
        ax.text(-0.3, fy + 0.65, flbl, ha="right", va="center", fontsize=7, fontweight="bold", color=WHITE if fy == -3.9 else NAVY)

    for j in range(16):
        # Abs
        ax.add_patch(mpatches.Rectangle((j, -1.3), 1.0, 1.3, facecolor=TEAL_LT, edgecolor=BORDER, linewidth=0.5))
        ax.text(j + 0.5, -0.65, str(abs_scores[j]), ha="center", va="center", fontsize=6.8, fontweight="bold", color=NAVY)
        # Rel %
        ax.add_patch(mpatches.Rectangle((j, -2.6), 1.0, 1.3, facecolor=BLUE_LT, edgecolor=BORDER, linewidth=0.5))
        ax.text(j + 0.5, -1.95, f"{abs_scores[j]/total_mass*100:.1f}%", ha="center", va="center", fontsize=5.8, fontweight="bold", color=BLUE)
        # Rank
        rk = ranks[j]
        rbg = TEAL if rk <= 3 else (AMBER_LT if rk <= 6 else WHITE)
        rtc = WHITE if rk <= 3 else NAVY
        ax.add_patch(mpatches.Rectangle((j, -3.9), 1.0, 1.3, facecolor=rbg, edgecolor=BORDER, linewidth=0.5))
        ax.text(j + 0.5, -3.25, f"#{rk}", ha="center", va="center", fontsize=6.8, fontweight="bold", color=rtc)

    ax.add_patch(mpatches.Rectangle((16.1, -1.3), 4.1, 1.3, facecolor=NAVY, edgecolor=BORDER))
    ax.text(18.15, -0.65, f"Mass={total_mass}", ha="center", va="center", fontsize=7.2, fontweight="bold", color=WHITE)

    plt.tight_layout(pad=0.15)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out_path


def render_pdca_wheel(out_path: str) -> str:
    fig, ax = plt.subplots(figsize=(5.6, 5.2), dpi=300)
    fig.patch.set_facecolor(WHITE)
    ax.set_xlim(-1.55, 1.55)
    ax.set_ylim(-1.45, 1.45)
    ax.set_aspect("equal")
    ax.axis("off")

    quads = [
        (90, 180, NAVY, "1. PLAN", "Identify Quality Gaps,\nVOC/CTQ & FMEA Risks\nDefine KPIs & CAPAs", -0.66, 0.65),
        (0, 90, TEAL, "2. DO", "Standardize Workflows,\nEnforce Poka-Yoke Gates\n& Execute Pilots", 0.66, 0.65),
        (270, 360, BLUE, "3. CHECK", "Monitor AuditLogs, KPIs,\nExpiry, Stock Variances\n& Regression Tests", 0.66, -0.65),
        (180, 270, AMBER, "4. ACT", "Update SOP Policies,\nTrain Staff, Remediate\nGaps & Repeat Cycle", -0.66, -0.65),
    ]
    for a1, a2, col, title, desc, tx, ty in quads:
        w = Wedge((0, 0), 1.32, a1 + 3, a2 - 3, width=0.84, facecolor=col, edgecolor=WHITE, linewidth=2.5, zorder=2)
        ax.add_patch(w)
        ax.text(tx, ty + 0.14, title, ha="center", va="center", fontsize=11, fontweight="bold", color=WHITE, zorder=4)
        ax.text(tx, ty - 0.14, desc, ha="center", va="center", fontsize=7.0, color="#F8FAFC", zorder=4)

    # Center hub
    circ = mpatches.Circle((0, 0), 0.44, facecolor=WHITE, edgecolor=NAVY, linewidth=3, zorder=5)
    ax.add_patch(circ)
    ax.text(0, 0.06, "PDCA\nCQI LOOP", ha="center", va="center", fontsize=10.5, fontweight="bold", color=NAVY, zorder=6)
    ax.text(0, -0.22, "Kaizen Culture", ha="center", va="center", fontsize=7.5, fontweight="bold", color=TEAL, zorder=6)

    plt.tight_layout(pad=0.2)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out_path


def render_fishbone_diagram(out_path: str) -> str:
    fig, ax = plt.subplots(figsize=(11.8, 5.1), dpi=300)
    fig.patch.set_facecolor(WHITE)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 60)
    ax.axis("off")

    # Main horizontal spine
    ax.annotate("", xy=(78, 30), xytext=(4, 30), arrowprops=dict(arrowstyle="-|>,head_length=8,head_width=4", lw=3.0, color=NAVY), zorder=3)

    # Problem head box
    head = FancyBboxPatch((78, 22), 20.5, 16, boxstyle="round,pad=0.4,rounding_size=1.5", facecolor=RED_LT, edgecolor=RED, linewidth=2.2, zorder=4)
    ax.add_patch(head)
    ax.text(88.25, 30, "EFFECT / DEFECT:\nClinical, Compliance &\nInventory Control Gaps\n(e.g., Unlinked Rx, CDSS,\nStock / Delivery Gaps)", ha="center", va="center", fontsize=8.3, fontweight="bold", color=RED, zorder=5)

    # 6M Bones: 3 top, 3 bottom
    bones = [
        ("PEOPLE", 22, True, [
            "Busy-counter cashier urgency",
            "Manual LASA batch/strength slips",
            "Shift handover discrepancies",
        ]),
        ("PROCESS", 47, True, [
            "POS Rx gate logs warning only",
            "Manual UPI/Card verification",
            "Inbound GRN misses <60d shelf-life",
        ]),
        ("TECHNOLOGY", 71, True, [
            "Automated CDSS engine absent",
            "Notification service file empty (0B)",
            "Outbound Delivery OTP unbuilt",
        ]),
        ("POLICIES / SOP", 22, False, [
            "Cold-chain logging text SOP only",
            "FEFO overrides lack PIN lock",
            "Purchase return debit SOP absent",
        ]),
        ("DATA / MATERIALS", 47, False, [
            "Passive free-text allergy field",
            "Hardcoded 'Settled' supplier view",
            "No barcode/GS1 expiry scan",
        ]),
        ("MEASUREMENT", 71, False, [
            "Cash Z-Report API not in UI",
            "No live CSAT feedback survey",
            "Passive reorder count without EOQ",
        ]),
    ]

    for cat, x_joint, is_top, causes in bones:
        x_tip = x_joint - 12
        y_tip = 53 if is_top else 7
        ax.plot([x_tip, x_joint], [y_tip, 30], color=TEAL, linewidth=2.0, zorder=2)
        badge_y = 55 if is_top else 5
        b = FancyBboxPatch((x_tip - 8.5, badge_y - 2.3), 17, 4.6, boxstyle="round,pad=0.25,rounding_size=0.8", facecolor=NAVY, edgecolor=TEAL, linewidth=1.2, zorder=4)
        ax.add_patch(b)
        ax.text(x_tip, badge_y, cat, ha="center", va="center", fontsize=8.5, fontweight="bold", color=WHITE, zorder=5)

        for idx, cause in enumerate(causes):
            t = 0.25 + idx * 0.27
            cx = x_tip + (x_joint - x_tip) * t
            cy = y_tip + (30 - y_tip) * t
            ax.plot([cx - 10, cx], [cy, cy], color=SLATE, linewidth=1.0, zorder=2)
            ax.text(cx - 10.2, cy + (0.6 if is_top else -0.6), cause, ha="right", va="center", fontsize=7.0, color=NAVY, fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.15", facecolor=SLATE_LT, edgecolor=BORDER, lw=0.5), zorder=5)

    plt.tight_layout(pad=0.2)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out_path


def render_pareto_chart(out_path: str) -> str:
    """Analytical Pareto chart built strictly from FMEA_Pharmacy_TQM.xlsx Module RPN Mass (Total = 2,477 across 22 modes)."""
    domain_pareto = [
        ("Clinical Verify & CDSS\n(FM-08,09,10)", 661),
        ("Dispensing & POS Ctrl\n(FM-11..15)", 392),
        ("GRN & Delivery Gap\n(FM-03,04,17)", 560),
        ("Payments, Reports & SaaS\n(FM-16,20,21)", 316),
        ("Replenish & Inventory\n(FM-05,06,07,19)", 314),
        ("Supplier & Purchasing\n(FM-01,02)", 180),
        ("Returns & Sec/Backup\n(FM-18,22)", 54),
    ]
    domain_pareto.sort(key=lambda x: -x[1])
    labels = [x[0] for x in domain_pareto]
    vals = [x[1] for x in domain_pareto]
    cum = np.cumsum(vals) / sum(vals) * 100.0

    fig, ax1 = plt.subplots(figsize=(6.4, 4.3), dpi=300)
    fig.patch.set_facecolor(WHITE)
    bars = ax1.bar(range(len(labels)), vals, color=[NAVY if i < 3 else TEAL for i in range(len(labels))], width=0.58, zorder=3)
    ax1.set_xticks(range(len(labels)))
    ax1.set_xticklabels(labels, fontsize=7.0, rotation=18, ha="right", color=NAVY)
    ax1.set_ylabel("Cumulative Domain RPN Exposure (Analytical)", fontsize=8.5, fontweight="bold", color=NAVY)
    ax1.set_ylim(0, max(vals) * 1.18)
    ax1.grid(axis="y", linestyle=":", alpha=0.5, zorder=0)

    for b, v in zip(bars, vals):
        ax1.text(b.get_x() + b.get_width() / 2, v + 12, str(v), ha="center", va="bottom", fontsize=7.5, fontweight="bold", color=NAVY)

    ax2 = ax1.twinx()
    ax2.plot(range(len(labels)), cum, color=RED, marker="o", linewidth=2.0, markersize=5, zorder=5)
    ax2.axhline(80, color=AMBER, linestyle="--", linewidth=1.2)
    ax2.text(len(labels) - 1, 82, "80% Vital Few Cutoff", ha="right", va="bottom", fontsize=7.5, fontweight="bold", color=AMBER)
    ax2.set_ylabel("Cumulative Share (%)", fontsize=8.5, fontweight="bold", color=RED)
    ax2.set_ylim(0, 108)

    ax1.set_title("Analytical Pareto (80/20) — Cumulative RPN Exposure by Process Domain\n(Derived from FMEA RPN Model; Not Live Incident Telemetry)", fontsize=8.8, fontweight="bold", color=NAVY, pad=8)
    plt.tight_layout(pad=0.25)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out_path


def render_fmea_comparison_chart(out_path: str) -> str:
    """Matches Module_Risk_Summary values from FMEA_Pharmacy_TQM.xlsx strictly."""
    modules = [
        "Customer Portal & Delivery (Gap)",
        "Clinical Prescription & CDSS",
        "TQM Audits, Reports & Z-Report",
        "Goods Receiving (GRN)",
        "Replenishment & Reorder",
        "Payments & Settlement",
        "Supplier & Purchasing",
        "Dispensing & POS Billing",
        "Inventory & FEFO Mgmt",
        "Returns Quarantine Inspection",
        "Super Admin SaaS Billing",
        "Security, RBAC & Backup",
    ]
    cur_rpn = [280.0, 220.3, 144.0, 140.0, 140.0, 140.0, 90.0, 78.4, 58.0, 36.0, 32.0, 18.0]
    exp_rpn = [32.0, 37.3, 24.0, 28.0, 28.0, 28.0, 25.0, 20.0, 24.7, 36.0, 32.0, 18.0]

    y = np.arange(len(modules))
    fig, ax = plt.subplots(figsize=(6.2, 4.3), dpi=300)
    fig.patch.set_facecolor(WHITE)
    h = 0.36
    ax.barh(y - h / 2, cur_rpn, height=h, label="Current / Verified Baseline RPN", color=NAVY, zorder=3)
    ax.barh(y + h / 2, exp_rpn, height=h, label="Expected Post-CAPA Target RPN", color=TEAL, zorder=3)
    ax.invert_yaxis()
    ax.set_yticks(y)
    ax.set_yticklabels(modules, fontsize=7.5, color=NAVY, fontweight="bold")
    ax.set_xlabel("Average RPN (S × O × D)", fontsize=8.5, fontweight="bold", color=NAVY)
    ax.set_title("Current Verified RPN vs. Expected Post-CAPA RPN\n(Mean Current/Verified = 112.6  |  Target Post-CAPA = 26.8)", fontsize=9.0, fontweight="bold", color=NAVY, pad=8)
    ax.axvline(100, color=AMBER, linestyle="--", linewidth=1.0, alpha=0.8)
    ax.axvline(200, color=RED, linestyle="--", linewidth=1.0, alpha=0.8)
    ax.grid(axis="x", linestyle=":", alpha=0.5, zorder=0)
    ax.legend(loc="lower right", fontsize=7.5, frameon=True)
    plt.tight_layout(pad=0.25)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out_path
