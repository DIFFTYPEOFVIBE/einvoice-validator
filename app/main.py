"""FastAPI application and CLI entrypoint for E-Invoice Validator."""

from __future__ import annotations

import argparse
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Union
from xml.sax.saxutils import escape

from fastapi import Body, Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
import uvicorn

__version__ = "0.3.0"
SITE_URL = "https://invoicerepair.com"
INDEXNOW_KEY = os.environ.get("INDEXNOW_KEY", "4f8a2c1e9b7d5f3a0c6e8b1d4f2a7c9e")

from app.auth import KeyTier, close_redis, enforce_rate_limit
from app.billing import billing_router, webhook_router
from app.billing_claim import router as billing_claim_router
from app.checkout import router as checkout_router
from app.errors import register_exception_handlers
from app.health import router as health_router
from app.portal import router as portal_router
from app.logging_middleware import RequestIdLatencyMiddleware, configure_json_logging
from app.robots_middleware import PrivateRouteNoIndexMiddleware
from app.db import (
    get_hub_pages,
    get_pseo_page,
    get_related_pseo_pages,
    list_error_codes_for_hub,
    list_published_sitemap_entries,
    list_standard_hub_lastmod,
    list_standards_with_counts,
    record_rule_hit,
)
from app.rules import RULES, RuleCategory, RuleSeverity
from app.validator import (
    Invoice,
    InvoiceValidator,
    ValidationResult,
    validate_and_fix_invoice_xml,
    validate_and_fix_ubl_xml,
)

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR) if TEMPLATES_DIR.exists() else "templates")

DEFAULT_SAMPLE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2">
  <cbc:ID>INV-2027-001</cbc:ID>
  <cac:TaxTotal>
    <cbc:TaxAmount currencyID="EUR">19.00</cbc:TaxAmount>
  </cac:TaxTotal>
  <cac:LegalMonetaryTotal>
    <cbc:TaxExclusiveAmount currencyID="EUR">100.00</cbc:TaxExclusiveAmount>
    <cbc:TaxInclusiveAmount currencyID="EUR">125.00</cbc:TaxInclusiveAmount>
  </cac:LegalMonetaryTotal>
</Invoice>"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await close_redis()


configure_json_logging()
app = FastAPI(title="E-Invoice Pre-Flight Validator", version="0.3.0", lifespan=lifespan)
app.add_middleware(PrivateRouteNoIndexMiddleware)
app.add_middleware(RequestIdLatencyMiddleware)
register_exception_handlers(app)
app.include_router(health_router)
app.include_router(billing_claim_router)
app.include_router(checkout_router)
app.include_router(portal_router)
app.include_router(billing_router)
app.include_router(webhook_router)
validator = InvoiceValidator()


class ValidateRequest(BaseModel):
    xml: str = Field(..., min_length=10, max_length=2_000_000)
    profile: str = Field(default="auto", pattern="^(auto|peppol|xrechnung)$")
    auto_fix: bool = True


@app.post("/v1/validate")
def validate_invoice(
    req: ValidateRequest,
    tier: KeyTier = Depends(enforce_rate_limit),
) -> dict:
    effective_autofix = req.auto_fix and tier.allow_autofix
    try:
        result = validate_and_fix_invoice_xml(
            req.xml,
            profile=req.profile,
            auto_fix=effective_autofix,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Malformed XML: {exc}") from exc

    for f in result.findings:
        slug = {
            "PEPPOL-BIS-3": "peppol-bis-3",
            "XRECHNUNG": "xrechnung",
        }.get(f.standard, "en16931")
        record_rule_hit(slug, f.code, f.auto_fixed)

    return {
        "format": result.format,
        "tier": tier.tier,
        "valid": result.valid,
        "findings": [f.__dict__ for f in result.findings],
        "fixed_xml": result.fixed_xml,
        "retained": False,
    }


@app.get("/health", tags=["Health"])
def health_check() -> Dict[str, Any]:
    """Service health and rule status check."""
    return {
        "status": "healthy",
        "service": "invoicerepair",
        "version": __version__,
        "rules_loaded": len(validator.get_rules()),
    }


@app.get("/rules", tags=["Rules"])
def list_rules() -> Dict[str, Any]:
    """Lists all configured validation rules."""
    rules = validator.get_rules()
    return {
        "total": len(rules),
        "rules": [
            {
                "id": r.id,
                "name": r.name,
                "description": r.description,
                "category": r.category.value,
                "severity": r.severity.value,
                "standard": r.standard,
                "fix_hint": r.fix_hint,
            }
            for r in rules
        ],
    }


@app.post("/validate", response_model=ValidationResult, tags=["Validation"])
async def validate_invoice_legacy(request: Request) -> ValidationResult:
    """Validates a single e-invoice provided as JSON or XML body."""
    content_type = request.headers.get("content-type", "").lower()
    body = await request.body()

    if not body:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Request body cannot be empty.",
        )

    try:
        if "xml" in content_type or body.strip().startswith(b"<"):
            return validator.validate(body)
        else:
            payload = json.loads(body.decode("utf-8"))
            return validator.validate(payload)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid JSON payload: {exc}",
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Validation processing error: {exc}",
        )


