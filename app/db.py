import os
import psycopg
from psycopg.rows import dict_row

from app.rules import RULES

DATABASE_URL = os.environ.get("DATABASE_URL", "")


def _fallback_rule_page(standard_slug: str, code_slug: str) -> dict | None:
    """Fallback generator for local dev / testing when DB is disconnected."""
    for r_code, spec in RULES.items():
        if r_code.lower().replace("_", "-") == code_slug.lower():
            return {
                "url_path": f"/errors/{standard_slug}/{code_slug}-fix",
                "title": f"{spec.standard} {r_code} Error Fix | E-Invoice Validator",
                "meta_description": f"Fix {spec.standard} {r_code} e-invoice validation error. {spec.summary}",
                "h1": f"How to Fix {spec.standard} Error {r_code}",
                "body_markdown": f"## What {r_code} triggers\n\n{spec.summary}\n\n## How to resolve it\n\n{spec.fix_hint}",
                "faq_json": [
                    {"question": f"What causes {r_code}?", "answer": spec.summary},
                    {"question": f"How do I fix {r_code}?", "answer": spec.fix_hint},
                    {"question": f"Can {r_code} be auto-fixed?", "answer": "Yes, via pre-flight validation auto-fix." if r_code in ("BR-CO-15", "PEPPOL-EN16931-R003") else "No, manual review required."},
                ],
                "cta_variant": "validator_autofix_embed" if r_code in ("BR-CO-15", "PEPPOL-EN16931-R003") else "validator_embed",
                "code": r_code,
                "rule_version": "1.0",
                "severity": spec.severity,
                "auto_fixable": r_code in ("BR-CO-15", "PEPPOL-EN16931-R003"),
                "bt_reference": "BT-112" if r_code == "BR-CO-15" else ("BT-10" if "R003" in r_code else "BT-1"),
                "target_xpath": "./cac:LegalMonetaryTotal/cbc:TaxInclusiveAmount" if r_code == "BR-CO-15" else None,
                "sample_bad_xml": "<cbc:TaxInclusiveAmount>125.00</cbc:TaxInclusiveAmount>" if r_code == "BR-CO-15" else None,
                "sample_fixed_xml": "<cbc:TaxInclusiveAmount>119.00</cbc:TaxInclusiveAmount>" if r_code == "BR-CO-15" else None,
                "standard_name": spec.standard,
                "standard_slug": standard_slug,
            }
    return None


def get_pseo_page(standard_slug: str, code_slug: str) -> dict | None:
    if not DATABASE_URL:
        return _fallback_rule_page(standard_slug, code_slug)

    url_path = f"/errors/{standard_slug}/{code_slug}-fix"
    query = """
        SELECT
            p.url_path,
            p.title,
            p.meta_description,
            p.h1,
            p.body_markdown,
            p.faq_json,
            p.cta_variant,
            ec.code,
            ec.rule_version,
            ec.severity,
            ec.auto_fixable,
            ec.bt_reference,
            ec.target_xpath,
            ec.sample_bad_xml,
            ec.sample_fixed_xml,
            st.display_name AS standard_name,
            st.slug AS standard_slug
        FROM pseo_pages p
        JOIN error_codes ec ON ec.id = p.error_code_id
        JOIN standards st ON st.id = ec.standard_id
        WHERE p.url_path = %s
          AND p.status = 'published'
        LIMIT 1;
    """
    try:
        with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute(query, (url_path,))
                row = cur.fetchone()
                return row if row else _fallback_rule_page(standard_slug, code_slug)
    except Exception:
        return _fallback_rule_page(standard_slug, code_slug)


