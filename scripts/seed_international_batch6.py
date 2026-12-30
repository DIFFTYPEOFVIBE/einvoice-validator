#!/usr/bin/env python3
"""Batch 6: Seed 6 international expansion mandates (GB, HU, TW, EC, ZA, RS) + deepen France & Poland."""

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

BATCH6_STANDARDS = [
    {"slug": "peppol-uk", "display_name": "UK MTD / Peppol UK", "country_code": "GB", "syntax_family": "UBL"},
    {"slug": "nav-szamla", "display_name": "Hungary NAV Online Számla", "country_code": "HU", "syntax_family": "BOTH"},
    {"slug": "mof-gui", "display_name": "Taiwan MOF e-GUI (Uniform Invoice)", "country_code": "TW", "syntax_family": "BOTH"},
    {"slug": "sri-ec", "display_name": "Ecuador SRI Facturación Electrónica", "country_code": "EC", "syntax_family": "BOTH"},
    {"slug": "sars-vat", "display_name": "South Africa SARS VAT", "country_code": "ZA", "syntax_family": "UBL"},
    {"slug": "sef-rs", "display_name": "Serbia SEF (Sistem E-Faktura)", "country_code": "RS", "syntax_family": "UBL"},
]

BATCH6_RULES = [
    # ── United Kingdom: HMRC MTD / Peppol UK ───────────────────────────
    {
        "standard_slug": "peppol-uk", "code": "UK-R-001", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "UK VAT Registration Number (VRN) must be exactly 9 digits and satisfy statutory Modulo-97 verification.",
        "fix_hint": "Supply the 9-digit UK VAT registration number with optional 'GB' prefix (e.g. GB123456782).",
        "sample_bad_xml": "<cbc:CompanyID>12345678</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>GB123456782</cbc:CompanyID>",
    },
    {
        "standard_slug": "peppol-uk", "code": "UK-R-002", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cbc:EndpointID[@schemeID='9932']", "bt_reference": "BT-49",
        "summary": "UK Peppol Endpoint ID must use statutory scheme identifier 9932 (GB:VAT).",
        "fix_hint": "Set schemeID='9932' with the buyer's 9-digit UK VAT number for domestic Peppol routing.",
        "sample_bad_xml": "<cbc:EndpointID>GB123456782</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"9932\">GB123456782</cbc:EndpointID>",
    },
    {
        "standard_slug": "peppol-uk", "code": "UK-R-005", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "UK standard Value Added Tax (VAT) rate amount does not match statutory 20.00% rate.",
        "fix_hint": "Recalculate UK VAT TaxAmount = round(TaxableAmount * 0.20, 2) according to HMRC invoicing guidelines.",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"GBP\">18.00</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"GBP\">20.00</cbc:TaxAmount>",
    },

    # ── Hungary: NAV Online Számla (v3.0) ──────────────────────────────
    {
        "standard_slug": "nav-szamla", "code": "NAV-HU-01", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./invoiceHead/supplierInfo/taxNumber/taxpayerId", "bt_reference": "BT-31",
        "summary": "Hungarian Tax Number (Adószám) must consist of 8-digit core taxpayer ID followed by 1-digit VAT code and 2-digit county code.",
        "fix_hint": "Supply the 8-digit taxpayerId registered with the National Tax and Customs Administration (NAV).",
        "sample_bad_xml": "<taxpayerId>1234567</taxpayerId>",
        "sample_fixed_xml": "<taxpayerId>12345678</taxpayerId>",
    },
    {
        "standard_slug": "nav-szamla", "code": "NAV-HU-02", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./header/requestSignature", "bt_reference": "BT-17",
        "summary": "NAV Online Számla requestSignature SHA-3-512 cryptographic hash does not match computed XML digest.",
        "fix_hint": "Recompute SHA-3-512 digest concatenating requestId + timestamp + technicalUserPasswordHash.",
        "sample_bad_xml": "<requestSignature>invalid_nav_hash</requestSignature>",
        "sample_fixed_xml": "<requestSignature>e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855</requestSignature>",
    },
    {
        "standard_slug": "nav-szamla", "code": "NAV-HU-05", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./invoiceLines/line/lineAmountsNormal/lineTaxAmount", "bt_reference": "BT-117",
        "summary": "Hungarian Value Added Tax (ÁFA) rate does not match statutory standard 27.00% rate.",
        "fix_hint": "Recalculate lineTaxAmount = round(lineNetAmount * 0.27, 2) in accordance with Hungarian VAT Law.",
        "sample_bad_xml": "<lineTaxAmount>2500</lineTaxAmount>",
        "sample_fixed_xml": "<lineTaxAmount>2700</lineTaxAmount>",
    },
    # ── Taiwan: MOF e-GUI (Uniform Invoice) ────────────────────────────
    {
        "standard_slug": "mof-gui", "code": "TW-GUI-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Seller/Identifier", "bt_reference": "BT-31",
        "summary": "Taiwan Unified Business Number (UBN / 統編) failed statutory 8-digit Modulo-10 checksum algorithm.",
        "fix_hint": "Supply the registered 8-digit UBN verified against the Ministry of Economic Affairs Commerce Industrial Services.",
        "sample_bad_xml": "<Identifier>12345670</Identifier>",
        "sample_fixed_xml": "<Identifier>12345675</Identifier>",
    },
    {
        "standard_slug": "mof-gui", "code": "TW-GUI-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Main/InvoiceNumber", "bt_reference": "BT-1",
        "summary": "Government Uniform Invoice (GUI) number must consist of 2 uppercase English letters followed by 8 digits.",
        "fix_hint": "Format GUI invoice number using the 10-character bi-monthly assigned track code (e.g. AB12345678).",
        "sample_bad_xml": "<InvoiceNumber>12345678</InvoiceNumber>",
        "sample_fixed_xml": "<InvoiceNumber>AB12345678</InvoiceNumber>",
    },
    {
        "standard_slug": "mof-gui", "code": "TW-GUI-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Amount/TaxAmount", "bt_reference": "BT-110",
        "summary": "Taiwan Business Tax (VAT) rate does not match statutory 5.00% rate.",
        "fix_hint": "Recalculate TaxAmount = round(SalesAmount * 0.05, 0) according to Value-Added and Non-Value-Added Business Tax Act.",
        "sample_bad_xml": "<TaxAmount>60</TaxAmount>",
        "sample_fixed_xml": "<TaxAmount>50</TaxAmount>",
    },

    # ── Ecuador: SRI Facturación Electrónica ───────────────────────────
    {
        "standard_slug": "sri-ec", "code": "SRI-EC-01", "rule_version": "1.1", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./infoTributaria/claveAcceso", "bt_reference": "BT-1",
        "summary": "Clave de Acceso de 49 dígitos no supera la validación del dígito verificador Módulo 11 oficial del SRI.",
        "fix_hint": "Recalcule el dígito verificador (posición 49) aplicando el algoritmo Módulo 11 con factores ponderados del 2 al 7.",
        "sample_bad_xml": "<claveAcceso>2912202601179001234500110010010000000011234567810</claveAcceso>",
        "sample_fixed_xml": "<claveAcceso>2912202601179001234500110010010000000011234567819</claveAcceso>",
    },
    {
        "standard_slug": "sri-ec", "code": "SRI-EC-02", "rule_version": "1.1", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./infoTributaria/ruc", "bt_reference": "BT-31",
        "summary": "RUC del emisor o adquiriente inválido. Debe contener 13 dígitos y terminar en 001 para personas jurídicas y naturales.",
        "fix_hint": "Proporcione un RUC ecuatoriano de 13 dígitos válido registrado ante el Servicio de Rentas Internas.",
        "sample_bad_xml": "<ruc>1790012345</ruc>",
        "sample_fixed_xml": "<ruc>1790012345001</ruc>",
    },
    {
        "standard_slug": "sri-ec", "code": "SRI-EC-05", "rule_version": "1.1", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./infoFactura/totalConImpuestos/totalImpuesto/valor", "bt_reference": "BT-110",
        "summary": "El valor del Impuesto al Valor Agregado (IVA) no coincide con la tarifa vigente del 15.00%.",
        "fix_hint": "Recalcule valor = round(baseImponible * 0.15, 2) bajo el código de tarifa IVA vigente en el SRI.",
        "sample_bad_xml": "<valor>12.00</valor>",
        "sample_fixed_xml": "<valor>15.00</valor>",
    },
    # ── South Africa: SARS VAT ─────────────────────────────────────────
    {
        "standard_slug": "sars-vat", "code": "ZA-SARS-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "SARS Tax Reference Number / VAT Registration Number must be 10 digits starting with '4'.",
        "fix_hint": "Provide a valid 10-digit South African VAT registration number issued by SARS.",
        "sample_bad_xml": "<cbc:CompanyID>1234567890</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>4012345678</cbc:CompanyID>",
    },
    {
        "standard_slug": "sars-vat", "code": "ZA-SARS-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "South African standard Value Added Tax (VAT) rate calculation does not equal statutory 15.00%.",
        "fix_hint": "Recalculate VAT TaxAmount = round(TaxableAmount * 0.15, 2) in accordance with the Value-Added Tax Act.",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"ZAR\">140.00</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"ZAR\">150.00</cbc:TaxAmount>",
    },

    # ── Serbia: SEF (Sistem E-Faktura) ──────────────────────────────────
    {
        "standard_slug": "sef-rs", "code": "RS-SEF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Serbian Tax Identification Number (Poreski Identifikacioni Broj - PIB) must be 9 digits satisfying Modulo-11.",
        "fix_hint": "Supply the 9-digit Serbian PIB verified in the National Tax Administration registry.",
        "sample_bad_xml": "<cbc:CompanyID>10000000</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>100000008</cbc:CompanyID>",
    },
    {
        "standard_slug": "sef-rs", "code": "RS-SEF-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "Serbian standard Porez na dodatu vrednost (PDV) calculation does not match standard 20.00% rate.",
        "fix_hint": "Recalculate PDV TaxAmount = round(TaxableAmount * 0.20, 2) according to the Serbian VAT Law.",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"RSD\">1800.00</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"RSD\">2000.00</cbc:TaxAmount>",
    },

    # ── High-Frequency Daily Rules: France (Factur-X / Chorus Pro) ──────
    {
        "standard_slug": "factur-x", "code": "FX-SIRET", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID[@schemeID='0002']", "bt_reference": "BT-47",
        "summary": "Numéro SIRET du destinataire invalide ou non conforme à l'algorithme de contrôle de Luhn (14 chiffres).",
        "fix_hint": "Fournissez le numéro SIRET à 14 chiffres enregistré auprès de l'INSEE pour l'acheminement Chorus Pro / PDP.",
        "sample_bad_xml": "<cbc:CompanyID schemeID=\"0002\">12345678900010</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID schemeID=\"0002\">13002526500013</cbc:CompanyID>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-SERVICE", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cbc:BuyerReference", "bt_reference": "BT-10",
        "summary": "Code Service manquant ou non reconnu pour l'établissement public destinataire dans Chorus Pro.",
        "fix_hint": "Renseignez le Code Service exact défini dans l'annuaire Chorus Pro de la collectivité ou entité publique.",
        "sample_bad_xml": "<cbc:BuyerReference/>",
        "sample_fixed_xml": "<cbc:BuyerReference>SERVICE_COMPTA_01</cbc:BuyerReference>",
    },

    # ── High-Frequency Daily Rules: Poland (KSeF FA_VAT) ────────────────
    {
        "standard_slug": "ksef", "code": "KSEF-100", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Podmiot1/DaneIdentyfikacyjne/NIP", "bt_reference": "BT-31",
        "summary": "Numer Identyfikacji Podatkowej (NIP) sprzedawcy lub nabywcy jest nieprawidłowy w algorytmie weryfikacji Modulo-11.",
        "fix_hint": "Podaj 10-cyfrowy NIP zarejestrowany w Centralnym Rejestrze Podmiotów (CRP KAS).",
        "sample_bad_xml": "<NIP>1234567890</NIP>",
        "sample_fixed_xml": "<NIP>5252248481</NIP>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-211", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Fa/FaWiersz", "bt_reference": "BT-126",
        "summary": "Błąd struktury schematu XSD FA(2): brakujące elementy węzła faktury lub nieprawidłowa kolejność tagów XML.",
        "fix_hint": "Uporządkuj elementy podrzędne węzła Faktura ściśle według kolejności zdefiniowanej w schemacie XSD KSeF.",
        "sample_bad_xml": "<Faktura><FaWiersz/><Naglowek/></Faktura>",
        "sample_fixed_xml": "<Faktura><Naglowek/><Podmiot1/><Podmiot2/><Fa/><FaWiersz/></Faktura>",
    },
]


def seed_batch6() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 6 international standards (GB, HU, TW, EC, ZA, RS)...")
        for std in BATCH6_STANDARDS:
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
        print("Upserting Batch 6 statutory & high-frequency error codes...")
        seeded_codes = 0
        for rule in BATCH6_RULES:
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
        print(f"-> {seeded_codes} Batch 6 error codes upserted.")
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
    seed_batch6()


