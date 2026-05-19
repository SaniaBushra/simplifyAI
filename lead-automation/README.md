# Lead Automation — Prototype (FastAPI + Enrichment + PDF + Email + Optional Google)

This project is a production-ready **prototype** of an automated lead follow-up system:
- Receives lead data via a web form (`GET /`) and form post (`POST /submit`)
- Enriches company data via **Clearbit** (or mock fallback)
- Generates personalized **business insights** via **OpenAI**
- Creates a professional **PDF audit report** using **ReportLab**
- Emails the PDF to the lead via **SMTP (Gmail App Password)** with **one retry**
- **Bonus**: logs leads to **Google Sheets** and uploads PDFs to **Google Drive** using a **service account**

---

## Project Structure
- `main.py` — FastAPI app + main workflow orchestration
- `enrichment.py` — Clearbit enrichment + OpenAI insights (async, with mock fallback)
- `pdf_generator.py` — ReportLab PDF generation (returns PDF as bytes)
- `email_sender.py` — SMTP email sender with PDF attachment + retry
- `google_integration.py` — Google Sheets logging + Drive archiving (graceful no-op)
- `templates/index.html` — simple HTML form

---

## Prerequisites
- Python 3.10+ recommended
- A Gmail account with **App Passwords** enabled
- (Optional) Clearbit API key
- (Optional) OpenAI API key
- (Optional bonus) Google service account JSON + Sheets/Drive IDs

---

## Setup

### 1) Create env file
Copy:
```bash
cp lead-automation/.env.example lead-automation/.env
```

Edit `lead-automation/.env` and set required values.

#### Required for real OpenAI/Clearbit (if you set `USE_MOCK=false`)
- `OPENAI_API_KEY`
- `CLEARBIT_API_KEY`

#### Required for email
- `SMTP_USERNAME` (your Gmail address)
- `SMTP_APP_PASSWORD` (Gmail App Password)
- `EMAIL_FROM_NAME`

---

## How to get API keys

### Gmail App Password
1. Go to your Google Account → Security
2. Enable **2-Step Verification**
3. Create an **App Password** for “Mail”
4. Put it into `SMTP_APP_PASSWORD`

### OpenAI API Key
1. Create an API key in OpenAI dashboard
2. Set `OPENAI_API_KEY` in `.env`

### Clearbit API Key
Clearbit endpoints and required headers/fields can vary by plan/account.
This prototype uses a best-effort approach and will fall back to mock data if Clearbit fails.
Set `CLEARBIT_API_KEY` in `.env`.

---

## Google Bonus Features (Sheets + Drive)

### Service account credentials
You must create a Google Cloud project → enable Sheets + Drive APIs → create a **service account**.

Then choose ONE method in `.env`:
- `GOOGLE_APPLICATION_CREDENTIALS_PATH=/full/path/to/service_account.json`
**or**
- `GOOGLE_SERVICE_ACCOUNT_JSON='{"type":"service_account", ... }'`

### IDs
Set:
- `GOOGLE_SHEETS_SPREADSHEET_ID` (spreadsheet key)
- `GOOGLE_SHEETS_TAB_NAME` (default: `Leads`)
- `GOOGLE_DRIVE_FOLDER_ID` (folder where PDFs are uploaded)

**If credentials/IDs are missing, the app will continue normally** and simply skip bonus logging/archiving.

---

## Install & Run

From the repository root (where `lead-automation/` exists):

```bash
cd lead-automation
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

### Open the form
- `http://127.0.0.1:8000/`

---

## Usage

### Submit lead
The HTML form posts to:
- `POST /submit`

Expected fields:
- `name` (required)
- `email` (required, valid email)
- `company` (required)
- `website` (optional)

### Expected response
`POST /submit` returns JSON containing:
- `status` (success/failure)
- `message`
- `email_sent` (boolean)
- `drive_link` (optional string; empty if skipped)

---

## Error Handling Notes
- **Clearbit failure** → mock company profile, continue
- **OpenAI failure** → mock insights, continue
- **Email sending failure**:
  - attempts SMTP send
  - retries **once**
  - returns `email_sent=false` if still failing
- **Google Sheets/Drive**:
  - if credentials/IDs missing → no-op (no crash)

---

## Limitations
- Clearbit schema/fields vary; this prototype stores enrichment results best-effort into the PDF.
- OpenAI output is parsed heuristically into strengths/risks/recommendations. If formatting changes, you may need to adjust parsing.
- Email deliverability depends on Gmail settings and recipient spam filters.
- PDF generation is text-based (no HTML-to-PDF conversion).

---

## Security
- Secrets are read from environment variables / `.env`
- Do not commit `.env` (it is ignored by `.gitignore`)
