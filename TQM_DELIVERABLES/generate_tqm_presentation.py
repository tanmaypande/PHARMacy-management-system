r"""
Master Editable Presentation Generator for:
  Pharmacy_Management_System_Complete_TQM_Analysis.pptx

Run with:
  .venv\Scripts\python.exe TQM_DELIVERABLES\generate_tqm_presentation.py

Generates crisp 300-DPI TQM diagrams cleanly into a temporary folder and produces the
38-slide 16:9 widescreen presentation saved in the project root directory.
"""
from __future__ import annotations

import os
import sys
import tempfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import tqm_charts
from tqm_slide_helpers import new_presentation
from tqm_slides_part1 import build_part1
from tqm_slides_part2 import build_part2

OUTPUT_PPTX = os.path.join(REPO_ROOT, "Pharmacy_Management_System_Complete_TQM_Analysis.pptx")


def build_presentation(out_pptx: str = OUTPUT_PPTX) -> str:
    with tempfile.TemporaryDirectory(prefix="pms_tqm_diagrams_") as tmpdir:
        img_paths = {
            "network": tqm_charts.render_stakeholder_network(os.path.join(tmpdir, "01_network.png")),
            "power_interest": tqm_charts.render_power_interest_chart(os.path.join(tmpdir, "02_power_interest.png")),
            "ctq": tqm_charts.render_ctq_tree(os.path.join(tmpdir, "03_ctq.png")),
            "hoq": tqm_charts.render_hoq_diagram(os.path.join(tmpdir, "04_hoq.png")),
            "pdca": tqm_charts.render_pdca_wheel(os.path.join(tmpdir, "05_pdca.png")),
            "fishbone": tqm_charts.render_fishbone_diagram(os.path.join(tmpdir, "06_fishbone.png")),
            "pareto": tqm_charts.render_pareto_chart(os.path.join(tmpdir, "07_pareto.png")),
            "fmea_comp": tqm_charts.render_fmea_comparison_chart(os.path.join(tmpdir, "08_fmea_comp.png")),
        }

        prs = new_presentation()
        build_part1(prs, img_paths)
        build_part2(prs, img_paths)

        prs.save(out_pptx)
    return out_pptx


if __name__ == "__main__":
    path = build_presentation()
    print(f"Successfully generated {path}")