@app.post("/validate/batch", response_model=List[ValidationResult], tags=["Validation"])
def validate_batch(invoices: List[Dict[str, Any]]) -> List[ValidationResult]:
    """Validates a batch of JSON invoices."""
    try:
        return validator.validate_batch(invoices)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Batch validation error: {exc}",
        )


@app.post("/fix/xml", response_model=ValidationResult, tags=["Fix"])
async def fix_ubl_xml_endpoint(request: Request, auto_fix: bool = True) -> ValidationResult:
    """Validates and auto-fixes issues in a UBL 2.1 XML e-invoice."""
    body = await request.body()
    if not body:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="XML body cannot be empty.")
    try:
        xml_text = body.decode("utf-8")
        return validate_and_fix_ubl_xml(xml_text, auto_fix=auto_fix)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"XML processing error: {exc}")


@app.get("/errors/{standard_slug}/{code_slug}-fix", response_class=HTMLResponse, tags=["SEO"])
def render_error_page(request: Request, standard_slug: str, code_slug: str) -> HTMLResponse:
    """Renders the programmatic SEO error guide page."""
    url_path = f"/errors/{standard_slug}/{code_slug}-fix"
    page = get_pseo_page(standard_slug, code_slug)

    if not page:
        # Fallback to local rule definitions if DB is disconnected
        matching_code = None
        for r_code in RULES:
            if r_code.lower().replace("_", "-") == code_slug.lower():
                matching_code = r_code
                break

        if matching_code:
            spec = RULES[matching_code]
            page = {
                "title": f"{spec.standard} {matching_code} Error Fix | InvoiceRepair",
                "meta_description": f"How to resolve {spec.standard} {matching_code} validation error: {spec.summary}",
                "h1": f"How to Fix {spec.standard} Error {matching_code}",
                "url_path": url_path,
                "code": matching_code,
                "summary": spec.summary,
                "fix_hint": spec.fix_hint,
                "severity": spec.severity,
                "standard_name": spec.standard,
                "standard_slug": standard_slug,
                "auto_fixable": matching_code in ("BR-CO-15", "PEPPOL-EN16931-R003"),
                "fix_strategy": "recalculate" if matching_code == "BR-CO-15" else "default_field",
                "sample_bad_xml": "<cbc:TaxInclusiveAmount>125.00</cbc:TaxInclusiveAmount>" if matching_code == "BR-CO-15" else None,
                "sample_fixed_xml": "<cbc:TaxInclusiveAmount>119.00</cbc:TaxInclusiveAmount>" if matching_code == "BR-CO-15" else None,
                "faq_json": [
                    {"question": f"What causes {matching_code}?", "answer": spec.summary},
                    {"question": f"How do I fix {matching_code}?", "answer": spec.fix_hint},
                    {"question": f"Can {matching_code} be auto-fixed?", "answer": "Yes, via pre-flight validation auto-fix." if matching_code in ("BR-CO-15", "PEPPOL-EN16931-R003") else "No, manual review required."},
                ],
            }
        else:
            raise HTTPException(status_code=404, detail="Error fix page not found")

    std_slug = page.get("standard_slug") or standard_slug
    std_name = page.get("standard_name") or standard_slug.upper()
    canonical_url = f"{SITE_URL}{page['url_path']}"

    faq_list = page.get("faq_json") or []
    if isinstance(faq_list, str):
        faq_list = json.loads(faq_list)
    page["faq_json"] = faq_list

    faq_entities = [
        {
            "@type": "Question",
            "name": item["question"] if "question" in item else item.get("q"),
            "acceptedAnswer": {"@type": "Answer", "text": item["answer"] if "answer" in item else item.get("a")},
        }
        for item in faq_list
    ]

    faq_ld = {
        "@type": "FAQPage",
        "mainEntity": faq_entities,
    }

    breadcrumb_ld = {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": 1,
                "name": "Home",
                "item": f"{SITE_URL}/",
            },
            {
                "@type": "ListItem",
                "position": 2,
                "name": "Validation Error Guides",
                "item": f"{SITE_URL}/errors",
            },
            {
                "@type": "ListItem",
                "position": 3,
                "name": f"{std_name} Hub",
                "item": f"{SITE_URL}/errors/{std_slug}",
            },
            {
                "@type": "ListItem",
                "position": 4,
                "name": f"{page['code']} Resolution Guide",
                "item": canonical_url,
            },
        ],
    }

    tech_article_ld = {
        "@type": "TechArticle",
        "headline": page.get("title") or f"How to Fix {std_name} Error {page['code']}",
        "description": page.get("meta_description") or f"Resolution guide for {page['code']}",
        "url": canonical_url,
        "articleSection": f"{std_name} E-Invoicing Compliance",
        "inLanguage": "en",
        "proficiencyLevel": "Expert",
        "publisher": {
            "@type": "Organization",
            "name": "InvoiceRepair",
            "url": SITE_URL,
        },
    }

    structured_ld = {
        "@context": "https://schema.org",
        "@graph": [
            breadcrumb_ld,
            tech_article_ld,
            faq_ld,
        ],
    }

    related_rules = get_related_pseo_pages(std_slug, page["code"], limit=6)

    return templates.TemplateResponse(
        request=request,
        name="error_page.html",
        context={
            "page": page,
            "sample_xml": page.get("sample_bad_xml") or DEFAULT_SAMPLE_XML,
            "canonical_url": canonical_url,
            "related_rules": related_rules,
            "structured_ld_json": json.dumps(structured_ld),
            "faq_ld_json": json.dumps({"@context": "https://schema.org", **faq_ld}),
        },
    )


