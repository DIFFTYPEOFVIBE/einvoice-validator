#!/usr/bin/env python3
"""Phase 2 Flagship Deepening Part 2: French Factur-X / Chorus Pro & Polish KSeF FA(2) High-Intent Rules."""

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

FLAGSHIP_PART2_RULES = [
    # ── Factur-X / Chorus Pro: French B2B / B2G Clearance Rules (Part 1) ────
    {
        "standard_slug": "factur-x", "code": "FX-PROFILE-MIN", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./rsm:ExchangedDocumentContext/ram:GuidelineSpecifiedDocumentContextParameter/ram:ID", "bt_reference": "BT-24",
        "summary": "Factur-X profile mismatch: Document contains line items while declared profile is MINIMUM or BASIC WL.",
        "fix_hint": "Upgrade declared profile to urn:factur-x.eu:1p0:basic or remove forbidden IncludedSupplyChainTradeLineItem elements.",
        "sample_bad_xml": "<ram:ID>urn:factur-x.eu:1p0:minimum</ram:ID><ram:IncludedSupplyChainTradeLineItem><ram:LineID>1</ram:LineID></ram:IncludedSupplyChainTradeLineItem>",
        "sample_fixed_xml": "<ram:ID>urn:factur-x.eu:1p0:basic</ram:ID><ram:IncludedSupplyChainTradeLineItem><ram:LineID>1</ram:LineID></ram:IncludedSupplyChainTradeLineItem>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-SIRET-CHORUS", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeAgreement/ram:BuyerTradeParty/ram:SpecifiedLegalOrganization/ram:ID", "bt_reference": "BT-47",
        "summary": "Chorus Pro public entity validation error: Buyer SIRET must contain 14 digits with valid Luhn checksum.",
        "fix_hint": "Ensure buyer public administration identifier is populated with a certified 14-digit SIRET number (9 digits SIREN + 5 digits NIC).",
        "sample_bad_xml": "<ram:SpecifiedLegalOrganization><ram:ID schemeID=\"0002\">123456789</ram:ID></ram:SpecifiedLegalOrganization>",
        "sample_fixed_xml": "<ram:SpecifiedLegalOrganization><ram:ID schemeID=\"0002\">12345678900014</ram:ID></ram:SpecifiedLegalOrganization>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-ENGAGEMENT", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeAgreement/ram:BuyerOrderReferencedDocument/ram:IssuerAssignedID", "bt_reference": "BT-13",
        "summary": "Chorus Pro public procurement rejection: Purchase order reference (Engagement Juridique / EJ) is mandatory.",
        "fix_hint": "Populate the official public tender legal engagement number (EJ) in ram:BuyerOrderReferencedDocument/ram:IssuerAssignedID.",
        "sample_bad_xml": "<ram:ApplicableHeaderTradeAgreement></ram:ApplicableHeaderTradeAgreement>",
        "sample_fixed_xml": "<ram:ApplicableHeaderTradeAgreement><ram:BuyerOrderReferencedDocument><ram:IssuerAssignedID>EJ-2026-09823</ram:IssuerAssignedID></ram:BuyerOrderReferencedDocument></ram:ApplicableHeaderTradeAgreement>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-SERVICE-CODE", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeAgreement/ram:BuyerReference", "bt_reference": "BT-10",
        "summary": "Chorus Pro routing error: Target public authority requires a designated operating service code (Code Service Exécutant).",
        "fix_hint": "Provide the exact Chorus Pro Code Service provided by the public entity in ram:BuyerReference.",
        "sample_bad_xml": "<ram:BuyerReference></ram:BuyerReference>",
        "sample_fixed_xml": "<ram:BuyerReference>FINANCE-SERVICE-01</ram:BuyerReference>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-TVA-INTRA", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeAgreement/ram:SellerTradeParty/ram:SpecifiedTaxRegistration/ram:ID", "bt_reference": "BT-31",
        "summary": "French intra-community VAT number format invalid: Must follow FR + 2 key digits + 9 SIREN digits with modulo-97 key.",
        "fix_hint": "Calculate the French VAT key: key = (12 + 3 * (SIREN % 97)) % 97, and format as FR[key][SIREN].",
        "sample_bad_xml": "<ram:SpecifiedTaxRegistration><ram:ID schemeID=\"VA\">FR00123456789</ram:ID></ram:SpecifiedTaxRegistration>",
        "sample_fixed_xml": "<ram:SpecifiedTaxRegistration><ram:ID schemeID=\"VA\">FR34123456789</ram:ID></ram:SpecifiedTaxRegistration>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-MENTION-DISPENSE", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax/ram:ExemptionReason", "bt_reference": "BT-120",
        "summary": "French statutory tax exemption reason missing: Required when VAT rate is 0% or exempt (e.g. art. 293 B du CGI).",
        "fix_hint": "Populate ram:ExemptionReason with official statutory exemption clause, e.g. 'TVA non applicable, art. 293 B du CGI' or 'Autoliquidation'.",
        "sample_bad_xml": "<ram:ApplicableTradeTax><ram:CategoryCode>E</ram:CategoryCode></ram:ApplicableTradeTax>",
        "sample_fixed_xml": "<ram:ApplicableTradeTax><ram:CategoryCode>E</ram:CategoryCode><ram:ExemptionReason>TVA non applicable, art. 293 B du CGI</ram:ExemptionReason></ram:ApplicableTradeTax>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-DECOTE-ESCOMPTE", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradePaymentTerms/ram:Description", "bt_reference": "BT-20",
        "summary": "Mandatory French commercial terms: Early payment discount or penalty clause missing in payment terms description.",
        "fix_hint": "Specify French mandatory terms in ram:SpecifiedTradePaymentTerms/ram:Description (e.g., 'Pénalités de retard: taux BCE + 10%. Indemnité forfaitaire: 40 €').",
        "sample_bad_xml": "<ram:SpecifiedTradePaymentTerms></ram:SpecifiedTradePaymentTerms>",
        "sample_fixed_xml": "<ram:SpecifiedTradePaymentTerms><ram:Description>Paiement à 30 jours net. Pas d'escompte pour paiement anticipé. Indemnité forfaitaire de 40 €.</ram:Description></ram:SpecifiedTradePaymentTerms>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-LIVRAISON-DATE", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeDelivery/ram:ActualDeliverySupplyChainEvent/ram:OccurrenceDateTime", "bt_reference": "BT-72",
        "summary": "Mandatory French delivery date missing: Actual delivery date must be populated when differing from invoice date.",
        "fix_hint": "Provide actual goods delivery timestamp under ram:ApplicableHeaderTradeDelivery/ram:ActualDeliverySupplyChainEvent/ram:OccurrenceDateTime.",
        "sample_bad_xml": "<ram:ApplicableHeaderTradeDelivery></ram:ApplicableHeaderTradeDelivery>",
        "sample_fixed_xml": "<ram:ApplicableHeaderTradeDelivery><ram:ActualDeliverySupplyChainEvent><ram:OccurrenceDateTime><udt:DateTimeString format=\"102\">20261228</udt:DateTimeString></ram:OccurrenceDateTime></ram:ActualDeliverySupplyChainEvent></ram:ApplicableHeaderTradeDelivery>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-PDP-ROUTING", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeAgreement/ram:BuyerTradeParty/ram:URIUniversalCommunication/ram:URIID", "bt_reference": "BT-49",
        "summary": "French Partner Dematerialization Platform (PDP) routing identifier unmapped or unregistered in national directory.",
        "fix_hint": "Confirm recipient digital address against French public directory (Annuaire National PPF / PDP) and populate certified URIID.",
        "sample_bad_xml": "<ram:URIUniversalCommunication><ram:URIID schemeID=\"9957\">FR999999999</ram:URIID></ram:URIUniversalCommunication>",
        "sample_fixed_xml": "<ram:URIUniversalCommunication><ram:URIID schemeID=\"0002\">12345678900014</ram:URIID></ram:URIUniversalCommunication>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-ECO-CONTRIB", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./rsm:SupplyChainTradeTransaction/ram:IncludedSupplyChainTradeLineItem/ram:SpecifiedLineTradeSettlement/ram:SpecifiedTradeAllowanceCharge", "bt_reference": "BT-141",
        "summary": "French environmental contribution (Éco-participation REP) line charge calculation or description missing.",
        "fix_hint": "Add line charge with ReasonCode='AEE' or Reason='Éco-participation REP' detailing unit eco-tax contribution.",
        "sample_bad_xml": "<ram:SpecifiedTradeAllowanceCharge><ram:ChargeIndicator><udt:Indicator>true</udt:Indicator></ram:ChargeIndicator><ram:ActualAmount>0.00</ram:ActualAmount></ram:SpecifiedTradeAllowanceCharge>",
        "sample_fixed_xml": "<ram:SpecifiedTradeAllowanceCharge><ram:ChargeIndicator><udt:Indicator>true</udt:Indicator></ram:ChargeIndicator><ram:ActualAmount>1.50</ram:ActualAmount><ram:Reason>Éco-participation DEEE</ram:Reason></ram:SpecifiedTradeAllowanceCharge>",
    },
    # ── Polish KSeF: Statutory FA(2) Clearance Rules ────────────────────────
    {
        "standard_slug": "ksef", "code": "KSEF-P-1", "rule_version": "FA(2)", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Fa/P_1", "bt_reference": "BT-2",
        "summary": "KSeF statutory date error: Invoice issue date P_1 is later than current clearance server timestamp.",
        "fix_hint": "Ensure P_1 represents the certified date of issuance and does not exceed current calendar timestamp.",
        "sample_bad_xml": "<P_1>2027-01-15</P_1>",
        "sample_fixed_xml": "<P_1>2026-12-30</P_1>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-P-2", "rule_version": "FA(2)", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Fa/P_2", "bt_reference": "BT-1",
        "summary": "KSeF invoice number error: Identifier in P_2 exceeds 256 characters or contains forbidden control characters.",
        "fix_hint": "Trim P_2 invoice identifier to under 256 valid printable characters conforming to Polish Ministry of Finance XSD.",
        "sample_bad_xml": "<P_2>FV/2026/12/01_INVALID_CHARS</P_2>",
        "sample_fixed_xml": "<P_2>FV/2026/12/01</P_2>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-P-13-2", "rule_version": "FA(2)", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Fa/P_14_2", "bt_reference": "BT-117",
        "summary": "KSeF 8% VAT calculation mismatch: Tax amount P_14_2 does not match statutory 8% rate applied to net base P_13_2.",
        "fix_hint": "Recalculate P_14_2 = round(P_13_2 * 0.08, 2) in Polish Złoty.",
        "sample_bad_xml": "<P_13_2>1000.00</P_13_2><P_14_2>75.00</P_14_2>",
        "sample_fixed_xml": "<P_13_2>1000.00</P_13_2><P_14_2>80.00</P_14_2>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-P-13-3", "rule_version": "FA(2)", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Fa/P_14_3", "bt_reference": "BT-117",
        "summary": "KSeF 5% VAT calculation mismatch: Tax amount P_14_3 does not match statutory 5% rate applied to net base P_13_3.",
        "fix_hint": "Recalculate P_14_3 = round(P_13_3 * 0.05, 2) in Polish Złoty.",
        "sample_bad_xml": "<P_13_3>500.00</P_13_3><P_14_3>20.00</P_14_3>",
        "sample_fixed_xml": "<P_13_3>500.00</P_13_3><P_14_3>25.00</P_14_3>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-P-18A", "rule_version": "FA(2)", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Fa/P_18A", "bt_reference": "BT-11",
        "summary": "KSeF mandatory split payment mechanism: Flag P_18A required when gross total exceeds 15,000 PLN with Annex 15 goods.",
        "fix_hint": "Set <P_18A>1</P_18A> to indicate mandatory application of Polish Split Payment Mechanism (Mechanizm Podzielonej Płatności).",
        "sample_bad_xml": "<P_15>18500.00</P_15>",
        "sample_fixed_xml": "<P_15>18500.00</P_15><P_18A>1</P_18A>",
    },

    {
        "standard_slug": "ksef", "code": "KSEF-P-19", "rule_version": "FA(2)", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Fa/P_19", "bt_reference": "BT-121",
        "summary": "KSeF reverse charge validation: P_19 set to true but recipient Polish NIP or EU VAT identification is omitted.",
        "fix_hint": "Supply the buyer tax identification number in Podmiot2/DaneIdentyfikacyjne/NIP when invoking domestic reverse charge.",
        "sample_bad_xml": "<P_19>1</P_19><Podmiot2><DaneIdentyfikacyjne><BrakID>1</BrakID></DaneIdentyfikacyjne></Podmiot2>",
        "sample_fixed_xml": "<P_19>1</P_19><Podmiot2><DaneIdentyfikacyjne><NIP>5252445767</NIP></DaneIdentyfikacyjne></Podmiot2>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-KOD-URZEDU", "rule_version": "FA(2)", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Naglowek/KodUrzedu", "bt_reference": "BT-30",
        "summary": "KSeF header validation error: KodUrzedu is missing or not an authorized 4-digit Polish Tax Office directory code.",
        "fix_hint": "Populate KodUrzedu with official 4-digit Urząd Skarbowy code (e.g., 1471 for Pierwszy Mazowiecki Urząd Skarbowy).",
        "sample_bad_xml": "<Naglowek><KodUrzedu>US-WAW</KodUrzedu></Naglowek>",
        "sample_fixed_xml": "<Naglowek><KodUrzedu>1471</KodUrzedu></Naglowek>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-KOR-PRZYCZYNA", "rule_version": "FA(2)", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Fa/PrzyczynaKorekty", "bt_reference": "BT-25",
        "summary": "KSeF corrective invoice rejection: Statutory reason for correction (PrzyczynaKorekty) is missing when RodzajFaktury is KOR.",
        "fix_hint": "Provide a descriptive correction reason under Fa/PrzyczynaKorekty (e.g. 'Korekta ilościowa i rabat potransakcyjny').",
        "sample_bad_xml": "<Fa><RodzajFaktury>KOR</RodzajFaktury></Fa>",
        "sample_fixed_xml": "<Fa><RodzajFaktury>KOR</RodzajFaktury><PrzyczynaKorekty>Korekta błędu w cenie jednostkowej</PrzyczynaKorekty></Fa>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-KOR-NR-KSEF", "rule_version": "FA(2)", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Fa/DaneFaKorygowanej/NrKSeF", "bt_reference": "BT-25-1",
        "summary": "KSeF corrective reference error: Original invoice 35-character KSeF platform number format is invalid.",
        "fix_hint": "Verify 35-character alphanumeric KSeF reference structure: 10-digit NIP + 8-digit date + 6-char hex + 6-char hex + 2-char check digits.",
        "sample_bad_xml": "<DaneFaKorygowanej><NrKSeF>FV-2026-INVALID-REF</NrKSeF></DaneFaKorygowanej>",
        "sample_fixed_xml": "<DaneFaKorygowanej><NrKSeF>5252445767-20261101-12A4F8-B93E21-09</NrKSeF></DaneFaKorygowanej>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-KURS-WALUTY", "rule_version": "FA(2)", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Fa/KursWaluty", "bt_reference": "BT-110",
        "summary": "KSeF foreign currency exchange rate missing: KursWaluty mandatory when billing in EUR/USD with VAT payable in PLN.",
        "fix_hint": "Specify the official National Bank of Poland (NBP) exchange rate table conversion in Fa/KursWaluty (e.g. 4.2850).",
        "sample_bad_xml": "<Naglowek><KodWaluty>EUR</KodWaluty></Naglowek><Fa><P_15>1000.00</P_15></Fa>",
        "sample_fixed_xml": "<Naglowek><KodWaluty>EUR</KodWaluty></Naglowek><Fa><KursWaluty>4.2850</KursWaluty><P_15>1000.00</P_15></Fa>",
    },
]