def get_related_pseo_pages(standard_slug: str, current_code: str, limit: int = 6) -> list[dict]:
    """Fetches sibling published error guides for the same standard, falling back to cross-standard guides."""
    if not DATABASE_URL:
        all_rules = []
        for code, spec in RULES.items():
            if code != current_code:
                std_slug = "peppol-bis-3" if "PEPPOL" in code else "en16931"
                std_name = "Peppol BIS 3.0" if "PEPPOL" in code else "EN 16931"
                all_rules.append({
                    "code": code,
                    "severity": spec.severity,
                    "auto_fixable": code in ("BR-CO-15", "PEPPOL-EN16931-R003"),
                    "summary": spec.summary,
                    "url_path": f"/errors/{std_slug}/{code.lower().replace('_', '-')}-fix",
                    "standard_slug": std_slug,
                    "standard_name": std_name,
                })
        return all_rules[:limit]

    query_siblings = """
        SELECT
            ec.code,
            ec.severity,
            ec.auto_fixable,
            ec.summary,
            p.url_path,
            st.slug AS standard_slug,
            st.display_name AS standard_name
        FROM pseo_pages p
        JOIN error_codes ec ON ec.id = p.error_code_id
        JOIN standards st ON st.id = ec.standard_id
        WHERE st.slug = %s
          AND ec.code != %s
          AND p.status = 'published'
        ORDER BY ec.code ASC
        LIMIT %s;
    """
    try:
        with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute(query_siblings, (standard_slug, current_code, limit))
                siblings = cur.fetchall() or []
                if len(siblings) < limit:
                    needed = limit - len(siblings)
                    exclude_codes = [r["code"] for r in siblings] + [current_code]
                    query_fill = """
                        SELECT
                            ec.code,
                            ec.severity,
                            ec.auto_fixable,
                            ec.summary,
                            p.url_path,
                            st.slug AS standard_slug,
                            st.display_name AS standard_name
                        FROM pseo_pages p
                        JOIN error_codes ec ON ec.id = p.error_code_id
                        JOIN standards st ON st.id = ec.standard_id
                        WHERE NOT (ec.code = ANY(%s))
                          AND p.status = 'published'
                        ORDER BY ec.id ASC
                        LIMIT %s;
                    """
                    cur.execute(query_fill, (exclude_codes, needed))
                    fill_rows = cur.fetchall() or []
                    siblings.extend(fill_rows)
                return siblings
    except Exception:
        all_rules = []
        for code, spec in RULES.items():
            if code != current_code:
                std_slug = "peppol-bis-3" if "PEPPOL" in code else "en16931"
                std_name = "Peppol BIS 3.0" if "PEPPOL" in code else "EN 16931"
                all_rules.append({
                    "code": code,
                    "severity": spec.severity,
                    "auto_fixable": code in ("BR-CO-15", "PEPPOL-EN16931-R003"),
                    "summary": spec.summary,
                    "url_path": f"/errors/{std_slug}/{code.lower().replace('_', '-')}-fix",
                    "standard_slug": std_slug,
                    "standard_name": std_name,
                })
        return all_rules[:limit]


_db_disabled = False


def record_rule_hit(standard_slug: str, code: str, auto_fixed: bool) -> None:
    """Anonymized telemetry only — never stores XML payloads or PII."""
    global _db_disabled
    if not DATABASE_URL or _db_disabled:
        return
    query = """
        INSERT INTO validation_rule_stats (bucket_date, standard_id, code, hit_count, auto_fixed_count)
        SELECT CURRENT_DATE, st.id, %s, 1, %s
        FROM standards st
        WHERE st.slug = %s
        ON CONFLICT (bucket_date, standard_id, code) DO UPDATE SET
            hit_count = validation_rule_stats.hit_count + 1,
            auto_fixed_count = validation_rule_stats.auto_fixed_count + EXCLUDED.auto_fixed_count;
    """
    try:
        with psycopg.connect(DATABASE_URL, connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute(query, (code, 1 if auto_fixed else 0, standard_slug))
    except Exception:
        _db_disabled = True



def list_published_sitemap_entries() -> list[dict]:
    query = """
        SELECT
            url_path,
            COALESCE(updated_at, published_at, created_at) AS lastmod
        FROM pseo_pages
        WHERE status = 'published'
        ORDER BY url_path ASC;
    """
    if not DATABASE_URL:
        from datetime import datetime, timezone
        now_dt = datetime.now(timezone.utc)
        return [
            {
                "url_path": f"/errors/{('peppol-bis-3' if 'PEPPOL' in code else 'en16931')}/{code.lower().replace('_', '-')}-fix",
                "lastmod": now_dt,
            }
            for code in sorted(RULES.keys())
        ]

    try:
        with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute(query)
                return cur.fetchall()
    except Exception:
        from datetime import datetime, timezone
        now_dt = datetime.now(timezone.utc)
        return [
            {
                "url_path": f"/errors/{('peppol-bis-3' if 'PEPPOL' in code else 'en16931')}/{code.lower().replace('_', '-')}-fix",
                "lastmod": now_dt,
            }
            for code in sorted(RULES.keys())
        ]



def get_hub_pages() -> list[dict]:
    query = """
        SELECT
            p.url_path,
            p.title,
            p.meta_description,
            p.h1,
            ec.code,
            ec.rule_version,
            ec.severity,
            ec.auto_fixable,
            ec.fix_strategy,
            ec.bt_reference,
            ec.summary,
            ec.fix_hint,
            st.display_name AS standard_name,
            st.slug AS standard_slug
        FROM pseo_pages p
        JOIN error_codes ec ON ec.id = p.error_code_id
        JOIN standards st ON st.id = ec.standard_id
        WHERE p.status = 'published'
        ORDER BY st.slug ASC, ec.code ASC;
    """
    if DATABASE_URL:
        try:
            with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=5) as conn:
                with conn.cursor() as cur:
                    cur.execute(query)
                    rows = cur.fetchall()
                    if rows:
                        return rows
        except Exception:
            pass

    pages = []
    for code, spec in sorted(RULES.items()):
        std_slug = "peppol-bis-3" if "PEPPOL" in code else "en16931"
        std_name = "Peppol BIS 3.0" if "PEPPOL" in code else "EN 16931"
        pages.append({
            "url_path": f"/errors/{std_slug}/{code.lower().replace('_', '-')}-fix",
            "title": f"{std_name} {code} Error Fix | E-Invoice Validator",
            "meta_description": f"How to resolve {code} error: {spec.summary}",
            "h1": f"How to Fix {std_name} Error {code}",
            "code": code,
            "rule_version": "1.0",
            "severity": spec.severity,
            "auto_fixable": code in ("BR-CO-15", "PEPPOL-EN16931-R003"),
            "fix_strategy": "recalculate" if code == "BR-CO-15" else ("default_field" if "R003" in code else "manual"),
            "bt_reference": "BT-112" if code == "BR-CO-15" else ("BT-10" if "R003" in code else "BT-1"),
            "summary": spec.summary,
            "fix_hint": spec.fix_hint,
            "standard_name": std_name,
            "standard_slug": std_slug,
        })
    return pages


