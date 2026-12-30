#!/usr/bin/env python3
"""Batch 7: Seed 6 global frontier mandates (US, KR, VN, TH, PY, GT) + deepen Germany & Spain (50 standards milestone)."""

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

BATCH7_STANDARDS = [
    {"slug": "dbna-us", "display_name": "US DBNA / BPC E-Delivery", "country_code": "US", "syntax_family": "UBL"},
    {"slug": "nts-korea", "display_name": "Korea NTS e-Tax Invoice", "country_code": "KR", "syntax_family": "BOTH"},
    {"slug": "gdt-vietnam", "display_name": "Vietnam GDT e-Invoice", "country_code": "VN", "syntax_family": "BOTH"},
    {"slug": "rd-thailand", "display_name": "Thailand RD e-Tax Invoice", "country_code": "TH", "syntax_family": "BOTH"},
    {"slug": "sifen-py", "display_name": "Paraguay SIFEN (Facturación Electrónica)", "country_code": "PY", "syntax_family": "BOTH"},
    {"slug": "fel-guatemala", "display_name": "Guatemala SAT FEL", "country_code": "GT", "syntax_family": "BOTH"},
]

BATCH7_RULES = [
    # ── United States: DBNA / BPC E-Delivery (US PINT) ─────────────────
    {
        "standard_slug": "dbna-us", "code": "US-DBNA-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Federal Employer Identification Number (FEIN/EIN) must be 9 digits in format XX-XXXXXXX or 9 consecutive digits.",
        "fix_hint": "Supply the 9-digit IRS Employer Identification Number (EIN) issued to the business entity.",
        "sample_bad_xml": "<cbc:CompanyID>12345678</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>12-3456789</cbc:CompanyID>",
    },
    {
        "standard_slug": "dbna-us", "code": "US-DBNA-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cbc:EndpointID[@schemeID='0199']", "bt_reference": "BT-49",
        "summary": "US DBNA Peppol Endpoint ID must use statutory scheme identifier 0199 (Dun & Bradstreet D-U-N-S) or 9959.",
        "fix_hint": "Set schemeID='0199' with the recipient's 9-digit D-U-N-S Number registered on the DBNA network.",
        "sample_bad_xml": "<cbc:EndpointID>123456789</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"0199\">123456789</cbc:EndpointID>",
    },
    {
        "standard_slug": "dbna-us", "code": "US-DBNA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "State and local sales tax calculation discrepancy against specified destination-based tax rates.",
        "fix_hint": "Recalculate combined state, county, and municipal sales tax = TaxableAmount * CombinedRate.",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"USD\">8.00</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"USD\">8.875</cbc:TaxAmount>",
    },

    # ── South Korea: NTS e-Tax Invoice (전자세금계산서) ────────────────
    {
        "standard_slug": "nts-korea", "code": "KR-NTS-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./TaxInvoiceDocument/IssueID", "bt_reference": "BT-1",
        "summary": "24-digit Approval Number (승인번호) format invalid or rejected by National Tax Service (NTS Hometax).",
        "fix_hint": "Format 24-digit IssueID as Date(8) + BusinessRegistration(10) + Sequential(6) or obtain NTS clearance.",
        "sample_bad_xml": "<IssueID>20261229-1234567890</IssueID>",
        "sample_fixed_xml": "<IssueID>202612291234567890000001</IssueID>",
    },
    {
        "standard_slug": "nts-korea", "code": "KR-NTS-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoiceDocument/InvoicerParty/ID", "bt_reference": "BT-31",
        "summary": "Korean Business Registration Number (사업자등록번호) failed statutory 10-digit Modulo-10 checksum test.",
        "fix_hint": "Supply the registered 10-digit Korean business number format (XXX-XX-XXXXX) verified on Hometax.",
        "sample_bad_xml": "<ID>1234567890</ID>",
        "sample_fixed_xml": "<ID>123-45-67891</ID>",
    },
    {
        "standard_slug": "nts-korea", "code": "KR-NTS-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoiceDocument/TaxTotal/TaxAmount", "bt_reference": "BT-110",
        "summary": "Statutory Korean Value Added Tax (부가가치세) does not equal 10.00% of the supply value (공급가액).",
        "fix_hint": "Recalculate TaxAmount = round(SupplyValue * 0.10, 0) according to Korean VAT law.",
        "sample_bad_xml": "<TaxAmount>9500</TaxAmount>",
        "sample_fixed_xml": "<TaxAmount>10000</TaxAmount>",
    },
    # ── Vietnam: GDT e-Invoice (Nghị định 123) ─────────────────────────
    {
        "standard_slug": "gdt-vietnam", "code": "VN-GDT-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./HDon/DLHDon/NDHDon/NBan/MST", "bt_reference": "BT-31",
        "summary": "Tax Identification Number (Mã số thuế - MST) must be 10 digits for main enterprises or 13 digits for branches.",
        "fix_hint": "Supply the 10-digit or 13-digit MST (e.g. 0101234567 or 0101234567-001) registered with the General Department of Taxation.",
        "sample_bad_xml": "<MST>010123456</MST>",
        "sample_fixed_xml": "<MST>0101234567</MST>",
    },
    {
        "standard_slug": "gdt-vietnam", "code": "VN-GDT-02", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./HDon/MCCQT", "bt_reference": "BT-1",
        "summary": "Tax authority verification code (Mã của cơ quan thuế - MCCQT) missing on invoice required for clearance.",
        "fix_hint": "Transmit pre-issuance payload to the CQT e-invoicing gateway to receive the mandatory 34-character clearance code.",
        "sample_bad_xml": "<MCCQT/>",
        "sample_fixed_xml": "<MCCQT>0023456789ABCDEF0123456789ABCDEF01</MCCQT>",
    },
    {
        "standard_slug": "gdt-vietnam", "code": "VN-GDT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./HDon/DLHDon/NDHDon/TToan/TgTTThue", "bt_reference": "BT-110",
        "summary": "Vietnamese Value Added Tax (Thuế GTGT) does not match statutory rates (Standard 10% or reduced 8%).",
        "fix_hint": "Recalculate TgTTThue = round(TgTCThue * 0.10, 0) under statutory Vietnamese tax guidelines.",
        "sample_bad_xml": "<TgTTThue>90000</TgTTThue>",
        "sample_fixed_xml": "<TgTTThue>100000</TgTTThue>",
    },

    # ── Thailand: RD e-Tax Invoice ──────────────────────────────────────
    {
        "standard_slug": "rd-thailand", "code": "TH-RD-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice_CrossIndustryInvoice/SupplyChainTradeTransaction/ApplicableHeaderTradeAgreement/SellerTradeParty/SpecifiedTaxRegistration/ID", "bt_reference": "BT-31",
        "summary": "Thai 13-digit Tax Identification Number (TIN) failed statutory Modulo-11 check digit verification.",
        "fix_hint": "Supply the registered 13-digit Tax ID Number issued by the Revenue Department (RD).",
        "sample_bad_xml": "<ID schemeID=\"TXID\">0105550000000</ID>",
        "sample_fixed_xml": "<ID schemeID=\"TXID\">0105558123456</ID>",
    },
    {
        "standard_slug": "rd-thailand", "code": "TH-RD-02", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./TaxInvoice_CrossIndustryInvoice/ExchangedDocument/IncludedNote/Content", "bt_reference": "BT-17",
        "summary": "Electronic timestamp signature failed ETDA PDF/XML signature verification rules.",
        "fix_hint": "Re-sign the payload using a trusted digital certificate accredited by Thailand National Root CA.",
        "sample_bad_xml": "<Content>invalid_pki_signature</Content>",
        "sample_fixed_xml": "<Content>compliant_etda_timestamp_signature</Content>",
    },
    {
        "standard_slug": "rd-thailand", "code": "TH-RD-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice_CrossIndustryInvoice/SupplyChainTradeTransaction/ApplicableHeaderTradeSettlement/ApplicableTradeTax/CalculatedAmount", "bt_reference": "BT-110",
        "summary": "Thai Value Added Tax (VAT) rate amount does not match statutory standard 7.00% rate.",
        "fix_hint": "Recalculate CalculatedAmount = round(BasisAmount * 0.07, 2) in accordance with the Revenue Code.",
        "sample_bad_xml": "<CalculatedAmount>65.00</CalculatedAmount>",
        "sample_fixed_xml": "<CalculatedAmount>70.00</CalculatedAmount>",
    },
    # ── Paraguay: SIFEN (Facturación Electrónica) ───────────────────────
    {
        "standard_slug": "sifen-py", "code": "PY-SIFEN-01", "rule_version": "1.5", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./rDE/DE/@Id", "bt_reference": "BT-1",
        "summary": "Código de Control CDC de 44 dígitos no coincide con el algoritmo oficial de generación criptográfica del SIFEN.",
        "fix_hint": "Recalcule el CDC concatenando TipoDocumento + RUC + DV + Timbrado + Serie + Folio + TipoEmision + CódigoSeguridad + DV_CDC.",
        "sample_bad_xml": "<DE Id=\"01800123450001001000000120261229123456789012\">",
        "sample_fixed_xml": "<DE Id=\"01800123450001001000000120261229123456789018\">",
    },
    {
        "standard_slug": "sifen-py", "code": "PY-SIFEN-02", "rule_version": "1.5", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./gEmis/dDVId", "bt_reference": "BT-31",
        "summary": "Dígito Verificador (DV) del RUC del emisor o receptor inválido en algoritmo Módulo 11 de la DNIT / SET.",
        "fix_hint": "Calcule el DV correcto mediante el algoritmo Módulo 11 con base 11 oficial de la administración tributaria.",
        "sample_bad_xml": "<dDVId>0</dDVId>",
        "sample_fixed_xml": "<dDVId>7</dDVId>",
    },

    # ── Guatemala: SAT FEL (Factura Electrónica en Línea) ───────────────
    {
        "standard_slug": "fel-guatemala", "code": "GT-FEL-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./dte:NumeroAutorizacion", "bt_reference": "BT-1",
        "summary": "Número de Autorización de 36 caracteres UUID no registrado o no emitido por el Certificador de DTE autorizado.",
        "fix_hint": "Certifique el DTE a través de un Certificador Autorizado (Digifact, Infile, etc.) para estampar el UUID de autorización oficial.",
        "sample_bad_xml": "<dte:NumeroAutorizacion>UUID-PENDING</dte:NumeroAutorizacion>",
        "sample_fixed_xml": "<dte:NumeroAutorizacion>C25A8492-9D01-4D93-8610-A9C38F218842</dte:NumeroAutorizacion>",
    },
    {
        "standard_slug": "fel-guatemala", "code": "GT-FEL-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./dte:TotalImpuestos/dte:TotalImpuesto/@MontoImpuesto", "bt_reference": "BT-110",
        "summary": "El MontoImpuesto del IVA no coincide con la tarifa del 12.00% sobre el precio de venta antes de impuestos.",
        "fix_hint": "Recalcule MontoImpuesto = round(MontoGravable * 0.12, 2) según las leyes tributarias de Guatemala.",
        "sample_bad_xml": "<dte:TotalImpuesto NombreCorto=\"IVA\" MontoImpuesto=\"10.00\"/>",
        "sample_fixed_xml": "<dte:TotalImpuesto NombreCorto=\"IVA\" MontoImpuesto=\"12.00\"/>",
    },

    # ── High-Frequency Daily Rules: Germany (ZUGFeRD 2.2) ──────────────
    {
        "standard_slug": "zugferd", "code": "ZF-HYBRID", "rule_version": "2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./rsm:CrossIndustryInvoice", "bt_reference": "BT-1",
        "summary": "ZUGFeRD hybrid conformance failure: embedded XML attachment filename in PDF/A-3 must be strictly 'zugferd-invoice.xml' or 'factur-x.xml'.",
        "fix_hint": "Embed the canonical XML with AFRelationship='Alternative' and exact statutory filename 'zugferd-invoice.xml'.",
        "sample_bad_xml": "<filename>invoice_zugferd.xml</filename>",
        "sample_fixed_xml": "<filename>zugferd-invoice.xml</filename>",
    },
    {
        "standard_slug": "zugferd", "code": "ZF-PROFILE", "rule_version": "2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./rsm:ExchangedDocumentContext/ram:GuidelineSpecifiedDocumentContextParameter/ram:ID", "bt_reference": "BT-24",
        "summary": "ZUGFeRD profile URN in XML does not match ConformanceLevel specified in PDF XMP metadata.",
        "fix_hint": "Synchronize XMP metadata (MINIMUM, BASIC, COMFORT, EXTENDED, EN 16931) with the XML Guideline Parameter ID.",
        "sample_bad_xml": "<ram:ID>urn:zugferd.de:2p0:basic</ram:ID>",
        "sample_fixed_xml": "<ram:ID>urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0</ram:ID>",
    },

    # ── High-Frequency Daily Rules: Spain (TicketBAI / Batuz) ───────────
    {
        "standard_slug": "facturae", "code": "TBAI-CRC", "rule_version": "1.2", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TicketBAI/Cabecera/IDVersionTBAI", "bt_reference": "BT-1",
        "summary": "TicketBAI QR code concatenation CRC-8 checksum verification error.",
        "fix_hint": "Recalculate the 3-digit CRC-8 checksum of the concatenated TicketBAI identifier string.",
        "sample_bad_xml": "<CRC8>000</CRC8>",
        "sample_fixed_xml": "<CRC8>087</CRC8>",
    },
    {
        "standard_slug": "facturae", "code": "TBAI-SIG", "rule_version": "1.2", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./TicketBAI/ds:Signature", "bt_reference": "BT-17",
        "summary": "Firma electrónica TicketBAI no válida o software garante no registrado ante las Diputaciones Forales.",
        "fix_hint": "Firme la factura utilizando un certificado de dispositivo o entidad homologado en el registro de software TicketBAI.",
        "sample_bad_xml": "<ds:DigestValue>invalid_tbai_signature</ds:DigestValue>",
        "sample_fixed_xml": "<ds:DigestValue>compliant_tbai_sha256</ds:DigestValue>",
    },
]


def seed_batch7() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 7 international standards (US, KR, VN, TH, PY, GT)...")
        for std in BATCH7_STANDARDS:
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
        print("Upserting Batch 7 statutory & high-frequency error codes...")
        seeded_codes = 0
        for rule in BATCH7_RULES:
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
        print(f"-> {seeded_codes} Batch 7 error codes upserted.")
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
    seed_batch7()


