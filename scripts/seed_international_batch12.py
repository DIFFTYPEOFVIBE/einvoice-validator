#!/usr/bin/env python3
"""Batch 12: Seed supply chain EDI titans (EDIFACT, X12, VDA, Peppol Logistics) + MENA & LatAm pioneers (AR, EG, OM, BH)."""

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

BATCH12_STANDARDS = [
    {"slug": "edifact-invoic", "display_name": "UN/EDIFACT INVOIC", "country_code": "EU", "syntax_family": "BOTH"},
    {"slug": "x12-810", "display_name": "ANSI ASC X12 810 Invoice", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "vda-auto", "display_name": "VDA / Odette Automotive EDI", "country_code": "DE", "syntax_family": "BOTH"},
    {"slug": "peppol-logistics", "display_name": "Peppol Order & Despatch (3-Way Match)", "country_code": "EU", "syntax_family": "UBL"},
    {"slug": "afip-ar", "display_name": "Argentina AFIP Factura Electrónica", "country_code": "AR", "syntax_family": "BOTH"},
    {"slug": "eta-egypt", "display_name": "Egypt ETA e-Invoicing (الفاتورة الإلكترونية)", "country_code": "EG", "syntax_family": "BOTH"},
    {"slug": "oman-tax", "display_name": "Oman Tax Authority e-Invoice", "country_code": "OM", "syntax_family": "UBL"},
    {"slug": "bahrain-nbr", "display_name": "Bahrain NBR e-Invoicing", "country_code": "BH", "syntax_family": "UBL"},
]