@app.get("/", response_class=HTMLResponse, tags=["SEO"])
@app.get("/errors", response_class=HTMLResponse, tags=["SEO"])
def errors_index(request: Request):
    standards = list_standards_with_counts()
    rules = list_error_codes_for_hub(standard_slug=None)
    canonical_url = f"{SITE_URL}/errors"

    structured_ld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{SITE_URL}/"},
                    {"@type": "ListItem", "position": 2, "name": "Validation Error Guides", "item": canonical_url},
                ],
            },
            {
                "@type": "CollectionPage",
                "name": "InvoiceRepair — E-Invoicing Validation Error Index",
                "description": "Validate and auto-repair EU e-invoices against EN 16931, Peppol BIS 3.0, and XRechnung. Browse active error codes, BT mappings, and live fix guides.",
                "url": canonical_url,
            },
        ],
    }

    return templates.TemplateResponse(
        request=request,
        name="errors_hub.html",
        context={
            "page_title": "InvoiceRepair — EU E-Invoice Validator & Auto-Repair Engine",
            "meta_description": "Validate and auto-repair EU e-invoices against EN 16931, Peppol BIS 3.0, and XRechnung. Browse active error codes, BT mappings, and live fix guides.",
            "canonical_url": canonical_url,
            "h1": "InvoiceRepair — E-Invoicing Validation Error Index",
            "standards": standards,
            "active_standard": None,
            "total_rules": sum(s["rule_count"] for s in standards),
            "rules": rules,
            "sample_xml": DEFAULT_SAMPLE_XML,
            "structured_ld_json": json.dumps(structured_ld),
        },
    )


