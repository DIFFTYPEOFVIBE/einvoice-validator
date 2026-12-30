#!/usr/bin/env python3
"""Batch 14: Seed cloud subscription & e-commerce titans (Zuora, Chargebee, Recurly, Paddle, Shopify, Adobe Commerce) + deepen DE, FR, PL, ES."""

import os
import sys
import json
import psycopg
from psycopg.rows import dict_row

DB_URL = os.environ.get(
    "DATABASE_URL_UNPOOLED",
    os.environ.get(
        "DATABASE_URL",
        "postgresql://neondb_owner:npg_DUKnZ43GevEN@ep-divine-waterfall-blwgijzh.c-17.us-east-1.aws.neon.tech/neondb?sslmode=require"
    )
)

BATCH14_STANDARDS = [
    {"slug": "zuora-billing", "display_name": "Zuora Enterprise Billing", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "chargebee-billing", "display_name": "Chargebee Subscriptions", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "recurly-billing", "display_name": "Recurly Subscription Billing", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "paddle-billing", "display_name": "Paddle Merchant of Record", "country_code": "GB", "syntax_family": "BOTH"},
    {"slug": "shopify-billing", "display_name": "Shopify Plus B2B Invoicing", "country_code": "CA", "syntax_family": "BOTH"},
    {"slug": "adobe-commerce", "display_name": "Adobe Commerce / Magento", "country_code": "US", "syntax_family": "BOTH"},
]