def seed_flagship_part2():
    print("Connecting to database...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Fetch standard IDs
        cur.execute("SELECT id, slug, display_name FROM standards WHERE slug IN ('factur-x', 'ksef');")
        standards_by_slug = {r["slug"]: r for r in cur.fetchall()}

        for s_slug in ['factur-x', 'ksef']:
            if s_slug not in standards_by_slug:
                print(f"ERROR: Standard '{s_slug}' not found in database!")
                sys.exit(1)

        print(f"Verified standards: {list(standards_by_slug.keys())}")

        # 2. Insert or update rules
        inserted_rules = 0
        for r in FLAGSHIP_PART2_RULES:
            st = standards_by_slug[r["standard_slug"]]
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
                    is_active = TRUE,
                    updated_at = now();
                """,
                (
                    st["id"],
                    r["code"],
                    r["rule_version"],
                    r["severity"],
                    r["auto_fixable"],
                    r["fix_strategy"],
                    r["target_xpath"],
                    r["bt_reference"],
                    r["summary"],
                    r["fix_hint"],
                    r["sample_bad_xml"],
                    r["sample_fixed_xml"],
                ),
            )
            inserted_rules += 1

        conn.commit()
        print(f"-> Upserted {inserted_rules} flagship Part 2 rules.")
        # 3. Publish pSEO pages for all active rules of factur-x and ksef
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
            WHERE ec.is_active = TRUE
              AND st.slug IN ('factur-x', 'ksef');
            """
        )
        flagship_rules = cur.fetchall()

        published_pages = 0
        for r in flagship_rules:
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

