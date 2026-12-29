#!/usr/bin/env python3
"""Batch 1: Seed top 6 international e-invoicing mandates (ES, SA, MY, SG, RO, AU)."""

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

BATCH1_STANDARDS = [
    {"slug": "facturae", "display_name": "Facturae (FACe / AEAT)", "country_code": "ES", "syntax_family": "BOTH"},
    {"slug": "zatca-fatoora", "display_name": "ZATCA Fatoora (Phase 2)", "country_code": "SA", "syntax_family": "UBL"},
    {"slug": "lhdn-myinvois", "display_name": "LHDN MyInvois", "country_code": "MY", "syntax_family": "BOTH"},
    {"slug": "peppol-sg", "display_name": "InvoiceNow (SG PINT)", "country_code": "SG", "syntax_family": "UBL"},
    {"slug": "ro-efactura", "display_name": "RO e-Factura (ANAF)", "country_code": "RO", "syntax_family": "BOTH"},
    {"slug": "peppol-anz", "display_name": "A-NZ Peppol PINT", "country_code": "AU", "syntax_family": "UBL"},
]

BATCH1_RULES = [
    # ── Spain: Facturae (FACe / AEAT / Ley Crea y Crece) ───────────────
    {
        "standard_slug": "facturae", "code": "FE-3101", "rule_version": "3.2.2", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./Parties/SellerParty/TaxIdentification/TaxIdentificationNumber", "bt_reference": "BT-31",
        "summary": "NIF/NIE del emisor inválido o no censado en el censo oficial de la AEAT.",
        "fix_hint": "Proporcione un NIF (letra + 7 dígitos + letra de control) o NIE válido censado en la Agencia Tributaria.",
        "sample_bad_xml": "<TaxIdentificationNumber>B1234567Z</TaxIdentificationNumber>",
        "sample_fixed_xml": "<TaxIdentificationNumber>B87654321</TaxIdentificationNumber>",
    },
    {
        "standard_slug": "facturae", "code": "FE-3102", "rule_version": "3.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Parties/BuyerParty/AdministrativeCentres/AdministrativeCentre/CentreCode", "bt_reference": "BT-49",
        "summary": "Códigos de centros administrativos DIR3 (Órgano Gestor, Unidad Tramitadora, Oficina Contable) requeridos para FACe.",
        "fix_hint": "Incluya los 3 códigos DIR3 oficiales de la administración pública receptora.",
        "sample_bad_xml": "<AdministrativeCentres/>",
        "sample_fixed_xml": "<AdministrativeCentres><AdministrativeCentre><CentreCode>E04930101</CentreCode><RoleTypeCode>01</RoleTypeCode></AdministrativeCentre></AdministrativeCentres>",
    },
    {
        "standard_slug": "facturae", "code": "FE-3105", "rule_version": "3.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Invoices/Invoice/InvoiceTotals/TotalGrossAmount", "bt_reference": "BT-112",
        "summary": "El TotalGrossAmount (importe total bruto) no coincide con la suma aritmética de bases imponibles e impuestos.",
        "fix_hint": "Recalcule TotalGrossAmount = TotalGrossAmountBeforeTaxes + TotalTaxOutputs - TotalTaxesWithheld.",
        "sample_bad_xml": "<TotalGrossAmount>1250.00</TotalGrossAmount>",
        "sample_fixed_xml": "<TotalGrossAmount>1210.00</TotalGrossAmount>",
    },
    {
        "standard_slug": "facturae", "code": "FE-3108", "rule_version": "3.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Invoices/Invoice/PaymentDetails/Installment/PaymentMeans", "bt_reference": "BT-81",
        "summary": "Forma de pago obligatoria cuando se especifican instrucciones de abono o transferencia SEPA.",
        "fix_hint": "Indique código de forma de pago válido (04 para transferencia bancaria SEPA) junto con IBAN.",
        "sample_bad_xml": "<Installment><Amount>1210.00</Amount></Installment>",
        "sample_fixed_xml": "<Installment><Amount>1210.00</Amount><PaymentMeans>04</PaymentMeans><AccountToBeCredited><IBAN>ES9121000418450200051332</IBAN></AccountToBeCredited></Installment>",
    },
    # ── Saudi Arabia: ZATCA Fatoora (Phase 2 Clearance & Reporting) ────
    {
        "standard_slug": "zatca-fatoora", "code": "KSA-13", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:AdditionalDocumentReference[cbc:ID='QR']/cbc:EmbeddedDocumentBinaryObject", "bt_reference": "BT-17",
        "summary": "Cryptographic invoice digest or TLV Base64 QR code does not match canonical XML payload.",
        "fix_hint": "Regenerate SHA-256 canonical hash excluding cryptographic signature and encode TLV tags 1-9 in QR code.",
        "sample_bad_xml": "<cbc:EmbeddedDocumentBinaryObject>aW52YWxpZF9xcl9kYXRh</cbc:EmbeddedDocumentBinaryObject>",
        "sample_fixed_xml": "<cbc:EmbeddedDocumentBinaryObject>AQZBY21lIElEAg8zMDEwMjg3NjU0MDAwMDM...</cbc:EmbeddedDocumentBinaryObject>",
    },
    {
        "standard_slug": "zatca-fatoora", "code": "KSA-14", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AdditionalDocumentReference[cbc:ID='PIH']/cbc:Attachment/cbc:EmbeddedDocumentBinaryObject", "bt_reference": "BT-18",
        "summary": "Previous Invoice Hash (PIH) blockchain linkage broken or not matching predecessor hash.",
        "fix_hint": "Set PIH to the exact Base64-encoded SHA-256 digest of the immediately preceding invoice in this device series.",
        "sample_bad_xml": "<cbc:EmbeddedDocumentBinaryObject>NWZkODAz</cbc:EmbeddedDocumentBinaryObject>",
        "sample_fixed_xml": "<cbc:EmbeddedDocumentBinaryObject>NWZkODAzMmE4YWY2...</cbc:EmbeddedDocumentBinaryObject>",
    },
    {
        "standard_slug": "zatca-fatoora", "code": "KSA-03", "rule_version": "2.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Seller VAT registration number must be 15 digits starting and ending with 3.",
        "fix_hint": "Supply the statutory 15-digit GAZT/ZATCA VAT number starting with 3 and ending with 3 (e.g. 300000000000003).",
        "sample_bad_xml": "<cbc:CompanyID>1234567890</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>310123456700003</cbc:CompanyID>",
    },
    {
        "standard_slug": "zatca-fatoora", "code": "KSA-25", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AdditionalDocumentReference[cbc:ID='ICV']/cbc:UUID", "bt_reference": "BT-1",
        "summary": "Invoice Counter Value (ICV) sequence number must increment strictly by 1 for this cryptographic device.",
        "fix_hint": "Ensure integer ICV counter strictly increments previous invoice counter without skips or duplicates.",
        "sample_bad_xml": "<cbc:UUID>0</cbc:UUID>",
        "sample_fixed_xml": "<cbc:UUID>1042</cbc:UUID>",
    },
    # ── Malaysia: LHDN MyInvois ─────────────────────────────────────────
    {
        "standard_slug": "lhdn-myinvois", "code": "MY-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyIdentification/cbc:ID[@schemeID='TIN']", "bt_reference": "BT-31",
        "summary": "Supplier Tax Identification Number (TIN) is missing or invalid according to LHDN syntax.",
        "fix_hint": "Provide a valid Malaysian TIN (e.g., C25845632020 for companies, IG for individuals) in PartyIdentification.",
        "sample_bad_xml": "<cbc:ID schemeID=\"TIN\">INVALID_TIN</cbc:ID>",
        "sample_fixed_xml": "<cbc:ID schemeID=\"TIN\">C25845632020</cbc:ID>",
    },
    {
        "standard_slug": "lhdn-myinvois", "code": "MY-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cac:PartyIdentification/cbc:ID[@schemeID='BRN']", "bt_reference": "BT-47",
        "summary": "Buyer Business Registration Number (BRN) or Identification (NRIC/Passport) mandatory for LHDN clearance.",
        "fix_hint": "Specify buyer's 12-digit new BRN with schemeID='BRN' or NRIC with schemeID='NRIC'.",
        "sample_bad_xml": "<cac:AccountingCustomerParty><cac:Party><cac:PartyName><cbc:Name>Buyer Sdn Bhd</cbc:Name></cac:PartyName></cac:Party></cac:AccountingCustomerParty>",
        "sample_fixed_xml": "<cac:AccountingCustomerParty><cac:Party><cac:PartyIdentification><cbc:ID schemeID=\"BRN\">202001001234</cbc:ID></cac:PartyIdentification></cac:Party></cac:AccountingCustomerParty>",
    },
    {
        "standard_slug": "lhdn-myinvois", "code": "MY-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:InvoiceLine/cbc:LineExtensionAmount", "bt_reference": "BT-131",
        "summary": "LineExtensionAmount does not equal quantity multiplied by net unit price less line allowances.",
        "fix_hint": "Recalculate LineExtensionAmount = InvoicedQuantity * (PriceAmount / BaseQuantity) - Allowances + Charges.",
        "sample_bad_xml": "<cbc:LineExtensionAmount currencyID=\"MYR\">105.00</cbc:LineExtensionAmount>",
        "sample_fixed_xml": "<cbc:LineExtensionAmount currencyID=\"MYR\">100.00</cbc:LineExtensionAmount>",
    },
    {
        "standard_slug": "lhdn-myinvois", "code": "MY-08", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:InvoiceLine/cac:Item/cac:CommodityClassification/cbc:ItemClassificationCode", "bt_reference": "BT-158",
        "summary": "Malaysia e-Invoice Classification Code (5-digit MSIC code) missing on invoice line.",
        "fix_hint": "Provide a valid 5-digit Malaysian Standard Industrial Classification (MSIC) product code under CommodityClassification.",
        "sample_bad_xml": "<cac:Item><cbc:Name>Consulting Service</cbc:Name></cac:Item>",
        "sample_fixed_xml": "<cac:Item><cbc:Name>Consulting Service</cbc:Name><cac:CommodityClassification><cbc:ItemClassificationCode listID=\"CLASS\">62021</cbc:ItemClassificationCode></cac:CommodityClassification></cac:Item>",
    },
    # ── Singapore: InvoiceNow (SG Peppol PINT) ──────────────────────────
    {
        "standard_slug": "peppol-sg", "code": "SG-R-001", "rule_version": "1.0.3", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Singapore GST Registration Number must match statutory format (e.g. M90000000X).",
        "fix_hint": "Provide valid 10-character IRAS GST Registration Number in CompanyID.",
        "sample_bad_xml": "<cbc:CompanyID>123456</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>M90372184X</cbc:CompanyID>",
    },
    {
        "standard_slug": "peppol-sg", "code": "SG-R-002", "rule_version": "1.0.3", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cbc:EndpointID[@schemeID='0195']", "bt_reference": "BT-34",
        "summary": "Singapore Peppol Endpoint must use statutory Singapore UEN scheme identifier 0195.",
        "fix_hint": "Specify supplier's 9- or 10-character Unique Entity Number (UEN) with schemeID 0195.",
        "sample_bad_xml": "<cbc:EndpointID>201812345A</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"0195\">201812345A</cbc:EndpointID>",
    },
    # ── Romania: RO e-Factura (ANAF) ────────────────────────────────────
    {
        "standard_slug": "ro-efactura", "code": "BR-RO-010", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Codul de identificare fiscala (CIF) al vanzatorului este invalid sau neinregistrat in registrul TVA al ANAF.",
        "fix_hint": "Furnizati un CIF valid romanesc (prefix RO pentru platitori de TVA urmat de 2-10 cifre) validat in VIES/ANAF.",
        "sample_bad_xml": "<cbc:CompanyID>RO123456</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>RO14399840</cbc:CompanyID>",
    },
    {
        "standard_slug": "ro-efactura", "code": "BR-RO-020", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:ID", "bt_reference": "BT-84",
        "summary": "Contul bancar IBAN de Trezorerie este obligatoriu pentru livrari catre institutii publice in RO e-Factura.",
        "fix_hint": "Specificati contul IBAN deschis la Trezoreria Statului in PayeeFinancialAccount/ID.",
        "sample_bad_xml": "<cbc:ID>NOT_TREZ_IBAN</cbc:ID>",
        "sample_fixed_xml": "<cbc:ID>RO84TREZ7005069XXX000123</cbc:ID>",
    },
    {
        "standard_slug": "ro-efactura", "code": "BR-RO-050", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxableAmount", "bt_reference": "BT-116",
        "summary": "Neconcordanta intre baza de impozitare TaxableAmount si suma liniilor de factura cu aceeasi cota de TVA.",
        "fix_hint": "Recalculati TaxableAmount = suma valorilor nete (LineExtensionAmount) ale liniilor asociate cotei de TVA.",
        "sample_bad_xml": "<cbc:TaxableAmount currencyID=\"RON\">1000.00</cbc:TaxableAmount>",
        "sample_fixed_xml": "<cbc:TaxableAmount currencyID=\"RON\">1190.00</cbc:TaxableAmount>",
    },

    # ── Australia & New Zealand: A-NZ Peppol PINT ───────────────────────
    {
        "standard_slug": "peppol-anz", "code": "ANZ-PINT-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID[@schemeID='0151']", "bt_reference": "BT-30",
        "summary": "Australian Business Number (ABN) failed statutory ATO modulo-89 checksum verification.",
        "fix_hint": "Provide valid 11-digit Australian Business Number (ABN) registered on the Australian Business Register (ABR).",
        "sample_bad_xml": "<cbc:CompanyID schemeID=\"0151\">12345678901</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID schemeID=\"0151\">51824753556</cbc:CompanyID>",
    },
    {
        "standard_slug": "peppol-anz", "code": "ANZ-PINT-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cbc:BuyerReference", "bt_reference": "BT-10",
        "summary": "BuyerReference (purchase order or routing reference) mandatory for Australian Government buyers.",
        "fix_hint": "Supply Commonwealth entity purchase order reference or cost center in BuyerReference.",
        "sample_bad_xml": "<cbc:BuyerReference/>",
        "sample_fixed_xml": "<cbc:BuyerReference>PO-2026-98765</cbc:BuyerReference>",
    },
    {
        "standard_slug": "peppol-anz", "code": "ANZ-PINT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cbc:TaxAmount", "bt_reference": "BT-110",
        "summary": "Calculated 10% Australian GST does not match statutory formula round(TaxableAmount * 0.10, 2).",
        "fix_hint": "Recalculate GST TaxAmount = round(TaxExclusiveAmount * 0.10, 2).",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"AUD\">12.50</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"AUD\">10.00</cbc:TaxAmount>",
    },
]


def seed_batch1() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 1 international standards (ES, SA, MY, SG, RO, AU)...")
        for std in BATCH1_STANDARDS:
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
        print("Upserting Batch 1 statutory error codes...")
        seeded_codes = 0
        for rule in BATCH1_RULES:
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
        print(f"-> {seeded_codes} international error codes upserted.")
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
This error occurs when the invoice generator emits invalid XML content, fails check-digit verification, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

### Step-by-Step Remediation
1. **Locate the Target Element**: Inspect `{r['target_xpath'] or 'the corresponding element'}` in your invoice XML.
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
    seed_batch1()


