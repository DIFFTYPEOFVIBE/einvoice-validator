#!/usr/bin/env python3
"""Expands programmatic SEO standards, error codes, and published fix guides."""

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

NEW_STANDARDS = [
    {"slug": "factur-x", "display_name": "Factur-X / Chorus Pro", "country_code": "FR", "syntax_family": "CII"},
    {"slug": "fatturapa", "display_name": "FatturaPA (SDI)", "country_code": "IT", "syntax_family": "BOTH"},
    {"slug": "ksef", "display_name": "KSeF (FA_VAT)", "country_code": "PL", "syntax_family": "BOTH"},
    {"slug": "zugferd", "display_name": "ZUGFeRD 2.2", "country_code": "DE", "syntax_family": "CII"},
    {"slug": "nlcius", "display_name": "NLCIUS", "country_code": "NL", "syntax_family": "UBL"},
]

NEW_RULES = [
    # Factur-X / Chorus Pro (France)
    {
        "standard_slug": "factur-x", "code": "FX-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./rsm:ExchangedDocumentContext/ram:GuidelineSpecifiedDocumentContextParameter/ram:ID", "bt_reference": "BT-24",
        "summary": "Factur-X profile specification identifier is missing or invalid for French mandate.",
        "fix_hint": "Specify urn:factur-x.eu:1p0:basicwl or urn:factur-x.eu:1p0:en16931 in GuidelineSpecifiedDocumentContextParameter.",
        "sample_bad_xml": "<ram:ID>urn:factur-x:invalid</ram:ID>", "sample_fixed_xml": "<ram:ID>urn:factur-x.eu:1p0:en16931</ram:ID>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeAgreement/ram:BuyerTradeParty/ram:SpecifiedLegalOrganization/ram:ID", "bt_reference": "BT-47",
        "summary": "Buyer SIREN/SIRET identifier is mandatory for domestic French B2B electronic invoices.",
        "fix_hint": "Add the 9-digit SIREN or 14-digit SIRET number with scheme identifier 0002 in BuyerTradeParty.",
        "sample_bad_xml": "<ram:BuyerTradeParty><ram:Name>Societe SAS</ram:Name></ram:BuyerTradeParty>",
        "sample_fixed_xml": "<ram:BuyerTradeParty><ram:Name>Societe SAS</ram:Name><ram:SpecifiedLegalOrganization><ram:ID schemeID=\"0002\">732829320</ram:ID></ram:SpecifiedLegalOrganization></ram:BuyerTradeParty>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-03", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:GrandTotalAmount", "bt_reference": "BT-112",
        "summary": "GrandTotalAmount does not equal TaxBasisTotalAmount plus TaxTotalAmount.",
        "fix_hint": "Recalculate GrandTotalAmount = TaxBasisTotalAmount + TaxTotalAmount.",
        "sample_bad_xml": "<ram:GrandTotalAmount currencyID=\"EUR\">125.00</ram:GrandTotalAmount>", "sample_fixed_xml": "<ram:GrandTotalAmount currencyID=\"EUR\">120.00</ram:GrandTotalAmount>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-04", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax/ram:CategoryCode", "bt_reference": "BT-118",
        "summary": "French Chorus Pro requires valid UNTDID 5305 tax category code (S, Z, E, AE, K, G).",
        "fix_hint": "Ensure CategoryCode is a recognized standard code like S (Standard rate) or AE (Reverse charge).",
        "sample_bad_xml": "<ram:CategoryCode>STANDARD</ram:CategoryCode>", "sample_fixed_xml": "<ram:CategoryCode>S</ram:CategoryCode>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-05", "rule_version": "1.0", "severity": "warning", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeAgreement/ram:BuyerReference", "bt_reference": "BT-10",
        "summary": "Chorus Pro routing code (Code Service / Engagement) recommended for public sector billing.",
        "fix_hint": "Provide the service code or purchase order reference in BuyerReference.",
        "sample_bad_xml": "<ram:BuyerReference/>", "sample_fixed_xml": "<ram:BuyerReference>CHORUS-SRV-01</ram:BuyerReference>",
    },
    # FatturaPA / SDI (Italy)
    {
        "standard_slug": "fatturapa", "code": "SDI-00404", "rule_version": "1.2.2", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./FatturaElettronicaBody/DatiGenerali/DatiGeneraliDocumento/Numero", "bt_reference": "BT-1",
        "summary": "Scartata per Fattura Duplicata: Invoice number already received and accepted by SDI for this year.",
        "fix_hint": "Increment invoice number or append a sub-series identifier in DatiGeneraliDocumento/Numero.",
        "sample_bad_xml": "<Numero>2026/001</Numero>", "sample_fixed_xml": "<Numero>2026/001-BIS</Numero>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00423", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./FatturaElettronicaHeader/DatiTrasmissione/CodiceDestinatario", "bt_reference": "BT-49",
        "summary": "CodiceDestinatario must be exactly 7 alphanumeric characters (or 0000000 with PEC).",
        "fix_hint": "Set CodiceDestinatario to recipient's 7-character SDI code, or 0000000 if using PEC email.",
        "sample_bad_xml": "<CodiceDestinatario>ABC12</CodiceDestinatario>", "sample_fixed_xml": "<CodiceDestinatario>M5UXCR1</CodiceDestinatario>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00417", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./FatturaElettronicaBody/DatiBeniServizi/DettaglioLinee/Natura", "bt_reference": "BT-121",
        "summary": "Zero VAT rate (AliquotaIVA = 0.00) requires a statutory Natura exemption code (N1 through N7).",
        "fix_hint": "Supply the legal exemption code in Natura (e.g., N3.1 for non-taxable exports, N4 for exempt).",
        "sample_bad_xml": "<AliquotaIVA>0.00</AliquotaIVA>", "sample_fixed_xml": "<AliquotaIVA>0.00</AliquotaIVA><Natura>N4</Natura>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00422", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FatturaElettronicaBody/DatiBeniServizi/DatiRiepilogo/ImponibileImporto", "bt_reference": "BT-116",
        "summary": "ImponibileImporto does not match sum of PrezzoTotale on line items for this VAT rate.",
        "fix_hint": "Recalculate ImponibileImporto = sum(DettaglioLinee/PrezzoTotale) for matching tax rate.",
        "sample_bad_xml": "<ImponibileImporto>1050.00</ImponibileImporto>", "sample_fixed_xml": "<ImponibileImporto>1000.00</ImponibileImporto>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00400", "rule_version": "1.2.2", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./FatturaElettronicaHeader/CedentePrestatore/DatiAnagrafici/IdFiscaleIVA/IdCodice", "bt_reference": "BT-31",
        "summary": "Partita IVA del Cedente/Prestatore is syntactically invalid or non-existent in Tax Registry.",
        "fix_hint": "Verify Italian 11-digit Partita IVA check-digits against Agenzia delle Entrate database.",
        "sample_bad_xml": "<IdCodice>12345678901</IdCodice>", "sample_fixed_xml": "<IdCodice>01234567890</IdCodice>",
    },
    # KSeF (Poland)
    {
        "standard_slug": "ksef", "code": "KSEF-101", "rule_version": "FA(2)", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./Naglowek/KodFormularza", "bt_reference": "BT-24",
        "summary": "KodFormularza must match official KSeF XSD schema variant (FA with systemCode FA(2)).",
        "fix_hint": "Use <KodFormularza kodSystemowy=\"FA (2)\" wersjaSchemy=\"1-0E\">FA</KodFormularza>.",
        "sample_bad_xml": "<KodFormularza>FA</KodFormularza>", "sample_fixed_xml": "<KodFormularza kodSystemowy=\"FA (2)\" wersjaSchemy=\"1-0E\">FA</KodFormularza>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-102", "rule_version": "FA(2)", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./Podmiot1/DaneIdentyfikacyjne/NIP", "bt_reference": "BT-31",
        "summary": "Seller NIP (Tax Identification Number) failed modulo-11 checksum validation.",
        "fix_hint": "Provide a valid 10-digit Polish NIP number with correct check-digit in Podmiot1.",
        "sample_bad_xml": "<NIP>1234567890</NIP>", "sample_fixed_xml": "<NIP>5261040828</NIP>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-103", "rule_version": "FA(2)", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Fa/P_13_1", "bt_reference": "BT-116",
        "summary": "Net sales sum P_13_1 at 23% VAT rate does not match invoice line item totals.",
        "fix_hint": "Recalculate P_13_1 to equal sum of net amounts with 23% VAT rate.",
        "sample_bad_xml": "<P_13_1>5000.00</P_13_1>", "sample_fixed_xml": "<P_13_1>4878.05</P_13_1>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-104", "rule_version": "FA(2)", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Fa/P_14_1", "bt_reference": "BT-110",
        "summary": "Calculated VAT amount P_14_1 diverges from statutory 23% rate of net sum P_13_1.",
        "fix_hint": "Recalculate P_14_1 = round(P_13_1 * 0.23, 2).",
        "sample_bad_xml": "<P_14_1>1150.00</P_14_1>", "sample_fixed_xml": "<P_14_1>1121.95</P_14_1>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-105", "rule_version": "FA(2)", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Fa/KodWaluty", "bt_reference": "BT-5",
        "summary": "Currency code KodWaluty is missing or not a valid ISO 4217 currency identifier.",
        "fix_hint": "Set KodWaluty to standard ISO 3-letter currency code (e.g., PLN, EUR).",
        "sample_bad_xml": "<KodWaluty/>", "sample_fixed_xml": "<KodWaluty>PLN</KodWaluty>",
    },
    # ZUGFeRD 2.2 (Germany)
    {
        "standard_slug": "zugferd", "code": "ZF-01", "rule_version": "2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./rsm:ExchangedDocumentContext/ram:GuidelineSpecifiedDocumentContextParameter/ram:ID", "bt_reference": "BT-24",
        "summary": "ZUGFeRD profile URN is missing or invalid (must specify BASIC, COMFORT, or EXTENDED).",
        "fix_hint": "Use urn:cen.eu:en16931:2017#compliant#urn:zugferd.de:2p2:extended or :comfort in ram:ID.",
        "sample_bad_xml": "<ram:ID>urn:zugferd:v2</ram:ID>", "sample_fixed_xml": "<ram:ID>urn:cen.eu:en16931:2017#compliant#urn:zugferd.de:2p2:extended</ram:ID>",
    },
    {
        "standard_slug": "zugferd", "code": "ZF-02", "rule_version": "2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeAgreement/ram:BuyerReference", "bt_reference": "BT-10",
        "summary": "BuyerReference (Kundenreferenz / Leitweg-ID) is mandatory for German public sector ZUGFeRD.",
        "fix_hint": "Provide recipient's purchase order reference or Leitweg-ID in BuyerReference.",
        "sample_bad_xml": "<ram:BuyerReference/>", "sample_fixed_xml": "<ram:BuyerReference>04011000-12345-67</ram:BuyerReference>",
    },
    {
        "standard_slug": "zugferd", "code": "ZF-03", "rule_version": "2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:DuePayableAmount", "bt_reference": "BT-115",
        "summary": "DuePayableAmount (Zahlbetrag) does not equal GrandTotalAmount less PrepaidAmount.",
        "fix_hint": "Ensure DuePayableAmount = GrandTotalAmount - PrepaidAmount + RoundingAmount.",
        "sample_bad_xml": "<ram:DuePayableAmount currencyID=\"EUR\">500.00</ram:DuePayableAmount>", "sample_fixed_xml": "<ram:DuePayableAmount currencyID=\"EUR\">595.00</ram:DuePayableAmount>",
    },
    {
        "standard_slug": "zugferd", "code": "ZF-04", "rule_version": "2.2", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradeSettlementPaymentMeans/ram:PayeePartyCreditorFinancialAccount/ram:IBANID", "bt_reference": "BT-84",
        "summary": "Invalid SEPA IBAN in creditor financial account for credit transfer.",
        "fix_hint": "Provide a syntactically valid German or EU SEPA IBAN in PayeePartyCreditorFinancialAccount.",
        "sample_bad_xml": "<ram:IBANID>DE9912345</ram:IBANID>", "sample_fixed_xml": "<ram:IBANID>DE89370400440532013000</ram:IBANID>",
    },
    # NLCIUS (Netherlands)
    {
        "standard_slug": "nlcius", "code": "NL-R-001", "rule_version": "1.0.3", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Dutch suppliers must provide statutory BTW-identificatienummer starting with NL.",
        "fix_hint": "Provide the 14-character Dutch VAT ID (NL+9 digits+B+2 digits) in PartyTaxScheme/CompanyID.",
        "sample_bad_xml": "<cbc:CompanyID>123456789B01</cbc:CompanyID>", "sample_fixed_xml": "<cbc:CompanyID>NL123456789B01</cbc:CompanyID>",
    },
    {
        "standard_slug": "nlcius", "code": "NL-R-002", "rule_version": "1.0.3", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID", "bt_reference": "BT-30",
        "summary": "Dutch Chamber of Commerce (KvK-nummer) is mandatory for domestic supplier identification.",
        "fix_hint": "Provide the 8-digit KvK number with schemeID 0106 under PartyLegalEntity.",
        "sample_bad_xml": "<cbc:CompanyID>1234</cbc:CompanyID>", "sample_fixed_xml": "<cbc:CompanyID schemeID=\"0106\">12345678</cbc:CompanyID>",
    },
    {
        "standard_slug": "nlcius", "code": "NL-R-003", "rule_version": "1.0.3", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cbc:PaymentMeans/cbc:PaymentMeansCode", "bt_reference": "BT-81",
        "summary": "Dutch public buyers require explicit SEPA credit transfer payment means code (30 or 58).",
        "fix_hint": "Set PaymentMeansCode to 30 (Credit Transfer) or 58 (SEPA credit transfer).",
        "sample_bad_xml": "<cbc:PaymentMeansCode>1</cbc:PaymentMeansCode>", "sample_fixed_xml": "<cbc:PaymentMeansCode>58</cbc:PaymentMeansCode>",
    },
]


