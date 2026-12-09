"""Build the reader-facing PRAT-GAI Training Package Catalogue PDF."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfbase import pdfmetrics
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "PRAT-GAI-Training-Package-Catalogue.pdf"
PRIMARY = colors.HexColor("#233B50")
SECONDARY = colors.HexColor("#336B87")
LIGHT = colors.HexColor("#E8F1F4")
NEUTRAL = colors.HexColor("#F2F2F2")
BORDER = colors.HexColor("#CBD5DC")


def load_font():
    candidates = [
        Path("/System/Library/Fonts/Helvetica.ttc"),
        Path("/Library/Fonts/Arial.ttf"),
    ]
    for path in candidates:
        if path.exists() and path.suffix.lower() == ".ttf":
            pdfmetrics.registerFont(TTFont("PRATBody", str(path)))
            return "PRATBody"
    return "Helvetica"


FONT = load_font()
FONT_BOLD = "Helvetica-Bold" if FONT == "Helvetica" else FONT


class CatalogueDocTemplate(SimpleDocTemplate):
    def afterInit(self):
        self.title = "PRAT-GAI Training Package Catalogue"


def build():
    with (ROOT / "training_packages.csv").open(encoding="utf-8", newline="") as stream:
        packages = list(csv.DictReader(stream))
    with (ROOT / "scenario_inputs.json").open(encoding="utf-8") as stream:
        config = json.load(stream)

    styles = getSampleStyleSheet()
    title = ParagraphStyle(
        "Title", parent=styles["Title"], fontName=FONT_BOLD, fontSize=21,
        leading=24, textColor=PRIMARY, alignment=TA_LEFT, spaceAfter=4,
    )
    subtitle = ParagraphStyle(
        "Subtitle", parent=styles["BodyText"], fontName=FONT, fontSize=9,
        leading=12, textColor=SECONDARY, spaceAfter=8,
    )
    body = ParagraphStyle(
        "Body", parent=styles["BodyText"], fontName=FONT, fontSize=8.7,
        leading=11.2, textColor=PRIMARY, spaceAfter=5,
    )
    small = ParagraphStyle(
        "Small", parent=body, fontSize=7.6, leading=9.6, textColor=SECONDARY,
    )
    section = ParagraphStyle(
        "Section", parent=body, fontName=FONT_BOLD, fontSize=10.2,
        leading=12, textColor=PRIMARY, spaceBefore=2, spaceAfter=4,
    )

    doc = CatalogueDocTemplate(
        str(OUTPUT), pagesize=landscape(letter),
        leftMargin=0.42 * inch, rightMargin=0.42 * inch,
        topMargin=0.35 * inch, bottomMargin=0.28 * inch,
        title="PRAT-GAI Training Package Catalogue",
        author="PRAT-GAI",
        subject="PRAT-GAI training package catalogue",
    )

    story = [
        Paragraph("PRAT-GAI Training Package Catalogue", title),
        Paragraph(
            "Parameter set P02 | Parent mitigation M1017 (User Training) | "
            "Target action: open a suspicious attachment before verification",
            subtitle,
        ),
        Paragraph(
            "Each PRAT-GAI option has one eligible starting level, one target level, "
            "one assignment cost, and one expected relative reduction in User vulnerability.",
            body,
        ),
    ]

    table_data = [[
        "Option ID", "Delivery", "Start", "Target", "Total min",
        "Cost (USD)", "Relative reduction in Vg(u)",
    ]]
    delivery_labels = {
        "adjacent_transition": "Adjacent transition",
        "staged_route": "Staged route",
        "scenario_comparator": "Scenario comparator",
    }
    for package in packages:
        table_data.append([
            package["option_id"],
            delivery_labels[package["delivery_type"]],
            package["eligible_starting_level"],
            package["target_level"],
            package["total_planned_minutes"],
            f'{float(package["assignment_cost"]):.2f}',
            f'{100 * float(package["expected_relative_V_reduction"]):.0f}%',
        ])
    package_table = Table(
        table_data,
        colWidths=[1.28 * inch, 1.5 * inch, 0.58 * inch, 0.58 * inch,
                   0.75 * inch, 0.9 * inch, 1.75 * inch],
        repeatRows=1,
    )
    package_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), PRIMARY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), FONT_BOLD),
        ("FONTNAME", (0, 1), (-1, -1), FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 8.2),
        ("LEADING", (0, 0), (-1, -1), 10),
        ("ALIGN", (2, 1), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, NEUTRAL]),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
        ("TOPPADDING", (0, 0), (-1, 0), 6),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 5),
        ("TOPPADDING", (0, 1), (-1, -1), 5),
        ("LINEBELOW", (0, 0), (-1, -1), 0.35, BORDER),
    ]))
    story.extend([package_table, Spacer(1, 7)])

    level_data = [["Level", "Safe-score band", "Meaning"]] + [
        [str(item["level"]), item["safe_score_band"], item["meaning"]]
        for item in config["level_definitions"]
    ]
    level_table = Table(level_data, colWidths=[0.65 * inch, 1.2 * inch, 3.85 * inch])
    level_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), LIGHT),
        ("TEXTCOLOR", (0, 0), (-1, 0), SECONDARY),
        ("FONTNAME", (0, 0), (-1, 0), FONT_BOLD),
        ("FONTNAME", (0, 1), (-1, -1), FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 7.4),
        ("ALIGN", (0, 0), (1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, NEUTRAL]),
        ("GRID", (0, 0), (-1, -1), 0.3, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))

    notes = [
        Paragraph("Performance levels", section),
        level_table,
        Spacer(1, 6),
        Paragraph(
            "<b>Cost.</b> Total planned employee minutes use the published USD 46.89 hourly "
            "compensation benchmark. Required assessments are included.", body,
        ),
        Paragraph(
            "<b>Staged route.</b> TR-12+TR-23 is one selectable option. Its complete route cost "
            "and net expected effect are counted once.", body,
        ),
        Paragraph(
            "<b>Effects.</b> P02 provides the baseline relative reductions in Vg(u). Alternative "
            "cost and effect values are evaluated through sensitivity parameter sets.", body,
        ),
        Paragraph(
            '<link href="https://attack.mitre.org/mitigations/M1017/" color="#0F6B7A">MITRE ATT&amp;CK M1017</link>'
            ' | <link href="https://github.com/gitprojectshare2025/FPS2025/blob/4ce9d72e2048c20fb374828f90c35c74d8b259db/ThreatMeasuresCatalogue/Attack_Measures_catalogue.xlsx" color="#0F6B7A">FPS2025 catalogue</link>'
            ' | <link href="https://www.bls.gov/news.release/archives/ecec_09092026.htm" color="#0F6B7A">BLS compensation benchmark</link>',
            small,
        ),
    ]
    story.extend(notes)
    doc.build(story)


if __name__ == "__main__":
    build()
