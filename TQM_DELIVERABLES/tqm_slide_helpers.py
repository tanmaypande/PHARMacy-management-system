"""
Reusable python-pptx UI & Layout Primitives for MediCare Pharmacy TQM Presentation.
Provides consistent 16:9 widescreen layouts, corporate healthcare palette, styled tables,
KPI metric cards, process chevron workflows, and overflow-safe typography.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# Slide dimensions (16:9 widescreen)
SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)
TOTAL_SLIDES = 38

# Palette
C_NAVY = RGBColor(0x14, 0x2D, 0x4E)
C_BLUE_HDR = RGBColor(0x1E, 0x3A, 0x5F)
C_TEAL = RGBColor(0x0D, 0x94, 0x88)
C_TEAL_LT = RGBColor(0xCC, 0xFB, 0xF1)
C_BG_APP = RGBColor(0xF8, 0xFA, 0xFC)
C_WHITE = RGBColor(0xFF, 0xFF, 0xFF)
C_TEXT = RGBColor(0x0F, 0x17, 0x2A)
C_MUTED = RGBColor(0x47, 0x55, 0x69)
C_BORDER = RGBColor(0xCB, 0xD5, 0xE1)
C_ZEBRA = RGBColor(0xF1, 0xF5, 0xF9)

C_GREEN_BG = RGBColor(0xDC, 0xFC, 0xE7)
C_GREEN_FG = RGBColor(0x16, 0x65, 0x34)
C_AMBER_BG = RGBColor(0xFE, 0xF3, 0xC7)
C_AMBER_FG = RGBColor(0x92, 0x40, 0x0E)
C_RED_BG = RGBColor(0xFE, 0xE2, 0xE2)
C_RED_FG = RGBColor(0x99, 0x1B, 0x1B)
C_BLUE_BG = RGBColor(0xDB, 0xEA, 0xFE)
C_BLUE_FG = RGBColor(0x1E, 0x40, 0xAF)
C_GRAY_BG = RGBColor(0xE2, 0xE8, 0xF0)
C_GRAY_FG = RGBColor(0x47, 0x55, 0x69)

STATUS_MAP: List[Tuple[str, RGBColor, RGBColor]] = [
    ("fully implemented", C_GREEN_BG, C_GREEN_FG),
    ("verified", C_GREEN_BG, C_GREEN_FG),
    ("partially solved", C_AMBER_BG, C_AMBER_FG),
    ("partially implemented", C_AMBER_BG, C_AMBER_FG),
    ("partial", C_AMBER_BG, C_AMBER_FG),
    ("schema only", C_GRAY_BG, C_GRAY_FG),
    ("not implemented", C_RED_BG, C_RED_FG),
    ("proposed", C_BLUE_BG, C_BLUE_FG),
    ("unavailable", C_GRAY_BG, C_GRAY_FG),
    ("critical", C_RED_BG, C_RED_FG),
    ("high", C_AMBER_BG, C_AMBER_FG),
    ("medium", C_BLUE_BG, C_BLUE_FG),
    ("low", C_GREEN_BG, C_GREEN_FG),
    ("planned capa", C_AMBER_BG, C_AMBER_FG),
]


def new_presentation() -> Presentation:
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    return prs


def _blank_layout(prs: Presentation):
    return prs.slide_layouts[6]


def add_content_slide(
    prs: Presentation,
    slide_num: int,
    section_tag: str,
    title: str,
    subtitle: str,
):
    slide = prs.slides.add_slide(_blank_layout(prs))
    # Light canvas background
    bg = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, SLIDE_W, SLIDE_H)
    bg.fill.solid()
    bg.fill.fore_color.rgb = C_BG_APP
    bg.line.fill.background()

    # Header bar
    hdr = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, SLIDE_W, Inches(0.92))
    hdr.fill.solid()
    hdr.fill.fore_color.rgb = C_NAVY
    hdr.line.fill.background()

    # Teal accent line under header
    stripe = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, Inches(0.92), SLIDE_W, Inches(0.055))
    stripe.fill.solid()
    stripe.fill.fore_color.rgb = C_TEAL
    stripe.line.fill.background()

    # Title + Subtitle
    tb = slide.shapes.add_textbox(Inches(0.45), Inches(0.08), Inches(9.7), Inches(0.78))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p1 = tf.paragraphs[0]
    p1.text = title
    p1.font.name = "Calibri"
    p1.font.size = Pt(20)
    p1.font.bold = True
    p1.font.color.rgb = C_WHITE

    p2 = tf.add_paragraph()
    p2.text = subtitle
    p2.font.name = "Calibri"
    p2.font.size = Pt(11)
    p2.font.italic = False
    p2.font.color.rgb = RGBColor(0xCB, 0xD5, 0xE1)

    # Top-right section badge pill
    pill = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(10.35), Inches(0.24), Inches(2.55), Inches(0.42))
    pill.fill.solid()
    pill.fill.fore_color.rgb = C_TEAL
    pill.line.fill.background()
    ptf = pill.text_frame
    ptf.word_wrap = False
    ptf.vertical_anchor = MSO_ANCHOR.MIDDLE
    pp = ptf.paragraphs[0]
    pp.alignment = PP_ALIGN.CENTER
    pp.text = section_tag.upper()
    pp.font.name = "Calibri"
    pp.font.size = Pt(9.5)
    pp.font.bold = True
    pp.font.color.rgb = C_WHITE

    # Bottom footer divider + text
    f_line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.45), Inches(7.10), Inches(12.43), Inches(0.015))
    f_line.fill.solid()
    f_line.fill.fore_color.rgb = C_BORDER
    f_line.line.fill.background()

    ft = slide.shapes.add_textbox(Inches(0.45), Inches(7.13), Inches(10.2), Inches(0.3))
    ftf = ft.text_frame
    ftf.margin_left = ftf.margin_top = 0
    fp = ftf.paragraphs[0]
    fp.text = "MediCare Pharmacy Management System — Total Quality Management (TQM) Evaluation  |  Evidence-Verified Analysis"
    fp.font.name = "Calibri"
    fp.font.size = Pt(9)
    fp.font.color.rgb = C_MUTED

    pg = slide.shapes.add_textbox(Inches(11.3), Inches(7.13), Inches(1.58), Inches(0.3))
    pgtf = pg.text_frame
    pgtf.margin_right = pgtf.margin_top = 0
    pgp = pgtf.paragraphs[0]
    pgp.alignment = PP_ALIGN.RIGHT
    pgp.text = f"Slide {slide_num} of {TOTAL_SLIDES}"
    pgp.font.name = "Calibri"
    pgp.font.size = Pt(9.5)
    pgp.font.bold = True
    pgp.font.color.rgb = C_NAVY
    return slide


def add_card(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    title: str,
    bullets: Sequence[Tuple[str, str]] | Sequence[str],
    *,
    header_color: RGBColor = C_BLUE_HDR,
    bg_color: RGBColor = C_WHITE,
    border_color: RGBColor = C_BORDER,
    font_size: float = 10.5,
    header_height: float = 0.36,
):
    """Adds a clean bordered card with solid colored title header and rich formatted items."""
    card = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(left), Inches(top), Inches(width), Inches(height),
    )
    card.adjustments[0] = 0.02
    card.fill.solid()
    card.fill.fore_color.rgb = bg_color
    card.line.color.rgb = border_color
    card.line.width = Pt(1.0)

    hdr = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Inches(left), Inches(top), Inches(width), Inches(header_height),
    )
    hdr.fill.solid()
    hdr.fill.fore_color.rgb = header_color
    hdr.line.fill.background()

    htf = hdr.text_frame
    htf.vertical_anchor = MSO_ANCHOR.MIDDLE
    htf.margin_left = Inches(0.12)
    hp = htf.paragraphs[0]
    hp.text = title
    hp.font.name = "Calibri"
    hp.font.size = Pt(11.5)
    hp.font.bold = True
    hp.font.color.rgb = C_WHITE

    tb = slide.shapes.add_textbox(
        Inches(left + 0.1),
        Inches(top + header_height + 0.06),
        Inches(width - 0.2),
        Inches(height - header_height - 0.12),
    )
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.04)
    tf.margin_top = tf.margin_bottom = Inches(0.02)

    for idx, item in enumerate(bullets):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(4)
        p.line_spacing = 1.12
        if isinstance(item, tuple):
            lead, body = item
            r1 = p.add_run()
            r1.text = f"• {lead}: " if lead else "• "
            r1.font.name = "Calibri"
            r1.font.size = Pt(font_size)
            r1.font.bold = True
            r1.font.color.rgb = C_NAVY
            r2 = p.add_run()
            r2.text = body
            r2.font.name = "Calibri"
            r2.font.size = Pt(font_size)
            r2.font.color.rgb = C_TEXT
        else:
            p.text = f"• {item}"
            p.font.name = "Calibri"
            p.font.size = Pt(font_size)
            p.font.color.rgb = C_TEXT
    return card


def add_kpi_tile(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    value: str,
    label: str,
    sub: str = "",
    *,
    accent: RGBColor = C_TEAL,
):
    card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    card.adjustments[0] = 0.04
    card.fill.solid()
    card.fill.fore_color.rgb = C_WHITE
    card.line.color.rgb = C_BORDER
    card.line.width = Pt(1.0)

    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(0.08), Inches(height))
    bar.fill.solid()
    bar.fill.fore_color.rgb = accent
    bar.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(left + 0.14), Inches(top + 0.06), Inches(width - 0.2), Inches(height - 0.1))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_top = 0

    p1 = tf.paragraphs[0]
    p1.text = value
    p1.font.name = "Calibri"
    p1.font.size = Pt(20)
    p1.font.bold = True
    p1.font.color.rgb = accent

    p2 = tf.add_paragraph()
    p2.text = label
    p2.font.name = "Calibri"
    p2.font.size = Pt(10)
    p2.font.bold = True
    p2.font.color.rgb = C_NAVY

    if sub:
        p3 = tf.add_paragraph()
        p3.text = sub
        p3.font.name = "Calibri"
        p3.font.size = Pt(8.5)
        p3.font.color.rgb = C_MUTED


def add_styled_table(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    headers: List[str],
    rows: List[List[str]],
    col_widths_in: Optional[List[float]] = None,
    *,
    font_size: float = 9.0,
    hdr_size: float = 9.5,
    center_cols: Optional[set] = None,
    status_cols: Optional[set] = None,
    hdr_color: RGBColor = C_NAVY,
):
    center_cols = center_cols or set()
    status_cols = status_cols or set()

    n_rows = len(rows) + 1
    n_cols = len(headers)
    shape = slide.shapes.add_table(n_rows, n_cols, Inches(left), Inches(top), Inches(width), Inches(height))
    table = shape.table

    if col_widths_in:
        for i, w in enumerate(col_widths_in):
            table.columns[i].width = Inches(w)

    # Header row
    for c_i, h_txt in enumerate(headers):
        cell = table.cell(0, c_i)
        cell.fill.solid()
        cell.fill.fore_color.rgb = hdr_color
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_left = cell.margin_right = Inches(0.06)
        cell.margin_top = cell.margin_bottom = Inches(0.04)
        p = cell.text_frame.paragraphs[0]
        p.text = h_txt
        p.alignment = PP_ALIGN.CENTER if c_i in center_cols else PP_ALIGN.LEFT
        p.font.name = "Calibri"
        p.font.size = Pt(hdr_size)
        p.font.bold = True
        p.font.color.rgb = C_WHITE

    # Data rows
    for r_i, row_data in enumerate(rows, start=1):
        row_bg = C_WHITE if r_i % 2 == 1 else C_ZEBRA
        for c_i, val in enumerate(row_data):
            cell = table.cell(r_i, c_i)
            cell.fill.solid()
            cell.fill.fore_color.rgb = row_bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = cell.margin_right = Inches(0.06)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            p = cell.text_frame.paragraphs[0]
            p.text = str(val)
            p.alignment = PP_ALIGN.CENTER if c_i in center_cols else PP_ALIGN.LEFT
            p.font.name = "Calibri"
            p.font.size = Pt(font_size)
            p.font.bold = (c_i == 0)
            p.font.color.rgb = C_NAVY if c_i == 0 else C_TEXT

            if c_i in status_cols:
                low = str(val).lower()
                for key, sbg, sfg in STATUS_MAP:
                    if key in low:
                        cell.fill.fore_color.rgb = sbg
                        p.font.color.rgb = sfg
                        p.font.bold = True
                        break
    return shape


def add_process_flow(
    slide,
    top: float,
    steps: List[Tuple[str, str, Optional[str]]],
    *,
    left: float = 0.45,
    total_width: float = 12.43,
    box_h: float = 1.12,
):
    """
    Renders a horizontal connected process flow of rounded steps with arrow connectors.
    Each tuple: (step_title, step_detail, status_tag_or_None)
    tag 'gap' -> amber/red dashed feel, 'ok' -> teal/green, None -> navy/blue
    """
    n = len(steps)
    gap_w = 0.24
    box_w = (total_width - gap_w * (n - 1)) / n

    for idx, (st_title, st_det, tag) in enumerate(steps):
        x = left + idx * (box_w + gap_w)
        if tag == "gap":
            bg, bd, hbg = C_RED_BG, RGBColor(0xB9, 0x1C, 0x1C), RGBColor(0xB9, 0x1C, 0x1C)
        elif tag == "partial":
            bg, bd, hbg = C_AMBER_BG, RGBColor(0xB4, 0x53, 0x09), RGBColor(0xB4, 0x53, 0x09)
        elif tag == "ok":
            bg, bd, hbg = C_WHITE, C_TEAL, C_TEAL
        else:
            bg, bd, hbg = C_WHITE, C_NAVY, C_NAVY

        box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(top), Inches(box_w), Inches(box_h))
        box.adjustments[0] = 0.06
        box.fill.solid()
        box.fill.fore_color.rgb = bg
        box.line.color.rgb = bd
        box.line.width = Pt(1.4)

        hdr = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(top), Inches(box_w), Inches(0.32))
        hdr.fill.solid()
        hdr.fill.fore_color.rgb = hbg
        hdr.line.fill.background()
        htf = hdr.text_frame
        htf.vertical_anchor = MSO_ANCHOR.MIDDLE
        hp = htf.paragraphs[0]
        hp.alignment = PP_ALIGN.CENTER
        hp.text = st_title
        hp.font.name = "Calibri"
        hp.font.size = Pt(9.5)
        hp.font.bold = True
        hp.font.color.rgb = C_WHITE

        tb = slide.shapes.add_textbox(Inches(x + 0.06), Inches(top + 0.34), Inches(box_w - 0.12), Inches(box_h - 0.38))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        p.text = st_det
        p.font.name = "Calibri"
        p.font.size = Pt(8.8)
        p.font.color.rgb = C_TEXT

        if idx < n - 1:
            arr = slide.shapes.add_shape(
                MSO_SHAPE.RIGHT_ARROW,
                Inches(x + box_w + 0.03),
                Inches(top + box_h / 2 - 0.11),
                Inches(gap_w - 0.06),
                Inches(0.22),
            )
            arr.fill.solid()
            arr.fill.fore_color.rgb = C_TEAL
            arr.line.fill.background()


def add_workflow_slide(
    prs: Presentation,
    slide_num: int,
    section_tag: str,
    title: str,
    subtitle: str,
    steps: List[Tuple[str, str, Optional[str]]],
    left_spec: List[Tuple[str, str]],
    right_spec: List[Tuple[str, str]],
    *,
    left_title: str = "TQM Process Controls, Inputs, Outputs & Checkpoints",
    right_title: str = "Errors, Risk Points, FMEA Link & Improvement Opportunities",
    right_hdr_color: RGBColor = C_BLUE_HDR,
):
    slide = add_content_slide(prs, slide_num, section_tag, title, subtitle)
    add_process_flow(slide, 1.08, steps)
    add_card(
        slide, 0.45, 2.34, 6.10, 4.62,
        left_title,
        left_spec,
        header_color=C_NAVY,
        font_size=9.8,
    )
    add_card(
        slide, 6.78, 2.34, 6.10, 4.62,
        right_title,
        right_spec,
        header_color=right_hdr_color,
        font_size=9.8,
    )
    return slide
