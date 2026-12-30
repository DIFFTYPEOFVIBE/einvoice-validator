#!/usr/bin/env python3
"""Batch 15: Seed developer e-invoicing libraries (Python, Node.js, Java, .NET, PHP, Ruby) + statutory nodes (NFS-e, OSE, Caribbean, ZUGFeRD 2.3)."""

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

BATCH15_STANDARDS = [
    {"slug": "python-einvoice", "display_name": "Python e-Invoicing (xmlschema / PyUBL)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "nodejs-ubl", "display_name": "Node.js & TypeScript e-Invoicing", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "java-ph-ubl", "display_name": "Java e-Invoicing (phax ph-ubl)", "country_code": "DE", "syntax_family": "BOTH"},
    {"slug": "dotnet-edi", "display_name": "C# / .NET e-Invoicing (UblSharp)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "php-einvoice", "display_name": "PHP e-Invoicing (sabre/xml)", "country_code": "EU", "syntax_family": "BOTH"},
    {"slug": "ruby-edi", "display_name": "Ruby on Rails e-Invoicing", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "nfse-brasil", "display_name": "Brazil NFS-e Nacional", "country_code": "BR", "syntax_family": "BOTH"},
    {"slug": "ose-peru", "display_name": "Peru OSE Clearance Gateway", "country_code": "PE", "syntax_family": "UBL"},
    {"slug": "caribbean-tax", "display_name": "Caribbean Spend Tax (Curaçao / Aruba)", "country_code": "NL", "syntax_family": "BOTH"},
    {"slug": "zugferd-23", "display_name": "Germany ZUGFeRD 2.3 / Factur-X 1.07", "country_code": "DE", "syntax_family": "BOTH"},
]

BATCH15_RULES = [
    # ── Python: xmlschema / PyUBL / lxml ───────────────────────────────
    {
        "standard_slug": "python-einvoice", "code": "PY-XML-001", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty", "bt_reference": "BT-27",
        "summary": "Python xmlschema validation failure: XML document does not conform to statutory OASIS UBL 2.1 XSD schema definition.",
        "fix_hint": "Validate element child order in Python dictionary before serializing with xmlschema.to_etree().",
        "sample_bad_xml": "xmlschema.exceptions.XMLSchemaValidationError: failed validating <Party> against PartyType",
        "sample_fixed_xml": "<cac:AccountingSupplierParty><cac:Party><cac:PartyName><cbc:Name>Valid Entity</cbc:Name></cac:PartyName></cac:Party></cac:AccountingSupplierParty>",
    },
    {
        "standard_slug": "python-einvoice", "code": "PY-LXML-002", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./", "bt_reference": "BT-1",
        "summary": "Python lxml.etree.XMLSyntaxError: XML External Entity (XXE) or recursive entity expansion constraint violation.",
        "fix_hint": "Disable resolve_entities=False and load_dtd=False in lxml XMLParser to prevent parser memory rejection.",
        "sample_bad_xml": "lxml.etree.XMLSyntaxError: Detected an entity reference loop or external DTD access disabled",
        "sample_fixed_xml": "parser = etree.XMLParser(resolve_entities=False, no_network=True, dtd_validation=False)",
    },

    # ── Node.js & TypeScript: ubl-builder / xml2js ─────────────────────
    {
        "standard_slug": "nodejs-ubl", "code": "NODE-UBL-001", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity", "bt_reference": "BT-44",
        "summary": "Node.js UBL builder validation error: mandatory child element RegistrationName missing in PartyLegalEntity.",
        "fix_hint": "Ensure customer registration name is defined in your TypeScript invoice payload object before building XML.",
        "sample_bad_xml": "Error: ValidationError: 'cac:PartyLegalEntity' expects element 'cbc:RegistrationName'",
        "sample_fixed_xml": "<cac:PartyLegalEntity><cbc:RegistrationName>Acme International Corp</cbc:RegistrationName></cac:PartyLegalEntity>",
    },
    {
        "standard_slug": "nodejs-ubl", "code": "NODE-XML-005", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ds:SignedInfo/ds:CanonicalizationMethod", "bt_reference": "BT-17",
        "summary": "Node.js xml-crypto canonicalization error: c14n algorithm mismatch during XMLDSig signature generation.",
        "fix_hint": "Use standard http://www.w3.org/2001/10/xml-exc-c14n# for exclusive XML canonicalization in Node.js.",
        "sample_bad_xml": "<ds:CanonicalizationMethod Algorithm=\"http://www.w3.org/TR/2001/REC-xml-c14n-20010315\"/>",
        "sample_fixed_xml": "<ds:CanonicalizationMethod Algorithm=\"http://www.w3.org/2001/10/xml-exc-c14n#\"/>",
    },

    # ── Java: phax ph-ubl / Schematron ─────────────────────────────────
    {
        "standard_slug": "java-ph-ubl", "code": "JAVA-PHUBL-001", "rule_version": "8.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:LegalMonetaryTotal/cbc:PayableRoundingAmount", "bt_reference": "BT-114",
        "summary": "Java ph-ubl validation error: UBL21Validator failed against OASIS UBL 2.1 invoice validation profile.",
        "fix_hint": "Validate Java BigDecimal rounding scale matches statutory 2 decimal places before serializing with UBL21Writer.",
        "sample_bad_xml": "com.helger.ubl21.UBL21Validator: Error validating UBL 2.1 document: element 'PayableRoundingAmount' scale > 2",
        "sample_fixed_xml": "<cbc:PayableRoundingAmount currencyID=\"EUR\">0.00</cbc:PayableRoundingAmount>",
    },
    {
        "standard_slug": "java-ph-ubl", "code": "JAVA-SCH-002", "rule_version": "8.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./", "bt_reference": "BT-24",
        "summary": "Java ph-schematron execution failure: pure Schematron XSLT transformation evaluation failed on custom rule.",
        "fix_hint": "Ensure the underlying Saxon XSLT transformer has access to all XPath extension functions and Schematron includes.",
        "sample_bad_xml": "com.helger.schematron.pure.errorhandler.AbstractCollectingSchematronErrorHandler: Failed to evaluate XPath",
        "sample_fixed_xml": "final ISchematronResource aRes = SchematronResourceXSLT.fromFile(new File(\"en16931-ubl.xslt\"));",
    },

    # ── C# / .NET: UblSharp / EdiFabric ────────────────────────────────
    {
        "standard_slug": "dotnet-edi", "code": "DOTNET-UBL-001", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cbc:InvoiceTypeCode", "bt_reference": "BT-3",
        "summary": "C# XmlSerializer deserialization exception: unexpected enum string value in InvoiceTypeCode.",
        "fix_hint": "Specify standard UNTDID 1001 integer code ('380' for commercial invoice, '381' for credit note) in C# model.",
        "sample_bad_xml": "System.InvalidOperationException: Instance validation error: 'CommercialInvoice' is not a valid value for InvoiceTypeCode",
        "sample_fixed_xml": "<cbc:InvoiceTypeCode>380</cbc:InvoiceTypeCode>",
    },
    {
        "standard_slug": "dotnet-edi", "code": "DOTNET-XSD-002", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:LegalMonetaryTotal/cbc:PayableAmount/@currencyID", "bt_reference": "BT-5",
        "summary": ".NET XmlSchemaValidationException: The required attribute 'currencyID' is missing on monetary amount element.",
        "fix_hint": "Set the CurrencyID attribute property on AmountType classes in C# before calling XmlSerializer.Serialize().",
        "sample_bad_xml": "<cbc:PayableAmount>120.00</cbc:PayableAmount>",
        "sample_fixed_xml": "<cbc:PayableAmount currencyID=\"EUR\">120.00</cbc:PayableAmount>",
    },
    # ── PHP: sabre/xml / Composer ──────────────────────────────────────
    {
        "standard_slug": "php-einvoice", "code": "PHP-XML-001", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./", "bt_reference": "BT-24",
        "summary": "PHP Sabre\\Xml\\ParseException: element namespace unmapped in XML reader during UBL invoice parsing.",
        "fix_hint": "Register standard UBL XML namespaces in Sabre\\Xml\\Service::elementMap before parsing payload string.",
        "sample_bad_xml": "Sabre\\Xml\\ParseException: Could not parse element with key: {urn:oasis:names:specification:ubl:schema:xsd:Invoice-2}Invoice",
        "sample_fixed_xml": "$service = new Sabre\\Xml\\Service(); $service->namespaceMap['urn:oasis:names:specification:ubl:schema:xsd:Invoice-2'] = 'ubl';",
    },
    {
        "standard_slug": "php-einvoice", "code": "PHP-UBL-005", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:InvoiceLine/cbc:LineExtensionAmount", "bt_reference": "BT-131",
        "summary": "PHP e-invoice float calculation precision error: round() cast mismatch on LineExtensionAmount.",
        "fix_hint": "Use bcmath / bcmul() or number_format($amount, 2, '.', '') to avoid IEEE 754 floating point precision drift in PHP.",
        "sample_bad_xml": "<cbc:LineExtensionAmount currencyID=\"EUR\">100.00000000000001</cbc:LineExtensionAmount>",
        "sample_fixed_xml": "<cbc:LineExtensionAmount currencyID=\"EUR\">100.00</cbc:LineExtensionAmount>",
    },

    # ── Ruby on Rails: nokogiri / ubl ──────────────────────────────────
    {
        "standard_slug": "ruby-edi", "code": "RUBY-NOKO-001", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./", "bt_reference": "BT-1",
        "summary": "Ruby Nokogiri::XML::SyntaxError: document root empty or unclosed tag in e-invoice builder output.",
        "fix_hint": "Ensure builder block executes within Nokogiri::XML::Builder.new(encoding: 'UTF-8') and invokes to_xml properly.",
        "sample_bad_xml": "Nokogiri::XML::SyntaxError: 1:1: FATAL: Document is empty",
        "sample_fixed_xml": "builder = Nokogiri::XML::Builder.new(encoding: 'UTF-8') { |xml| xml.Invoice('xmlns' => '...') }",
    },
    {
        "standard_slug": "ruby-edi", "code": "RUBY-PEPPOL-002", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cbc:ProfileID", "bt_reference": "BT-23",
        "summary": "Ruby e-invoice builder assertion failure: ProfileID missing for Peppol BIS 3.0 billing process.",
        "fix_hint": "Set ProfileID to 'urn:fdc:peppol.eu:2017:poacc:billing:01:1.0' in the Ruby builder invoice header template.",
        "sample_bad_xml": "<cbc:ProfileID/>",
        "sample_fixed_xml": "<cbc:ProfileID>urn:fdc:peppol.eu:2017:poacc:billing:01:1.0</cbc:ProfileID>",
    },
    # ── Brazil: NFS-e Nacional (Nota Fiscal de Serviço Eletrônica) ─────
    {
        "standard_slug": "nfse-brasil", "code": "BR-NFSE-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./infDPS/serv/cTribNac", "bt_reference": "BT-158",
        "summary": "Código de Tributação Nacional do ISSQN (cTribNac) inválido ou não homologado no padrão nacional da NFS-e.",
        "fix_hint": "Forneça o código de 6 dígitos da Tabela de Tributação Nacional do ISSQN publicado pela Receita Federal.",
        "sample_bad_xml": "<cTribNac>01010</cTribNac>",
        "sample_fixed_xml": "<cTribNac>010701</cTribNac>",
    },
    {
        "standard_slug": "nfse-brasil", "code": "BR-NFSE-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./infDPS/valores/vAliq", "bt_reference": "BT-119",
        "summary": "Alíquota do ISSQN informada fora do limite constitucional municipal (mínimo de 2.00% e máximo de 5.00%).",
        "fix_hint": "Ajuste a alíquota municipal vAliq para respeitar o intervalo legal entre 2.00 e 5.00 conforme a LC 116/2003.",
        "sample_bad_xml": "<vAliq>1.50</vAliq>",
        "sample_fixed_xml": "<vAliq>2.00</vAliq>",
    },

    # ── Peru: OSE Clearance Gateway (Operador de Servicios) ────────────
    {
        "standard_slug": "ose-peru", "code": "PE-OSE-01", "rule_version": "2.1", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./ar:ApplicationResponse", "bt_reference": "BT-1",
        "summary": "Constancia de Recepción (CDR) rechazada por el Operador de Servicios Electrónicos (OSE): error de firma o esquema XSD.",
        "fix_hint": "Verifique el estado del comprobante en el portal del OSE y subsane la regla de negocio informada en el código de error.",
        "sample_bad_xml": "<cbc:ResponseCode>0100</cbc:ResponseCode><cbc:Description>El comprobante fue rechazado por el OSE</cbc:Description>",
        "sample_fixed_xml": "<cbc:ResponseCode>0</cbc:ResponseCode><cbc:Description>El comprobante fue aceptado por el OSE</cbc:Description>",
    },
    {
        "standard_slug": "ose-peru", "code": "PE-OSE-05", "rule_version": "2.1", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:InvoiceLine/cac:PricingReference", "bt_reference": "BT-146",
        "summary": "Catálogo 51 SUNAT: operaciones no onerosas (transferencias gratuitas) requieren código de afectación al IGV tipo '11'-'16'.",
        "fix_hint": "Especifique el código de tipo de precio no oneroso '02' en PricingReference para muestras gratuitas o bonificaciones.",
        "sample_bad_xml": "<PricingReference/>",
        "sample_fixed_xml": "<PricingReference><cac:AlternativeConditionPrice><cbc:PriceAmount currencyID=\"PEN\">0.00</cbc:PriceAmount><cbc:PriceTypeCode>02</cbc:PriceTypeCode></cac:AlternativeConditionPrice></PricingReference>",
    },
    # ── Caribbean: Spend Tax (Curaçao / Aruba) ─────────────────────────
    {
        "standard_slug": "caribbean-tax", "code": "CB-TAX-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Supplier/CribNumber", "bt_reference": "BT-31",
        "summary": "Curaçao Cribnummer / Aruba BBO taxpayer registration number failed 8-digit format verification.",
        "fix_hint": "Supply the 8-digit CRIB number allocated by the Tax Collector (Ontvanger der Belastingen).",
        "sample_bad_xml": "<CribNumber>1234567</CribNumber>",
        "sample_fixed_xml": "<CribNumber>12345678</CribNumber>",
    },
    {
        "standard_slug": "caribbean-tax", "code": "CB-TAX-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxSubtotal/TaxAmount", "bt_reference": "BT-117",
        "summary": "Caribbean turnover tax (OB / BBO / BAVP) calculation mismatch against statutory rates (6% or 14%).",
        "fix_hint": "Recalculate turnover tax TaxAmount = round(TaxableTurnover * 0.06, 2) in Antillean Guilders (ANG / AWG).",
        "sample_bad_xml": "<TaxAmount currencyID=\"ANG\">5.00</TaxAmount>",
        "sample_fixed_xml": "<TaxAmount currencyID=\"ANG\">6.00</TaxAmount>",
    },

    # ── Germany: ZUGFeRD 2.3 / Factur-X 1.0.07 ────────────────────────
    {
        "standard_slug": "zugferd-23", "code": "ZF23-EXT-01", "rule_version": "2.3", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./rsm:CrossIndustryInvoice/rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradePaymentTerms/ram:DirectDebitMandateID", "bt_reference": "BT-89",
        "summary": "ZUGFeRD 2.3 Extended Profile rule BR-EX-01: DirectDebitMandateID mandatory for SEPA direct debit payment means.",
        "fix_hint": "Include the SEPA Direct Debit Mandate reference ID in DirectDebitMandateID when PaymentMeansCode is 59.",
        "sample_bad_xml": "<ram:SpecifiedTradePaymentTerms/>",
        "sample_fixed_xml": "<ram:SpecifiedTradePaymentTerms><ram:DirectDebitMandateID>MANDATE-2026-0042</ram:DirectDebitMandateID></ram:SpecifiedTradePaymentTerms>",
    },
    {
        "standard_slug": "zugferd-23", "code": "ZF23-BT131-02", "rule_version": "2.3", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./rsm:CrossIndustryInvoice/rsm:SupplyChainTradeTransaction/ram:IncludedSupplyChainTradeLineItem/ram:SpecifiedLineTradeSettlement/ram:SpecifiedTradeSettlementLineMonetarySummation/ram:LineTotalAmount", "bt_reference": "BT-131",
        "summary": "Line net total amount rounding precision error under updated EN 16931-1:2017+A1:2019 validation artifact.",
        "fix_hint": "Recalculate LineTotalAmount = round(BilledQuantity * NetPricePerUnit, 2) according to ZUGFeRD 2.3 arithmetic rules.",
        "sample_bad_xml": "<ram:LineTotalAmount>100.005</ram:LineTotalAmount>",
        "sample_fixed_xml": "<ram:LineTotalAmount>100.01</ram:LineTotalAmount>",
    },
]


def seed_batch15() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 15 developer libraries & statutory clearance nodes...")
        for std in BATCH15_STANDARDS:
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
        print("Upserting Batch 15 developer & statutory error codes...")
        seeded_codes = 0
        for rule in BATCH15_RULES:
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
        print(f"-> {seeded_codes} Batch 15 error codes upserted.")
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
This error occurs when the invoice generator emits invalid XML, programming library exception, or serialization payload structure, fails tax authority directory checks, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
    seed_batch15()


