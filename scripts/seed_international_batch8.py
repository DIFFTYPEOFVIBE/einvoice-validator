#!/usr/bin/env python3
"""Batch 8: Seed 6 global expansion mandates (CR, UY, PA, CZ, SK, LU) + deepen ERP billing rejections (SAP, NetSuite, D365, Odoo)."""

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

BATCH8_STANDARDS = [
    {"slug": "hacienda-cr", "display_name": "Costa Rica Hacienda Factura Electrónica", "country_code": "CR", "syntax_family": "BOTH"},
    {"slug": "cfe-uy", "display_name": "Uruguay DGI CFE", "country_code": "UY", "syntax_family": "BOTH"},
    {"slug": "sfep-pa", "display_name": "Panama DGI SFEP (Factura Electrónica)", "country_code": "PA", "syntax_family": "BOTH"},
    {"slug": "isdoc-cz", "display_name": "Czech Republic ISDOC", "country_code": "CZ", "syntax_family": "BOTH"},
    {"slug": "isdoc-sk", "display_name": "Slovakia ISDOC SK / e-Faktúra", "country_code": "SK", "syntax_family": "BOTH"},
    {"slug": "peppol-lu", "display_name": "Luxembourg Peppol LU (B2G)", "country_code": "LU", "syntax_family": "UBL"},
]

