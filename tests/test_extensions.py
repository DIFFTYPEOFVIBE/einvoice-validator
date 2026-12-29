"""Tests for authentication, database extensions, and SEO endpoints."""

import os
from datetime import datetime, timezone
import xml.etree.ElementTree as ET
import app.main as main_mod
from fastapi import HTTPException
from fastapi.testclient import TestClient
import pytest

from app.auth import (
    ApiKeyInfo,
    KeyTier,
    _BUCKETS,
    enforce_rate_limit,
    generate_api_key,
    get_api_key_info,
    hash_api_key,
    verify_api_key,
)
from app.db import (
    get_hub_pages,
    get_pseo_page,
    list_error_codes_for_hub,
    list_published_sitemap_entries,
    list_standard_hub_lastmod,
    list_standards_with_counts,
    record_rule_hit,
)
from app.main import app
from app.validator import validate_and_fix_invoice_xml


def test_generate_and_hash_api_key():
    key1 = generate_api_key()
    key2 = generate_api_key()
    assert key1 != key2
    assert key1.startswith("sk_live_")
    assert len(key1) > 20

    h1 = hash_api_key("my_secret_key")
    h2 = hash_api_key("my_secret_key")
    assert h1 == h2
    assert len(h1) == 64  # SHA-256


def test_verify_api_key_tiers():
    # Anonymous when not required
    anon = verify_api_key(api_key=None)
    assert anon.tier == "anonymous"

    # Known free key
    free_info = verify_api_key(api_key="sk_test_free_12345")
    assert free_info.tier == "free"
    assert free_info.is_active is True

    # Known pro key
    pro_info = verify_api_key(api_key="sk_live_pro_998877")
    assert pro_info.tier == "pro"
    assert pro_info.rate_limit_per_minute == 600

    # Invalid key
    with pytest.raises(HTTPException) as exc_info:
        verify_api_key(api_key="invalid_key_xyz")
    assert exc_info.value.status_code == 403


def test_verify_api_key_required_mode(monkeypatch):
    monkeypatch.setenv("REQUIRE_API_KEY", "true")
    with pytest.raises(HTTPException) as exc_info:
        verify_api_key(api_key=None)
    assert exc_info.value.status_code == 401


def test_master_key_auth(monkeypatch):
    monkeypatch.setenv("EINVOICE_API_KEY", "master_enterprise_secret_2027")
    # Need to update module's MASTER_KEY reference for testing
    import app.auth as auth_mod
    monkeypatch.setattr(auth_mod, "MASTER_KEY", "master_enterprise_secret_2027")

    info = verify_api_key(api_key="master_enterprise_secret_2027")
    assert info.tier == "enterprise"
    assert info.rate_limit_per_minute >= 10000


def test_db_get_pseo_page_known_rules():
    page_br01 = get_pseo_page("en16931", "br-01")
    assert page_br01 is not None
    assert page_br01["code"] == "BR-01"
    assert "Invoice" in page_br01["meta_description"] or "BR-01" in page_br01["title"]

    page_r003 = get_pseo_page("peppol-bis-3", "peppol-en16931-r003")
    assert page_r003 is not None
    assert page_r003["code"] == "PEPPOL-EN16931-R003"
    assert page_r003["auto_fixable"] is True


def test_db_get_pseo_page_unknown():
    res = get_pseo_page("en16931", "non-existent-rule-999")
    assert res is None


def test_telemetry_safe_execution():
    # Calling telemetry should never raise an unhandled exception
    record_rule_hit("en16931", "BR-01", auto_fixed=False)
    record_rule_hit("peppol-bis-3", "PEPPOL-EN16931-R003", auto_fixed=True)


