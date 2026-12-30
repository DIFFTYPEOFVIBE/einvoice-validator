#!/usr/bin/env python3
"""Batch 13: The Century Mark (100 Standards) — African modernization, LatAm final sweep, fintech APIs, and NHS B2G."""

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

BATCH13_STANDARDS = [
    {"slug": "kenya-etims", "display_name": "Kenya KRA eTIMS", "country_code": "KE", "syntax_family": "BOTH"},
    {"slug": "nigeria-firs", "display_name": "Nigeria FIRS e-Invoice (TaxPro Max)", "country_code": "NG", "syntax_family": "BOTH"},
    {"slug": "ghana-gra", "display_name": "Ghana GRA e-VAT (Certified Invoicing)", "country_code": "GH", "syntax_family": "BOTH"},
    {"slug": "honduras-sar", "display_name": "Honduras SAR Facturación", "country_code": "HN", "syntax_family": "BOTH"},
    {"slug": "el-salvador-dte", "display_name": "El Salvador DTE Factura Electrónica", "country_code": "SV", "syntax_family": "BOTH"},
    {"slug": "adyen-invoice", "display_name": "Adyen Invoicing & Pay-by-Link", "country_code": "NL", "syntax_family": "BOTH"},
    {"slug": "paypal-invoicing", "display_name": "PayPal Invoicing REST API", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "billcom-api", "display_name": "Bill.com Invoicing API", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "square-invoices", "display_name": "Square Invoices REST API", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "nhs-peppol", "display_name": "NHS England Healthcare Peppol", "country_code": "GB", "syntax_family": "UBL"},
]