BATCH8_RULES = [
    # ── Costa Rica: Ministerio de Hacienda (v4.3) ──────────────────────
    {
        "standard_slug": "hacienda-cr", "code": "CR-HAC-01", "rule_version": "4.3", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Clave", "bt_reference": "BT-1",
        "summary": "Clave numérica de 50 dígitos inválida o no coincide con los campos País + Día + Mes + Año + Cédula + Consecutivo + Situación + CódigoSeguridad.",
        "fix_hint": "Recalcule la Clave de 50 dígitos según la estructura oficial de la Resolución DGT-R-48-2016 de Hacienda.",
        "sample_bad_xml": "<Clave>50629122026003101123456001000010100000000110000000</Clave>",
        "sample_fixed_xml": "<Clave>50629122026003101123456001000010100000000112345678</Clave>",
    },
    {
        "standard_slug": "hacienda-cr", "code": "CR-HAC-02", "rule_version": "4.3", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Emisor/Identificacion/Numero", "bt_reference": "BT-31",
        "summary": "Número de cédula física o jurídica del emisor/receptor debe contener exactamente 10 dígitos (física) o 10-12 dígitos (jurídica).",
        "fix_hint": "Complete con ceros a la izquierda según el tipo de identificación (01: Física 9-10 dígitos, 02: Jurídica 10 dígitos).",
        "sample_bad_xml": "<Numero>310112345</Numero>",
        "sample_fixed_xml": "<Numero>3101123456</Numero>",
    },
    {
        "standard_slug": "hacienda-cr", "code": "CR-HAC-05", "rule_version": "4.3", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ResumenFactura/TotalImpuesto", "bt_reference": "BT-110",
        "summary": "Total del Impuesto sobre el Valor Agregado (IVA) no coincide con la tarifa general vigente del 13.00%.",
        "fix_hint": "Recalcule TotalImpuesto = round(TotalVentaNeta * 0.13, 5) en conformidad con la Ley de Fortalecimiento de las Finanzas Públicas.",
        "sample_bad_xml": "<TotalImpuesto>12.00000</TotalImpuesto>",
        "sample_fixed_xml": "<TotalImpuesto>13.00000</TotalImpuesto>",
    },

    # ── Uruguay: DGI CFE (Comprobante Fiscal Electrónico) ───────────────
    {
        "standard_slug": "cfe-uy", "code": "UY-CFE-01", "rule_version": "1.39", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./CFE/ds:Signature", "bt_reference": "BT-17",
        "summary": "Sello electrónico digital inválido o certificado X.509 revocado en la lista de confianza de la DGI.",
        "fix_hint": "Firme el sobre CFE con un certificado digital emitido por un prestador de servicios de certificación acreditado (Abitab, Correo Uruguayo).",
        "sample_bad_xml": "<ds:DigestValue>invalid_cfe_digest</ds:DigestValue>",
        "sample_fixed_xml": "<ds:DigestValue>compliant_cfe_sha256_digest</ds:DigestValue>",
    },
    {
        "standard_slug": "cfe-uy", "code": "UY-CFE-02", "rule_version": "1.39", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./CFE/e-Fact/Encabezado/Emisor/RUCEmisor", "bt_reference": "BT-31",
        "summary": "Número de RUC del emisor o receptor inválido en algoritmo Módulo 11 de la Dirección General Impositiva (DGI).",
        "fix_hint": "Proporcione un RUC uruguayo de 12 dígitos con dígito verificador válido registrado en el RUT de la DGI.",
        "sample_bad_xml": "<RUCEmisor>219999990010</RUCEmisor>",
        "sample_fixed_xml": "<RUCEmisor>219999990019</RUCEmisor>",
    },
    {
        "standard_slug": "cfe-uy", "code": "UY-CFE-05", "rule_version": "1.39", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./CFE/e-Fact/Encabezado/IdDoc/Nro", "bt_reference": "BT-1",
        "summary": "Número de comprobante fuera del rango numérico autorizado en la Constancia de Autorización de Emisión (CAE) vigente.",
        "fix_hint": "Asigne un número correlativo dentro del rango desde/hasta y con fecha anterior al vencimiento de la CAE.",
        "sample_bad_xml": "<Nro>500000</Nro>",
        "sample_fixed_xml": "<Nro>1042</Nro>",
    },
    # ── Panama: DGI SFEP (Factura Electrónica) ─────────────────────────
    {
        "standard_slug": "sfep-pa", "code": "PA-SFEP-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./dGen/iDoc/dCUFE", "bt_reference": "BT-1",
        "summary": "Código Único de Factura Electrónica (CUFE) de Panamá no coincide con el resumen criptográfico SHA-256 oficial.",
        "fix_hint": "Recalcule el CUFE concatenando dNumDoc + dFecEm + dValTot + dCodSeg + dRucEmisor + dRucRecep.",
        "sample_bad_xml": "<dCUFE>invalid_panama_cufe</dCUFE>",
        "sample_fixed_xml": "<dCUFE>FE0120000000001000000000120261229000000010042</dCUFE>",
    },
    {
        "standard_slug": "sfep-pa", "code": "PA-SFEP-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./dGen/gEmis/gRucEmi/dDV", "bt_reference": "BT-31",
        "summary": "Dígito Verificador (DV) del RUC del contribuyente no coincide con el cálculo del algoritmo oficial de la DGI Panamá.",
        "fix_hint": "Calcule el DV reglamentario según el algoritmo oficial de la DGI para personas jurídicas (RUC con tomo, rollo, asiento).",
        "sample_bad_xml": "<dDV>00</dDV>",
        "sample_fixed_xml": "<dDV>54</dDV>",
    },
    {
        "standard_slug": "sfep-pa", "code": "PA-SFEP-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./dGen/gTot/dTotITBMS", "bt_reference": "BT-110",
        "summary": "El cálculo del Impuesto de Transferencia de Bienes Corporales Muebles y Prestación de Servicios (ITBMS) no coincide con la tasa del 7.00%.",
        "fix_hint": "Recalcule dTotITBMS = round(dTotGravado * 0.07, 2) según las disposiciones de la DGI.",
        "sample_bad_xml": "<dTotITBMS>5.00</dTotITBMS>",
        "sample_fixed_xml": "<dTotITBMS>7.00</dTotITBMS>",
    },

    # ── Czech Republic: ISDOC ──────────────────────────────────────────
    {
        "standard_slug": "isdoc-cz", "code": "CZ-ISDOC-01", "rule_version": "6.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./AccountingSupplierParty/Party/PartyTaxScheme/CompanyID", "bt_reference": "BT-30",
        "summary": "Czech 8-digit Company Identification Number (IČO) failed statutory Modulo-11 check digit verification.",
        "fix_hint": "Supply the registered 8-digit IČO verified in the ARES register of the Ministry of Finance.",
        "sample_bad_xml": "<CompanyID>12345670</CompanyID>",
        "sample_fixed_xml": "<CompanyID>12345679</CompanyID>",
    },
    {
        "standard_slug": "isdoc-cz", "code": "CZ-ISDOC-02", "rule_version": "6.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./Signature", "bt_reference": "BT-17",
        "summary": "X.509 XMLDSig digital signature verification failed against accredited Czech certification authority (I.CA, PostSignum).",
        "fix_hint": "Re-sign the ISDOC document using an active qualified corporate certificate under eIDAS / Czech electronic signature law.",
        "sample_bad_xml": "<DigestValue>invalid_isdoc_signature</DigestValue>",
        "sample_fixed_xml": "<DigestValue>compliant_isdoc_sha256_digest</DigestValue>",
    },
    {
        "standard_slug": "isdoc-cz", "code": "CZ-ISDOC-05", "rule_version": "6.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxTotal/TaxSubTotal/TaxAmount", "bt_reference": "BT-117",
        "summary": "Czech Value Added Tax (DPH) amount does not match statutory rates (Standard 21.00% or reduced 12.00%).",
        "fix_hint": "Recalculate TaxAmount = round(TaxableAmount * 0.21, 2) in accordance with the Czech VAT Act.",
        "sample_bad_xml": "<TaxAmount>200.00</TaxAmount>",
        "sample_fixed_xml": "<TaxAmount>210.00</TaxAmount>",
    },
    # ── Slovakia: ISDOC SK / e-Faktúra ─────────────────────────────────
    {
        "standard_slug": "isdoc-sk", "code": "SK-ISDOC-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Slovak 10-digit Tax Identification Number (DIČ) must be 10 digits beginning with 10, 20, or 30.",
        "fix_hint": "Supply the 10-digit DIČ registered with Finančná správa SR.",
        "sample_bad_xml": "<cbc:CompanyID>123456789</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>2023456789</cbc:CompanyID>",
    },
    {
        "standard_slug": "isdoc-sk", "code": "SK-ISDOC-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "Slovak Value Added Tax (DPH) amount does not match standard 20.00% or reduced 10.00% rate.",
        "fix_hint": "Recalculate DPH TaxAmount = round(TaxableAmount * 0.20, 2) in accordance with the Slovak VAT Act.",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"EUR\">19.00</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"EUR\">20.00</cbc:TaxAmount>",
    },

    # ── Luxembourg: Peppol LU (B2G Clearance) ──────────────────────────
    {
        "standard_slug": "peppol-lu", "code": "LU-PEPPOL-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID", "bt_reference": "BT-30",
        "summary": "Luxembourg 11-digit national identification matricule must conform to the national register of legal entities (RCS).",
        "fix_hint": "Supply the statutory 11-digit matricule number (e.g. 19991234567) registered with the Luxembourg trade register.",
        "sample_bad_xml": "<cbc:CompanyID>1234567890</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>19991234567</cbc:CompanyID>",
    },
    {
        "standard_slug": "peppol-lu", "code": "LU-PEPPOL-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "Luxembourg Value Added Tax (TVA) rate calculation does not match standard 17.00% rate.",
        "fix_hint": "Recalculate TVA TaxAmount = round(TaxableAmount * 0.17, 2) according to the Luxembourg tax administration.",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"EUR\">16.00</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"EUR\">17.00</cbc:TaxAmount>",
    },

    # ── Enterprise ERP Rejection Rules: SAP & NetSuite ─────────────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-SAP-01", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:ID", "bt_reference": "BT-84",
        "summary": "SAP eDocument mapping error: Payment account identifier (BT-84) missing in outbound billing document generation.",
        "fix_hint": "Maintain the bank details in the company code master data (table T012K) to ensure IBAN is populated in the eDocument interface.",
        "sample_bad_xml": "<cac:PayeeFinancialAccount/>",
        "sample_fixed_xml": "<cac:PayeeFinancialAccount><cbc:ID>DE89370400440532013000</cbc:ID></cac:PayeeFinancialAccount>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-NS-02", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cbc:CustomizationID", "bt_reference": "BT-24",
        "summary": "NetSuite Electronic Invoicing SuiteApp schema constraint violation: CustomizationID does not match specification identifier.",
        "fix_hint": "Update the E-Document Template in NetSuite to output the statutory Peppol BIS 3.0 specification URN.",
        "sample_bad_xml": "<cbc:CustomizationID>urn:cen.eu:en16931:2017</cbc:CustomizationID>",
        "sample_fixed_xml": "<cbc:CustomizationID>urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0</cbc:CustomizationID>",
    },

    # ── Enterprise ERP Rejection Rules: Microsoft Dynamics 365 & Odoo ──
    {
        "standard_slug": "xrechnung", "code": "DE-D365-01", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cbc:BuyerReference", "bt_reference": "BT-10",
        "summary": "Microsoft Dynamics 365 Finance Electronic Invoicing rejection: Leitweg-ID mapping missing on customer master record.",
        "fix_hint": "Populate the 'Leitweg-ID' field under Customer Master > Invoice and delivery > E-invoice before generating XRechnung.",
        "sample_bad_xml": "<cbc:BuyerReference>CUST-9901</cbc:BuyerReference>",
        "sample_fixed_xml": "<cbc:BuyerReference>04011000-12345-67</cbc:BuyerReference>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-ODOO-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ram:ApplicableHeaderTradeAgreement/ram:BuyerTradeParty/ram:SpecifiedTaxRegistration/ram:ID", "bt_reference": "BT-48",
        "summary": "Odoo account_edi Factur-X export failure: partner VAT / SIRET number missing for Chorus Pro transmission.",
        "fix_hint": "Enter a valid TVA intracommunautaire or 14-digit SIRET on the customer contact form in Odoo.",
        "sample_bad_xml": "<ram:ID schemeID=\"VA\"/>",
        "sample_fixed_xml": "<ram:ID schemeID=\"VA\">FR12345678901</ram:ID>",
    },
]


def seed_batch8() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 8 international standards (CR, UY, PA, CZ, SK, LU)...")
        for std in BATCH8_STANDARDS:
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
        print("Upserting Batch 8 statutory & ERP error codes...")
        seeded_codes = 0
        for rule in BATCH8_RULES:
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
        print(f"-> {seeded_codes} Batch 8 error codes upserted.")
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
    seed_batch8()