def test_rendered_pseo_pages():
    client = TestClient(app)

    # 1. EN 16931 BR-01 page
    res = client.get("/errors/en16931/br-01-fix")
    assert res.status_code == 200
    assert "text/html" in res.headers["content-type"]
    assert "BR-01" in res.text
    assert "Pre-Flight Checker" in res.text

    # 2. Peppol BIS 3.0 R003 page
    res2 = client.get("/errors/peppol-bis-3/peppol-en16931-r003-fix")
    assert res2.status_code == 200
    assert "PEPPOL-EN16931-R003" in res2.text

    # 3. 404 for unknown page
    res3 = client.get("/errors/en16931/unknown-rule-xyz-fix")
    assert res3.status_code == 404

    # 4. Errors hub directory page
    res_hub = client.get("/errors")
    assert res_hub.status_code == 200
    assert "E-Invoicing Validation Error Index" in res_hub.text
    assert "BR-01" in res_hub.text
    assert len(get_hub_pages()) > 0


def test_enforce_rate_limit_and_tiers():
    import asyncio
    from starlette.requests import Request
    _BUCKETS.clear()

    # Public caller (rpm=10)
    mock_request = Request({"type": "http", "method": "POST", "path": "/v1/validate", "headers": [], "client": ("192.168.1.100", 50000)})
    for _ in range(10):
        tier = asyncio.run(enforce_rate_limit(mock_request, x_api_key=None))
        assert tier.tier == "public"

    # 11th request exceeds limit
    with pytest.raises(HTTPException) as exc:
        asyncio.run(enforce_rate_limit(mock_request, x_api_key=None))
    assert exc.value.status_code == 429
    assert "Retry-After" in exc.value.headers

    # Starter tier key (rpm=120) with separate bucket
    starter_req = Request({"type": "http", "method": "POST", "path": "/v1/validate", "headers": [], "client": ("192.168.1.100", 50000)})
    tier = asyncio.run(enforce_rate_limit(starter_req, x_api_key="key_starter_1"))
    assert tier.tier == "starter"
    assert tier.allow_autofix is True
    _BUCKETS.clear()


def test_sitemap_entries_and_endpoint():
    hub_mods = list_standard_hub_lastmod()
    assert len(hub_mods) >= 3
    assert any(h["slug"] == "en16931" for h in hub_mods)

    entries = list_published_sitemap_entries()
    assert len(entries) > 0
    assert any("br-01" in e["url_path"].lower() for e in entries)

    client = TestClient(app)
    res = client.get("/sitemap.xml")
    assert res.status_code == 200
    assert "xml" in res.headers["content-type"]
    assert "<urlset" in res.text
    assert "<loc>" in res.text
    assert "/errors</loc>" in res.text
    assert "/errors/en16931</loc>" in res.text
    assert "<changefreq>daily</changefreq>" in res.text
    assert "<priority>0.9</priority>" in res.text
    assert "max-age=300" in res.headers.get("Cache-Control", "")

    # Test robots.txt
    res_robots = client.get("/robots.txt")
    assert res_robots.status_code == 200
    assert "User-agent: *" in res_robots.text
    assert "Sitemap: https://invoicerepair.com/sitemap.xml" in res_robots.text



def test_sitemap_includes_hubs_and_pages(monkeypatch) -> None:
    ts = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(main_mod, "list_standard_hub_lastmod", lambda: [{"slug": "xrechnung", "lastmod": ts}])
    monkeypatch.setattr(
        main_mod,
        "list_published_sitemap_entries",
        lambda: [{"url_path": "/errors/xrechnung/xr-11-fix", "lastmod": ts}],
    )

    client = TestClient(main_mod.app)
    res = client.get("/sitemap.xml")
    assert res.status_code == 200

    root = ET.fromstring(res.text)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = {el.text for el in root.findall("sm:url/sm:loc", ns)}
    assert locs == {
        f"{main_mod.SITE_URL}/errors",
        f"{main_mod.SITE_URL}/errors/xrechnung",
        f"{main_mod.SITE_URL}/errors/xrechnung/xr-11-fix",
    }


