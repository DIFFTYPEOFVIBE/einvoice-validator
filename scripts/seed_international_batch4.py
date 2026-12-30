#!/usr/bin/env python3
"""Batch 4: Seed top 6 global clearance & modernization mandates (CL, PE, ID, PH, SE, AT)."""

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

BATCH4_STANDARDS = [
    {"slug": "sii-cl", "display_name": "Chile SII DTE (Factura Electrónica)", "country_code": "CL", "syntax_family": "BOTH"},
    {"slug": "sunat-pe", "display_name": "Peru SUNAT Factura Electrónica", "country_code": "PE", "syntax_family": "UBL"},
    {"slug": "djptax-coretax", "display_name": "Indonesia DJP e-Faktur (Coretax)", "country_code": "ID", "syntax_family": "BOTH"},
    {"slug": "bir-eis", "display_name": "Philippines BIR EIS (e-Invoicing)", "country_code": "PH", "syntax_family": "BOTH"},
    {"slug": "peppol-se", "display_name": "Peppol BIS SE (Svefaktura)", "country_code": "SE", "syntax_family": "UBL"},
    {"slug": "ebinterface", "display_name": "Austria ebInterface (e-Rechnung.gv.at)", "country_code": "AT", "syntax_family": "BOTH"},
]

BATCH4_RULES = [
    # ── Chile: SII DTE (Factura Electrónica) ────────────────────────────
    {
        "standard_slug": "sii-cl", "code": "SII-TED01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Documento/TED", "bt_reference": "BT-17",
        "summary": "Firma electrónica del Timbre Electrónico DTE (TED) no coincide con la llave privada del Código de Autorización de Folios (CAF).",
        "fix_hint": "Regenere la firma RSA-SHA1 del nodo DD con la clave privada provista en el archivo CAF oficial del SII.",
        "sample_bad_xml": "<TED version=\"1.0\"><DD>...</DD><FRMT algoritmo=\"SHA1withRSA\">invalido</FRMT></TED>",
        "sample_fixed_xml": "<TED version=\"1.0\"><DD>...</DD><FRMT algoritmo=\"SHA1withRSA\">k8F0...firma_valida</FRMT></TED>",
    },
    {
        "standard_slug": "sii-cl", "code": "SII-RUT02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Documento/Encabezado/Emisor/RUTEmisor", "bt_reference": "BT-31",
        "summary": "RUT del emisor o receptor inválido en algoritmo Módulo 11 oficial del Servicio de Impuestos Internos (SII).",
        "fix_hint": "Proporcione un RUT chileno válido (sin puntos, con guion y dígito verificador 0-9 o K).",
        "sample_bad_xml": "<RUTEmisor>76123456-0</RUTEmisor>",
        "sample_fixed_xml": "<RUTEmisor>76123456-K</RUTEmisor>",
    },
    {
        "standard_slug": "sii-cl", "code": "SII-FOL05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Documento/Encabezado/IdDoc/Folio", "bt_reference": "BT-1",
        "summary": "El número de Folio del documento se encuentra fuera del rango numérico autorizado en el CAF vigente.",
        "fix_hint": "Asigne un Folio consecutivo que se encuentre dentro del rango [RangoH / RangoD] del CAF activo.",
        "sample_bad_xml": "<Folio>500000</Folio>",
        "sample_fixed_xml": "<Folio>1042</Folio>",
    },

    # ── Peru: SUNAT Factura Electrónica (UBL 2.1) ───────────────────────
    {
        "standard_slug": "sunat-pe", "code": "SUNAT-1033", "rule_version": "2.1", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cac:PartyIdentification/cbc:ID[@schemeID='6']", "bt_reference": "BT-48",
        "summary": "El número de RUC del receptor no está inscrito o activo en el padrón de contribuyentes de la SUNAT.",
        "fix_hint": "Verifique el estado del RUC del cliente (debe figurar como ACTIVO y HABIDO) en la consulta RUC de SUNAT.",
        "sample_bad_xml": "<cbc:ID schemeID=\"6\">20123456780</cbc:ID>",
        "sample_fixed_xml": "<cbc:ID schemeID=\"6\">20512345671</cbc:ID>",
    },
    {
        "standard_slug": "sunat-pe", "code": "SUNAT-2014", "rule_version": "2.1", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./ext:UBLExtensions/ext:UBLExtension/ext:ExtensionContent/ds:Signature", "bt_reference": "BT-17",
        "summary": "Firma digital del comprobante es inválida o no corresponde al certificado digital tributario registrado ante la SUNAT.",
        "fix_hint": "Firme el XML canonicalizado con un Certificado Digital Tributario emitido por una entidad de certificación acreditada por Indecopi.",
        "sample_bad_xml": "<ds:DigestValue>invalid_signature</ds:DigestValue>",
        "sample_fixed_xml": "<ds:DigestValue>compliant_sha256_digest</ds:DigestValue>",
    },
    {
        "standard_slug": "sunat-pe", "code": "SUNAT-2060", "rule_version": "2.1", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "Inconsistencia en el cálculo del 18.00% IGV entre el monto base (TaxableAmount) y el impuesto (TaxAmount).",
        "fix_hint": "Recalcule TaxAmount = round(TaxableAmount * 0.18, 2) para operaciones gravadas con el IGV.",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"PEN\">15.00</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"PEN\">18.00</cbc:TaxAmount>",
    },
    # ── Indonesia: DJP e-Faktur (Coretax) ──────────────────────────────
    {
        "standard_slug": "djptax-coretax", "code": "DJP-CORE-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FakturPajak/SubjekPajak/NPWP", "bt_reference": "BT-31",
        "summary": "Taxpayer identification number does not conform to the statutory 16-digit Coretax NIK/NPWP format.",
        "fix_hint": "Provide a 16-digit format (16-digit NIK for individuals or 16-digit NPWP for legal entities) compliant with Coretax.",
        "sample_bad_xml": "<NPWP>01.234.567.8-012.000</NPWP>",
        "sample_fixed_xml": "<NPWP>0123456789012345</NPWP>",
    },
    {
        "standard_slug": "djptax-coretax", "code": "DJP-CORE-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FakturPajak/NomorFakturPajak", "bt_reference": "BT-1",
        "summary": "Nomor Seri Faktur Pajak (NSFP) sequence number is invalid, expired, or outside the DJP allocation quota.",
        "fix_hint": "Supply an active NSFP allocated through the e-Nofa portal or Coretax tax invoice numbering service.",
        "sample_bad_xml": "<NomorFakturPajak>010.000-24.00000000</NomorFakturPajak>",
        "sample_fixed_xml": "<NomorFakturPajak>010.001-26.00001042</NomorFakturPajak>",
    },
    {
        "standard_slug": "djptax-coretax", "code": "DJP-CORE-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FakturPajak/JumlahPPN", "bt_reference": "BT-110",
        "summary": "Statutory Indonesian Value Added Tax (PPN) does not equal 11.00% of the taxable base (Dasar Pengenaan Pajak).",
        "fix_hint": "Recalculate JumlahPPN = round(DPP * 0.11, 0) under statutory UU HPP rates.",
        "sample_bad_xml": "<JumlahPPN>100000</JumlahPPN>",
        "sample_fixed_xml": "<JumlahPPN>110000</JumlahPPN>",
    },
    # ── Philippines: BIR EIS (e-Invoicing) ──────────────────────────────
    {
        "standard_slug": "bir-eis", "code": "BIR-EIS-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./sellerDetails/tin", "bt_reference": "BT-31",
        "summary": "Taxpayer Identification Number (TIN) must be 9 digits followed by a 3- to 5-digit Branch Code.",
        "fix_hint": "Provide a valid 12-digit format (e.g. 123-456-789-000 for Head Office or branch extension).",
        "sample_bad_xml": "<tin>123456789</tin>",
        "sample_fixed_xml": "<tin>123-456-789-000</tin>",
    },
    {
        "standard_slug": "bir-eis", "code": "BIR-EIS-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./taxDetails/vatAmount", "bt_reference": "BT-110",
        "summary": "Standard 12.00% VAT calculation discrepancy against total Vatable Sales amount.",
        "fix_hint": "Recalculate vatAmount = round(vatableSales * 0.12, 2) in accordance with the National Internal Revenue Code (NIRC).",
        "sample_bad_xml": "<vatAmount>100.00</vatAmount>",
        "sample_fixed_xml": "<vatAmount>120.00</vatAmount>",
    },
    {
        "standard_slug": "bir-eis", "code": "BIR-EIS-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./invoiceDetails/invoiceNumber", "bt_reference": "BT-1",
        "summary": "Invoice serial number prefix or series does not match the registered BIR Notice to Issue Invoices (Authority to Print).",
        "fix_hint": "Ensure invoice number sequence matches registered series approved in the BIR Electronic Invoicing/Receipting System.",
        "sample_bad_xml": "<invoiceNumber>INV-00001</invoiceNumber>",
        "sample_fixed_xml": "<invoiceNumber>SI-2026-00001</invoiceNumber>",
    },
    # ── Sweden: Peppol BIS SE (Svefaktura) ─────────────────────────────
    {
        "standard_slug": "peppol-se", "code": "SE-R-001", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID", "bt_reference": "BT-30",
        "summary": "Swedish Corporate Identity Number (Organisationsnummer) failed statutory Modulo-10 Luhn check digit test.",
        "fix_hint": "Supply the registered 10-digit Swedish Organisationsnummer (or 12-digit format with century prefix 16/20).",
        "sample_bad_xml": "<cbc:CompanyID>5560000000</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>5560123456</cbc:CompanyID>",
    },
    {
        "standard_slug": "peppol-se", "code": "SE-R-002", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cbc:EndpointID[@schemeID='0007']", "bt_reference": "BT-34",
        "summary": "Swedish Peppol Endpoint ID must use statutory scheme identifier 0007 with valid 10-digit organisation number.",
        "fix_hint": "Set schemeID='0007' with the Swedish 10-digit organisation number without hyphens.",
        "sample_bad_xml": "<cbc:EndpointID>5560123456</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"0007\">5560123456</cbc:EndpointID>",
    },
    {
        "standard_slug": "peppol-se", "code": "SE-R-005", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:PaymentMeans/cbc:PaymentID", "bt_reference": "BT-83",
        "summary": "Payment reference must comply with Swedish Bankgiro or Plusgiro OCR length and check digit rules.",
        "fix_hint": "Provide a valid Swedish OCR reference number verified against Modulo-10 or Modulo-11.",
        "sample_bad_xml": "<cbc:PaymentID>REF-001</cbc:PaymentID>",
        "sample_fixed_xml": "<cbc:PaymentID>12345678904</cbc:PaymentID>",
    },

    # ── Austria: ebInterface (e-Rechnung.gv.at) ─────────────────────────
    {
        "standard_slug": "ebinterface", "code": "EB-AT-01", "rule_version": "6.1", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./eb:Biller/eb:VATIdentificationNumber", "bt_reference": "BT-31",
        "summary": "Austrian UID-Nummer (Umsatzsteuer-Identifikationsnummer) must begin with 'ATU' followed by 8 alphanumeric characters.",
        "fix_hint": "Supply the statutory 9-character Austrian VAT number beginning with 'ATU' registered in FinanzOnline.",
        "sample_bad_xml": "<eb:VATIdentificationNumber>AT12345678</eb:VATIdentificationNumber>",
        "sample_fixed_xml": "<eb:VATIdentificationNumber>ATU12345678</eb:VATIdentificationNumber>",
    },
    {
        "standard_slug": "ebinterface", "code": "EB-AT-02", "rule_version": "6.1", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./eb:OrderReference/eb:OrderID", "bt_reference": "BT-13",
        "summary": "Auftragsreferenz (mandatory purchase order or internal order reference) required for Austrian Federal Government routing.",
        "fix_hint": "Include the official 10-character Bund reference code (Referenznummer/Bestellnummer) in OrderReference.",
        "sample_bad_xml": "<eb:OrderReference/>",
        "sample_fixed_xml": "<eb:OrderReference><eb:OrderID>BUND-2026-98765</eb:OrderID></eb:OrderReference>",
    },
    {
        "standard_slug": "ebinterface", "code": "EB-AT-05", "rule_version": "6.1", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./eb:Tax/eb:VAT/eb:VATItem/eb:Amount", "bt_reference": "BT-117",
        "summary": "Calculated Austrian VAT amount does not match statutory rates (Standard 20%, Reduced 10% or 13%).",
        "fix_hint": "Recalculate VAT amount = TaxedAmount * Percentage / 100 according to Austrian federal tax regulations.",
        "sample_bad_xml": "<eb:Amount>19.00</eb:Amount>",
        "sample_fixed_xml": "<eb:Amount>20.00</eb:Amount>",
    },
]


def seed_batch4() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 4 international standards (CL, PE, ID, PH, SE, AT)...")
        for std in BATCH4_STANDARDS:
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
        print("Upserting Batch 4 statutory error codes...")
        seeded_codes = 0
        for rule in BATCH4_RULES:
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
        print(f"-> {seeded_codes} Batch 4 error codes upserted.")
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
    seed_batch4()


