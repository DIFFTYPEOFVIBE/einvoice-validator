from datetime import datetime, timezone
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient
from fastapi.templating import Jinja2Templates

import app.main as main_mod


SAMPLE_STANDARDS = [
    {
        "slug": "en16931",
        "display_name": "EN 16931",
        "country_code": "EU",
        "syntax_family": "UBL / CII",
        "rule_count": 2,
    },
    {
        "slug": "xrechnung",
        "display_name": "XRechnung 3.0",
        "country_code": "DE",
        "syntax_family": "UBL / CII",
        "rule_count": 1,
    },
]

SAMPLE_RULES = [
    {
        "standard_slug": "en16931",
        "standard_name": "EN 16931",
        "code": "BR-01",
        "rule_version": "2025",
        "severity": "error",
        "auto_fixable": False,
        "bt_reference": "BT-1",
        "summary": "An Invoice shall have an Invoice number.",
        "url_path": "/errors/en16931/br-01-fix",
    },
    {
        "standard_slug": "xrechnung",
        "standard_name": "XRechnung 3.0",
        "code": "XR-11",
        "rule_version": "3.0",
        "severity": "error",
        "auto_fixable": False,
        "bt_reference": "BT-10",
        "summary": "BuyerReference / Leitweg-ID is mandatory.",
        "url_path": "/errors/xrechnung/xr-11-fix",
    },
]


@pytest.fixture
def hub_client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> TestClient:
    # Ensure templates exist even if a test runs from a slim working directory
    templates_dir = Path("templates")
    if not (templates_dir / "errors_hub.html").exists():
        tpl_dir = tmp_path / "templates"
        tpl_dir.mkdir()
        (tpl_dir / "errors_hub.html").write_text(
            "<h1>{{ h1 }}</h1><p>{{ total_rules }}</p>"
            "{% for r in rules %}<span>{{ r.code }}</span>{% endfor %}",
            encoding="utf-8",
        )
        monkeypatch.setattr(main_mod, "templates", Jinja2Templates(directory=str(tpl_dir)))

    ts = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)

    monkeypatch.setattr(main_mod, "SITE_URL", "https://example.com")
    monkeypatch.setattr(main_mod, "list_standards_with_counts", lambda: SAMPLE_STANDARDS)
    monkeypatch.setattr(
        main_mod,
        "list_error_codes_for_hub",
        lambda standard_slug=None: (
            SAMPLE_RULES
            if standard_slug is None
            else [r for r in SAMPLE_RULES if r["standard_slug"] == standard_slug]
        ),
    )
    monkeypatch.setattr(
        main_mod,
        "list_standard_hub_lastmod",
        lambda: [
            {"slug": "en16931", "lastmod": ts},
            {"slug": "xrechnung", "lastmod": ts},
        ],
    )
    monkeypatch.setattr(
        main_mod,
        "list_published_sitemap_entries",
        lambda: [
            {"url_path": "/errors/en16931/br-01-fix", "lastmod": ts},
            {"url_path": "/errors/xrechnung/xr-11-fix", "lastmod": ts},
        ],
    )

    return TestClient(main_mod.app)


def test_errors_hub_renders_all_standards_and_rules(hub_client: TestClient) -> None:
    res = hub_client.get("/errors")
    assert res.status_code == 200
    assert "text/html" in res.headers["content-type"]
    assert "BR-01" in res.text
    assert "XR-11" in res.text
    assert "https://example.com/errors" in res.text


def test_standard_hub_filters_rules_and_sets_canonical(hub_client: TestClient) -> None:
    res = hub_client.get("/errors/xrechnung")
    assert res.status_code == 200
    assert "XR-11" in res.text
    assert "BR-01" not in res.text
    assert "https://example.com/errors/xrechnung" in res.text


def test_unknown_standard_hub_returns_404(hub_client: TestClient) -> None:
    res = hub_client.get("/errors/does-not-exist")
    assert res.status_code == 404


def test_sitemap_xml_contains_hubs_and_deduped_leaves(
    hub_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ts = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(
        main_mod,
        "list_published_sitemap_entries",
        lambda: [
            {"url_path": "/errors/xrechnung/xr-11-fix", "lastmod": ts},
            {"url_path": "/errors/xrechnung/xr-11-fix", "lastmod": ts},
        ],
    )

    res = hub_client.get("/sitemap.xml")
    assert res.status_code == 200
    assert "application/xml" in res.headers["content-type"]

    root = ET.fromstring(res.text)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [el.text for el in root.findall("sm:url/sm:loc", ns)]

    assert len(locs) == len(set(locs))
    assert set(locs) == {
        "https://example.com/errors",
        "https://example.com/errors/en16931",
        "https://example.com/errors/xrechnung",
        "https://example.com/errors/xrechnung/xr-11-fix",
    }