def test_validate_request_profile_pattern():
    client = TestClient(app)
    # Valid profile
    res1 = client.post("/v1/validate", json={"xml": "<Invoice><ID>INV</ID></Invoice>", "profile": "peppol"})
    assert res1.status_code == 200
    assert res1.json()["tier"] == "public"

    # Invalid profile
    res2 = client.post("/v1/validate", json={"xml": "<Invoice><ID>INV</ID></Invoice>", "profile": "invalid_profile"})
    assert res2.status_code == 422





SAMPLE_CII_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rsm:CrossIndustryInvoice xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"
                         xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"
                         xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100">
  <rsm:ExchangedDocumentContext>
    <ram:GuidelineSpecifiedDocumentContextParameter>
      <ram:ID>urn:cen.eu:en16931:2017</ram:ID>
    </ram:GuidelineSpecifiedDocumentContextParameter>
  </rsm:ExchangedDocumentContext>
  <rsm:ExchangedDocument>
    <ram:ID>CII-2027-001</ram:ID>
  </rsm:ExchangedDocument>
  <rsm:SupplyChainTradeTransaction>
    <ram:ApplicableHeaderTradeAgreement>
      <ram:BuyerReference>PO-9988</ram:BuyerReference>
    </ram:ApplicableHeaderTradeAgreement>
    <ram:ApplicableHeaderTradeSettlement>
      <ram:SpecifiedTradeSettlementHeaderMonetarySummation>
        <ram:TaxBasisTotalAmount>100.00</ram:TaxBasisTotalAmount>
        <ram:TaxTotalAmount>19.00</ram:TaxTotalAmount>
        <ram:GrandTotalAmount>125.00</ram:GrandTotalAmount>
      </ram:SpecifiedTradeSettlementHeaderMonetarySummation>
    </ram:ApplicableHeaderTradeSettlement>
  </rsm:SupplyChainTradeTransaction>
</rsm:CrossIndustryInvoice>"""


def test_cii_invoice_validation_and_autofix():
    res = validate_and_fix_invoice_xml(SAMPLE_CII_XML, profile="auto", auto_fix=True)
    assert res.format == "CII"
    assert res.valid is True
    assert res.fixed_xml is not None
    assert "119.00" in res.fixed_xml
    assert any(f.code == "BR-CO-15" and f.auto_fixed for f in res.findings)


def test_xrechnung_fail_closed_leitweg_id():
    # In XRechnung, missing BuyerReference must never be auto-invented
    cii_missing_ref = SAMPLE_CII_XML.replace("<ram:BuyerReference>PO-9988</ram:BuyerReference>", "")
    res = validate_and_fix_invoice_xml(cii_missing_ref, profile="xrechnung", auto_fix=True)
    assert res.format == "CII"
    assert res.valid is False
    assert any(f.code == "XR-11" and f.severity == "error" for f in res.findings)



CII_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rsm:CrossIndustryInvoice xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"
                          xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100">
  <rsm:ExchangedDocumentContext>
    <ram:GuidelineSpecifiedDocumentContextParameter>
      <ram:ID>urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0</ram:ID>
    </ram:GuidelineSpecifiedDocumentContextParameter>
  </rsm:ExchangedDocumentContext>
  <rsm:ExchangedDocument>
    <ram:ID>XR-2027-01</ram:ID>
  </rsm:ExchangedDocument>
  <rsm:SupplyChainTradeTransaction>
    <ram:ApplicableHeaderTradeAgreement/>
    <ram:ApplicableHeaderTradeSettlement>
      <ram:SpecifiedTradeSettlementHeaderMonetarySummation>
        <ram:TaxBasisTotalAmount>100.00</ram:TaxBasisTotalAmount>
        <ram:TaxTotalAmount>19.00</ram:TaxTotalAmount>
        <ram:GrandTotalAmount>130.00</ram:GrandTotalAmount>
      </ram:SpecifiedTradeSettlementHeaderMonetarySummation>
    </ram:ApplicableHeaderTradeSettlement>
  </rsm:SupplyChainTradeTransaction>
</rsm:CrossIndustryInvoice>"""


