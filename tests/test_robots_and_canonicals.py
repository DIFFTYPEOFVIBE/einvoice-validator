from datetime import datetime, timezone
from pathlib import Path
import re

import pytest
from fastapi.testclient import TestClient
from fastapi.templating import Jinja2Templates

import app.main as main_mod

CANONICAL_RE = re.compile(
    r'<link[^>]+rel=["\']canonical["\'][^>]*href=["\']([^"\']+)["\'][^>]*>',
    re.IGNORECASE,
)

SAMPLE_STANDARDS = [
    {
        "slug": "en16931",
        "display_name": "EN 16931",
        "country_code": "EU",
        "syntax_family": "UBL / CII",
        "rule_count": 1,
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
def seo_client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> TestClient:
    templates_dir = Path("templates")
    if not (templates_dir / "errors_hub.html").exists():
        tpl_dir = tmp_path / "templates"
        tpl_dir.mkdir()
        (tpl_dir / "errors_hub.html").write_text(
            "<html><head>"
            '<link rel="canonical" href="{{ canonical_url }}" />'
            "</head><body><h1>{{ h1 }}</h1></body></html>",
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
        lambda: [{"slug": s["slug"], "lastmod": ts} for s in SAMPLE_STANDARDS],
    )
    monkeypatch.setattr(main_mod, "list_published_sitemap_entries", lambda: [])

    return TestClient(main_mod.app)


def test_robots_txt_references_sitemap_xml(seo_client: TestClient) -> None:
    res = seo_client.get("/robots.txt")
    assert res.status_code == 200
    assert "text/plain" in res.headers["content-type"]
    assert "Disallow: /v1/" in res.text
    assert "Disallow: /webhooks/" in res.text
    assert "Disallow: /billing/" in res.text
    assert "max-age=3600" in res.headers.get("Cache-Control", "")

    sitemap_lines = [
        line.strip()
        for line in res.text.splitlines()
        if line.strip().lower().startswith("sitemap:")
    ]
    assert sitemap_lines == ["Sitemap: https://example.com/sitemap.xml"]


@pytest.mark.parametrize(
    ("path", "expected_canonical"),
    [
        ("/errors", "https://example.com/errors"),
        ("/errors/en16931", "https://example.com/errors/en16931"),
        ("/errors/xrechnung", "https://example.com/errors/xrechnung"),
    ],
)
def test_hub_pages_emit_single_canonical_tag(
    seo_client: TestClient,
    path: str,
    expected_canonical: str,
) -> None:
    res = seo_client.get(path)
    assert res.status_code == 200
    assert "text/html" in res.headers["content-type"]

    matches = CANONICAL_RE.findall(res.text)
    assert len(matches) == 1, f"Expected exactly 1 canonical tag on {path}, got {matches}"
    assert matches[0] == expected_canonical


def test_robots_txt_disallows_private_routes_and_links_sitemap(monkeypatch) -> None:
    monkeypatch.setattr(main_mod, "SITE_URL", "https://example.com/")
    client = TestClient(main_mod.app)

    res = client.get("/robots.txt")
    assert res.status_code == 200
    assert "text/plain" in res.headers["content-type"]
    assert "Disallow: /v1/" in res.text
    assert "Disallow: /webhooks/" in res.text
    assert "Disallow: /billing/" in res.text
    assert "Sitemap: https://example.com/sitemap.xml" in res.text

