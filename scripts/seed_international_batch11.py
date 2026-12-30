#!/usr/bin/env python3
"""Batch 11: Seed enterprise middleware engines (Avalara, Sovos, Vertex, Coupa, Tradeshift, Basware) + emerging clearance mandates (JO, KZ, DO, BO)."""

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

BATCH11_STANDARDS = [
    {"slug": "avalara-tax", "display_name": "Avalara AvaTax & E-Invoicing", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "sovos-compliance", "display_name": "Sovos Trust E-Invoicing", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "vertex-tax", "display_name": "Vertex Enterprise Tax Engine", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "coupa-cxml", "display_name": "Coupa Invoicing (cXML)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "tradeshift-edi", "display_name": "Tradeshift B2B Network", "country_code": "DK", "syntax_family": "UBL"},
    {"slug": "basware-edi", "display_name": "Basware E-Invoicing Platform", "country_code": "FI", "syntax_family": "BOTH"},
    {"slug": "jordan-istd", "display_name": "Jordan ISTD JoFotara", "country_code": "JO", "syntax_family": "BOTH"},
    {"slug": "kazakhstan-esf", "display_name": "Kazakhstan IS ESF (ИС ЭСФ)", "country_code": "KZ", "syntax_family": "BOTH"},
    {"slug": "dgii-ecf", "display_name": "Dominican Republic DGII (e-CF)", "country_code": "DO", "syntax_family": "BOTH"},
    {"slug": "sin-bolivia", "display_name": "Bolivia SIN Facturación en Línea", "country_code": "BO", "syntax_family": "BOTH"},
]

BATCH11_RULES = [
    # ── Avalara: AvaTax & E-Invoicing ──────────────────────────────────
    {
        "standard_slug": "avalara-tax", "code": "AVATAX-ERR-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./addresses/shipTo/postalCode", "bt_reference": "BT-53",
        "summary": "AvaTax jurisdiction determination error: destination postal code spans multiple tax jurisdictions or address unresolvable.",
        "fix_hint": "Supply the full 9-digit US ZIP+4 code or validate destination street address using AvaTax address resolution.",
        "sample_bad_xml": "{\"shipTo\": {\"postalCode\": \"90210\", \"line1\": \"Unknown\"}}",
        "sample_fixed_xml": "{\"shipTo\": {\"postalCode\": \"90210-1234\", \"line1\": \"9400 Wilshire Blvd\", \"city\": \"Beverly Hills\", \"region\": \"CA\"}}",
    },
    {
        "standard_slug": "avalara-tax", "code": "AVALARA-DOC-02", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./code", "bt_reference": "BT-1",
        "summary": "Avalara transaction commit rejection: DocumentCode already exists in Committed status and cannot be modified.",
        "fix_hint": "Issue an Adjustment transaction or generate a unique DocumentCode for new outbound invoice requests.",
        "sample_bad_xml": "{\"code\": \"INV-2026-001\", \"commit\": true}",
        "sample_fixed_xml": "{\"code\": \"INV-2026-002\", \"commit\": true}",
    },

    # ── Sovos: Trust E-Invoicing ───────────────────────────────────────
    {
        "standard_slug": "sovos-compliance", "code": "SOVOS-SCH-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./SovosDocument/Payload", "bt_reference": "BT-24",
        "summary": "Sovos canonical schema mapping validation failure: mandatory tax jurisdiction profile element missing at payload root.",
        "fix_hint": "Verify ERP connector field mapping assigns the statutory jurisdiction code matching the clearance endpoint.",
        "sample_bad_xml": "<SovosDocument><Payload/></SovosDocument>",
        "sample_fixed_xml": "<SovosDocument><CountryCode>DE</CountryCode><ProfileID>XRECHNUNG_3.0</ProfileID><Payload/></SovosDocument>",
    },
    {
        "standard_slug": "sovos-compliance", "code": "SOVOS-AUTH-02", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./AuthToken", "bt_reference": "BT-17",
        "summary": "Sovos government clearance token expired or tax authority PAC / gateway connection dropped during submission.",
        "fix_hint": "Refresh the OAuth2 API bearer token in the Sovos Tenant Management console and retransmit the payload.",
        "sample_bad_xml": "<Response><Status>401 Unauthorized</Status><Detail>Token Expired</Detail></Response>",
        "sample_fixed_xml": "<Response><Status>200 OK</Status><ClearanceStatus>APPROVED</ClearanceStatus></Response>",
    },

    # ── Vertex Inc: Enterprise Tax Engine (O Series) ───────────────────
    {
        "standard_slug": "vertex-tax", "code": "VERTEX-GEO-01", "rule_version": "9.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Destination/Jurisdiction/GeoCode", "bt_reference": "BT-55",
        "summary": "Vertex GeoCode resolution error: destination postal address unresolved or missing composite taxing jurisdiction code.",
        "fix_hint": "Provide a standardized street address or configure automated address cleansing via Vertex Address Cleansing Service.",
        "sample_bad_xml": "<Destination><PostalCode>60601</PostalCode></Destination>",
        "sample_fixed_xml": "<Destination><GeoCode>170310000</GeoCode><PostalCode>60601</PostalCode></Destination>",
    },
    {
        "standard_slug": "vertex-tax", "code": "VERTEX-TAX-05", "rule_version": "9.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./LineItem/CommodityCode", "bt_reference": "BT-158",
        "summary": "Vertex line item tax calculation warning: commodity classification unmapped in Vertex Product Taxability Matrix.",
        "fix_hint": "Map the product SKU to an official Vertex Tax Category or standard UNSPSC commodity classification.",
        "sample_bad_xml": "<LineItem><Product>MISC_SERVICE</Product></LineItem>",
        "sample_fixed_xml": "<LineItem><Product>MISC_SERVICE</Product><CommodityCode>81111508</CommodityCode></LineItem>",
    },

    # ── Coupa: Business Spend Management (cXML) ────────────────────────
    {
        "standard_slug": "coupa-cxml", "code": "COUPA-CXML-01", "rule_version": "1.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cXML/Request/InvoiceDetailRequest", "bt_reference": "BT-1",
        "summary": "Coupa cXML validation error: InvoiceDetailRequest violates cXML 1.2.050 DTD structural constraints.",
        "fix_hint": "Ensure required elements (InvoiceDetailRequestHeader, InvoiceDetailOrder, InvoiceDetailSummary) adhere to the DTD order.",
        "sample_bad_xml": "<InvoiceDetailRequest><InvoiceDetailSummary/><InvoiceDetailRequestHeader/></InvoiceDetailRequest>",
        "sample_fixed_xml": "<InvoiceDetailRequest><InvoiceDetailRequestHeader/><InvoiceDetailSummary/></InvoiceDetailRequest>",
    },
    {
        "standard_slug": "coupa-cxml", "code": "COUPA-ROUTING-02", "rule_version": "1.2", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cXML/Header/Sender/Credential/@domain", "bt_reference": "BT-34",
        "summary": "Coupa supplier network routing failure: Sender Credential domain or shared secret invalid in Supplier Portal.",
        "fix_hint": "Verify the Coupa Supplier Network (CSN) Dun & Bradstreet, NetworkID, or Email credential and shared secret in Coupa.",
        "sample_bad_xml": "<Sender><Credential domain=\"NetworkID\"><Identity>INVALID_ID</Identity></Credential></Sender>",
        "sample_fixed_xml": "<Sender><Credential domain=\"NetworkID\"><Identity>COUPA-SUPPLIER-1042</Identity></Credential></Sender>",
    },
    # ── Tradeshift: B2B Network ────────────────────────────────────────
    {
        "standard_slug": "tradeshift-edi", "code": "TRADESHIFT-UBL-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:LegalMonetaryTotal/cbc:PayableAmount", "bt_reference": "BT-115",
        "summary": "Tradeshift dispatch rule validation rejection: PayableAmount does not equal TaxInclusiveAmount less PrepaidAmount.",
        "fix_hint": "Recalculate PayableAmount = TaxInclusiveAmount - PrepaidAmount + RoundingAmount before dispatching to Tradeshift.",
        "sample_bad_xml": "<cbc:TaxInclusiveAmount>120.00</cbc:TaxInclusiveAmount><cbc:PayableAmount>125.00</cbc:PayableAmount>",
        "sample_fixed_xml": "<cbc:TaxInclusiveAmount>120.00</cbc:TaxInclusiveAmount><cbc:PayableAmount>120.00</cbc:PayableAmount>",
    },
    {
        "standard_slug": "tradeshift-edi", "code": "TRADESHIFT-PEPPOL-02", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cbc:EndpointID", "bt_reference": "BT-49",
        "summary": "Tradeshift Peppol delivery failed: recipient participant identifier is unregistered or deactivated on Tradeshift Access Point.",
        "fix_hint": "Confirm recipient's electronic address is verified and activated in the Tradeshift network company profile.",
        "sample_bad_xml": "<cbc:EndpointID schemeID=\"9930\">DE000000000</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"9930\">DE289374012</cbc:EndpointID>",
    },

    # ── Basware: E-Invoicing Platform ──────────────────────────────────
    {
        "standard_slug": "basware-edi", "code": "BASWARE-XML-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Invoice/Party/PartyCode", "bt_reference": "BT-46",
        "summary": "Basware schema validation error: mandatory supplier / buyer ERP internal party code missing on invoice header.",
        "fix_hint": "Specify the Basware Vendor ID or Customer ERP account code in PartyCode to enable automated match and route.",
        "sample_bad_xml": "<Party><PartyName>Acme Corp</PartyName></Party>",
        "sample_fixed_xml": "<Party><PartyCode>BAS-VEND-9901</PartyCode><PartyName>Acme Corp</PartyName></Party>",
    },
    {
        "standard_slug": "basware-edi", "code": "BASWARE-ROUTING-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Invoice/RoutingDetails/ReceiverRoutingID", "bt_reference": "BT-49",
        "summary": "Basware document routing failed: receiver electronic address or Basware Network ID invalid.",
        "fix_hint": "Update the Basware Network recipient e-invoicing address (e.g. OVT or Peppol ID) in Basware Portal.",
        "sample_bad_xml": "<ReceiverRoutingID>INVALID_ROUTE</ReceiverRoutingID>",
        "sample_fixed_xml": "<ReceiverRoutingID>003712345678</ReceiverRoutingID>",
    },
    # ── Jordan: ISTD JoFotara (الضريبة) ─────────────────────────────────
    {
        "standard_slug": "jordan-istd", "code": "JO-ISTD-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Jordanian National Tax Number (الرقم الضريبي - TIN) must be exactly 8 digits conforming to ISTD syntax.",
        "fix_hint": "Provide the 8-digit TIN issued by the Income and Sales Tax Department (ISTD).",
        "sample_bad_xml": "<cbc:CompanyID>1234567</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>12345678</cbc:CompanyID>",
    },
    {
        "standard_slug": "jordan-istd", "code": "JO-ISTD-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "Jordanian General Sales Tax (ضريبة المبيعات العامة) calculation mismatch against statutory 16.00% standard rate.",
        "fix_hint": "Recalculate GST TaxAmount = round(TaxableAmount * 0.16, 3) under statutory Jordanian tax law.",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"JOD\">15.000</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"JOD\">16.000</cbc:TaxAmount>",
    },

    # ── Kazakhstan: IS ESF (ИС ЭСФ) ────────────────────────────────────
    {
        "standard_slug": "kazakhstan-esf", "code": "KZ-ESF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./sellers/seller/tin", "bt_reference": "BT-31",
        "summary": "Kazakh Business Identification Number (БИН / ИИН) failed statutory 12-digit check digit verification.",
        "fix_hint": "Supply the 12-digit BIN/IIN registered with the State Revenue Committee (КГД МФ РК).",
        "sample_bad_xml": "<tin>123456789010</tin>",
        "sample_fixed_xml": "<tin>120440001234</tin>",
    },
    {
        "standard_slug": "kazakhstan-esf", "code": "KZ-ESF-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./productSet/products/product/vatAmount", "bt_reference": "BT-117",
        "summary": "Kazakh Value Added Tax (НДС) calculation mismatch against standard 12.00% statutory rate.",
        "fix_hint": "Recalculate vatAmount = round(turnoverSize * 0.12, 2) in accordance with the Tax Code of Kazakhstan.",
        "sample_bad_xml": "<vatAmount>1000.00</vatAmount>",
        "sample_fixed_xml": "<vatAmount>1200.00</vatAmount>",
    },

    # ── Dominican Republic: DGII (e-CF) ────────────────────────────────
    {
        "standard_slug": "dgii-ecf", "code": "DO-DGII-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Encabezado/IdDoc/eNCF", "bt_reference": "BT-1",
        "summary": "Número de Comprobante Fiscal electrónico (e-NCF) must be 13 characters beginning with 'E' followed by 2-digit type and 10-digit sequence.",
        "fix_hint": "Format e-NCF using the statutory 13-character structure (e.g. E310000000001 for electronic tax invoices) approved by DGII.",
        "sample_bad_xml": "<eNCF>B0100000001</eNCF>",
        "sample_fixed_xml": "<eNCF>E310000000001</eNCF>",
    },
    {
        "standard_slug": "dgii-ecf", "code": "DO-DGII-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Totales/TotalITBIS", "bt_reference": "BT-110",
        "summary": "El cálculo del Impuesto sobre Transferencias de Bienes Industrializados y Servicios (ITBIS) no coincide con la tasa del 18.00%.",
        "fix_hint": "Recalcule TotalITBIS = round(MontoGravadoTotal * 0.18, 2) bajo las regulaciones de la DGII.",
        "sample_bad_xml": "<TotalITBIS>16.00</TotalITBIS>",
        "sample_fixed_xml": "<TotalITBIS>18.00</TotalITBIS>",
    },

    # ── Bolivia: SIN Facturación en Línea ───────────────────────────────
    {
        "standard_slug": "sin-bolivia", "code": "BO-SIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./cabecera/cuf", "bt_reference": "BT-1",
        "summary": "Código Único de Factura (CUF) de 64 caracteres hexadecimales inválido o no coincide con los parámetros de emisión del SIN.",
        "fix_hint": "Recalcule el CUF concatenando NIT + FechaHora + Sucursal + Modalidad + TipoEmision + TipoFactura + TipoDocSector + NumeroFactura + PuntoVenta.",
        "sample_bad_xml": "<cuf>invalid_bolivia_cuf</cuf>",
        "sample_fixed_xml": "<cuf>E1F2A3B4C5D6E7F80123456789ABCDEF0123456789ABCDEF0123456789ABCDEF</cuf>",
    },
    {
        "standard_slug": "sin-bolivia", "code": "BO-SIN-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cabecera/montoTotalSujetoIva", "bt_reference": "BT-110",
        "summary": "El monto total sujeto al Impuesto al Valor Agregado (IVA 13.00%) no coincide con el cálculo del importe base.",
        "fix_hint": "Recalcule montoTotalSujetoIva = montoTotal - montoTotalExento - descuentos.",
        "sample_bad_xml": "<montoTotalSujetoIva>85.00</montoTotalSujetoIva>",
        "sample_fixed_xml": "<montoTotalSujetoIva>100.00</montoTotalSujetoIva>",
    },
]


def seed_batch11() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 11 enterprise middleware & clearance mandates...")
        for std in BATCH11_STANDARDS:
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
        print("Upserting Batch 11 statutory & enterprise error codes...")
        seeded_codes = 0
        for rule in BATCH11_RULES:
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
        print(f"-> {seeded_codes} Batch 11 error codes upserted.")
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
    seed_batch11()