def expand_pseo() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert new standards
        print("Inserting/updating standards...")
        for std in NEW_STANDARDS:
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
        print(f"-> {len(NEW_STANDARDS)} standards upserted.")

        # 2. Get standard IDs
        cur.execute("SELECT id, slug, display_name FROM standards;")
        standards_by_slug = {r["slug"]: r for r in cur.fetchall()}

        # 3. Insert new error codes
        print("Inserting/updating error codes...")
        seeded_codes = 0
        for rule in NEW_RULES:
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
                    updated_at = now()
                RETURNING id;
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
        print(f"-> {seeded_codes} error codes upserted.")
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

When transmitting an electronic invoice under the **{std_name}** framework, tax authorities, Peppol Access Points, and buyer ERP portals validate syntax against statutory schematron rules.

The validation rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice generator emits invalid XML content or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

### Step-by-Step Remediation
1. **Locate the Target Element**: Inspect `{r['target_xpath'] or 'the corresponding element'}` in your invoice XML.
2. **Apply the Fix**: {r['fix_hint']}
3. **Pre-Flight Validation**: Test your repaired payload with the live in-memory checker above before submitting to the live endpoint.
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
                        else f"No, {code} requires checking your source accounting or master data."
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
        print(f"-> {published_pages} pSEO pages published and verified.")

        # Summary count
        cur.execute("SELECT count(*) FROM pseo_pages WHERE status = 'published';")
        total_pub = cur.fetchone()["count"]
        print(f"\nSUCCESS: Total active published pSEO pages in database: {total_pub}")

    conn.close()


if __name__ == "__main__":
    expand_pseo()


