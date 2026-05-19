from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.lib.enums import TA_LEFT

# NOTE:
# - ReportLab can embed standard fonts without extra dependencies.
# - We keep it simple and professional with Paragraph/Table styles.
# - No HTML->PDF conversion is used.


@dataclass(frozen=True)
class LeadInfo:
    name: str
    email: str
    company: str
    website: Optional[str]


def _parse_insights_text(insights_text: str) -> Tuple[list[str], list[str], list[str]]:
    """
    Parse the AI insights text into three sections:
      - strengths bullets
      - risks bullets
      - recommendation lines (up to 3)

    The enrichment module emits a structured format with headings and bullets.
    This parser is defensive and works with reasonable variations.
    """
    strengths: list[str] = []
    risks: list[str] = []
    recs: list[str] = []

    section = None
    for raw_line in insights_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        lower = line.lower()
        if lower.startswith("strengths"):
            section = "strengths"
            continue
        if lower.startswith("risks"):
            section = "risks"
            continue
        if lower.startswith("recommendations"):
            section = "recs"
            continue

        if line.startswith("-"):
            value = line[1:].strip()
        else:
            # Handle "1) ..." style
            value = line
            if lower[:2].isdigit() and (")" in line):
                value = line.split(")", 1)[1].strip()

        if section == "strengths":
            strengths.append(value)
        elif section == "risks":
            risks.append(value)
        elif section == "recs":
            recs.append(value)

    return strengths[:5], risks[:5], recs[:3]


def generate_audit_pdf_bytes(
    *,
    lead: LeadInfo,
    company_data: Dict[str, Any],
    insights_text: str,
) -> bytes:
    """
    Generate a professional PDF audit report.

    Args:
        lead: LeadInfo containing contact info
        company_data: Enriched company data
        insights_text: AI-generated insights

    Returns:
        PDF file content as bytes.
    """
    # Use in-memory buffer
    buffer = io.BytesIO()

    # Create a document template to a BytesIO buffer
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=0.7 * inch,
        rightMargin=0.7 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.6 * inch,
        title="Business Audit Report",
        author="Lead Automation System",
    )

    styles = {
        "title": ParagraphStyle(
            name="title",
            fontSize=18,
            leading=22,
            spaceAfter=12,
            alignment=TA_LEFT,
            textColor=colors.HexColor("#0f172a"),
        ),
        "subtitle": ParagraphStyle(
            name="subtitle",
            fontSize=11.5,
            leading=15,
            spaceAfter=14,
            textColor=colors.HexColor("#334155"),
        ),
        "h2": ParagraphStyle(
            name="h2",
            fontSize=13,
            leading=17,
            spaceBefore=10,
            spaceAfter=6,
            textColor=colors.HexColor("#0b3a6f"),
        ),
        "body": ParagraphStyle(
            name="body",
            fontSize=10.5,
            leading=14,
            spaceAfter=6,
            textColor=colors.HexColor("#0f172a"),
        ),
        "small": ParagraphStyle(
            name="small",
            fontSize=9.5,
            leading=12,
            spaceAfter=2,
            textColor=colors.HexColor("#475569"),
        ),
        "table_header": ParagraphStyle(
            name="table_header",
            fontSize=10,
            leading=12,
            textColor=colors.white,
        ),
    }

    # Parse insights into bullets
    strengths, risks, recs = _parse_insights_text(insights_text)

    company_name = str(company_data.get("name") or lead.company)
    domain = str(company_data.get("domain") or "").strip()
    industry = str(company_data.get("industry") or "Unknown").strip()
    employee_range = str(company_data.get("employee_range") or "Unknown").strip()
    location = str(company_data.get("location") or "Unknown").strip()
    description = str(company_data.get("description") or "").strip()
    website = str(company_data.get("website") or lead.website or "").strip()

    # Header block
    story: list[Any] = []
    story.append(Paragraph("Business Audit Report", styles["title"]))
    story.append(
        Paragraph(
            f"Prepared for <b>{lead.name}</b> · {lead.email}<br/>"
            f"Company: <b>{company_name}</b>{' · ' + website if website else ''}",
            styles["subtitle"],
        )
    )

    # Company profile section
    story.append(Paragraph("Company Profile", styles["h2"]))

    profile_rows = [
        ["Domain", domain or "N/A"],
        ["Industry", industry],
        ["Employee Range", employee_range],
        ["Location", location],
        ["Website", website or "N/A"],
    ]
    profile_table = Table(profile_rows, colWidths=[1.2 * inch, 3.6 * inch])
    profile_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#0f766e")),
                ("TEXTCOLOR", (0, 0), (0, -1), colors.white),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (0, -1), 10),
                ("ALIGN", (0, 0), (0, -1), "LEFT"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(profile_table)

    if description:
        story.append(Spacer(1, 8))
        story.append(Paragraph("Overview", styles["h2"]))
        story.append(Paragraph(description, styles["body"]))

    story.append(Spacer(1, 8))
    story.append(Paragraph("AI Insights", styles["h2"]))

    def _bullet_list(items: list[str]) -> Paragraph:
        if not items:
            return Paragraph("N/A", styles["body"])
        bullets_html = "<br/>".join([f"• {i}" for i in items])
        return Paragraph(bullets_html, styles["body"])

    story.append(Paragraph("Strengths", styles["h2"]))
    story.append(_bullet_list(strengths))

    story.append(Paragraph("Risks", styles["h2"]))
    story.append(_bullet_list(risks))

    story.append(Paragraph("Recommendations", styles["h2"]))
    if recs:
        rec_lines = "<br/>".join([f"{idx + 1}) {val}" for idx, val in enumerate(recs)])
        story.append(Paragraph(rec_lines, styles["body"]))
    else:
        story.append(Paragraph("N/A", styles["body"]))

    # Footer
    story.append(Spacer(1, 18))
    generated_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    story.append(
        Paragraph(
            f"Generated automatically by Lead Automation · {generated_at}<br/>"
            "This prototype uses best-effort enrichment and AI insights; validate against your internal sources.",
            styles["small"],
        )
    )

    # Build PDF
    doc.build(story)
    return buffer.getvalue()
