from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Optional

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from .email_sender import send_email_with_pdf
from .enrichment import enrich_company
from .google_integration import archive_pdf_to_drive, log_to_google_sheets
from .pdf_generator import LeadInfo, generate_audit_pdf_bytes


app = FastAPI(title="Lead Automation Prototype", version="1.0.0")
templates = Jinja2Templates(directory="templates")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_str(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    v = value.strip()
    return v or None


@app.get("/", response_class=HTMLResponse)
async def index(request: Request) -> HTMLResponse:
    """
    Render the lead submission form.
    """
    return templates.TemplateResponse("index.html", {"request": request})


@app.post("/submit")
async def submit(
    name: str = Form(...),
    email: str = Form(...),
    company: str = Form(...),
    website: Optional[str] = Form(None),
) -> JSONResponse:
    """
    Main automated workflow:
      1) Enrich company data (Clearbit or mock)
      2) Generate AI insights via OpenAI (or mock)
      3) Generate PDF audit report (ReportLab) as bytes
      4) Email the PDF to the lead (SMTP) with retry once
      5) Bonus: log to Google Sheets and archive PDF to Drive (service account)
    """
    name = name.strip()
    email = email.strip()
    company = company.strip()
    website = _safe_str(website)

    if not name or not email or not company:
        raise HTTPException(status_code=400, detail="name, email, and company are required")

    lead = LeadInfo(name=name, email=email, company=company, website=website)

    status = "success"
    message = "Audit generated and email workflow executed."
    drive_link = ""
    pdf_filename = f"audit_{company.replace(' ', '_')}.pdf"

    # Timestamp for logs
    timestamp_iso = _utc_now_iso()

    # 1-2) Enrichment + insights
    company_data = {}
    insights_text = ""
    try:
        company_data, insights_text = await enrich_company(company_name=company, website=website)
    except Exception:
        # enrich_company is specified to never raise, but keep a hard guard.
        status = "partial_failure"
        message = "Enrichment failed unexpectedly; proceeded with fallback content."
        company_data = {"name": company}
        insights_text = "Strengths:\n- N/A\n\nRisks:\n- N/A\n\nRecommendations:\n1) N/A\n2) N/A\n3) N/A\n"

    # 3) PDF generation
    pdf_bytes: bytes
    try:
        pdf_bytes = generate_audit_pdf_bytes(lead=lead, company_data=company_data, insights_text=insights_text)
    except Exception as e:
        status = "failure"
        message = f"PDF generation failed: {e}"
        # Cannot continue without PDF
        return JSONResponse(
            status_code=500,
            content={
                "status": status,
                "message": message,
                "email_sent": False,
                "drive_link": "",
                "timestamp": timestamp_iso,
            },
        )

    # Bonus (archive first so drive_link is available even if email fails)
    bonus_drive_folder = os.getenv("GOOGLE_DRIVE_FOLDER_ID", "").strip()
    if bonus_drive_folder:
        try:
            drive_link = archive_pdf_to_drive(pdf_bytes=pdf_bytes, filename=pdf_filename)
        except Exception:
            # skip silently
            drive_link = ""

    # 4) Email sending with retry once (implemented inside email_sender)
    email_sent = False
    try:
        email_sent = send_email_with_pdf(
            to_email=email,
            to_name=name,
            company_name=company_data.get("name") or company,
            pdf_bytes=pdf_bytes,
            filename=pdf_filename,
        )
        if not email_sent:
            status = "partial_failure"
            message = "PDF generated, but email sending failed after retry."
    except Exception as e:
        status = "partial_failure"
        message = f"Email sending failed unexpectedly: {e}"

    # 5) Bonus log to Sheets
    try:
        if os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID", "").strip():
            log_to_google_sheets(
                name=name,
                email=email,
                company=company,
                timestamp_iso=timestamp_iso,
                status=status,
                drive_link=drive_link,
            )
    except Exception:
        # Gracefully ignore
        pass

    return JSONResponse(
        content={
            "status": status,
            "message": message,
            "email_sent": email_sent,
            "drive_link": drive_link,
            "timestamp": timestamp_iso,
        }
    )
