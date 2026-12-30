#!/usr/bin/env python3
"""Batch 10: Seed ERP billing gateway engines (SAP, NetSuite, D365, Stripe, SMB, AS4) + 4 emerging statutory mandates (IS, CY, MT, MA)."""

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

BATCH10_STANDARDS = [
    {"slug": "sap-edoc", "display_name": "SAP S/4HANA & ECC eDocument", "country_code": "DE", "syntax_family": "BOTH"},
    {"slug": "netsuite-edi", "display_name": "Oracle NetSuite E-Invoicing", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "d365-finance", "display_name": "Microsoft Dynamics 365 Finance", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "stripe-billing", "display_name": "Stripe Invoicing & Billing", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "smb-billing", "display_name": "QuickBooks Online & Xero Billing", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "peppol-transport", "display_name": "OpenPeppol AS4 & SMP Transport", "country_code": "EU", "syntax_family": "UBL"},
    {"slug": "ts-136-is", "display_name": "Iceland ICEPRO TS 136 (Peppol IS)", "country_code": "IS", "syntax_family": "UBL"},
    {"slug": "peppol-cy", "display_name": "Cyprus Peppol CY (Ariadne B2G)", "country_code": "CY", "syntax_family": "UBL"},
    {"slug": "peppol-mt", "display_name": "Malta Treasury e-Invoicing", "country_code": "MT", "syntax_family": "UBL"},
    {"slug": "dgi-morocco", "display_name": "Morocco DGI e-Facture", "country_code": "MA", "syntax_family": "BOTH"},
]

