import pytest
from unittest.mock import patch, MagicMock
from httpx import AsyncClient, ASGITransport
from main import app

@pytest.mark.asyncio
async def test_submit_missing_fields():
    """
    Test case: Missing or empty required form fields.
    Expects: 400 Bad Request.
    """
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Missing 'company'
        response = await ac.post("/submit", data={
            "name": "John Doe",
            "email": "john@example.com"
        })
        assert response.status_code == 422  # FastAPI validation error for missing field

        # Empty string for 'name' (logic in main.py)
        response = await ac.post("/submit", data={
            "name": "   ",
            "email": "john@example.com",
            "company": "Acme Corp"
        })
        assert response.status_code == 400
        assert response.json()["detail"] == "name, email, and company are required"

@pytest.mark.asyncio
@patch("main.enrich_company")
@patch("main.generate_audit_pdf_bytes")
@patch("main.send_email_with_pdf")
async def test_submit_enrichment_failure_fallback(mock_email, mock_pdf, mock_enrich):
    """
    Test case: Enrichment API fails/raises.
    Expects: System proceeds with fallback content and status 'partial_failure'.
    """
    mock_enrich.side_effect = Exception("API Down")
    mock_pdf.return_value = b"mock_pdf_content"
    mock_email.return_value = True

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.post("/submit", data={
            "name": "John",
            "email": "john@example.com",
            "company": "Acme"
        })
        
        data = response.json()
        assert data["status"] == "partial_failure"
        assert "Enrichment failed" in data["message"]
        assert data["email_sent"] is True

@pytest.mark.asyncio
@patch("main.generate_audit_pdf_bytes")
async def test_submit_pdf_generation_error(mock_pdf):
    """
    Test case: PDF generation fails (e.g., ReportLab error).
    Expects: 500 Internal Server Error.
    """
    mock_pdf.side_effect = Exception("PDF Engine Crash")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.post("/submit", data={
            "name": "John",
            "email": "john@example.com",
            "company": "Acme"
        })
        
        assert response.status_code == 500
        assert response.json()["status"] == "failure"

@pytest.mark.asyncio
@patch("main.send_email_with_pdf")
@patch("main.enrich_company")
@patch("main.generate_audit_pdf_bytes")
async def test_submit_smtp_failure(mock_pdf, mock_enrich, mock_email):
    """
    Test case: SMTP sending fails after internal retries.
    Expects: Response indicates email_sent=False and status 'partial_failure'.
    """
    mock_enrich.return_value = ({"name": "Acme"}, "Insights")
    mock_pdf.return_value = b"pdf"
    mock_email.return_value = False # Simulated failure after 2 attempts

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.post("/submit", data={
            "name": "John",
            "email": "john@example.com",
            "company": "Acme"
        })
        
        data = response.json()
        assert data["email_sent"] is False
        assert data["status"] == "partial_failure"

@pytest.mark.asyncio
@patch("main.archive_pdf_to_drive")
@patch("main.log_to_google_sheets")
@patch("main.send_email_with_pdf")
@patch("main.enrich_company")
@patch("main.generate_audit_pdf_bytes")
@patch("main.os.getenv")
async def test_submit_google_bonus_paths(mock_getenv, mock_pdf, mock_enrich, mock_email, mock_sheets, mock_drive):
    """
    Test case: Google credentials provided.
    Expects: archive_pdf_to_drive and log_to_google_sheets are called.
    """
    # Mock environment variables to trigger Google logic
    mock_getenv.side_effect = lambda k, default=None: {
        "GOOGLE_DRIVE_FOLDER_ID": "folder_123",
        "GOOGLE_SHEETS_SPREADSHEET_ID": "sheet_123"
    }.get(k, default)

    mock_enrich.return_value = ({"name": "Acme"}, "Insights")
    mock_pdf.return_value = b"pdf_content"
    mock_email.return_value = True
    mock_drive.return_value = "https://drive.google.com/test"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.post("/submit", data={
            "name": "John",
            "email": "john@example.com",
            "company": "Acme"
        })
        
        assert response.status_code == 200
        data = response.json()
        assert data["drive_link"] == "https://drive.google.com/test"
        
        # Verify integrations were triggered
        mock_drive.assert_called_once()
        mock_sheets.assert_called_once()

@pytest.mark.asyncio
async def test_index_page():
    """
    Test case: GET / returns HTML form.
    """
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.get("/")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        assert "<form" in response.text
        assert 'action="/submit"' in response.text
        assert 'method="post"' in response.text