When issuing electronic invoices under the **{std_name}** framework, clearance platforms (such as the French Public Invoicing Portal Chorus Pro / PPF or the Polish National e-Invoicing System KSeF) validate submitted payloads against statutory XML Schematron and schema rules.

The validation rule **`{code}`** enforces statutory requirement **`{r['bt_reference'] or 'Rule'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice generator emits invalid XML hierarchy, omits mandatory clearing parameters, fails statutory VAT rate reconciliation, or violates recipient routing specifications at `{r['target_xpath'] or 'document root'}`.

### Step-by-Step Remediation
1. **Locate Target Element**: Inspect `{r['target_xpath'] or 'the corresponding element'}` in your invoice payload.
2. **Apply Remediation**: {r['fix_hint']}
3. **Pre-Flight Validation**: Test your corrected XML with the live in-memory validator above before transmitting to production clearance endpoints.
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
                    "question": f"Can {code} be auto-fixed by InvoiceRepair?",
                    "answer": f"Yes, InvoiceRepair applies automated {r.get('fix_strategy', 'format_cast')} remediation to recover compliant XML." if r.get("auto_fixable") else "This rule requires updating source master data or public sector order references in your ERP.",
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
        print(f"-> {published_pages} Factur-X & KSeF pSEO pages published / refreshed.")

        # Total counts
        cur.execute("SELECT count(*) FROM standards;")
        total_st = cur.fetchone()["count"]
        cur.execute("SELECT count(*) FROM error_codes WHERE is_active = TRUE;")
        total_ec = cur.fetchone()["count"]
        cur.execute("SELECT count(*) FROM pseo_pages WHERE status = 'published';")
        total_pub = cur.fetchone()["count"]
        print(f"\nSUCCESS:")
        print(f"  Standards: {total_st}")
        print(f"  Active error codes: {total_ec}")
        print(f"  Total published pSEO pages: {total_pub}")

    conn.close()


if __name__ == "__main__":
    seed_flagship_part2()



