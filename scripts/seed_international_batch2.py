#!/usr/bin/env python3
"""Batch 2: Seed top 6 high-volume international CTC & e-invoicing mandates (IN, MX, BR, AE, JP, PT)."""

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

BATCH2_STANDARDS = [
    {"slug": "gst-india", "display_name": "India GST e-Invoice (IRP)", "country_code": "IN", "syntax_family": "BOTH"},
    {"slug": "cfdi-sat", "display_name": "Mexico CFDI 4.0 (SAT)", "country_code": "MX", "syntax_family": "BOTH"},
    {"slug": "nfe-sefaz", "display_name": "Brazil NF-e (SEFAZ)", "country_code": "BR", "syntax_family": "BOTH"},
    {"slug": "peppol-uae", "display_name": "UAE E-Invoicing (PINT)", "country_code": "AE", "syntax_family": "UBL"},
    {"slug": "peppol-jp", "display_name": "Japan JP PINT", "country_code": "JP", "syntax_family": "UBL"},
    {"slug": "cius-pt", "display_name": "Portugal CIUS-PT (AT)", "country_code": "PT", "syntax_family": "BOTH"},
]

BATCH2_RULES = [
    # ── India: GST e-Invoice (IRP / NIC) ────────────────────────────────
    {
        "standard_slug": "gst-india", "code": "IRP-2150", "rule_version": "1.03", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./DocDtls/No", "bt_reference": "BT-1",
        "summary": "Duplicate Invoice Reference Number (IRN). An invoice with this document number, financial year, and supplier GSTIN is already registered on the IRP.",
        "fix_hint": "Generate a unique document number or verify if this invoice was previously registered and retrieve existing AckNo.",
        "sample_bad_xml": "<DocDtls><Typ>INV</Typ><No>INV-2026-001</No><Dt>01/01/2026</Dt></DocDtls>",
        "sample_fixed_xml": "<DocDtls><Typ>INV</Typ><No>INV-2026-002</No><Dt>01/01/2026</Dt></DocDtls>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2281", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ItemList/Item/HsnCd", "bt_reference": "BT-158",
        "summary": "Invalid or inactive HSN Code. The Harmonized System of Nomenclature code is missing or not active in the Master HSN Directory.",
        "fix_hint": "Supply a valid 6-digit or 8-digit HSN code currently active in the NIC/GSTN master list.",
        "sample_bad_xml": "<HsnCd>9999</HsnCd>",
        "sample_fixed_xml": "<HsnCd>998311</HsnCd>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2265", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ValDtls/TotInvVal", "bt_reference": "BT-112",
        "summary": "Total invoice value mismatch. TotInvVal does not match sum of AssVal + CgstVal + SgstVal + IgstVal + CesVal + OthChrg - DiscAmt.",
        "fix_hint": "Recalculate TotInvVal using arithmetic sum of assessable value and all statutory tax values less discounts.",
        "sample_bad_xml": "<ValDtls><AssVal>1000.00</AssVal><CgstVal>90.00</CgstVal><SgstVal>90.00</SgstVal><TotInvVal>1200.00</TotInvVal></ValDtls>",
        "sample_fixed_xml": "<ValDtls><AssVal>1000.00</AssVal><CgstVal>90.00</CgstVal><SgstVal>90.00</SgstVal><TotInvVal>1180.00</TotInvVal></ValDtls>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2174", "rule_version": "1.03", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./BuyerDtls/Gstin", "bt_reference": "BT-48",
        "summary": "Recipient GSTIN is inactive, cancelled, or does not exist on the GST Common Portal.",
        "fix_hint": "Verify buyer GSTIN status on the GST portal or treat transaction as B2C with Gstin set to URP (Unregistered Person).",
        "sample_bad_xml": "<Gstin>27AAPFU0939F1ZV</Gstin>",
        "sample_fixed_xml": "<Gstin>27AAPFU0939F1ZW</Gstin>",
    },
    # ── Mexico: CFDI 4.0 (SAT) ──────────────────────────────────────────
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40102", "rule_version": "4.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./cfdi:Receptor/@Rfc", "bt_reference": "BT-48",
        "summary": "El RFC del receptor no se encuentra en la lista de RFC inscritos no cancelados en el SAT (l-RFC).",
        "fix_hint": "Verifique el RFC del receptor con su Constancia de Situación Fiscal oficial emitida por el SAT.",
        "sample_bad_xml": "<cfdi:Receptor Rfc=\"XAXX010101001\" Nombre=\"PUBLICO\"/>",
        "sample_fixed_xml": "<cfdi:Receptor Rfc=\"XAXX010101000\" Nombre=\"PUBLICO EN GENERAL\"/>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40145", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cfdi:Receptor/@RegimenFiscalReceptor", "bt_reference": "BT-49",
        "summary": "El régimen fiscal registrado del receptor no es compatible con la clave UsoCFDI seleccionada según el catálogo c_UsoCFDI.",
        "fix_hint": "Ajuste el UsoCFDI (ej. G03 Gastos en general) para que sea válido bajo el RegimenFiscalReceptor especificado.",
        "sample_bad_xml": "<cfdi:Receptor RegimenFiscalReceptor=\"605\" UsoCFDI=\"I01\"/>",
        "sample_fixed_xml": "<cfdi:Receptor RegimenFiscalReceptor=\"605\" UsoCFDI=\"D01\"/>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40147", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cfdi:Receptor/@DomicilioFiscalReceptor", "bt_reference": "BT-53",
        "summary": "El código postal DomicilioFiscalReceptor no coincide con el código postal registrado ante el SAT para este RFC.",
        "fix_hint": "Actualice DomicilioFiscalReceptor con el código postal exacto de 5 dígitos de la Constancia de Situación Fiscal.",
        "sample_bad_xml": "<cfdi:Receptor DomicilioFiscalReceptor=\"06000\"/>",
        "sample_fixed_xml": "<cfdi:Receptor DomicilioFiscalReceptor=\"06700\"/>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40199", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cfdi:Conceptos/cfdi:Concepto/@ObjetoImp", "bt_reference": "BT-151",
        "summary": "El atributo ObjetoImp es '02' (Sí objeto de impuesto) pero no se desglosan impuestos de Traslado ni Retención.",
        "fix_hint": "Agregue el nodo cfdi:Impuestos/cfdi:Traslados con la tasa correspondiente o cambie ObjetoImp a '01' (No objeto).",
        "sample_bad_xml": "<cfdi:Concepto ObjetoImp=\"02\" Importe=\"100.00\"/>",
        "sample_fixed_xml": "<cfdi:Concepto ObjetoImp=\"02\" Importe=\"100.00\"><cfdi:Impuestos><cfdi:Traslados><cfdi:Traslado Base=\"100.00\" Impuesto=\"002\" TipoFactor=\"Tasa\" TasaOCuota=\"0.160000\" Importe=\"16.00\"/></cfdi:Traslados></cfdi:Impuestos></cfdi:Concepto>",
    },
    # ── Brazil: NF-e Model 55 (SEFAZ) ───────────────────────────────────
    {
        "standard_slug": "nfe-sefaz", "code": "SEFAZ-225", "rule_version": "4.00", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./NFe/infNFe", "bt_reference": "BT-1",
        "summary": "Rejeição 225: Falha no Schema XML do lote de NFe (elemento mal formatado ou fora da ordem estrita do XSD).",
        "fix_hint": "Reordene as tags XML respeitando estritamente a sequência exigida pelo Manual de Orientação do Contribuinte (MOC).",
        "sample_bad_xml": "<infNFe><dest/><emit/></infNFe>",
        "sample_fixed_xml": "<infNFe><ide/><emit/><dest/></infNFe>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "SEFAZ-539", "rule_version": "4.00", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./NFe/infNFe/@Id", "bt_reference": "BT-1",
        "summary": "Rejeição 539: Duplicidade de NF-e com diferença na Chave de Acesso (mesmo CNPJ, modelo, série e número).",
        "fix_hint": "Recalcule o dígito verificador ou incremente o número sequencial nNF caso seja uma nova emissão.",
        "sample_bad_xml": "<infNFe Id=\"NFe35240100000000000191550010000000011000000010\">",
        "sample_fixed_xml": "<infNFe Id=\"NFe35240100000000000191550010000000021000000025\">",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "SEFAZ-778", "rule_version": "4.00", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./NFe/infNFe/det/prod/NCM", "bt_reference": "BT-158",
        "summary": "Rejeição 778: Informado NCM inexistente na tabela oficial de NCM publicada pelo Siscomex / Receita Federal.",
        "fix_hint": "Utilize um código NCM de 8 dígitos válido e ativo na Tabela de NCM da Receita Federal.",
        "sample_bad_xml": "<NCM>00000000</NCM>",
        "sample_fixed_xml": "<NCM>84713012</NCM>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "SEFAZ-600", "rule_version": "4.00", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./NFe/infNFe/det/imposto/ICMS/ICMSSN102/CSOSN", "bt_reference": "BT-151",
        "summary": "Rejeição 600: CSOSN incompatível na operação com Não Contribuinte do ICMS.",
        "fix_hint": "Para operações com Não Contribuinte ou consumidor final no Simples Nacional, utilize CSOSN 102, 103 ou 500 conforme a tributação.",
        "sample_bad_xml": "<CSOSN>201</CSOSN>",
        "sample_fixed_xml": "<CSOSN>102</CSOSN>",
    },

    # ── UAE: E-Invoicing (PINT) ─────────────────────────────────────────
    {
        "standard_slug": "peppol-uae", "code": "UAE-PINT-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Federal Tax Authority (FTA) Tax Registration Number (TRN) must be exactly 15 digits.",
        "fix_hint": "Supply the statutory 15-digit UAE TRN issued by the Federal Tax Authority.",
        "sample_bad_xml": "<cbc:CompanyID>100200300</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>100259874100003</cbc:CompanyID>",
    },
    {
        "standard_slug": "peppol-uae", "code": "UAE-PINT-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:Percent", "bt_reference": "BT-119",
        "summary": "Standard UAE VAT rate must equal 5.00% under standard tax category 'S'.",
        "fix_hint": "Set Percent to 5.00 for standard rated domestic taxable supplies in the UAE.",
        "sample_bad_xml": "<cbc:Percent>10.00</cbc:Percent>",
        "sample_fixed_xml": "<cbc:Percent>5.00</cbc:Percent>",
    },
    # ── Japan: JP PINT (Digital Agency / EIPA) ──────────────────────────
    {
        "standard_slug": "peppol-jp", "code": "JP-PINT-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Qualified Invoice Issuer Registration Number (インボイス登録番号) must consist of prefix 'T' followed by 13 digits.",
        "fix_hint": "Supply the statutory 14-character Japanese Qualified Invoice registration number starting with 'T'.",
        "sample_bad_xml": "<cbc:CompanyID>1234567890123</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>T1234567890123</cbc:CompanyID>",
    },
    {
        "standard_slug": "peppol-jp", "code": "JP-PINT-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "Japanese Consumption Tax (JCT) rounding error. JCT fraction rounding must occur once per tax rate category per invoice.",
        "fix_hint": "Round JCT tax amounts at the subtotal level according to the agreed business practice (round half up / truncate).",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"JPY\">1000.50</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"JPY\">1000</cbc:TaxAmount>",
    },

    # ── Portugal: CIUS-PT (Autoridade Tributária) ───────────────────────
    {
        "standard_slug": "cius-pt", "code": "PT-R-01", "rule_version": "2.1", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./cbc:ID", "bt_reference": "BT-1",
        "summary": "ATCUD code missing or invalid. Every invoice issued under Portuguese tax law must include a validated ATCUD code.",
        "fix_hint": "Include the official AT Validation Code and document sequential number in format 'ATCUD:VALIDATIONCODE-SEQUENTIAL'.",
        "sample_bad_xml": "<cbc:ID>FT 2026/001</cbc:ID>",
        "sample_fixed_xml": "<cbc:ID>FT 2026/001</cbc:ID><!-- ATCUD:CS89201-001 -->",
    },
    {
        "standard_slug": "cius-pt", "code": "PT-R-02", "rule_version": "2.1", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Portuguese Tax Identification Number (NIF) failed statutory Modulo 11 check digit verification.",
        "fix_hint": "Provide a valid 9-digit Portuguese NIF with compliant Modulo 11 control digit registered with AT.",
        "sample_bad_xml": "<cbc:CompanyID>PT123456780</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>PT509442013</cbc:CompanyID>",
    },
    {
        "standard_slug": "cius-pt", "code": "PT-R-05", "rule_version": "2.1", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:TaxExemptionReasonCode", "bt_reference": "BT-121",
        "summary": "Tax exemption reason code mandatory for VAT exemption categories (E, AE, M).",
        "fix_hint": "Specify statutory AT reason code (e.g. M01 to M99) in TaxExemptionReasonCode when VAT rate is 0%.",
        "sample_bad_xml": "<cac:TaxCategory><cbc:ID>E</cbc:ID><cbc:Percent>0</cbc:Percent></cac:TaxCategory>",
        "sample_fixed_xml": "<cac:TaxCategory><cbc:ID>E</cbc:ID><cbc:Percent>0</cbc:Percent><cbc:TaxExemptionReasonCode>M01</cbc:TaxExemptionReasonCode></cac:TaxCategory>",
    },
]


def seed_batch2() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 2 international standards (IN, MX, BR, AE, JP, PT)...")
        for std in BATCH2_STANDARDS:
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
        print("Upserting Batch 2 statutory error codes...")
        seeded_codes = 0
        for rule in BATCH2_RULES:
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
        print(f"-> {seeded_codes} Batch 2 error codes upserted.")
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
    seed_batch2()