BATCH12_RULES = [
    # ── UN/EDIFACT: INVOIC (D96A / D01B) ───────────────────────────────
    {
        "standard_slug": "edifact-invoic", "code": "EDIFACT-BGM-1004", "rule_version": "D96A", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./BGM/C002/1004", "bt_reference": "BT-1",
        "summary": "UN/EDIFACT syntax violation: mandatory Document/Message Number (tag 1004) missing or blank in BGM segment.",
        "fix_hint": "Supply the alphanumeric invoice identification number in element 1004 of the BGM segment (e.g. BGM+380+INV-2026-001+9').",
        "sample_bad_xml": "BGM+380++9'",
        "sample_fixed_xml": "BGM+380+INV-2026-001+9'",
    },
    {
        "standard_slug": "edifact-invoic", "code": "EDIFACT-C506-1153", "rule_version": "D96A", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./RFF/C506/1153", "bt_reference": "BT-13",
        "summary": "UN/EDIFACT reference qualifier missing: mandatory purchase order reference (RFF+ON) unmapped in RFF segment.",
        "fix_hint": "Map the buyer's purchase order number under composite element C506 with qualifier ON (e.g. RFF+ON:PO-98765').",
        "sample_bad_xml": "RFF+::'",
        "sample_fixed_xml": "RFF+ON:PO-2026-98765'",
    },
    {
        "standard_slug": "edifact-invoic", "code": "EDIFACT-MOA-5025", "rule_version": "D96A", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./MOA/C516/5025", "bt_reference": "BT-112",
        "summary": "EDIFACT monetary amount balance check failure: total invoice amount (qualifier 86) does not equal sum of lines plus taxes.",
        "fix_hint": "Recalculate MOA qualifier 86 (Message total amount) = net lines total (qualifier 79) + tax total (qualifier 124).",
        "sample_bad_xml": "MOA+86:1250.00'",
        "sample_fixed_xml": "MOA+86:1200.00'",
    },

    # ── ANSI ASC X12: EDI 810 Invoice ──────────────────────────────────
    {
        "standard_slug": "x12-810", "code": "X12-BIG-02", "rule_version": "4010", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./BIG/BIG02", "bt_reference": "BT-1",
        "summary": "ANSI X12 810 syntax rejection: Invoice Number element BIG02 missing in Beginning Segment for Invoice.",
        "fix_hint": "Provide the invoice identification number in element BIG02 (e.g. BIG*20261229*INV-2026-001*20261220*PO-98765~).",
        "sample_bad_xml": "BIG*20261229**20261220*PO-98765~",
        "sample_fixed_xml": "BIG*20261229*INV-2026-001*20261220*PO-98765~",
    },
    {
        "standard_slug": "x12-810", "code": "X12-TDS-01", "rule_version": "4010", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TDS/TDS01", "bt_reference": "BT-115",
        "summary": "Total monetary value in TDS01 segment does not match line-item extension amounts and allowances.",
        "fix_hint": "Recalculate TDS01 (Total Monetary Value, expressed without decimal points in cents) = sum(IT1 line totals) + taxes.",
        "sample_bad_xml": "TDS*125000~",
        "sample_fixed_xml": "TDS*120000~",
    },
    {
        "standard_slug": "x12-810", "code": "X12-IT1-04", "rule_version": "4010", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./IT1/IT104", "bt_reference": "BT-146",
        "summary": "ANSI X12 line item unit price (IT104) and quantity (IT102) arithmetic mismatch against line extended amount.",
        "fix_hint": "Verify unit price in IT104 multiplied by invoiced quantity in IT102 equals the line total in the downstream TXI segment.",
        "sample_bad_xml": "IT1*1*10*EA*0.00*PE~",
        "sample_fixed_xml": "IT1*1*10*EA*10.00*PE~",
    },
    # ── VDA / Odette: Automotive EDI ───────────────────────────────────
    {
        "standard_slug": "vda-auto", "code": "VDA-4906-LNR", "rule_version": "4906", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VDA4906/Vorschlagsdaten/LieferantenNummer", "bt_reference": "BT-31",
        "summary": "VDA 4906 rejection: mandatory 9-digit Lieferanten-Nummer (supplier number) missing in Record Type 711.",
        "fix_hint": "Supply the supplier ID assigned by the automotive OEM (e.g. BMW, VW, Daimler) formatted to 9 characters in positions 10-18.",
        "sample_bad_xml": "71101000000000        ",
        "sample_fixed_xml": "71101000000000V98765432",
    },
    {
        "standard_slug": "vda-auto", "code": "ODETTE-DESP-02", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./DespatchAdviceReference/DocumentID", "bt_reference": "BT-16",
        "summary": "Odette automotive invoice rejection: mandatory delivery note / Warenbegleitschein reference unlinked in electronic invoice.",
        "fix_hint": "Include the DespatchAdviceReference (BT-16) referencing the goods delivery note number confirmed at the manufacturing plant dock.",
        "sample_bad_xml": "<DespatchAdviceReference/>",
        "sample_fixed_xml": "<DespatchAdviceReference><DocumentID>WBS-2026-98765</DocumentID></DespatchAdviceReference>",
    },

    # ── Peppol Logistics: Order & Despatch (3-Way Matching) ────────────
    {
        "standard_slug": "peppol-logistics", "code": "ORDER-REF-01", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:OrderReference/cbc:ID", "bt_reference": "BT-13",
        "summary": "3-Way matching failure: Buyer OrderReference (BT-13) does not match any open purchase order in ERP accounts payable.",
        "fix_hint": "Verify the buyer's purchase order number in OrderReference/ID matches the PO acknowledged in the procurement portal.",
        "sample_bad_xml": "<cac:OrderReference/>",
        "sample_fixed_xml": "<cac:OrderReference><cbc:ID>PO-2026-44012</cbc:ID></cac:OrderReference>",
    },
    {
        "standard_slug": "peppol-logistics", "code": "DESPATCH-REF-02", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:DespatchDocumentReference/cbc:ID", "bt_reference": "BT-16",
        "summary": "DespatchAdviceReference (BT-16) goods receipt mismatch: delivery note ID cannot be matched against receiving log.",
        "fix_hint": "Specify the exact delivery note number from the supplier's advanced shipping notice (ASN / Peppol Despatch Advice).",
        "sample_bad_xml": "<cac:DespatchDocumentReference><cbc:ID>UNKNOWN_ASN</cbc:ID></cac:DespatchDocumentReference>",
        "sample_fixed_xml": "<cac:DespatchDocumentReference><cbc:ID>ASN-2026-88019</cbc:ID></cac:DespatchDocumentReference>",
    },

    # ── Argentina: AFIP Factura Electrónica (WSFEv1) ───────────────────
    {
        "standard_slug": "afip-ar", "code": "AFIP-CAE-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./FECAESolicitar/FeDetReq/FECAEDetRequest/CAE", "bt_reference": "BT-1",
        "summary": "Código de Autorización Electrónico (CAE) de 14 dígitos rechazado o ausente en el servicio web WSFEv1 de AFIP/ARCA.",
        "fix_hint": "Solicite autorización previa de emisión al webservice WSFEv1 de AFIP para obtener el CAE y su fecha de vencimiento.",
        "sample_bad_xml": "<CAE/>",
        "sample_fixed_xml": "<CAE>74123456789012</CAE><CAEFchVto>20270110</CAEFchVto>",
    },
    {
        "standard_slug": "afip-ar", "code": "AFIP-CUIT-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FECAESolicitar/FeCAEReq/FeCabReq/Cuit", "bt_reference": "BT-31",
        "summary": "Clave Única de Identificación Tributaria (CUIT) de 11 dígitos no supera el algoritmo de validación Módulo 11 de AFIP.",
        "fix_hint": "Proporcione un CUIT argentino de 11 dígitos válido (con tipo 20, 23, 27 o 30 y dígito verificador correcto).",
        "sample_bad_xml": "<Cuit>30123456780</Cuit>",
        "sample_fixed_xml": "<Cuit>30500010912</Cuit>",
    },
    {
        "standard_slug": "afip-ar", "code": "AFIP-IVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FECAESolicitar/FeDetReq/FECAEDetRequest/Iva/AlicIva/Importe", "bt_reference": "BT-110",
        "summary": "El importe del Impuesto al Valor Agregado (IVA) no coincide con la alícuota general vigente del 21.00% (código 5).",
        "fix_hint": "Recalcule Importe = round(BaseImp * 0.21, 2) según las especificaciones del régimen de facturación electrónica de AFIP.",
        "sample_bad_xml": "<Importe>18.00</Importe>",
        "sample_fixed_xml": "<Importe>21.00</Importe>",
    },
    # ── Egypt: ETA e-Invoicing (الفاتورة الإلكترونية) ──────────────────
    {
        "standard_slug": "eta-egypt", "code": "ETA-TRN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./issuer/id", "bt_reference": "BT-31",
        "summary": "Egyptian 9-digit Tax Registration Number (رقم التسجيل الضريبي - TRN) must be 9 digits without hyphens.",
        "fix_hint": "Supply the 9-digit TRN registered in the Egyptian Tax Authority (ETA) e-invoicing portal.",
        "sample_bad_xml": "<id>123-456-789</id>",
        "sample_fixed_xml": "<id>123456789</id>",
    },
    {
        "standard_slug": "eta-egypt", "code": "ETA-UUID-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./document/uuid", "bt_reference": "BT-1",
        "summary": "Egyptian e-invoice canonical SHA-256 hash or document UUID does not match computed JSON/XML payload.",
        "fix_hint": "Recalculate SHA-256 canonical hash of all invoice serialization fields before signing with Egypt Trust / MCDR token.",
        "sample_bad_xml": "<uuid>invalid_eta_sha256_hash</uuid>",
        "sample_fixed_xml": "<uuid>e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855</uuid>",
    },
    {
        "standard_slug": "eta-egypt", "code": "ETA-GS1-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./invoiceLines/itemCode", "bt_reference": "BT-158",
        "summary": "Missing statutory GS1 Global Product Classification (GPC) or Egyptian Goods and Services (EGS) product code.",
        "fix_hint": "Specify valid itemCode with itemType 'GS1' or 'EGS' (format EG-TaxpayerID-InternalSKU) registered on ETA.",
        "sample_bad_xml": "<itemCode>UNMAPPED_ITEM</itemCode>",
        "sample_fixed_xml": "<itemType>GS1</itemType><itemCode>10000028</itemCode>",
    },

    # ── Oman: Tax Authority e-Invoice ──────────────────────────────────
    {
        "standard_slug": "oman-tax", "code": "OM-VATIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Omani VAT Identification Number (VATIN) must be 15 digits starting with 'OM' followed by 12 digits and 1 check digit.",
        "fix_hint": "Supply the statutory 15-character Omani VATIN issued by the Oman Tax Authority.",
        "sample_bad_xml": "<cbc:CompanyID>1234567890123</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>OM1234567890123</cbc:CompanyID>",
    },
    {
        "standard_slug": "oman-tax", "code": "OM-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "Omani Value Added Tax rate amount does not match statutory standard 5.00% rate.",
        "fix_hint": "Recalculate Oman VAT TaxAmount = round(TaxableAmount * 0.05, 3) in Omani Rials (OMR).",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"OMR\">4.000</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"OMR\">5.000</cbc:TaxAmount>",
    },

    # ── Bahrain: NBR e-Invoicing ───────────────────────────────────────
    {
        "standard_slug": "bahrain-nbr", "code": "BH-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Bahraini Tax Identification Number (TIN) must be exactly 15 digits conforming to National Bureau for Revenue syntax.",
        "fix_hint": "Supply the registered 15-digit Bahraini VAT account number starting with 200.",
        "sample_bad_xml": "<cbc:CompanyID>2001234567</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>200123456700002</cbc:CompanyID>",
    },
    {
        "standard_slug": "bahrain-nbr", "code": "BH-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "Bahraini standard Value Added Tax calculation does not match statutory 10.00% rate.",
        "fix_hint": "Recalculate Bahrain VAT TaxAmount = round(TaxableAmount * 0.10, 3) in Bahraini Dinars (BHD).",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"BHD\">8.000</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"BHD\">10.000</cbc:TaxAmount>",
    },
]


def seed_batch12() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 12 supply chain EDI standards & MENA/LatAm pioneers...")
        for std in BATCH12_STANDARDS:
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
        print("Upserting Batch 12 EDI & statutory error codes...")
        seeded_codes = 0
        for rule in BATCH12_RULES:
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
        print(f"-> {seeded_codes} Batch 12 error codes upserted.")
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
This error occurs when the invoice generator emits invalid XML, EDI, or JSON payload structure, fails tax authority directory checks, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
    seed_batch12()