def test_cii_xrechnung_blocks_missing_leitweg_id_and_fixes_total() -> None:
    client = TestClient(app)
    res = client.post("/v1/validate", json={"xml": CII_XML, "profile": "xrechnung", "auto_fix": True})
    assert res.status_code == 200
    body = res.json()
    assert body["format"] == "CII"
    assert body["valid"] is False
    assert any(f["code"] == "XR-11" and f["severity"] == "error" for f in body["findings"])
    assert "119.00" in body["fixed_xml"]


def test_rate_limit_returns_429() -> None:
    client = TestClient(app)
    headers = {"X-Forwarded-For": "203.0.113.55"}
    payload = {"xml": CII_XML, "auto_fix": False}
    statuses = []
    for _ in range(25):
        code = client.post("/v1/validate", json=payload, headers=headers).status_code
        statuses.append(code)
        if code == 429:
            break
    assert 429 in statuses



@pytest.mark.asyncio
async def test_resolve_api_key_and_redis_lifecycle():
    from app.auth import close_redis, resolve_api_key

    assert await resolve_api_key(None) is None
    ctx = await resolve_api_key("key_starter_1")
    assert ctx is not None
    assert ctx.tier == "starter"
    await close_redis()


def test_list_standards_and_hub_filtering():
    stds = list_standards_with_counts()
    assert len(stds) >= 3
    assert any(s["slug"] == "en16931" for s in stds)

    all_rules = list_error_codes_for_hub()
    assert len(all_rules) > 0

    en_rules = list_error_codes_for_hub("en16931")
    assert all(r.get("standard_slug") == "en16931" for r in en_rules)

    client = TestClient(app)
    # Test all errors hub
    res_all = client.get("/errors")
    assert res_all.status_code == 200
    assert "All Standards" in res_all.text
    assert "active rules" in res_all.text

    # Test query param filtering
    res_query = client.get("/errors?standard=en16931")
    assert res_query.status_code == 200
    assert "EN 16931" in res_query.text

    # Test standard path parameter
    res_path = client.get("/errors/en16931")
    assert res_path.status_code == 200
    assert "EN 16931 Validation Error Codes" in res_path.text

    # Test 404 for unknown standard
    res_404 = client.get("/errors/unknown-mandate")
    assert res_404.status_code == 404


def test_healthz_endpoint_ok_and_degraded(monkeypatch):
    import app.health as health_mod
    from unittest.mock import AsyncMock

    client = TestClient(app)

    # 1. Both healthy -> 200
    monkeypatch.setattr(
        health_mod,
        "_check_postgres",
        AsyncMock(return_value=health_mod.DependencyStatus(status="ok", latency_ms=1.5)),
    )
    monkeypatch.setattr(
        health_mod,
        "_check_redis",
        AsyncMock(return_value=health_mod.DependencyStatus(status="ok", latency_ms=0.8)),
    )
    res_ok = client.get("/healthz")
    assert res_ok.status_code == 200
    data_ok = res_ok.json()
    assert data_ok["status"] == "ok"
    assert data_ok["checks"]["postgres"]["status"] == "ok"
    assert data_ok["checks"]["redis"]["status"] == "ok"

    # 2. Redis failing -> 503 degraded
    monkeypatch.setattr(
        health_mod,
        "_check_redis",
        AsyncMock(return_value=health_mod.DependencyStatus(status="error", latency_ms=2.0, detail="ConnectionRefusedError")),
    )
    res_deg = client.get("/healthz")
    assert res_deg.status_code == 503
    data_deg = res_deg.json()
    assert data_deg["status"] == "degraded"
    assert data_deg["checks"]["postgres"]["status"] == "ok"
    assert data_deg["checks"]["redis"]["status"] == "error"
    assert data_deg["checks"]["redis"]["detail"] == "ConnectionRefusedError"