def list_standards_with_counts() -> list[dict]:
    query = """
        SELECT
            st.slug,
            st.display_name,
            st.country_code,
            st.syntax_family,
            COUNT(ec.id) FILTER (WHERE ec.is_active) AS rule_count
        FROM standards st
        LEFT JOIN error_codes ec ON ec.standard_id = st.id
        GROUP BY st.id, st.slug, st.display_name, st.country_code, st.syntax_family
        ORDER BY st.id ASC;
    """
    if DATABASE_URL:
        try:
            with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=5) as conn:
                with conn.cursor() as cur:
                    cur.execute(query)
                    rows = cur.fetchall()
                    if rows:
                        return rows
        except Exception:
            pass

    return [
        {"slug": "en16931", "display_name": "EN 16931", "country_code": None, "syntax_family": "BOTH", "rule_count": 16},
        {"slug": "peppol-bis-3", "display_name": "Peppol BIS 3.0", "country_code": None, "syntax_family": "UBL", "rule_count": 8},
        {"slug": "xrechnung", "display_name": "XRechnung", "country_code": "DE", "syntax_family": "BOTH", "rule_count": 7},
    ]


def list_error_codes_for_hub(standard_slug: str | None = None) -> list[dict]:
    query = """
        SELECT
            st.slug AS standard_slug,
            st.display_name AS standard_name,
            ec.code,
            ec.rule_version,
            ec.severity,
            ec.auto_fixable,
            ec.bt_reference,
            ec.summary,
            p.url_path
        FROM error_codes ec
        JOIN standards st ON st.id = ec.standard_id
        LEFT JOIN LATERAL (
            SELECT url_path
            FROM pseo_pages
            WHERE error_code_id = ec.id
              AND status = 'published'
              AND locale = 'en'
            ORDER BY published_at DESC NULLS LAST, created_at DESC
            LIMIT 1
        ) p ON TRUE
        WHERE ec.is_active = TRUE
          AND (%s::text IS NULL OR st.slug = %s)
        ORDER BY st.id ASC, ec.code ASC;
    """
    if DATABASE_URL:
        try:
            with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=5) as conn:
                with conn.cursor() as cur:
                    cur.execute(query, (standard_slug, standard_slug))
                    rows = cur.fetchall()
                    if rows:
                        return rows
        except Exception:
            pass

    # Fallback to in-memory pages
    all_pages = get_hub_pages()
    if standard_slug:
        return [p for p in all_pages if p.get("standard_slug") == standard_slug]
    return all_pages



def list_standard_hub_lastmod() -> list[dict]:
    """Returns each standard hub URL and the freshest lastmod from its active rules/pages."""
    query = """
        SELECT
            st.slug,
            MAX(
                GREATEST(
                    COALESCE(p.updated_at, p.published_at, p.created_at, ec.updated_at, ec.created_at, st.created_at),
                    COALESCE(ec.updated_at, ec.created_at, st.created_at)
                )
            ) AS lastmod
        FROM standards st
        LEFT JOIN error_codes ec ON ec.standard_id = st.id AND ec.is_active = TRUE
        LEFT JOIN pseo_pages p ON p.error_code_id = ec.id AND p.status = 'published'
        GROUP BY st.id, st.slug
        ORDER BY st.id ASC;
    """
    if DATABASE_URL:
        try:
            with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=5) as conn:
                with conn.cursor() as cur:
                    cur.execute(query)
                    rows = cur.fetchall()
                    if rows:
                        return rows
        except Exception:
            pass

    from datetime import datetime, timezone
    now_dt = datetime.now(timezone.utc)
    return [
        {"slug": "en16931", "lastmod": now_dt},
        {"slug": "peppol-bis-3", "lastmod": now_dt},
        {"slug": "xrechnung", "lastmod": now_dt},
    ]