BATCH13_RULES = [
    # ── Kenya: KRA eTIMS (Electronic Tax Invoice) ──────────────────────
    {
        "standard_slug": "kenya-etims", "code": "KE-ETIMS-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxpayerPin", "bt_reference": "BT-31",
        "summary": "Kenya Revenue Authority (KRA) PIN must be exactly 11 characters starting with 'A' or 'P' and ending with an alphabetical letter.",
        "fix_hint": "Supply the valid 11-character KRA PIN (e.g. P051234567Z) verified in the iTax portal.",
        "sample_bad_xml": "<TaxpayerPin>1234567890</TaxpayerPin>",
        "sample_fixed_xml": "<TaxpayerPin>P051234567Z</TaxpayerPin>",
    },
    {
        "standard_slug": "kenya-etims", "code": "KE-ETIMS-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TotalTaxableAmount/VATAmount", "bt_reference": "BT-110",
        "summary": "Kenyan Value Added Tax (VAT) rate amount does not match statutory standard 16.00% rate.",
        "fix_hint": "Recalculate VATAmount = round(TaxableAmount * 0.16, 2) in accordance with the VAT Act of Kenya.",
        "sample_bad_xml": "<VATAmount>14.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>16.00</VATAmount>",
    },

    # ── Nigeria: FIRS e-Invoice (TaxPro Max) ────────────────────────────
    {
        "standard_slug": "nigeria-firs", "code": "NG-FIRS-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Supplier/TIN", "bt_reference": "BT-31",
        "summary": "Nigerian Tax Identification Number (TIN) must be 12 digits or verified JTB TIN format.",
        "fix_hint": "Provide a valid 12-digit corporate TIN registered with the Federal Inland Revenue Service (FIRS).",
        "sample_bad_xml": "<TIN>123456789</TIN>",
        "sample_fixed_xml": "<TIN>12345678-0001</TIN>",
    },
    {
        "standard_slug": "nigeria-firs", "code": "NG-FIRS-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./InvoiceSummary/VATAmount", "bt_reference": "BT-110",
        "summary": "Nigerian Value Added Tax calculation mismatch against statutory 7.50% standard rate.",
        "fix_hint": "Recalculate VATAmount = round(NetTaxableAmount * 0.075, 2) under the Nigerian Finance Act.",
        "sample_bad_xml": "<VATAmount>5.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>7.50</VATAmount>",
    },
    # ── Ghana: GRA e-VAT (Certified Invoicing) ─────────────────────────
    {
        "standard_slug": "ghana-gra", "code": "GH-GRA-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxpayerDetails/TIN", "bt_reference": "BT-31",
        "summary": "Ghana Taxpayer Identification Number must be a valid 11-digit TIN or 10-digit Ghana Card PIN starting with 'GHA-'.",
        "fix_hint": "Supply the registered Ghana Card PIN (e.g. GHA-712345678-9) or corporate TIN issued by the Ghana Revenue Authority.",
        "sample_bad_xml": "<TIN>12345678</TIN>",
        "sample_fixed_xml": "<TIN>GHA-712345678-9</TIN>",
    },
    {
        "standard_slug": "ghana-gra", "code": "GH-GRA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxSummary/TotalLeviesAndVAT", "bt_reference": "BT-110",
        "summary": "Ghana composite VAT calculation mismatch against statutory rates (15% VAT + 2.5% NHIL + 2.5% GETFund + 1% COVID Levy).",
        "fix_hint": "Recalculate composite tax levies according to GRA Certified Invoicing System cascade guidelines.",
        "sample_bad_xml": "<TotalLeviesAndVAT>18.00</TotalLeviesAndVAT>",
        "sample_fixed_xml": "<TotalLeviesAndVAT>21.90</TotalLeviesAndVAT>",
    },

    # ── Honduras: SAR Régimen de Facturación ────────────────────────────
    {
        "standard_slug": "honduras-sar", "code": "HN-SAR-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./Encabezado/CAI", "bt_reference": "BT-1",
        "summary": "Código de Autorización de Impresión (CAI) de 32 caracteres alfanuméricos vencido o no autorizado por el SAR.",
        "fix_hint": "Verifique la vigencia de la autorización CAI otorgada por el Servicio de Administración de Rentas (SAR).",
        "sample_bad_xml": "<CAI>INVALID_CAI_CODE</CAI>",
        "sample_fixed_xml": "<CAI>3B8A72-9D014E-8610A9-C38F21-8842E1-F2</CAI>",
    },
    {
        "standard_slug": "honduras-sar", "code": "HN-SAR-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Totales/ISV15", "bt_reference": "BT-110",
        "summary": "El cálculo del Impuesto sobre Ventas (ISV) no coincide con la tarifa legal del 15.00%.",
        "fix_hint": "Recalcule ISV15 = round(ImporteGravado15 * 0.15, 2) según la Ley de Impuesto sobre Ventas de Honduras.",
        "sample_bad_xml": "<ISV15>12.00</ISV15>",
        "sample_fixed_xml": "<ISV15>15.00</ISV15>",
    },

    # ── El Salvador: DTE Factura Electrónica ────────────────────────────
    {
        "standard_slug": "el-salvador-dte", "code": "SV-DTE-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./identificacion/codigoGeneracion", "bt_reference": "BT-1",
        "summary": "Código de Generación UUID v4 de 36 caracteres inválido o no transmitido en formato en mayúsculas.",
        "fix_hint": "Genere un UUID versión 4 en mayúsculas estricto (ej. D1A2B3C4-E5F6-7A8B-9C0D-1E2F3A4B5C6D) para el DTE.",
        "sample_bad_xml": "<codigoGeneracion>invalid_code</codigoGeneracion>",
        "sample_fixed_xml": "<codigoGeneracion>D1A2B3C4-E5F6-7A8B-9C0D-1E2F3A4B5C6D</codigoGeneracion>",
    },
    {
        "standard_slug": "el-salvador-dte", "code": "SV-DTE-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./resumen/totalIva", "bt_reference": "BT-110",
        "summary": "El total del Impuesto a la Transferencia de Bienes Muebles y a la Prestación de Servicios (IVA) no coincide con el 13.00%.",
        "fix_hint": "Recalcule totalIva = round(totalGravada * 0.13, 2) según las normativas de la DGII de El Salvador.",
        "sample_bad_xml": "<totalIva>10.00</totalIva>",
        "sample_fixed_xml": "<totalIva>13.00</totalIva>",
    },
    # ── Adyen: Invoicing & Pay-by-Link API ──────────────────────────────
    {
        "standard_slug": "adyen-invoice", "code": "ADYEN-INV-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./paymentMethod/taxInformation", "bt_reference": "BT-48",
        "summary": "Adyen tax compliance mismatch: merchant account acquiring country does not match shopper country tax requirements.",
        "fix_hint": "Configure multi-currency and local tax compliance parameters on the Adyen merchant account.",
        "sample_bad_xml": "{\"shopperCountry\": \"DE\", \"merchantAccount\": \"US_ACCOUNT\"}",
        "sample_fixed_xml": "{\"shopperCountry\": \"DE\", \"merchantAccount\": \"EU_ACCOUNT_EUR\"}",
    },
    {
        "standard_slug": "adyen-invoice", "code": "ADYEN-INV-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./shopperReference", "bt_reference": "BT-46",
        "summary": "Adyen invoice creation failure: shopperReference must be a unique non-empty string for recurring/split billing.",
        "fix_hint": "Supply a unique customer ID in shopperReference to maintain billing ledger synchronization.",
        "sample_bad_xml": "{\"amount\": {\"value\": 10000, \"currency\": \"EUR\"}}",
        "sample_fixed_xml": "{\"shopperReference\": \"CUST-990142\", \"amount\": {\"value\": 10000, \"currency\": \"EUR\"}}",
    },

    # ── PayPal: Invoicing REST API ─────────────────────────────────────
    {
        "standard_slug": "paypal-invoicing", "code": "PAYPAL-INV-01", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./detail/invoice_number", "bt_reference": "BT-1",
        "summary": "PayPal REST Invoicing API rejection: invoice_number must be unique within merchant account.",
        "fix_hint": "Assign an incremental alphanumeric invoice number not previously used in the merchant PayPal wallet.",
        "sample_bad_xml": "{\"detail\": {\"invoice_number\": \"INV-001\"}}",
        "sample_fixed_xml": "{\"detail\": {\"invoice_number\": \"INV-2026-0042\"}}",
    },
    {
        "standard_slug": "paypal-invoicing", "code": "PAYPAL-INV-05", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./items/tax/percent", "bt_reference": "BT-119",
        "summary": "PayPal line item tax percentage precision constraint violation: percent must have at most 2 decimal places.",
        "fix_hint": "Round tax percent string to a maximum of 2 decimal places (e.g. '19.00' or '8.25').",
        "sample_bad_xml": "{\"tax\": {\"percent\": \"19.55555\"}}",
        "sample_fixed_xml": "{\"tax\": {\"percent\": \"19.56\"}}",
    },

    # ── Bill.com: Invoicing API ─────────────────────────────────────────
    {
        "standard_slug": "billcom-api", "code": "BILLCOM-API-01", "rule_version": "2.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./sessionId", "bt_reference": "BT-17",
        "summary": "Bill.com API communication failure: developer sessionId or vendor sync token expired during invoice sync.",
        "fix_hint": "Re-authenticate using the Bill.com Login API to generate an active sessionId before posting invoices.",
        "sample_bad_xml": "{\"response_status\": 1, \"response_message\": \"Session expired\"}",
        "sample_fixed_xml": "{\"response_status\": 0, \"response_data\": {\"id\": \"inv01234567890\"}}",
    },
    {
        "standard_slug": "billcom-api", "code": "BILLCOM-API-05", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./invoiceLineItems/chartOfAccountId", "bt_reference": "BT-158",
        "summary": "Bill.com invoice line item rejected: general ledger account (chartOfAccountId) is unassigned or inactive.",
        "fix_hint": "Provide an active General Ledger chart of account ID from your accounting software sync.",
        "sample_bad_xml": "{\"invoiceLineItems\": [{\"amount\": 100.00}]}",
        "sample_fixed_xml": "{\"invoiceLineItems\": [{\"chartOfAccountId\": \"ca010000000001\", \"amount\": 100.00}]}",
    },
    # ── Square: Invoices REST API ───────────────────────────────────────
    {
        "standard_slug": "square-invoices", "code": "SQUARE-INV-01", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./invoice/primary_recipient/customer_id", "bt_reference": "BT-46",
        "summary": "Square Invoicing API rejection: primary recipient customer_id does not exist or is not associated with merchant location.",
        "fix_hint": "Create or retrieve the customer record using the Square Customers API before creating the draft invoice.",
        "sample_bad_xml": "{\"invoice\": {\"location_id\": \"LOC_01\"}}",
        "sample_fixed_xml": "{\"invoice\": {\"location_id\": \"LOC_01\", \"primary_recipient\": {\"customer_id\": \"CUST_8842\"}}}",
    },
    {
        "standard_slug": "square-invoices", "code": "SQUARE-INV-05", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./invoice/custom_fields/value", "bt_reference": "BT-48",
        "summary": "Square electronic invoice export: statutory tax ID custom field exceeds maximum character length.",
        "fix_hint": "Format tax ID / fiscal code within standard length constraints in Square invoice custom fields.",
        "sample_bad_xml": "{\"custom_fields\": [{\"label\": \"VAT\", \"value\": \"INVALID_TAX_ID_TOO_LONG_0000000\"}]}",
        "sample_fixed_xml": "{\"custom_fields\": [{\"label\": \"VAT\", \"value\": \"FR12345678901\"}]}",
    },

    # ── NHS England: Healthcare Peppol (Scan4Safety) ───────────────────
    {
        "standard_slug": "nhs-peppol", "code": "NHS-GLN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cbc:EndpointID[@schemeID='0088']", "bt_reference": "BT-49",
        "summary": "Mandatory NHS Trust GS1 Global Location Number (GLN) missing or not conforming to 13 digits.",
        "fix_hint": "Supply the 13-digit GLN assigned to the NHS hospital or trust location with schemeID='0088'.",
        "sample_bad_xml": "<cbc:EndpointID>NHS-TRUST-01</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"0088\">5012345678901</cbc:EndpointID>",
    },
    {
        "standard_slug": "nhs-peppol", "code": "NHS-ORDER-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:InvoiceLine/cac:OrderLineReference/cbc:LineID", "bt_reference": "BT-132",
        "summary": "NHS Scan4Safety 3-way matching rejection: purchase order line reference (BT-132) missing on medical supply invoice line.",
        "fix_hint": "Map the exact PO line number from the NHS Trust purchase order in OrderLineReference/LineID.",
        "sample_bad_xml": "<cac:InvoiceLine><cbc:ID>1</cbc:ID></cac:InvoiceLine>",
        "sample_fixed_xml": "<cac:InvoiceLine><cbc:ID>1</cbc:ID><cac:OrderLineReference><cbc:LineID>10</cbc:LineID></cac:OrderLineReference></cac:InvoiceLine>",
    },
]


def seed_batch13() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 13 international standards & fintech APIs (The Century Mark - 100 Standards)...")
        for std in BATCH13_STANDARDS:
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
        print("Upserting Batch 13 statutory & fintech error codes...")
        seeded_codes = 0
        for rule in BATCH13_RULES:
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
        print(f"-> {seeded_codes} Batch 13 error codes upserted.")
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
This error occurs when the invoice generator emits invalid XML or JSON payload structure, fails tax authority directory checks, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
    seed_batch13()


