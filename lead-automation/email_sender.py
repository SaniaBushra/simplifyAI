from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage
from typing import Optional


def _render_email_body(
    *,
    name: str,
    company_name: str,
    from_name: str,
    body_template: str,
) -> str:
    """
    Render email body with simple string formatting.
    """
    return (
        body_template.format(
            name=name,
            company_name=company_name,
            from_name=from_name,
        )
        .replace("\\n", "\n")
        .strip()
    )


def send_email_with_pdf(
    *,
    to_email: str,
    to_name: str,
    company_name: str,
    pdf_bytes: bytes,
    filename: str,
) -> bool:
    """
    Send an email with a PDF attachment using SMTP over SSL.

    Required env vars:
      - SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_APP_PASSWORD, EMAIL_FROM_NAME
      - EMAIL_SUBJECT_TEMPLATE, EMAIL_BODY_TEMPLATE (optional defaults)

    Args:
        to_email: Recipient email address
        to_name: Recipient name
        company_name: Used for subject/body templating
        pdf_bytes: PDF bytes to attach
        filename: attachment filename (e.g., audit_{company}.pdf)

    Returns:
        True if sent, False otherwise.
    """
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "465").strip() or "465")
    smtp_username = os.getenv("SMTP_USERNAME", "").strip()
    smtp_app_password = os.getenv("SMTP_APP_PASSWORD", "").strip()
    from_name = os.getenv("EMAIL_FROM_NAME", "Lead Follow-Up").strip()

    if not smtp_host or not smtp_username or not smtp_app_password:
        # Gracefully skip if email config missing.
        return False

    subject_template = os.getenv("EMAIL_SUBJECT_TEMPLATE", "Business Audit for {company_name}")
    body_template = os.getenv(
        "EMAIL_BODY_TEMPLATE",
        "Hi {name},\n\nPlease find attached your company audit report.\n\nBest regards,\n{from_name}",
    )

    subject = subject_template.format(company_name=company_name).strip()
    body = _render_email_body(
        name=to_name,
        company_name=company_name,
        from_name=from_name,
        body_template=body_template,
    )

    # Build email message
    msg = EmailMessage()
    msg["From"] = f"{from_name} <{smtp_username}>"
    msg["To"] = f"{to_name} <{to_email}>"
    msg["Subject"] = subject
    msg.set_content(body)

    # Attach PDF
    msg.add_attachment(
        pdf_bytes,
        maintype="application",
        subtype="pdf",
        filename=filename,
    )

    # Retry once on failure
    for attempt in (1, 2):
        try:
            with smtplib.SMTP_SSL(host=smtp_host, port=smtp_port, timeout=25) as server:
                server.login(smtp_username, smtp_app_password)
                server.send_message(msg)
            return True
        except Exception:
            if attempt == 2:
                return False
    return False