BATCH14_RULES = [
    # ── Zuora: Enterprise Billing & Revenue ─────────────────────────────
    {
        "standard_slug": "zuora-billing", "code": "ZUORA-TAX-001", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxationItems/TaxCode", "bt_reference": "BT-118",
        "summary": "Zuora tax engine call timeout or external jurisdiction rate unresolvable for billing account location.",
        "fix_hint": "Configure fallback tax rates or verify the customer ship-to address resolves to a valid tax jurisdiction in Zuora Tax.",
        "sample_bad_xml": "{\"taxStatus\": \"Error\", \"taxMessage\": \"Unresolved tax jurisdiction\"}",
        "sample_fixed_xml": "{\"taxStatus\": \"Success\", \"taxRate\": 0.19, \"taxCode\": \"EU_VAT_STANDARD\"}",
    },
    {
        "standard_slug": "zuora-billing", "code": "ZUORA-INV-002", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./Invoice/TargetDate", "bt_reference": "BT-2",
        "summary": "Zuora invoice posting rejected: accounting period is closed or foreign currency exchange rate is unconfigured.",
        "fix_hint": "Reopen the accounting period in Finance Settings or maintain active currency conversion rates for the invoice currency.",
        "sample_bad_xml": "{\"success\": false, \"reasons\": [{\"message\": \"Accounting period closed\"}]}",
        "sample_fixed_xml": "{\"success\": true, \"invoiceId\": \"2c92c0f984210000018420000001\"}",
    },

    # ── Chargebee: Subscription Billing ────────────────────────────────
    {
        "standard_slug": "chargebee-billing", "code": "CB-REV-001", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./customer/vat_number", "bt_reference": "BT-48",
        "summary": "Chargebee EU VAT reverse charge validation failure: customer VAT ID invalid or unverified in the VIES database.",
        "fix_hint": "Verify the customer VAT number format and confirm active registration in the European VIES database before applying 0% reverse charge.",
        "sample_bad_xml": "{\"vat_number\": \"INVALID_VAT\", \"vat_number_status\": \"invalid\"}",
        "sample_fixed_xml": "{\"vat_number\": \"DE123456789\", \"vat_number_status\": \"valid\"}",
    },
    {
        "standard_slug": "chargebee-billing", "code": "CB-TAX-002", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./line_items/tax_code", "bt_reference": "BT-158",
        "summary": "Chargebee line item tax code missing: subscription plan item must specify statutory tax category for automated e-invoicing export.",
        "fix_hint": "Assign an official tax code (e.g. Avalara tax code or standard statutory code) under Plan Settings > Taxes in Chargebee.",
        "sample_bad_xml": "{\"line_item\": {\"id\": \"plan_pro_monthly\", \"tax_code\": null}}",
        "sample_fixed_xml": "{\"line_item\": {\"id\": \"plan_pro_monthly\", \"tax_code\": \"D0000000\"}}",
    },
    # ── Recurly: Subscription Billing ──────────────────────────────────
    {
        "standard_slug": "recurly-billing", "code": "REC-INV-001", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./invoice/customer_notes", "bt_reference": "BT-22",
        "summary": "Recurly localized electronic invoice schema validation error: missing statutory tax clearance notes on invoice.",
        "fix_hint": "Configure localized invoice notes (e.g. Reverse Charge / Exoneration legal references) under Recurly Invoice Settings.",
        "sample_bad_xml": "{\"invoice\": {\"notes\": null}}",
        "sample_fixed_xml": "{\"invoice\": {\"notes\": \"Exempt from VAT under Article 196 EU Directive 2006/112/EC\"}}",
    },
    {
        "standard_slug": "recurly-billing", "code": "REC-TAX-002", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./account/tax_exemption", "bt_reference": "BT-48",
        "summary": "Recurly customer tax exemption certificate expired or missing statutory certificate identifier.",
        "fix_hint": "Update the customer tax exemption certificate number and upload an active certificate under Customer Account > Tax Info.",
        "sample_bad_xml": "{\"tax_exemption\": {\"exempt\": true, \"certificate_id\": \"\"}}",
        "sample_fixed_xml": "{\"tax_exemption\": {\"exempt\": true, \"certificate_id\": \"CERT-2026-98765\"}}",
    },

    # ── Paddle: Merchant of Record ─────────────────────────────────────
    {
        "standard_slug": "paddle-billing", "code": "PADDLE-TAX-001", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./details/tax_rate", "bt_reference": "BT-119",
        "summary": "Paddle digital services tax determination error: checkout currency does not support automatic sales tax collection.",
        "fix_hint": "Ensure customer address contains a recognized country code and currency is configured for automated MoR tax remittance.",
        "sample_bad_xml": "{\"error\": \"tax_calculation_failed\", \"currency\": \"XXX\"}",
        "sample_fixed_xml": "{\"tax_rate\": \"0.20\", \"tax_amount\": \"20.00\", \"currency\": \"GBP\"}",
    },
    {
        "standard_slug": "paddle-billing", "code": "PADDLE-INV-002", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./customer/tax_number", "bt_reference": "BT-48",
        "summary": "Paddle B2B electronic invoice dispatch rejected: customer tax ID / business number format invalid for destination country.",
        "fix_hint": "Provide valid statutory business tax number format (e.g. UK VAT GB123456782, French SIREN 123456789) in customer.tax_number.",
        "sample_bad_xml": "{\"customer\": {\"tax_number\": \"1234\"}}",
        "sample_fixed_xml": "{\"customer\": {\"tax_number\": \"GB123456782\"}}",
    },

    # ── Shopify: Plus B2B Invoicing ────────────────────────────────────
    {
        "standard_slug": "shopify-billing", "code": "SHOPIFY-INV-001", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./draft_order/po_number", "bt_reference": "BT-13",
        "summary": "Shopify B2B checkout draft invoice: mandatory Purchase Order (PO) number missing on business customer order.",
        "fix_hint": "Enter the buyer's Purchase Order number in the PO Number field during B2B checkout or via draft order API.",
        "sample_bad_xml": "{\"draft_order\": {\"po_number\": null}}",
        "sample_fixed_xml": "{\"draft_order\": {\"po_number\": \"PO-2026-B2B-01\"}}",
    },
    {
        "standard_slug": "shopify-billing", "code": "SHOPIFY-TAX-002", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./tax_lines/rate", "bt_reference": "BT-119",
        "summary": "Shopify Tax duty and tax line calculation mismatch against statutory destination rates.",
        "fix_hint": "Verify tax overrides or automated tax settings in Shopify Admin > Settings > Taxes and Duties.",
        "sample_bad_xml": "{\"tax_lines\": [{\"title\": \"VAT\", \"rate\": 0.15}]}",
        "sample_fixed_xml": "{\"tax_lines\": [{\"title\": \"VAT\", \"rate\": 0.20}]}",
    },

    # ── Adobe Commerce / Magento ───────────────────────────────────────
    {
        "standard_slug": "adobe-commerce", "code": "MAGENTO-TAX-001", "rule_version": "2.4", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./tax_rate_id", "bt_reference": "BT-118",
        "summary": "Adobe Commerce / Magento tax calculation rate code unassigned for customer shipping destination.",
        "fix_hint": "Map the tax rate in Stores > Tax Rules and assign appropriate tax zones and customer tax classes.",
        "sample_bad_xml": "<tax_rate_id>0</tax_rate_id>",
        "sample_fixed_xml": "<tax_rate_id>12</tax_rate_id><code_name>VAT_STANDARD_20</code_name>",
    },
    {
        "standard_slug": "adobe-commerce", "code": "MAGENTO-INV-002", "rule_version": "2.4", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./customer_taxvat", "bt_reference": "BT-48",
        "summary": "Magento outbound e-invoice export: customer_taxvat does not meet statutory national tax identifier syntax.",
        "fix_hint": "Ensure customer TAX/VAT number matches destination country statutory regex (e.g. Italian Codice Fiscale, German USt-IdNr).",
        "sample_bad_xml": "<customer_taxvat>12345</customer_taxvat>",
        "sample_fixed_xml": "<customer_taxvat>DE123456789</customer_taxvat>",
    },
    # ── High-Frequency European Mandate Deepening (DE, FR, PL, ES) ─────
    {
        "standard_slug": "xrechnung", "code": "BR-DE-21", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cbc:BuyerReference", "bt_reference": "BT-10",
        "summary": "German Leitweg-ID sub-unit identifier (Fein-Adressierung) format validation error for federal authorities.",
        "fix_hint": "Format Leitweg-ID with valid agency code, separator, and 2-digit checksum (e.g. 991-12345-67).",
        "sample_bad_xml": "<cbc:BuyerReference>991-INVALID</cbc:BuyerReference>",
        "sample_fixed_xml": "<cbc:BuyerReference>991-12345-67</cbc:BuyerReference>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-TVA-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ram:ApplicableHeaderTradeAgreement/ram:SellerTradeParty/ram:SpecifiedTaxRegistration/ram:ID[@schemeID='VA']", "bt_reference": "BT-31",
        "summary": "Numéro de TVA intracommunautaire du vendeur non valide dans la base de données VIES de la Commission européenne.",
        "fix_hint": "Indiquez un numéro de TVA français valide (FR suivi de 2 chiffres de clé et 9 chiffres de SIREN, ex: FR12345678901).",
        "sample_bad_xml": "<ram:ID schemeID=\"VA\">FR0012345678</ram:ID>",
        "sample_fixed_xml": "<ram:ID schemeID=\"VA\">FR12345678901</ram:ID>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-300", "rule_version": "2.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./Fa/FaKorygowana/NrKSeFFaKorygowanej", "bt_reference": "BT-25",
        "summary": "Brak unikalnego numeru KSeF faktury korygowanej (NrKSeFFaKorygowanej) w fakturze korygującej KSeF FA(2).",
        "fix_hint": "Podaj 35-znakowy numer KSeF nadany oryginalnej fakturze przez Krajowy System e-Faktur.",
        "sample_bad_xml": "<FaKorygowana><NrKSeFFaKorygowanej/></FaKorygowana>",
        "sample_fixed_xml": "<FaKorygowana><NrKSeFFaKorygowanej>1234567890-20261229-ABCDEF-01</NrKSeFFaKorygowanej></FaKorygowana>",
    },
    {
        "standard_slug": "facturae", "code": "FE-3104", "rule_version": "3.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Parties/BuyerParty/AdministrativeCentres/AdministrativeCentre[RoleTypeCode='02']/CentreCode", "bt_reference": "BT-49",
        "summary": "Código DIR3 de Unidad Tramitadora no coincide con los centros administrativos oficiales registrados en el directorio FACe.",
        "fix_hint": "Especifique el código DIR3 de 9 caracteres de la Unidad Tramitadora (RoleTypeCode='02') correspondiente al órgano gestor.",
        "sample_bad_xml": "<AdministrativeCentre><RoleTypeCode>02</RoleTypeCode></AdministrativeCentre>",
        "sample_fixed_xml": "<AdministrativeCentre><CentreCode>U00001234</CentreCode><RoleTypeCode>02</RoleTypeCode></AdministrativeCentre>",
    },
]