BATCH10_RULES = [
    # ── SAP S/4HANA & ECC: eDocument / CPI ──────────────────────────────
    {
        "standard_slug": "sap-edoc", "code": "SAP-CPI-001", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./SOAP:Envelope/SOAP:Header", "bt_reference": "BT-17",
        "summary": "SAP Cloud Platform Integration (CPI) SOAP communication fault: SSL client certificate or keystore alias expired.",
        "fix_hint": "Renew the X.509 client certificate in the SAP CPI keystore and update the RFC destination in transaction SM59.",
        "sample_bad_xml": "<SOAP:Fault><faultcode>Client</faultcode><faultstring>Certificate expired</faultstring></SOAP:Fault>",
        "sample_fixed_xml": "<SOAP:Envelope xmlns:SOAP=\"http://schemas.xmlsoap.org/soap/envelope/\"><SOAP:Header/><SOAP:Body/></SOAP:Envelope>",
    },
    {
        "standard_slug": "sap-edoc", "code": "SAP-EDOC-002", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:ID", "bt_reference": "BT-118",
        "summary": "SAP eDocument tax category determination error: statutory tax category (S, Z, E, AE) missing in table EDOTAXDET.",
        "fix_hint": "Maintain the tax code mapping in customizing view EDOTAXDETV (transaction SM30) for your country code.",
        "sample_bad_xml": "<cac:TaxCategory><cbc:Percent>19.00</cbc:Percent></cac:TaxCategory>",
        "sample_fixed_xml": "<cac:TaxCategory><cbc:ID>S</cbc:ID><cbc:Percent>19.00</cbc:Percent></cac:TaxCategory>",
    },

    # ── Oracle NetSuite: E-Invoicing SuiteApp ───────────────────────────
    {
        "standard_slug": "netsuite-edi", "code": "NS-EDI-101", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Invoice/@xmlns", "bt_reference": "BT-24",
        "summary": "NetSuite outbound XML generation failure: schema namespace declaration missing or unmapped in FreeMarker template.",
        "fix_hint": "Ensure standard UBL 2.1 namespaces (oasis:names:specification:ubl:schema:xsd:Invoice-2) are declared at the root node.",
        "sample_bad_xml": "<Invoice>",
        "sample_fixed_xml": "<Invoice xmlns=\"urn:oasis:names:specification:ubl:schema:xsd:Invoice-2\" xmlns:cac=\"urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2\" xmlns:cbc=\"urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2\">",
    },
    {
        "standard_slug": "netsuite-edi", "code": "NS-EDI-104", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cbc:EndpointID", "bt_reference": "BT-49",
        "summary": "NetSuite SuiteApp clearance rejection (HTTP 400): Recipient EndpointID not registered in Peppol SMP directory.",
        "fix_hint": "Verify the buyer's Peppol participant identifier in the Peppol Directory before sending the e-document transmission.",
        "sample_bad_xml": "<cbc:EndpointID schemeID=\"9930\">DE999999999</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"9930\">DE123456789</cbc:EndpointID>",
    },
    # ── Microsoft Dynamics 365: Finance & Operations ───────────────────
    {
        "standard_slug": "d365-finance", "code": "D365-INV-002", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:LegalMonetaryTotal/cbc:PayableAmount/@currencyID", "bt_reference": "BT-5",
        "summary": "Dynamics 365 invoice currency validation failure: currencyID must be an exact 3-character ISO 4217 code.",
        "fix_hint": "Verify the currency code setup under General ledger > Currencies > Currencies in Dynamics 365.",
        "sample_bad_xml": "<cbc:PayableAmount currencyID=\"EURO\">100.00</cbc:PayableAmount>",
        "sample_fixed_xml": "<cbc:PayableAmount currencyID=\"EUR\">100.00</cbc:PayableAmount>",
    },
    {
        "standard_slug": "d365-finance", "code": "D365-INV-005", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cac:PartyIdentification/cbc:ID", "bt_reference": "BT-46",
        "summary": "Dynamics 365 electronic invoicing routing error: GLN / EAN number missing on Customer Card.",
        "fix_hint": "Enter the statutory 13-digit GLN in the 'EAN' or 'GLN' field under the Customer Card in Business Central / F&O.",
        "sample_bad_xml": "<cac:PartyIdentification/>",
        "sample_fixed_xml": "<cac:PartyIdentification><cbc:ID schemeID=\"0088\">5790000432109</cbc:ID></cac:PartyIdentification>",
    },

    # ── Stripe Invoicing & Billing ──────────────────────────────────────
    {
        "standard_slug": "stripe-billing", "code": "STRIPE-INV-001", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./customer/tax_ids/data/value", "bt_reference": "BT-48",
        "summary": "Stripe e-invoice export failure: customer tax_id country prefix does not match billing address country.",
        "fix_hint": "Update the Stripe customer's tax_id using the correct country prefix matching customer.address.country.",
        "sample_bad_xml": "{\"tax_id\": {\"type\": \"eu_vat\", \"value\": \"DE123456789\"}, \"address\": {\"country\": \"FR\"}}",
        "sample_fixed_xml": "{\"tax_id\": {\"type\": \"eu_vat\", \"value\": \"FR12345678901\"}, \"address\": {\"country\": \"FR\"}}",
    },
    {
        "standard_slug": "stripe-billing", "code": "STRIPE-INV-002", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./total_tax_amounts/amount", "bt_reference": "BT-110",
        "summary": "Stripe Tax automatic calculation error: active tax registration missing for destination jurisdiction.",
        "fix_hint": "Activate tax collection for the customer's state or country in Stripe Tax settings > Registrations.",
        "sample_bad_xml": "{\"tax\": {\"status\": \"failed\", \"reason\": \"missing_registration\"}}",
        "sample_fixed_xml": "{\"tax\": {\"status\": \"complete\", \"amount\": 1900}}",
    },

    # ── QuickBooks Online & Xero Billing ────────────────────────────────
    {
        "standard_slug": "smb-billing", "code": "QBO-EDI-001", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Invoice/Line/SalesItemLineDetail/ItemRef", "bt_reference": "BT-158",
        "summary": "QuickBooks e-invoice export rejection: line item missing statutory commodity classification / HSN code.",
        "fix_hint": "Edit the Product/Service in QuickBooks and assign a valid HSN, UNSPSC, or statutory commodity code.",
        "sample_bad_xml": "<SalesItemLineDetail><ItemRef name=\"Consulting\"/></SalesItemLineDetail>",
        "sample_fixed_xml": "<SalesItemLineDetail><ItemRef name=\"Consulting\"><ClassificationCode>998311</ClassificationCode></ItemRef></SalesItemLineDetail>",
    },
    {
        "standard_slug": "smb-billing", "code": "XERO-EINVOICE-001", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./Invoice/Contact/TaxNumber", "bt_reference": "BT-48",
        "summary": "Xero e-invoicing delivery failed: recipient business number (ABN/NZBN/UEN) not registered on the Peppol network.",
        "fix_hint": "Verify the customer's business number in Xero Contacts and confirm they are registered to receive e-invoices.",
        "sample_bad_xml": "<Contact><TaxNumber>00000000000</TaxNumber></Contact>",
        "sample_fixed_xml": "<Contact><TaxNumber>51824753556</TaxNumber></Contact>",
    },
    # ── OpenPeppol AS4 / SMP Transport ─────────────────────────────────
    {
        "standard_slug": "peppol-transport", "code": "PEPPOL-AS4-EBMS0004", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./eb3:Messaging/eb3:UserMessage", "bt_reference": "BT-17",
        "summary": "AS4 ebMS3 processing error (EBMS:0004): XML signature verification failed against Peppol Trust Service Provider (PKI).",
        "fix_hint": "Verify the AP sender certificate is issued by an authorized Peppol Trust Service Provider and the Peppol Policy matches.",
        "sample_bad_xml": "<eb3:Error errorCode=\"EBMS:0004\" severity=\"failure\"><eb3:Description>Signature validation failed</eb3:Description></eb3:Error>",
        "sample_fixed_xml": "<eb3:UserMessage mpc=\"http://docs.oasis-open.org/ebxml-msg/ebms/v3.0/ns/core/200704/defaultMPC\"/>",
    },
    {
        "standard_slug": "peppol-transport", "code": "PEPPOL-SMP-404", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./ParticipantIdentifier", "bt_reference": "BT-49",
        "summary": "Peppol SMP lookup error: recipient Participant Identifier is not registered to receive the requested DocumentType ID.",
        "fix_hint": "Confirm recipient's SMP publication has registered the required Document Identifier (e.g. busdox:docid:qns:...) in the Peppol SML.",
        "sample_bad_xml": "<Error>SMP participant lookup returned 404 Not Found</Error>",
        "sample_fixed_xml": "<ServiceMetadata><ServiceInformation><ParticipantIdentifier scheme=\"iso6523-actorid-upis\">0088:5790000432109</ParticipantIdentifier></ServiceInformation></ServiceMetadata>",
    },

    # ── Iceland: ICEPRO TS 136 (Peppol IS) ─────────────────────────────
    {
        "standard_slug": "ts-136-is", "code": "IS-TS136-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID", "bt_reference": "BT-30",
        "summary": "Icelandic 10-digit National Identification Number (Kennitala) failed statutory Modulo-11 check digit verification.",
        "fix_hint": "Supply the 10-digit Kennitala without hyphens registered in the National Registry (Þjóðskrá).",
        "sample_bad_xml": "<cbc:CompanyID>1234567890</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>5101234569</cbc:CompanyID>",
    },
    {
        "standard_slug": "ts-136-is", "code": "IS-TS136-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "Icelandic Value Added Tax (Virðisaukaskattur - VSK) calculation does not match standard 24.00% rate.",
        "fix_hint": "Recalculate VSK TaxAmount = round(TaxableAmount * 0.24, 2) in accordance with the Icelandic VAT Act.",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"ISK\">2200</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"ISK\">2400</cbc:TaxAmount>",
    },

    # ── Cyprus: Peppol CY (Ariadne B2G) ────────────────────────────────
    {
        "standard_slug": "peppol-cy", "code": "CY-PEPPOL-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Cypriot 9-character Tax Identification Code (TIC) must begin with 1 or 9 followed by 7 digits and a trailing letter.",
        "fix_hint": "Provide a valid Cypriot TIC/VAT number (e.g. CY10123456L) verified in the Tax Department registry.",
        "sample_bad_xml": "<cbc:CompanyID>CY1234567</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>CY10123456L</cbc:CompanyID>",
    },
    {
        "standard_slug": "peppol-cy", "code": "CY-PEPPOL-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "Cyprus standard Value Added Tax (VAT) rate amount does not match standard 19.00% rate.",
        "fix_hint": "Recalculate Cyprus VAT TaxAmount = round(TaxableAmount * 0.19, 2).",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"EUR\">18.00</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"EUR\">19.00</cbc:TaxAmount>",
    },
    # ── Malta: Treasury e-Invoicing (Peppol MT) ─────────────────────────
    {
        "standard_slug": "peppol-mt", "code": "MT-PEPPOL-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "Maltese VAT Identification Number must be 8 digits with statutory 'MT' prefix.",
        "fix_hint": "Supply the 8-digit Maltese VAT number (e.g. MT12345678) registered with the Commissioner for Revenue.",
        "sample_bad_xml": "<cbc:CompanyID>12345678</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID>MT12345678</cbc:CompanyID>",
    },
    {
        "standard_slug": "peppol-mt", "code": "MT-PEPPOL-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "Maltese standard Value Added Tax (VAT) calculation does not match standard 18.00% rate.",
        "fix_hint": "Recalculate Malta VAT TaxAmount = round(TaxableAmount * 0.18, 2).",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"EUR\">17.00</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"EUR\">18.00</cbc:TaxAmount>",
    },

    # ── Morocco: DGI e-Facture (PortNet) ───────────────────────────────
    {
        "standard_slug": "dgi-morocco", "code": "MA-DGI-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Entreprise/ICE", "bt_reference": "BT-30",
        "summary": "Identifiant Commun de l'Entreprise (ICE) must be exactly 15 digits conforming to the Moroccan DGI master directory.",
        "fix_hint": "Supply the statutory 15-digit ICE code issued by OMPIC and Direction Générale des Impôts.",
        "sample_bad_xml": "<ICE>0012345670000</ICE>",
        "sample_fixed_xml": "<ICE>001234567000042</ICE>",
    },
    {
        "standard_slug": "dgi-morocco", "code": "MA-DGI-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Totaux/MontantTVA", "bt_reference": "BT-110",
        "summary": "Moroccan Taxe sur la Valeur Ajoutée (TVA) rate amount does not match standard 20.00% rate.",
        "fix_hint": "Recalculate MontantTVA = round(MontantHT * 0.20, 2) in accordance with the Moroccan General Tax Code.",
        "sample_bad_xml": "<MontantTVA>180.00</MontantTVA>",
        "sample_fixed_xml": "<MontantTVA>200.00</MontantTVA>",
    },
]


def seed_batch10() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 10 international standards & ERP engines...")
        for std in BATCH10_STANDARDS:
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
        print("Upserting Batch 10 statutory & ERP error codes...")
        seeded_codes = 0
        for rule in BATCH10_RULES:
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
        print(f"-> {seeded_codes} Batch 10 error codes upserted.")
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
    seed_batch10()


