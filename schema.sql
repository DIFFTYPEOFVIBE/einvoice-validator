-- Enable UUID / crypto helpers if needed
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Standards & Mandate Profiles (EN 16931, Peppol BIS 3.0, XRechnung, etc.)
CREATE TABLE IF NOT EXISTS standards (
    id              SMALLSERIAL PRIMARY KEY,
    slug            TEXT NOT NULL UNIQUE,          -- e.g. 'en16931', 'peppol-bis-3', 'xrechnung'
    display_name    TEXT NOT NULL,                 -- e.g. 'EN 16931', 'Peppol BIS 3.0', 'XRechnung'
    country_code    CHAR(2),                       -- NULL for cross-EU, 'DE' for XRechnung
    syntax_family   TEXT NOT NULL CHECK (syntax_family IN ('UBL', 'CII', 'BOTH')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 2. Deterministic Error / Rule Codes (versioned by effective window)
CREATE TABLE IF NOT EXISTS error_codes (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    standard_id         SMALLINT NOT NULL REFERENCES standards(id) ON DELETE CASCADE,
    code                TEXT NOT NULL,                 -- e.g. 'BR-CO-15', 'PEPPOL-EN16931-R003'
    rule_version        TEXT NOT NULL DEFAULT '1.0', -- e.g. '2026.11', '3.0.15'
    severity            TEXT NOT NULL CHECK (severity IN ('error', 'warning')),
    auto_fixable        BOOLEAN NOT NULL DEFAULT FALSE,
    fix_strategy        TEXT NOT NULL DEFAULT 'none'
                        CHECK (fix_strategy IN ('none', 'recalculate', 'default_field', 'format_cast', 'manual')),
    target_xpath        TEXT,                          -- e.g. './cac:LegalMonetaryTotal/cbc:TaxInclusiveAmount'
    bt_reference        TEXT,                          -- e.g. 'BT-10', 'BT-112'
    summary             TEXT NOT NULL,
    fix_hint            TEXT NOT NULL,
    sample_bad_xml      TEXT,
    sample_fixed_xml    TEXT,
    effective_from      DATE NOT NULL,
    effective_to        DATE,                          -- NULL = currently active
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT uq_error_code_version UNIQUE (standard_id, code, rule_version, effective_from),
    CONSTRAINT chk_effective_dates CHECK (effective_to IS NULL OR effective_to >= effective_from)
);

CREATE INDEX IF NOT EXISTS idx_error_codes_lookup
    ON error_codes (standard_id, code, is_active)
    WHERE is_active = TRUE;

-- 3. Programmatic SEO Pages (1-to-many or 1-to-1 with error_codes for localized/variant URLs)
CREATE TABLE IF NOT EXISTS pseo_pages (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    error_code_id       UUID NOT NULL REFERENCES error_codes(id) ON DELETE CASCADE,
    locale              TEXT NOT NULL DEFAULT 'en',  -- 'en', 'de', 'fr', etc.
    url_path            TEXT NOT NULL UNIQUE,          -- e.g. '/errors/xrechnung/br-co-15-fix'
    title               TEXT NOT NULL,
    meta_description    TEXT NOT NULL,
    h1                  TEXT NOT NULL,
    body_markdown       TEXT NOT NULL,
    faq_json            JSONB NOT NULL DEFAULT '[]'::jsonb,
    cta_variant         TEXT NOT NULL DEFAULT 'validator_embed',
    status              TEXT NOT NULL DEFAULT 'draft'
                        CHECK (status IN ('draft', 'published', 'archived')),
    canonical_page_id   UUID REFERENCES pseo_pages(id) ON DELETE SET NULL,
    published_at        TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_pseo_pages_status_locale
    ON pseo_pages (status, locale, published_at DESC);

CREATE INDEX IF NOT EXISTS idx_pseo_pages_error_code
    ON pseo_pages (error_code_id);

-- 4. Anonymized Telemetry Only (no XML payloads, no PII, no invoice IDs)
CREATE TABLE IF NOT EXISTS validation_rule_stats (
    bucket_date         DATE NOT NULL,
    standard_id         SMALLINT NOT NULL REFERENCES standards(id) ON DELETE CASCADE,
    code                TEXT NOT NULL,
    hit_count           BIGINT NOT NULL DEFAULT 0,
    auto_fixed_count    BIGINT NOT NULL DEFAULT 0,
    PRIMARY KEY (bucket_date, standard_id, code)
);

-- Seed the three core standards
INSERT INTO standards (slug, display_name, country_code, syntax_family) VALUES
    ('en16931',      'EN 16931',      NULL, 'BOTH'),
    ('peppol-bis-3', 'Peppol BIS 3.0',NULL, 'UBL'),
    ('xrechnung',    'XRechnung',     'DE', 'BOTH')
ON CONFLICT (slug) DO NOTHING;
