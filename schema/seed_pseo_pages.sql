-- Generate pseo_pages rows for all 25 seeded error_codes
-- Uses deterministic slugs, titles, meta descriptions, Markdown bodies, and JSONB FAQs.

WITH target_codes AS (
    SELECT
        ec.id AS error_code_id,
        st.slug AS standard_slug,
        st.display_name AS standard_name,
        ec.code,
        ec.rule_version,
        ec.severity,
        ec.auto_fixable,
        ec.fix_strategy,
        ec.bt_reference,
        ec.target_xpath,
        ec.summary,
        ec.fix_hint,
        ec.sample_bad_xml,
        ec.sample_fixed_xml,
        lower(regexp_replace(ec.code, '[^a-zA-Z0-9]+', '-', 'g')) AS code_slug
    FROM error_codes ec
    JOIN standards st ON st.id = ec.standard_id
    WHERE ec.is_active = TRUE
      AND (st.slug, ec.code) IN (
          ('en16931', 'BR-01'),
          ('en16931', 'BR-02'),
          ('en16931', 'BR-03'),
          ('en16931', 'BR-04'),
          ('en16931', 'BR-06'),
          ('en16931', 'BR-07'),
          ('en16931', 'BR-CO-10'),
          ('en16931', 'BR-CO-13'),
          ('en16931', 'BR-CO-15'),
          ('en16931', 'BR-S-08'),
          ('peppol-bis-3', 'PEPPOL-EN16931-R003'),
          ('peppol-bis-3', 'PEPPOL-EN16931-R010'),
          ('peppol-bis-3', 'PEPPOL-EN16931-R020'),
          ('peppol-bis-3', 'PEPPOL-EN16931-R046'),
          ('peppol-bis-3', 'PEPPOL-EN16931-R053'),
          ('peppol-bis-3', 'PEPPOL-EN16931-R100'),
          ('peppol-bis-3', 'PEPPOL-EN16931-R120'),
          ('peppol-bis-3', 'PEPPOL-EN16931-R121'),
          ('xrechnung', 'XR-01'),
          ('xrechnung', 'XR-02'),
          ('xrechnung', 'XR-07'),
          ('xrechnung', 'XR-09'),
          ('xrechnung', 'XR-10'),
          ('xrechnung', 'XR-11'),
          ('xrechnung', 'XR-24')
      )
)
INSERT INTO pseo_pages (
    error_code_id,
    locale,
    url_path,
    title,
    meta_description,
    h1,
    body_markdown,
    faq_json,
    cta_variant,
    status,
    published_at
)
SELECT
    tc.error_code_id,
    'en' AS locale,
    format('/errors/%s/%s-fix', tc.standard_slug, tc.code_slug) AS url_path,
    left(
        format('%s %s Error Fix (%s) | E-Invoice Validator', tc.standard_name, tc.code, COALESCE(tc.bt_reference, 'Rule')),
        70
    ) AS title,
    left(
        format(
            'Fix %s %s (%s) e-invoice validation errors. %s Auto-fixable: %s.',
            tc.standard_name,
            tc.code,
            COALESCE(tc.bt_reference, 'EN16931'),
            tc.summary,
            CASE WHEN tc.auto_fixable THEN 'Yes' ELSE 'Manual review' END
        ),
        160
    ) AS meta_description,
    format('How to Fix %s Error %s', tc.standard_name, tc.code) AS h1,
    concat_ws(
        E'\n\n',
        format('## What %s triggers', tc.code),
        tc.summary,
        format('- **Standard:** %s (rule version `%s`)', tc.standard_name, tc.rule_version),
        format('- **Severity:** `%s`', tc.severity),
        format('- **Business Term / XPath:** `%s` · `%s`', COALESCE(tc.bt_reference, 'N/A'), COALESCE(tc.target_xpath, 'N/A')),
        format('## How to resolve it\n\n%s', tc.fix_hint),
        CASE
            WHEN tc.sample_bad_xml IS NOT NULL AND tc.sample_fixed_xml IS NOT NULL
            THEN format(
                E'## Example XML diff\n\nBefore:\n```xml\n%s\n```\n\nAfter:\n```xml\n%s\n```',
                tc.sample_bad_xml,
                tc.sample_fixed_xml
            )
            ELSE ''
        END
    ) AS body_markdown,
    jsonb_build_array(
        jsonb_build_object(
            'question', format('What causes %s %s in e-invoicing?', tc.standard_name, tc.code),
            'answer', tc.summary
        ),
        jsonb_build_object(
            'question', format('How do I fix %s?', tc.code),
            'answer', tc.fix_hint
        ),
        jsonb_build_object(
            'question', format('Can %s be auto-fixed before submission?', tc.code),
            'answer', CASE
                WHEN tc.auto_fixable THEN format('Yes, via %s strategy in stateless pre-flight validation.', tc.fix_strategy)
                ELSE 'No, this rule requires verified source or counterparty data before re-submitting.'
            END
        )
    ) AS faq_json,
    CASE WHEN tc.auto_fixable THEN 'validator_autofix_embed' ELSE 'validator_embed' END AS cta_variant,
    'published' AS status,
    now() AS published_at
FROM target_codes tc
ON CONFLICT (url_path) DO UPDATE SET
    title = EXCLUDED.title,
    meta_description = EXCLUDED.meta_description,
    h1 = EXCLUDED.h1,
    body_markdown = EXCLUDED.body_markdown,
    faq_json = EXCLUDED.faq_json,
    cta_variant = EXCLUDED.cta_variant,
    status = EXCLUDED.status,
    published_at = EXCLUDED.published_at,
    updated_at = now();