@app.get("/errors/{standard_slug}", response_class=HTMLResponse, tags=["SEO"])
def standard_errors_hub(request: Request, standard_slug: str):
    standards = list_standards_with_counts()
    active = next((s for s in standards if s["slug"] == standard_slug), None)
    if not active:
        raise HTTPException(status_code=404, detail="Standard not found")

    rules = list_error_codes_for_hub(standard_slug=standard_slug)
    canonical_url = f"{SITE_URL}/errors/{standard_slug}"

    structured_ld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{SITE_URL}/"},
                    {"@type": "ListItem", "position": 2, "name": "Validation Error Guides", "item": f"{SITE_URL}/errors"},
                    {"@type": "ListItem", "position": 3, "name": active["display_name"], "item": canonical_url},
                ],
            },
            {
                "@type": "CollectionPage",
                "name": f"{active['display_name']} Error Codes & Fixes | InvoiceRepair",
                "description": f"All active {active['display_name']} validation rules, XML auto-fix flags, and step-by-step remediation guides.",
                "url": canonical_url,
            },
        ],
    }

    return templates.TemplateResponse(
        request=request,
        name="errors_hub.html",
        context={
            "page_title": f"{active['display_name']} Error Codes & Fixes | InvoiceRepair",
            "meta_description": f"All active {active['display_name']} validation rules, XML auto-fix flags, and step-by-step remediation guides.",
            "canonical_url": canonical_url,
            "h1": f"{active['display_name']} Validation Error Codes",
            "standards": standards,
            "active_standard": active,
            "total_rules": active["rule_count"],
            "rules": rules,
            "structured_ld_json": json.dumps(structured_ld),
        },
    )




@app.get("/pricing", response_class=HTMLResponse, tags=["Billing"])
def pricing_page(request: Request) -> HTMLResponse:
    """Renders the subscription pricing and emergency pass comparison page."""
    return templates.TemplateResponse(
        request=request,
        name="pricing.html",
        context={
            "site_url": SITE_URL,
        },
    )


