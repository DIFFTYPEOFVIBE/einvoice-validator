import json
import re
from datetime import datetime, timezone
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.db import get_related_pseo_pages


def test_get_related_pseo_pages_fallback():
    """Verify fallback returns sibling rules excluding the current code."""
    related = get_related_pseo_pages("en16931", "BR-01", limit=4)
    assert len(related) == 4
    codes = [r["code"] for r in related]
    assert "BR-01" not in codes
    assert any(c.startswith("BR-") for c in codes)
    for r in related:
        assert "url_path" in r
        assert "summary" in r
        assert "severity" in r


def test_error_page_renders_breadcrumbs_and_cross_links():
    """Verify that an error guide renders breadcrumbs, related rules, and standard links."""
    client = TestClient(main_mod.app)
    res = client.get("/errors/en16931/br-co-15-fix")
    assert res.status_code == 200
    html = res.text

    # 1. Breadcrumbs
    assert 'aria-label="Breadcrumb"' in html
    assert 'href="/"' in html
    assert 'href="/errors"' in html
    assert 'href="/errors/en16931"' in html
    assert "BR-CO-15" in html

    # 2. Header and footer navigation
    assert 'class="site-brand"' in html
    assert 'class="site-footer"' in html
    assert 'href="/sitemap.xml"' in html

    # 3. Canonical link
    assert '<link rel="canonical" href="https://invoicerepair.com/errors/en16931/br-co-15-fix"' in html

    # 4. Related rules section
    assert "Related" in html and "Validation Rules" in html
    assert 'class="related-grid"' in html
    assert 'href="/errors/en16931"' in html
    assert 'href="/errors/en16931/br-01-fix"' in html

    # 5. Upgraded JSON-LD structured data with @graph
    json_ld_matches = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.DOTALL)
    assert len(json_ld_matches) >= 1
    ld_data = json.loads(json_ld_matches[0])

    assert "@graph" in ld_data
    graph = ld_data["@graph"]
    types = [node.get("@type") for node in graph]
    assert "BreadcrumbList" in types
    assert "TechArticle" in types
    assert "FAQPage" in types

    breadcrumb_node = next(n for n in graph if n.get("@type") == "BreadcrumbList")
    items = breadcrumb_node["itemListElement"]
    assert len(items) == 4
    assert items[0]["name"] == "Home"
    assert items[1]["name"] == "Validation Error Guides"
    assert "EN16931" in items[2]["name"] or "EN 16931" in items[2]["name"]
    assert "BR-CO-15" in items[3]["name"]


def test_hub_pages_render_structured_data_and_standards_section():
    """Verify /errors and /errors/{standard_slug} render valid structured data and section tags."""
    client = TestClient(main_mod.app)

    # 1. Main /errors hub
    res_errors = client.get("/errors")
    assert res_errors.status_code == 200
    html_errors = res_errors.text

    assert '<section class="standards">' in html_errors
    assert 'id="standard-search"' in html_errors
    assert 'class="site-header"' in html_errors
    assert 'class="site-footer"' in html_errors

    json_ld_errors = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html_errors, re.DOTALL)
    assert len(json_ld_errors) >= 1
    ld_errors = json.loads(json_ld_errors[0])
    graph_errors = ld_errors.get("@graph", [])
    types_errors = [n.get("@type") for n in graph_errors]
    assert "BreadcrumbList" in types_errors
    assert "CollectionPage" in types_errors

    # 2. Specific standard hub /errors/en16931
    res_std = client.get("/errors/en16931")
    assert res_std.status_code == 200
    html_std = res_std.text

    assert '<section class="standards">' in html_std
    assert "EN 16931" in html_std
    assert 'href="/errors"' in html_std


def test_flagship_deepened_rules_render_correctly():
    """Verify newly added flagship rules for EN16931, Peppol, and XRechnung render correctly."""
    client = TestClient(main_mod.app)

    # 1. EN 16931 BR-05 (InvoiceTypeCode)
    res_br05 = client.get("/errors/en16931/br-05-fix")
    assert res_br05.status_code == 200
    assert "BR-05" in res_br05.text
    assert "InvoiceTypeCode" in res_br05.text
    assert "380" in res_br05.text

    # 2. Peppol BIS 3.0 R006 (EndpointID)
    res_r006 = client.get("/errors/peppol-bis-3/peppol-en16931-r006-fix")
    assert res_r006.status_code == 200
    assert "PEPPOL-EN16931-R006" in res_r006.text
    assert "EndpointID" in res_r006.text

    # 3. XRechnung BR-DE-12 (Seller contact email)
    res_de12 = client.get("/errors/xrechnung/br-de-12-fix")
    assert res_de12.status_code == 200
    assert "BR-DE-12" in res_de12.text
    assert "ElectronicMail" in res_de12.text

    # 4. Factur-X FX-PROFILE-MIN
    res_fx = client.get("/errors/factur-x/fx-profile-min-fix")
    assert res_fx.status_code == 200
    assert "FX-PROFILE-MIN" in res_fx.text
    assert "MINIMUM" in res_fx.text or "basic" in res_fx.text

    # 5. Polish KSeF KSEF-P-18A (Split payment MPP)
    res_ksef = client.get("/errors/ksef/ksef-p-18a-fix")
    assert res_ksef.status_code == 200
    assert "KSEF-P-18A" in res_ksef.text
    assert "P_18A" in res_ksef.text
    # 6. Batch 39 Walmart EDI WMT-810-PO
    res_wmt = client.get("/errors/walmart-edi/wmt-810-po-fix")
    assert res_wmt.status_code == 200
    assert "WMT-810-PO" in res_wmt.text
    assert "10 digits" in res_wmt.text

    # 7. Batch 39 DHL Express EDI DHL-AWB-01
    res_dhl = client.get("/errors/dhl-express-edi/dhl-awb-01-fix")
    assert res_dhl.status_code == 200
    assert "DHL-AWB-01" in res_dhl.text
    assert "modulo-7" in res_dhl.text



