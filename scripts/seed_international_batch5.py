#!/usr/bin/env python3
"""Batch 5 (Powerhouse): Seed 6 Tier-1 expansion mandates + deepen Core Giants with high-frequency rejection codes."""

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

BATCH5_STANDARDS = [
    {"slug": "nemhandel-oioubl", "display_name": "Denmark NemHandel (OIOUBL)", "country_code": "DK", "syntax_family": "UBL"},
    {"slug": "finvoice", "display_name": "Finland Finvoice / TEAPPSXML", "country_code": "FI", "syntax_family": "BOTH"},
    {"slug": "peppol-ie", "display_name": "eInvoicing Ireland (Peppol)", "country_code": "IE", "syntax_family": "UBL"},
    {"slug": "peppol-ca", "display_name": "Canada Peppol PINT", "country_code": "CA", "syntax_family": "UBL"},
    {"slug": "peppol-nz", "display_name": "New Zealand Peppol PINT", "country_code": "NZ", "syntax_family": "UBL"},
    {"slug": "swiss-qr", "display_name": "Switzerland Swiss QR-Invoice", "country_code": "CH", "syntax_family": "BOTH"},
]

BATCH5_RULES = [
    # ── Denmark: NemHandel / OIOUBL 2.1 ────────────────────────────────
    {
        "standard_slug": "nemhandel-oioubl", "code": "DK-R-001", "rule_version": "2.1", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID", "bt_reference": "BT-30",
        "summary": "Danish Central Business Register number (CVR) must be exactly 8 digits with statutory 'DK' country prefix.",
        "fix_hint": "Supply the 8-digit CVR number with 'DK' prefix (e.g. DK12345678) registered in Erhvervsstyrelsen.",
        "sample_bad_xml": "<cbc:CompanyID>12345678</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>DK12345678</cbc:CompanyID>",
    },
    {
        "standard_slug": "nemhandel-oioubl", "code": "DK-R-002", "rule_version": "2.1", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cbc:EndpointID[@schemeID='0088']", "bt_reference": "BT-49",
        "summary": "Danish NemHandel EAN / GLN location number must be 13 digits using scheme identifier 0088.",
        "fix_hint": "Provide statutory 13-digit GS1 GLN / EAN number registered for electronic receiving in NemHandelsRegistret.",
        "sample_bad_xml": "<cbc:EndpointID>579800000000</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"0088\">5798000000004</cbc:EndpointID>",
    },
    {
        "standard_slug": "nemhandel-oioubl", "code": "DK-R-005", "rule_version": "2.1", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "Standard Danish VAT (Dansk moms) calculation mismatch against standard 25.00% statutory rate.",
        "fix_hint": "Recalculate moms TaxAmount = round(TaxableAmount * 0.25, 2) according to Danish tax administration rules.",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"DKK\">240.00</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"DKK\">250.00</cbc:TaxAmount>",
    },

    # ── Finland: Finvoice 3.0 / TEAPPSXML ───────────────────────────────
    {
        "standard_slug": "finvoice", "code": "FI-R-001", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./SellerPartyDetails/SellerPartyIdentifier", "bt_reference": "BT-30",
        "summary": "Finnish Business ID (Y-tunnus) must have 7 digits, a hyphen, and a check digit (1234567-8).",
        "fix_hint": "Supply the statutory 8-character Finnish Business ID registered in the YTJ business information system.",
        "sample_bad_xml": "<SellerPartyIdentifier>12345678</SellerPartyIdentifier>",
        "sample_fixed_xml": "<SellerPartyIdentifier>1234567-8</SellerPartyIdentifier>",
    },
    {
        "standard_slug": "finvoice", "code": "FI-R-002", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./RecipientPartyDetails/RecipientOrganisationTaxCode", "bt_reference": "BT-49",
        "summary": "Finnish e-invoicing address (OVT-tunnus) must begin with 0037 followed by 8-digit Business ID without hyphen.",
        "fix_hint": "Format OVT address as '0037' + 8-digit business ID (e.g. 003712345678) registered in TIEKE directory.",
        "sample_bad_xml": "<RecipientOrganisationTaxCode>1234567-8</RecipientOrganisationTaxCode>",
        "sample_fixed_xml": "<RecipientOrganisationTaxCode>003712345678</RecipientOrganisationTaxCode>",
    },
    {
        "standard_slug": "finvoice", "code": "FI-R-005", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./InvoiceDetails/VatSpecificationDetails/VatRateAmount", "bt_reference": "BT-117",
        "summary": "Finnish Value Added Tax (ALV) rate amount mismatch against statutory standard 25.50% or reduced rates.",
        "fix_hint": "Verify VAT rate matches current statutory rates (Standard 25.5%, Reduced 14% or 10%) and recalculate VatRateAmount.",
        "sample_bad_xml": "<VatRateAmount>24.00</VatRateAmount>",
        "sample_fixed_xml": "<VatRateAmount>25.50</VatRateAmount>",
    },
    # ── Ireland: eInvoicing Ireland (Peppol) ────────────────────────────
    {
        "standard_slug": "peppol-ie", "code": "IE-R-001", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Irish VAT Registration Number must contain 8 or 9 alphanumeric characters starting with 'IE'.",
        "fix_hint": "Supply the registered Irish VAT number (e.g. IE1234567T or IE1234567WA) verified in Revenue / VIES.",
        "sample_bad_xml": "<cbc:CompanyID>1234567T</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>IE1234567T</cbc:CompanyID>",
    },
    {
        "standard_slug": "peppol-ie", "code": "IE-R-002", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cbc:EndpointID[@schemeID='9935']", "bt_reference": "BT-49",
        "summary": "Irish Peppol Endpoint must use statutory scheme identifier 9935 (IE:VAT) or 0208.",
        "fix_hint": "Set schemeID='9935' along with the Irish entity VAT number registered on the Peppol network.",
        "sample_bad_xml": "<cbc:EndpointID>IE1234567T</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"9935\">IE1234567T</cbc:EndpointID>",
    },
    {
        "standard_slug": "peppol-ie", "code": "IE-R-005", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "Irish standard statutory VAT rate must equal 23.00% under standard tax category 'S'.",
        "fix_hint": "Recalculate Irish VAT TaxAmount = round(TaxableAmount * 0.23, 2).",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"EUR\">21.00</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"EUR\">23.00</cbc:TaxAmount>",
    },

    # ── Canada: Peppol PINT CA ──────────────────────────────────────────
    {
        "standard_slug": "peppol-ca", "code": "CA-PINT-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Canada Revenue Agency (CRA) Business Number (BN9) must have 9 digits followed by RT0001 for GST/HST accounts.",
        "fix_hint": "Provide a valid 15-character CRA GST/HST program account number (e.g. 123456789RT0001).",
        "sample_bad_xml": "<cbc:CompanyID>123456789</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>123456789RT0001</cbc:CompanyID>",
    },
    {
        "standard_slug": "peppol-ca", "code": "CA-PINT-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "Canadian Provincial Sales Tax (PST/QST/HST/GST) subtotal calculation does not match provincial rate.",
        "fix_hint": "Verify applicable provincial rate (e.g., 5% GST, 13% ON HST, 15% NS/NB/NL HST, 9.975% QST) and recalculate tax subtotal.",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"CAD\">10.00</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"CAD\">13.00</cbc:TaxAmount>",
    },

    # ── New Zealand: Peppol PINT NZ ────────────────────────────────────
    {
        "standard_slug": "peppol-nz", "code": "NZ-PINT-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID[@schemeID='0088']", "bt_reference": "BT-30",
        "summary": "New Zealand Business Number (NZBN) must be exactly 13 digits satisfying the statutory Modulo-10 checksum.",
        "fix_hint": "Supply the 13-digit NZBN allocated by the New Zealand Companies Office.",
        "sample_bad_xml": "<cbc:CompanyID schemeID=\"0088\">942900000000</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID schemeID=\"0088\">9429037890123</cbc:CompanyID>",
    },
    {
        "standard_slug": "peppol-nz", "code": "NZ-PINT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "New Zealand Goods and Services Tax (GST) rate calculation does not match standard 15.00% rate.",
        "fix_hint": "Recalculate NZ GST TaxAmount = round(TaxableAmount * 0.15, 2) in accordance with the Goods and Services Tax Act.",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"NZD\">12.00</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"NZD\">15.00</cbc:TaxAmount>",
    },
    # ── Switzerland: Swiss QR-Invoice (ISO 20022) ──────────────────────
    {
        "standard_slug": "swiss-qr", "code": "CH-QR-001", "rule_version": "2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./CdtrAgt/FinInstnId/BIC", "bt_reference": "BT-84",
        "summary": "QR-IBAN validation failure. When using a structured QR reference, a special QR-IBAN with IID between 30000 and 31999 is mandatory.",
        "fix_hint": "Supply the official Swiss QR-IBAN provided by your financial institution for QR-bill collections.",
        "sample_bad_xml": "<IBAN>CH9300762011623852957</IBAN>",
        "sample_fixed_xml": "<IBAN>CH4431999123000889012</IBAN>",
    },
    {
        "standard_slug": "swiss-qr", "code": "CH-QR-002", "rule_version": "2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./RmtInf/Strd/CdtrRefInf/Ref", "bt_reference": "BT-83",
        "summary": "Structured 27-character QR-reference failed recursive Modulo-10 checksum verification.",
        "fix_hint": "Recalculate the check digit of the 27-character reference string using the statutory Modulo 10 recursive algorithm.",
        "sample_bad_xml": "<Ref>210000000003139471530000000</Ref>",
        "sample_fixed_xml": "<Ref>210000000003139471530000004</Ref>",
    },

    # ── High-Frequency Daily Rules: Peppol BIS 3.0 / EN 16931 ──────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R008", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cbc:TaxAmount", "bt_reference": "BT-110",
        "summary": "Invoice total VAT amount (BT-110) must equal the sum of VAT category tax amounts (BT-117) across all tax subtotals.",
        "fix_hint": "Recalculate document TaxAmount = sum of TaxSubtotal/TaxAmount values across all VAT breakdown lines.",
        "sample_bad_xml": "<cac:TaxTotal><cbc:TaxAmount currencyID=\"EUR\">21.05</cbc:TaxAmount></cac:TaxTotal>",
        "sample_fixed_xml": "<cac:TaxTotal><cbc:TaxAmount currencyID=\"EUR\">21.00</cbc:TaxAmount></cac:TaxTotal>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R002", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:InvoiceLine/cbc:LineExtensionAmount", "bt_reference": "BT-131",
        "summary": "Line extension amount must equal quantity multiplied by item net price divided by price base quantity less line allowances.",
        "fix_hint": "Recalculate LineExtensionAmount = round(InvoicedQuantity * (PriceAmount / BaseQuantity) - Allowances, 2).",
        "sample_bad_xml": "<cbc:LineExtensionAmount currencyID=\"EUR\">105.00</cbc:LineExtensionAmount>",
        "sample_fixed_xml": "<cbc:LineExtensionAmount currencyID=\"EUR\">100.00</cbc:LineExtensionAmount>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R004", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:LegalMonetaryTotal/cbc:TaxExclusiveAmount", "bt_reference": "BT-109",
        "summary": "Tax exclusive amount must equal the sum of invoice line net amounts less document-level allowances plus document charges.",
        "fix_hint": "Recalculate TaxExclusiveAmount = sum(LineExtensionAmount) - sum(AllowanceAmount) + sum(ChargeAmount).",
        "sample_bad_xml": "<cbc:TaxExclusiveAmount currencyID=\"EUR\">102.00</cbc:TaxExclusiveAmount>",
        "sample_fixed_xml": "<cbc:TaxExclusiveAmount currencyID=\"EUR\">100.00</cbc:TaxExclusiveAmount>",
    },

    # ── High-Frequency Daily Rules: Germany XRechnung ──────────────────
    {
        "standard_slug": "xrechnung", "code": "BR-DE-17", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cbc:BuyerReference", "bt_reference": "BT-10",
        "summary": "German Leitweg-ID format invalid. In XRechnung B2G invoices, BuyerReference must be a validly structured Leitweg-ID.",
        "fix_hint": "Provide statutory Leitweg-ID format (e.g. 04011000-12345-67) issued by the German public administration entity.",
        "sample_bad_xml": "<cbc:BuyerReference>PO123456</cbc:BuyerReference>",
        "sample_fixed_xml": "<cbc:BuyerReference>04011000-12345-67</cbc:BuyerReference>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-15", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:Contact/cbc:ElectronicMail", "bt_reference": "BT-43",
        "summary": "Seller contact email address (BT-43) or telephone number (BT-42) mandatory in German XRechnung profile.",
        "fix_hint": "Specify valid operational email address under AccountingSupplierParty/Party/Contact/ElectronicMail.",
        "sample_bad_xml": "<cac:Contact><cbc:Name>Support</cbc:Name></cac:Contact>",
        "sample_fixed_xml": "<cac:Contact><cbc:Name>Support</cbc:Name><cbc:ElectronicMail>invoicing@company.de</cbc:ElectronicMail></cac:Contact>",
    },
    # ── High-Frequency Daily Rules: Italy FatturaPA (SDI) ──────────────
    {
        "standard_slug": "fatturapa", "code": "SDI-00404", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FatturaElettronicaHeader/DatiTrasmissione/CodiceDestinatario", "bt_reference": "BT-49",
        "summary": "CodiceDestinatario non valido o canale telematico SDI non accreditato per il recapito della fattura.",
        "fix_hint": "Fornire codice SDI di 7 caratteri alfanumerici accreditato o '0000000' in caso di recapito tramite PEC.",
        "sample_bad_xml": "<CodiceDestinatario>12345</CodiceDestinatario>",
        "sample_fixed_xml": "<CodiceDestinatario>M5UXCR1</CodiceDestinatario>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00471", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./FatturaElettronicaBody/DatiBeniServizi/DatiRiepilogo/EsigibilitaIVA", "bt_reference": "BT-118",
        "summary": "EsigibilitaIVA impostata a 'S' (Split Payment / Scissione dei pagamenti) per cliente non appartenente alla Pubblica Amministrazione.",
        "fix_hint": "Impostare EsigibilitaIVA su 'I' (IVA ad esigibilita immediata) o 'D' (differita) per cessioni tra privati.",
        "sample_bad_xml": "<EsigibilitaIVA>S</EsigibilitaIVA>",
        "sample_fixed_xml": "<EsigibilitaIVA>I</EsigibilitaIVA>",
    },

    # ── High-Frequency Daily Rules: Mexico CFDI 4.0 ─────────────────────
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40138", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./@TipoCambio", "bt_reference": "BT-111",
        "summary": "El atributo TipoCambio debe ser especificado cuando el atributo Moneda es distinto de MXN (pesos mexicanos).",
        "fix_hint": "Especifique el tipo de cambio oficial FIX del Banco de México correspondiente a la fecha de emisión del comprobante.",
        "sample_bad_xml": "<cfdi:Comprobante Moneda=\"USD\"/>",
        "sample_fixed_xml": "<cfdi:Comprobante Moneda=\"USD\" TipoCambio=\"17.1524\"/>",
    },

    # ── High-Frequency Daily Rules: India GST e-Invoice ─────────────────
    {
        "standard_slug": "gst-india", "code": "IRP-2266", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ValDtls/CgstVal", "bt_reference": "BT-117",
        "summary": "CGST and SGST values must be identical for intra-state supplies under statutory Indian GST law.",
        "fix_hint": "Ensure equal 50/50 division between Central GST (CGST) and State GST (SGST) amounts.",
        "sample_bad_xml": "<CgstVal>90.00</CgstVal><SgstVal>85.00</SgstVal>",
        "sample_fixed_xml": "<CgstVal>90.00</CgstVal><SgstVal>90.00</SgstVal>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2182", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./BuyerDtls/Pos", "bt_reference": "BT-48",
        "summary": "Place of Supply (POS) 2-digit state code is invalid or inconsistent with intra-state / inter-state tax categorization.",
        "fix_hint": "Supply valid 2-digit Indian State Code (e.g. 27 for Maharashtra, 29 for Karnataka, 07 for Delhi) in Pos.",
        "sample_bad_xml": "<Pos>99</Pos>",
        "sample_fixed_xml": "<Pos>27</Pos>",
    },
]


def seed_batch5() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 5 international standards (DK, FI, IE, CA, NZ, CH)...")
        for std in BATCH5_STANDARDS:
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
        print("Upserting Batch 5 statutory & high-frequency error codes...")
        seeded_codes = 0
        for rule in BATCH5_RULES:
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
        print(f"-> {seeded_codes} Batch 5 error codes upserted.")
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
    seed_batch5()