@app.get("/robots.txt", response_class=PlainTextResponse, tags=["SEO"])
def robots_txt() -> PlainTextResponse:
    base_url = SITE_URL.rstrip("/")
    body = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /v1/\n"
        "Disallow: /webhooks/\n"
        "Disallow: /billing/\n"
        f"Sitemap: {base_url}/sitemap.xml\n"
    )
    return PlainTextResponse(
        content=body,
        media_type="text/plain; charset=utf-8",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.get(f"/{INDEXNOW_KEY}.txt", response_class=PlainTextResponse, tags=["SEO"])
@app.get("/indexnow-key.txt", response_class=PlainTextResponse, tags=["SEO"])
def indexnow_key_endpoint() -> PlainTextResponse:
    """Serves the IndexNow key verification file for Bing, Yandex, and other search engines."""
    return PlainTextResponse(
        content=INDEXNOW_KEY,
        media_type="text/plain; charset=utf-8",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/{key_name}.txt", response_class=PlainTextResponse, tags=["SEO"])
def indexnow_dynamic_key_endpoint(key_name: str) -> PlainTextResponse:
    """Dynamic fallback for IndexNow key verification if key changed in runtime environment."""
    if key_name in (INDEXNOW_KEY, "indexnow-key"):
        return PlainTextResponse(
            content=INDEXNOW_KEY,
            media_type="text/plain; charset=utf-8",
            headers={"Cache-Control": "public, max-age=86400"},
        )
    raise HTTPException(status_code=404, detail="Key file not found")


def _format_lastmod(value: object) -> str:
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return datetime.now(timezone.utc).date().isoformat()


@app.get("/sitemap.xml", response_class=Response, tags=["SEO"])
def sitemap_xml() -> Response:
    page_entries = list_published_sitemap_entries()
    hub_entries = list_standard_hub_lastmod()

    # Map url_path -> (lastmod_str, changefreq, priority) so hubs & leaves stay deduplicated
    entries_by_path: dict[str, tuple[str, str, str]] = {}

    hub_dates = [_format_lastmod(row.get("lastmod")) for row in hub_entries]
    page_dates = [_format_lastmod(row.get("lastmod")) for row in page_entries]
    root_lastmod = max(hub_dates + page_dates, default=datetime.now(timezone.utc).date().isoformat())
    entries_by_path["/errors"] = (root_lastmod, "daily", "0.9")

    for row in hub_entries:
        path = f"/errors/{row['slug']}"
        entries_by_path[path] = (_format_lastmod(row.get("lastmod")), "daily", "0.8")

    for row in page_entries:
        path = row["url_path"]
        lastmod = _format_lastmod(row.get("lastmod"))
        existing = entries_by_path.get(path)
        if existing is None or lastmod > existing[0]:
            entries_by_path[path] = (lastmod, "weekly", "0.7")

    url_nodes = [
        "  <url>\n"
        f"    <loc>{escape(SITE_URL + path)}</loc>\n"
        f"    <lastmod>{lastmod}</lastmod>\n"
        f"    <changefreq>{changefreq}</changefreq>\n"
        f"    <priority>{priority}</priority>\n"
        "  </url>"
        for path, (lastmod, changefreq, priority) in sorted(entries_by_path.items())
    ]

    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(url_nodes)
        + "\n</urlset>\n"
    )
    return Response(
        content=xml,
        media_type="application/xml; charset=utf-8",
        headers={"Cache-Control": "public, max-age=300"},
    )



def cli_main():
    """Command-line interface runner."""
    parser = argparse.ArgumentParser(description="E-Invoice Validator CLI")
    parser.add_argument("--file", "-f", help="Path to invoice file (.json or .xml) to validate")
    parser.add_argument("--auto-fix", action="store_true", help="Auto-fix UBL XML issues where possible")
    parser.add_argument("--output", "-o", help="Optional path to write fixed XML file")
    parser.add_argument("--serve", "-s", action="store_true", help="Start the FastAPI HTTP server")
    parser.add_argument("--host", default="0.0.0.0", help="HTTP server host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8000, help="HTTP server port (default: 8000)")

    args = parser.parse_args()

    if args.serve:
        print(f"Starting E-Invoice Validator server on {args.host}:{args.port}...")
        uvicorn.run(app, host=args.host, port=args.port)
        return

    if args.file:
        try:
            with open(args.file, "r", encoding="utf-8") as f:
                content = f.read()

            if args.auto_fix and content.strip().startswith("<"):
                fix_res = validate_and_fix_ubl_xml(content, auto_fix=True)
                print(f"XML Auto-Fix Result for: {args.file}")
                print(f"Valid: {'YES' if fix_res.valid else 'NO'}")
                print(f"Total Findings: {len(fix_res.findings)}")
                for f in fix_res.findings:
                    status_tag = "[AUTO-FIXED]" if f.auto_fixed else f"[{f.severity.upper()}]"
                    print(f" - {status_tag} {f.code}: {f.message} (Hint: {f.fix_hint})")
                if fix_res.fixed_xml and args.output:
                    with open(args.output, "w", encoding="utf-8") as out:
                        out.write(fix_res.fixed_xml)
                    print(f"\nFixed XML successfully written to: {args.output}")
                sys.exit(0 if fix_res.valid else 1)

            result = validator.validate(content)
            print(f"Invoice Validation Result for: {args.file}")
            print(f"Valid: {'YES' if result.is_valid else 'NO'}")
            print(f"Invoice Number: {result.invoice_number}")
            print(f"Rules Evaluated: {result.total_rules_evaluated} (Passed: {result.passed_rules}, Failed: {result.failed_rules})")
            if result.errors:
                print("\n[ERRORS]")
                for err in result.errors:
                    print(f" - [{getattr(err, 'rule_id', getattr(err, 'code', ''))}] {getattr(err, 'field', 'general')}: {err.message}")
            if result.warnings:
                print("\n[WARNINGS]")
                for warn in result.warnings:
                    print(f" - [{getattr(warn, 'rule_id', getattr(warn, 'code', ''))}] {getattr(warn, 'field', 'general')}: {warn.message}")
            sys.exit(0 if result.is_valid else 1)
        except Exception as exc:
            print(f"Error reading or validating file: {exc}", file=sys.stderr)
            sys.exit(2)

    parser.print_help()


if __name__ == "__main__":
    cli_main()
