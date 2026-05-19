from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional, Tuple

import httpx
from openai import AsyncOpenAI


async def _mock_company_profile(company_name: str, website: Optional[str]) -> Dict[str, Any]:
    """
    Deterministically generate mock company profile + structured "insights inputs"
    so the system can continue even when real APIs fail.

    Returns:
        dict with basic company facts suitable for PDF/report generation.
    """
    website = website or f"https://{company_name.replace(' ', '').lower()}.com"
    return {
        "name": company_name,
        "domain": website.replace("https://", "").replace("http://", "").split("/")[0],
        "description": (
            f"{company_name} is a modern organization building value in its market. "
            "This profile is mock data used as a fallback when enrichment APIs fail."
        ),
        "industry": "Unknown (mock)",
        "employee_range": "Unknown (mock)",
        "location": "Unknown (mock)",
        "website": website,
        "sources": ["mock_clearbit_fallback"],
    }


async def _mock_insights_text(company_name: str) -> str:
    """
    Produce mock insights text formatted for downstream PDF sections.
    """
    return (
        "Strengths:\n"
        f"- {company_name} shows potential for customer-centric growth based on typical industry patterns.\n"
        "- Clear differentiation can be reinforced with messaging and product proof points.\n\n"
        "Risks:\n"
        "- Market saturation or unclear positioning may limit pipeline velocity.\n"
        "- Brand trust can be improved with case studies and transparent outcomes.\n\n"
        "Recommendations:\n"
        "- Publish a 30/60/90-day value narrative tailored to key buyer personas.\n"
        "- Add proof-led content (case studies, benchmarks) aligned to their likely pain points.\n"
        "- Create a lightweight outreach sequence that references relevant business outcomes.\n"
    )


async def _enrich_with_clearbit(
    client: httpx.AsyncClient,
    api_key: str,
    company_name: str,
    website: Optional[str],
) -> Dict[str, Any]:
    """
    Attempt Clearbit enrichment. Clearbit endpoints and fields can vary by account/plan.
    This function uses a best-effort approach:
      - Prefer domain lookup if website provided (search by domain).
      - Fall back to name-based guess if domain not resolvable.

    On error, raise to let the caller decide fallback.
    """
    base_url = os.getenv("CLEARBIT_API_BASE_URL", "https://company.clearbit.com/v1/companies")
    headers = {"Authorization": f"Bearer {api_key}"}

    domain: Optional[str] = None
    if website:
        domain = website.replace("https://", "").replace("http://", "").split("/")[0].strip()

    if domain:
        url = f"{base_url}/domain/{domain}"
    else:
        # Best-effort fallback. Not all accounts support this; may fail and trigger fallback.
        url = f"{base_url}/company?name={httpx.utils.quote(company_name)}"

    resp = await client.get(url, headers=headers, timeout=20)
    resp.raise_for_status()
    data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else resp.text
    if isinstance(data, str):
        # If Clearbit returns plain text, convert to a minimal dict.
        return {"name": company_name, "raw": data, "sources": ["clearbit_non_json_response"]}
    data["name"] = data.get("name") or company_name
    data["sources"] = data.get("sources") or ["clearbit"]
    return data


async def _generate_ai_insights(
    openai_client: AsyncOpenAI,
    model: str,
    company_data: Dict[str, Any],
    lead_name: Optional[str] = None,
) -> str:
    """
    Use OpenAI to create business insights in a PDF-friendly format:
      - Strengths
      - Risks
      - 3 recommendations

    If OpenAI fails, caller will fallback.
    """
    company_name = company_data.get("name") or "the company"

    prompt = (
        "You are a sales strategy analyst. Using the company profile below, generate a concise "
        "business audit for a lead follow-up.\n\n"
        f"Company profile (JSON):\n{json.dumps(company_data, ensure_ascii=False, indent=2)}\n\n"
        "Output format (exact headings, keep it short):\n"
        "Strengths:\n"
        "- ...\n"
        "Risks:\n"
        "- ...\n"
        "Recommendations:\n"
        "1) ...\n"
        "2) ...\n"
        "3) ...\n\n"
        "Tailor recommendations for sales outreach and discovery calls."
    )

    # Using a single user message for deterministic output structure.
    completion = await openai_client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.4,
    )
    return completion.choices[0].message.content.strip()


async def enrich_company(
    company_name: str,
    website: Optional[str],
) -> Tuple[Dict[str, Any], str]:
    """
    Enrich company data and generate personalized business insights.

    Args:
        company_name: Company name from the lead form.
        website: Optional website URL from the lead form.

    Returns:
        (company_data_dict, insights_text)

    Behavior:
        - If USE_MOCK=true, skip real APIs and return mock data.
        - On Clearbit failure, use mock company profile.
        - On OpenAI failure, use mock insights text.
        - Never raise; always return something usable for PDF generation.
    """
    use_mock = os.getenv("USE_MOCK", "true").lower() == "true"
    model = os.getenv("OPENAI_MODEL", "gpt-3.5-turbo")

    if use_mock:
        company_data = await _mock_company_profile(company_name, website)
        insights_text = await _mock_insights_text(company_name)
        return company_data, insights_text

    openai_api_key = os.getenv("OPENAI_API_KEY", "").strip()
    clearbit_api_key = os.getenv("CLEARBIT_API_KEY", "").strip()

    async with httpx.AsyncClient() as http_client:
        try:
            if not clearbit_api_key:
                raise RuntimeError("CLEARBIT_API_KEY missing")
            company_data = await _enrich_with_clearbit(
                client=http_client,
                api_key=clearbit_api_key,
                company_name=company_name,
                website=website,
            )
        except Exception:
            company_data = await _mock_company_profile(company_name, website)
            # keep mock as fallback, continue

    insights_text: str
    try:
        if not openai_api_key:
            raise RuntimeError("OPENAI_API_KEY missing")

        openai_client = AsyncOpenAI(api_key=openai_api_key)
        insights_text = await _generate_ai_insights(
            openai_client=openai_client,
            model=model,
            company_data=company_data,
        )
    except Exception:
        insights_text = await _mock_insights_text(company_name)

    return company_data, insights_text