def seed_batch14() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 14 cloud billing & e-commerce platforms...")
        for std in BATCH14_STANDARDS:
            cur.execute(
                """
                INSERT INTO standards (slug, display_name, country_code, syntax_family)
                VALUES (%(slug)s, %(display_name)s, %(country_code)s, %(syntax_family)s)
                ON CONFLICT (slug) DO UPDATE SET
                    display_name = EXCLUDED.display_name,
                    country_code = EXCLUDED.country_code,
                    syntax_family = EXCLUDED.syntax_family;
                """,
                std,
            )
        conn.commit()

        # 2. Get standard IDs
        cur.execute("SELECT id, slug, display_name FROM standards;")
        standards_by_slug = {r["slug"]: r for r in cur.fetchall()}

        # 3. Insert new error codes
        print("Upserting Batch 14 SaaS & European deepening error codes...")
        seeded_codes = 0
        for rule in BATCH14_RULES:
            std = standards_by_slug.get(rule["standard_slug"])
            if not std:
                print(f"ERROR: Unknown standard slug {rule['standard_slug']}", file=sys.stderr)
                continue

            cur.execute(
                """
                INSERT INTO error_codes (
                    standard_id, code, rule_version, severity, auto_fixable, fix_strategy,
                    target_xpath, bt_reference, summary, fix_hint, sample_bad_xml, sample_fixed_xml,
                    effective_from, is_active
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s,
                    '2024-01-01', TRUE
                )
                ON CONFLICT (standard_id, code, rule_version, effective_from) DO UPDATE SET
                    severity = EXCLUDED.severity,
                    auto_fixable = EXCLUDED.auto_fixable,
                    fix_strategy = EXCLUDED.fix_strategy,
                    target_xpath = EXCLUDED.target_xpath,
                    bt_reference = EXCLUDED.bt_reference,
                    summary = EXCLUDED.summary,
                    fix_hint = EXCLUDED.fix_hint,
                    sample_bad_xml = EXCLUDED.sample_bad_xml,
                    sample_fixed_xml = EXCLUDED.sample_fixed_xml,
                    updated_at = now();
                """,
                (
                    std["id"],
                    rule["code"],
                    rule["rule_version"],
                    rule["severity"],
                    rule["auto_fixable"],
                    rule["fix_strategy"],
                    rule["target_xpath"],
                    rule["bt_reference"],
                    rule["summary"],
                    rule["fix_hint"],
                    rule["sample_bad_xml"],
                    rule["sample_fixed_xml"],
                ),
            )
            seeded_codes += 1
        conn.commit()
        print(f"-> {seeded_codes} Batch 14 error codes upserted.")
        # 4. Generate & publish pSEO pages for ALL active error codes
        print("Generating and publishing pSEO pages...")
        cur.execute(
            """
            SELECT
                ec.id AS error_code_id,
                ec.code,
                ec.rule_version,
                ec.severity,
                ec.auto_fixable,
                ec.fix_strategy,
                ec.bt_reference,
                ec.target_xpath,
                ec.summary,
                ec.fix_hint,
                st.slug AS standard_slug,
                st.display_name AS standard_name,
                lower(regexp_replace(ec.code, '[^a-zA-Z0-9]+', '-', 'g')) AS code_slug
            FROM error_codes ec
            JOIN standards st ON st.id = ec.standard_id
            WHERE ec.is_active = TRUE;
            """
        )
        all_rules = cur.fetchall()

        published_pages = 0
        for r in all_rules:
            std_slug = r["standard_slug"]
            code_slug = r["code_slug"]
            code = r["code"]
            std_name = r["standard_name"]
            url_path = f"/errors/{std_slug}/{code_slug}-fix"

            title = f"{std_name} {code} Error Fix & Validator | InvoiceRepair"
            meta_desc = f"Resolve {std_name} error {code} ({r['bt_reference'] or 'Rule'}). {r['summary']} Free pre-flight XML validator and auto-repair guide."
            h1 = f"How to Fix {std_name} Error {code}"

            body_markdown = f"""
## Understanding {std_name} Rule {code}

When transmitting an electronic invoice under the **{std_name}** framework, tax authorities, clearance portals, and buyer ERPs validate invoice syntax against statutory specifications.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice generator emits invalid XML, SaaS JSON, or checkout payload structure, fails tax authority directory checks, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

### Step-by-Step Remediation
1. **Locate the Target Element**: Inspect `{r['target_xpath'] or 'the corresponding element'}` in your invoice payload.
2. **Apply the Fix**: {r['fix_hint']}
3. **Pre-Flight Validation**: Test your repaired payload with the live in-memory checker above before transmitting to the tax clearance endpoint.
            """.strip()

            faq_list = [
                {
                    "question": f"What causes {std_name} error {code}?",
                    "answer": r["summary"],
                },
                {
                    "question": f"How do I fix {code} in my XML invoice?",
                    "answer": r["fix_hint"],
                },
                {
                    "question": f"Can {code} be automatically fixed?",
                    "answer": (
                        f"Yes, InvoiceRepair automatically repairs {code} using deterministic {r['fix_strategy']} rules."
                        if r["auto_fixable"]
                        else f"No, {code} requires verifying your master accounting or tax authority credentials."
                    ),
                },
            ]

            cur.execute(
                """
                INSERT INTO pseo_pages (
                    error_code_id, locale, url_path, title, meta_description, h1,
                    body_markdown, faq_json, cta_variant, status, published_at, updated_at
                )
                VALUES (
                    %s, 'en', %s, %s, %s, %s,
                    %s, %s::jsonb, 'validator_embed', 'published', now(), now()
                )
                ON CONFLICT (url_path) DO UPDATE SET
                    title = EXCLUDED.title,
                    meta_description = EXCLUDED.meta_description,
                    h1 = EXCLUDED.h1,
                    body_markdown = EXCLUDED.body_markdown,
                    faq_json = EXCLUDED.faq_json,
                    status = 'published',
                    updated_at = now();
                """,
                (
                    r["error_code_id"],
                    url_path,
                    title,
                    meta_desc,
                    h1,
                    body_markdown,
                    json.dumps(faq_list),
                ),
            )
            published_pages += 1

        conn.commit()
        print(f"-> {published_pages} pSEO pages published.")

        cur.execute("SELECT count(*) FROM pseo_pages WHERE status = 'published';")
        total_pub = cur.fetchone()["count"]
        print(f"\nSUCCESS: Total active published pSEO pages in database: {total_pub}")

    conn.close()


if __name__ == "__main__":
    seed_batch14()


