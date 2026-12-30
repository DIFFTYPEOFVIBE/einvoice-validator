#!/usr/bin/env python3
"""Batch 3: Seed top 6 upcoming & real-time clearance mandates (BE, CO, TR, GR, NO, IL)."""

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

BATCH3_STANDARDS = [
    {"slug": "peppol-be", "display_name": "Peppol BE / Mercurius", "country_code": "BE", "syntax_family": "UBL"},
    {"slug": "dian-co", "display_name": "Colombia DIAN (Factura Electrónica)", "country_code": "CO", "syntax_family": "BOTH"},
    {"slug": "gib-efatura", "display_name": "Turkey GİB e-Fatura / e-Arşiv", "country_code": "TR", "syntax_family": "BOTH"},
    {"slug": "mydata-gr", "display_name": "Greece myDATA (AADE)", "country_code": "GR", "syntax_family": "BOTH"},
    {"slug": "ehf-no", "display_name": "Norway EHF Faktura 3.0", "country_code": "NO", "syntax_family": "UBL"},
    {"slug": "ita-il", "display_name": "Israel ITA Allocation Numbers", "country_code": "IL", "syntax_family": "BOTH"},
]

BATCH3_RULES = [
    # ── Belgium: Peppol BE / Mercurius ─────────────────────────────────
    {
        "standard_slug": "peppol-be", "code": "BE-R-001", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Belgian Enterprise Number (KBO/BCE) must have 10 digits starting with 0 or 1 with valid Modulo-97 checksum.",
        "fix_hint": "Supply the statutory 10-digit Belgian enterprise number with 'BE' prefix (e.g. BE0123456749).",
        "sample_bad_xml": "<cbc:CompanyID>BE12345678</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>BE0123456749</cbc:CompanyID>",
    },
    {
        "standard_slug": "peppol-be", "code": "BE-R-002", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cbc:EndpointID[@schemeID='0208']", "bt_reference": "BT-34",
        "summary": "Belgian Peppol Endpoint ID must use statutory scheme identifier 0208 (CBE/KBO).",
        "fix_hint": "Set schemeID to '0208' alongside the 10-digit CBE number without country prefix.",
        "sample_bad_xml": "<cbc:EndpointID>0123456749</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"0208\">0123456749</cbc:EndpointID>",
    },
    {
        "standard_slug": "peppol-be", "code": "BE-R-005", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cbc:BuyerReference", "bt_reference": "BT-10",
        "summary": "Mercurius public procurement routing reference or order reference mandatory for Belgian public authorities.",
        "fix_hint": "Supply the specific administrative service code or engagement reference provided by the Belgian contracting authority.",
        "sample_bad_xml": "<cbc:BuyerReference/>",
        "sample_fixed_xml": "<cbc:BuyerReference>MERCURIUS-SVC-2026</cbc:BuyerReference>",
    },

    # ── Colombia: DIAN (Resolución 000165) ──────────────────────────────
    {
        "standard_slug": "dian-co", "code": "DIAN-FAD09", "rule_version": "2.1", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cbc:UUID[@schemeName='CUFE-SHA384']", "bt_reference": "BT-1",
        "summary": "Código Único de Factura Electrónica (CUFE) no coincide con el hash SHA-384 reglamentario calculado por la DIAN.",
        "fix_hint": "Recalcule el CUFE concatenando NumFac + FecFac + HorFac + ValFac + CodImp1 + ValImp1 + NitOfe + NumAdq + ClaveTecnica.",
        "sample_bad_xml": "<cbc:UUID schemeName=\"CUFE-SHA384\">invalid_cufe_hash</cbc:UUID>",
        "sample_fixed_xml": "<cbc:UUID schemeName=\"CUFE-SHA384\">c0a80101b4f6e3a9c7d8e9f0a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6</cbc:UUID>",
    },
    {
        "standard_slug": "dian-co", "code": "DIAN-FAD12", "rule_version": "2.1", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID/@schemeID", "bt_reference": "BT-31",
        "summary": "El Dígito de Verificación (DV) del NIT del obligado a facturar o del adquiriente no supera el algoritmo Módulo 11 de la DIAN.",
        "fix_hint": "Calcule el DV reglamentario mediante el algoritmo de ponderación oficial de la DIAN (factores 71, 67, 59, 53...).",
        "sample_bad_xml": "<cbc:CompanyID schemeID=\"9\">900123456</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID schemeID=\"1\">900123456</cbc:CompanyID>",
    },
    {
        "standard_slug": "dian-co", "code": "DIAN-FAD25", "rule_version": "2.1", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cbc:CustomizationID", "bt_reference": "BT-24",
        "summary": "El tipo de operación CustomizationID no corresponde al catálogo oficial de operaciones de la DIAN (ej. 10 para Estándar).",
        "fix_hint": "Asigne un código de operación válido según la Resolución DIAN (ej. '10' Estándar, '11' Mandatos, '12' Transporte).",
        "sample_bad_xml": "<cbc:CustomizationID>0</cbc:CustomizationID>",
        "sample_fixed_xml": "<cbc:CustomizationID>10</cbc:CustomizationID>",
    },
    # ── Turkey: GİB e-Fatura / e-Arşiv ──────────────────────────────────
    {
        "standard_slug": "gib-efatura", "code": "GIB-1200", "rule_version": "1.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Invoice/cbc:ProfileID", "bt_reference": "BT-23",
        "summary": "Schematron validation error: ProfileID must be either TEMELFATURA, TICARIFATURA, KAMU, or IHRACAT under UBL-TR.",
        "fix_hint": "Supply a statutory scenario identifier according to GİB guidelines (e.g. TEMELFATURA for standard clearance).",
        "sample_bad_xml": "<cbc:ProfileID>STANDARD</cbc:ProfileID>",
        "sample_fixed_xml": "<cbc:ProfileID>TEMELFATURA</cbc:ProfileID>",
    },
    {
        "standard_slug": "gib-efatura", "code": "GIB-1215", "rule_version": "1.2", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./ext:UBLExtensions/ext:UBLExtension/ext:ExtensionContent/ds:Signature", "bt_reference": "BT-17",
        "summary": "Mali Mühür or qualified electronic signature (X.509 XMLDSig) verification failed against KamuSM root certificate.",
        "fix_hint": "Re-sign the canonical XML using an active Mali Mühür corporate certificate or qualified e-signature registered with GİB.",
        "sample_bad_xml": "<ds:DigestValue>invalid_signature_hash</ds:DigestValue>",
        "sample_fixed_xml": "<ds:DigestValue>g8Fk3...compliant_digest</ds:DigestValue>",
    },
    {
        "standard_slug": "gib-efatura", "code": "GIB-1100", "rule_version": "1.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyIdentification/cbc:ID[@schemeID='VKN']", "bt_reference": "BT-31",
        "summary": "Vergi Kimlik Numarası (VKN) must be exactly 10 digits and satisfy the statutory GİB Modulo-10 checksum.",
        "fix_hint": "Provide a valid 10-digit VKN verified on the GİB Interactive Tax Office registry.",
        "sample_bad_xml": "<cbc:ID schemeID=\"VKN\">123456789</cbc:ID>",
        "sample_fixed_xml": "<cbc:ID schemeID=\"VKN\">1234567890</cbc:ID>",
    },

    # ── Greece: IAPR myDATA (AADE) ──────────────────────────────────────
    {
        "standard_slug": "mydata-gr", "code": "AADE-201", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./issuer/vatNumber", "bt_reference": "BT-31",
        "summary": "Greek VAT identification number (AFM / ΑΦΜ) failed statutory 9-digit Modulo-11 verification algorithm.",
        "fix_hint": "Supply a valid 9-digit AFM registered in the TAXISnet database with compliant check digit.",
        "sample_bad_xml": "<vatNumber>094123450</vatNumber>",
        "sample_fixed_xml": "<vatNumber>094123459</vatNumber>",
    },
    {
        "standard_slug": "mydata-gr", "code": "AADE-305", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./invoiceDetails/incomeClassification/classificationType", "bt_reference": "BT-158",
        "summary": "Mandatory myDATA revenue classificationType missing on invoice line (e.g. E3_561_001 for service sales).",
        "fix_hint": "Provide statutory Greek AADE income classification code for income line category mapping.",
        "sample_bad_xml": "<incomeClassification/>",
        "sample_fixed_xml": "<incomeClassification><classificationType>E3_561_001</classificationType><classificationCategory>category1_1</classificationCategory><amount>100.00</amount></incomeClassification>",
    },
    {
        "standard_slug": "mydata-gr", "code": "AADE-410", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./invoiceDetails/vatAmount", "bt_reference": "BT-117",
        "summary": "VAT amount does not match statutory Greek rates (Standard 24%, Reduced 13%, Super-reduced 6%, or Island rates).",
        "fix_hint": "Recalculate VAT amount = netValue * vatCategoryRate.",
        "sample_bad_xml": "<vatAmount>20.00</vatAmount>",
        "sample_fixed_xml": "<vatAmount>24.00</vatAmount>",
    },
    # ── Norway: EHF Faktura 3.0 (DFØ / ELMA) ───────────────────────────
    {
        "standard_slug": "ehf-no", "code": "EHF-R-001", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID", "bt_reference": "BT-30",
        "summary": "Norwegian Organization Number (Organisasjonsnummer) failed statutory 9-digit Modulo-11 check digit verification.",
        "fix_hint": "Provide a valid 9-digit Norwegian organization number registered in the Brønnøysund Register Centre (Enhetsregisteret).",
        "sample_bad_xml": "<cbc:CompanyID>123456780</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>987654321</cbc:CompanyID>",
    },
    {
        "standard_slug": "ehf-no", "code": "EHF-R-002", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cbc:EndpointID[@schemeID='0192']", "bt_reference": "BT-49",
        "summary": "Norwegian Peppol Endpoint ID must use scheme 0192 and resolve to an active receiver in the ELMA SMP directory.",
        "fix_hint": "Specify schemeID='0192' with the buyer's 9-digit organization number registered in ELMA.",
        "sample_bad_xml": "<cbc:EndpointID>987654321</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"0192\">987654321</cbc:EndpointID>",
    },
    {
        "standard_slug": "ehf-no", "code": "EHF-R-005", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:PaymentMeans/cbc:PaymentID", "bt_reference": "BT-83",
        "summary": "Norwegian KID payment reference (Kundeidentifikasjon) invalid or not conforming to Modulo-10 or Modulo-11.",
        "fix_hint": "Provide a valid KID string compliant with standard Norwegian OCR banking clearing rules.",
        "sample_bad_xml": "<cbc:PaymentID>0000</cbc:PaymentID>",
        "sample_fixed_xml": "<cbc:PaymentID>123456789012345</cbc:PaymentID>",
    },

    # ── Israel: ITA Allocation Numbers (רשות המסים) ────────────────────
    {
        "standard_slug": "ita-il", "code": "ITA-001", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./cbc:ID[@schemeID='ALLOCATION_NUMBER']", "bt_reference": "BT-1",
        "summary": "ITA Allocation Number (מספר הקצאה) missing or rejected by the Israel Tax Authority real-time clearance API.",
        "fix_hint": "Transmit pre-clearance request to ITA API to obtain the mandatory 9-digit Allocation Number for B2B invoices.",
        "sample_bad_xml": "<cbc:ID>INV-2026-001</cbc:ID>",
        "sample_fixed_xml": "<cbc:ID>INV-2026-001</cbc:ID><cbc:UUID schemeID=\"ALLOCATION_NUMBER\">123456789</cbc:UUID>",
    },
    {
        "standard_slug": "ita-il", "code": "ITA-002", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Israeli Company Registration / Authorized Dealer (HP / ע.מ.) 9-digit checksum verification failed.",
        "fix_hint": "Provide statutory 9-digit Israeli corporate HP or dealer ID with compliant Modulo-10 Luhn check digit.",
        "sample_bad_xml": "<cbc:CompanyID>510000000</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>514865123</cbc:CompanyID>",
    },
    {
        "standard_slug": "ita-il", "code": "ITA-005", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:Percent", "bt_reference": "BT-119",
        "summary": "Israeli standard statutory VAT rate must equal 17.00% under standard tax category.",
        "fix_hint": "Ensure standard taxable supplies apply the current statutory Israeli VAT rate of 17.00%.",
        "sample_bad_xml": "<cbc:Percent>18.00</cbc:Percent>",
        "sample_fixed_xml": "<cbc:Percent>17.00</cbc:Percent>",
    },
]


def seed_batch3() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 3 international standards (BE, CO, TR, GR, NO, IL)...")
        for std in BATCH3_STANDARDS:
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
        print("Upserting Batch 3 statutory error codes...")
        seeded_codes = 0
        for rule in BATCH3_RULES:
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
        print(f"-> {seeded_codes} Batch 3 error codes upserted.")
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
    seed_batch3()


