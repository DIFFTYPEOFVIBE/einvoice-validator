#!/usr/bin/env python3
"""Batch 9: Seed 6 EU expansion mandates (EE, HR, LV, LT, SI, BG) + deepen Saudi Arabia, Spain, Mexico, India (300 URLs milestone)."""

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

BATCH9_STANDARDS = [
    {"slug": "e-arve-ee", "display_name": "Estonia E-Arve", "country_code": "EE", "syntax_family": "BOTH"},
    {"slug": "fina-hr", "display_name": "Croatia e-Račun (FINA)", "country_code": "HR", "syntax_family": "UBL"},
    {"slug": "peppol-lv", "display_name": "Latvia e-Rēķins (Peppol LV)", "country_code": "LV", "syntax_family": "UBL"},
    {"slug": "sabis-lt", "display_name": "Lithuania e.Sąskaita (SABIS)", "country_code": "LT", "syntax_family": "UBL"},
    {"slug": "eslog-si", "display_name": "Slovenia e-SLOG 2.0 (UJP)", "country_code": "SI", "syntax_family": "BOTH"},
    {"slug": "peppol-bg", "display_name": "Bulgaria e-Faktura (NAP)", "country_code": "BG", "syntax_family": "UBL"},
]

BATCH9_RULES = [
    # ── Estonia: E-Arve (Eesti Standard) ───────────────────────────────
    {
        "standard_slug": "e-arve-ee", "code": "EE-ARVE-01", "rule_version": "1.3", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Header/SellerParty/RegNum", "bt_reference": "BT-30",
        "summary": "Estonian 8-digit Business Registry Code (Registrikood) failed statutory check-digit verification algorithm.",
        "fix_hint": "Supply the registered 8-digit commercial code verified in the e-Business Register (e-Äriregister).",
        "sample_bad_xml": "<RegNum>12345670</RegNum>",
        "sample_fixed_xml": "<RegNum>12345678</RegNum>",
    },
    {
        "standard_slug": "e-arve-ee", "code": "EE-ARVE-02", "rule_version": "1.3", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./E_Invoice", "bt_reference": "BT-1",
        "summary": "E-Arve XML schema validation failure: root element must be E_Invoice compliant with Estonian national XSD 1.3.",
        "fix_hint": "Ensure document conforms to the Estonian Banking Association standard e-invoice schema version 1.3.",
        "sample_bad_xml": "<Invoice xmlns=\"urn:oasis:names:specification:ubl:schema:xsd:Invoice-2\">",
        "sample_fixed_xml": "<E_Invoice xmlns:xsi=\"http://www.w3.org/2001/XMLSchema-instance\">",
    },
    {
        "standard_slug": "e-arve-ee", "code": "EE-ARVE-05", "rule_version": "1.3", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Invoice/InvoiceSumGroup/TotalVATSum", "bt_reference": "BT-110",
        "summary": "Estonian Value Added Tax (Käibemaks - KM) does not match the standard statutory rate of 22.00%.",
        "fix_hint": "Recalculate TotalVATSum = round(TotalSum * 0.22, 2) in accordance with the Estonian VAT Act.",
        "sample_bad_xml": "<TotalVATSum>20.00</TotalVATSum>",
        "sample_fixed_xml": "<TotalVATSum>22.00</TotalVATSum>",
    },

    # ── Croatia: e-Račun (FINA / Fiskalizacija) ─────────────────────────
    {
        "standard_slug": "fina-hr", "code": "HR-FINA-01", "rule_version": "2.1", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Croatian Personal Identification Number (Osobni identifikacijski broj - OIB) failed Modulo-11 ISO 7064 check.",
        "fix_hint": "Supply the 11-digit OIB verified on the Croatian Tax Administration (Porezna uprava) register.",
        "sample_bad_xml": "<cbc:CompanyID>HR12345678900</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>HR12345678903</cbc:CompanyID>",
    },
    {
        "standard_slug": "fina-hr", "code": "HR-FINA-02", "rule_version": "2.1", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cbc:EndpointID[@schemeID='9934']", "bt_reference": "BT-49",
        "summary": "Croatian Peppol Endpoint ID must use scheme identifier 9934 (HR:OIB) or 0211.",
        "fix_hint": "Set schemeID='9934' along with the 11-digit buyer OIB registered in the FINA e-Račun directory.",
        "sample_bad_xml": "<cbc:EndpointID>12345678903</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"9934\">12345678903</cbc:EndpointID>",
    },
    {
        "standard_slug": "fina-hr", "code": "HR-FINA-05", "rule_version": "2.1", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "Croatian standard Porez na dodanu vrijednost (PDV) calculation does not match standard 25.00% rate.",
        "fix_hint": "Recalculate PDV TaxAmount = round(TaxableAmount * 0.25, 2) according to Croatian tax law.",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"EUR\">24.00</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"EUR\">25.00</cbc:TaxAmount>",
    },
    # ── Latvia: e-Rēķins (Peppol LV) ───────────────────────────────────
    {
        "standard_slug": "peppol-lv", "code": "LV-PEPPOL-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID", "bt_reference": "BT-30",
        "summary": "Latvian 11-digit Registration Number (Reģistrācijas numurs - NMR) format invalid or unregistered in VID.",
        "fix_hint": "Supply the 11-digit legal entity registration number verified in the Register of Enterprises of the Republic of Latvia.",
        "sample_bad_xml": "<cbc:CompanyID>4000123456</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>40001234567</cbc:CompanyID>",
    },
    {
        "standard_slug": "peppol-lv", "code": "LV-PEPPOL-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cbc:EndpointID[@schemeID='9939']", "bt_reference": "BT-49",
        "summary": "Latvian Peppol Endpoint ID must use statutory scheme identifier 9939 (LV:VAT).",
        "fix_hint": "Specify schemeID='9939' with the Latvian taxpayer number registered in the State Revenue Service (VID).",
        "sample_bad_xml": "<cbc:EndpointID>LV40001234567</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"9939\">LV40001234567</cbc:EndpointID>",
    },
    {
        "standard_slug": "peppol-lv", "code": "LV-PEPPOL-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "Latvian standard Pievienotās vērtības nodoklis (PVN) calculation does not match standard 21.00% rate.",
        "fix_hint": "Recalculate PVN TaxAmount = round(TaxableAmount * 0.21, 2) in accordance with the Law on Value Added Tax.",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"EUR\">20.00</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"EUR\">21.00</cbc:TaxAmount>",
    },

    # ── Lithuania: e.Sąskaita (SABIS / Peppol LT) ───────────────────────
    {
        "standard_slug": "sabis-lt", "code": "LT-SABIS-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID", "bt_reference": "BT-30",
        "summary": "Lithuanian 9-digit Legal Entity Code (Įmonės kodas) failed statutory Modulo-11 check digit verification.",
        "fix_hint": "Supply the 9-digit company code registered in the State Enterprise Centre of Registers (Registrų centras).",
        "sample_bad_xml": "<cbc:CompanyID>123456780</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>123456789</cbc:CompanyID>",
    },
    {
        "standard_slug": "sabis-lt", "code": "LT-SABIS-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cbc:BuyerReference", "bt_reference": "BT-10",
        "summary": "SABIS public buyer contracting authority identification number mandatory for Lithuanian B2G e-invoicing.",
        "fix_hint": "Specify the official SABIS buyer identification code in BuyerReference for public procurement clearance.",
        "sample_bad_xml": "<cbc:BuyerReference/>",
        "sample_fixed_xml": "<cbc:BuyerReference>SABIS-LT-2026-987</cbc:BuyerReference>",
    },
    {
        "standard_slug": "sabis-lt", "code": "LT-SABIS-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "Lithuanian standard Pridėtinės vertės mokestis (PVM) calculation does not match standard 21.00% rate.",
        "fix_hint": "Recalculate PVM TaxAmount = round(TaxableAmount * 0.21, 2) in accordance with the Law on VAT.",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"EUR\">19.00</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"EUR\">21.00</cbc:TaxAmount>",
    },
    # ── Slovenia: e-SLOG 2.0 (UJP) ─────────────────────────────────────
    {
        "standard_slug": "eslog-si", "code": "SI-ESLOG-01", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Izdajatelj/DavcnaStevilka", "bt_reference": "BT-31",
        "summary": "Slovenian 8-digit Tax Number (Davčna številka) failed statutory Modulo-11 check digit verification.",
        "fix_hint": "Supply the 8-digit Davčna številka with optional SI prefix registered with the Financial Administration (FURS).",
        "sample_bad_xml": "<DavcnaStevilka>12345670</DavcnaStevilka>",
        "sample_fixed_xml": "<DavcnaStevilka>12345679</DavcnaStevilka>",
    },
    {
        "standard_slug": "eslog-si", "code": "SI-ESLOG-02", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Prejemnik/IdentifikatorProracunskegaUporabnika", "bt_reference": "BT-10",
        "summary": "Budget User Identification Number (Številka proračunskega uporabnika) mandatory for Slovenian public sector B2G billing.",
        "fix_hint": "Provide the official 5-digit budget user code assigned by the Public Payments Administration (UJP).",
        "sample_bad_xml": "<IdentifikatorProracunskegaUporabnika/>",
        "sample_fixed_xml": "<IdentifikatorProracunskegaUporabnika>12345</IdentifikatorProracunskegaUporabnika>",
    },
    {
        "standard_slug": "eslog-si", "code": "SI-ESLOG-05", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./VsoteRacuna/ZnesekDDV", "bt_reference": "BT-110",
        "summary": "Slovenian Davek na dodano vrednost (DDV) calculation does not match standard statutory 22.00% rate.",
        "fix_hint": "Recalculate ZnesekDDV = round(OsnovaZaDDV * 0.22, 2) in accordance with the Slovenian ZDDV-1 act.",
        "sample_bad_xml": "<ZnesekDDV>20.00</ZnesekDDV>",
        "sample_fixed_xml": "<ZnesekDDV>22.00</ZnesekDDV>",
    },

    # ── Bulgaria: e-Faktura (NAP / Peppol BG) ───────────────────────────
    {
        "standard_slug": "peppol-bg", "code": "BG-PEPOLL-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID", "bt_reference": "BT-30",
        "summary": "Bulgarian Unified Identification Code (EIK / Bulstat) must be 9 or 10 digits with valid statutory checksum.",
        "fix_hint": "Supply the registered 9-digit or 10-digit EIK code verified in the Bulgarian Registry Agency (Търговски регистър).",
        "sample_bad_xml": "<cbc:CompanyID>12345678</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>123456789</cbc:CompanyID>",
    },
    {
        "standard_slug": "peppol-bg", "code": "BG-PEPOLL-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "Bulgarian Danak varhu dobavenata stoynost (ДДС) calculation does not match standard 20.00% rate.",
        "fix_hint": "Recalculate ДДС TaxAmount = round(TaxableAmount * 0.20, 2) in accordance with the Value Added Tax Act.",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"BGN\">18.00</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"BGN\">20.00</cbc:TaxAmount>",
    },
    # ── High-Frequency Daily Rules: Global Mandates Deepening ──────────
    {
        "standard_slug": "zatca-fatoora", "code": "KSA-09", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cbc:InvoiceTypeCode", "bt_reference": "BT-3",
        "summary": "ZATCA statutory InvoiceTypeCode must be 388 (Tax Invoice) or 381 (Credit Note) with subtype 0100000 or 0200000.",
        "fix_hint": "Specify InvoiceTypeCode='388' with name='0100000' for standard tax invoices or '0200000' for simplified tax invoices.",
        "sample_bad_xml": "<cbc:InvoiceTypeCode>INV</cbc:InvoiceTypeCode>",
        "sample_fixed_xml": "<cbc:InvoiceTypeCode name=\"0100000\">388</cbc:InvoiceTypeCode>",
    },
    {
        "standard_slug": "facturae", "code": "FE-3103", "rule_version": "3.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Parties/BuyerParty/AdministrativeCentres/AdministrativeCentre[RoleTypeCode='03']/CentreCode", "bt_reference": "BT-49",
        "summary": "Código DIR3 de Órgano Proponente obligatorio en facturas dirigidas a la administración pública en FACe.",
        "fix_hint": "Incluya el código de centro administrativo con RoleTypeCode='03' (Órgano Proponente) en el directorio DIR3.",
        "sample_bad_xml": "<AdministrativeCentre><RoleTypeCode>01</RoleTypeCode></AdministrativeCentre>",
        "sample_fixed_xml": "<AdministrativeCentre><CentreCode>GE0001234</CentreCode><RoleTypeCode>03</RoleTypeCode></AdministrativeCentre>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40141", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./@FormaPago", "bt_reference": "BT-81",
        "summary": "El atributo FormaPago no puede ser '99' (Por definir) cuando el atributo MetodoPago es 'PUE' (Pago en una sola exhibición).",
        "fix_hint": "Para facturas con MetodoPago PUE, asigne una clave de forma de pago efectiva (ej. 01 Efectivo, 03 Transferencia, 04 Tarjeta).",
        "sample_bad_xml": "<cfdi:Comprobante MetodoPago=\"PUE\" FormaPago=\"99\"/>",
        "sample_fixed_xml": "<cfdi:Comprobante MetodoPago=\"PUE\" FormaPago=\"03\"/>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2283", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./ExpDtls/Port", "bt_reference": "BT-158",
        "summary": "Export supply with/without payment of tax requires a valid 6-character ICEGATE Indian Port Code in ExpDtls/Port.",
        "fix_hint": "Provide statutory 6-character Port Code (e.g. INNSA1 for Nhava Sheva, INDEL4 for Delhi Air Cargo) for export clearance.",
        "sample_bad_xml": "<ExpDtls><ShipBNo>1234567</ShipBNo></ExpDtls>",
        "sample_fixed_xml": "<ExpDtls><Port>INNSA1</Port><ShipBNo>1234567</ShipBNo></ExpDtls>",
    },
]


def seed_batch9() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 9 international standards (EE, HR, LV, LT, SI, BG)...")
        for std in BATCH9_STANDARDS:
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
        print("Upserting Batch 9 statutory & global deepening error codes...")
        seeded_codes = 0
        for rule in BATCH9_RULES:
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
        print(f"-> {seeded_codes} Batch 9 error codes upserted.")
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
    seed_batch9()


