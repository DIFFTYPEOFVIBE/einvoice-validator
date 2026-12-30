#!/usr/bin/env python3
"""Batch 29: Next-gen FinTech spend platforms (Brex, Ramp, Airbase, Navan) + Southern African mandates (MW, ZM, ZW, BW) + Core Deepening."""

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

BATCH29_STANDARDS = [
    {"slug": "brex-spend", "display_name": "Brex Financial OS (Card & Bill Pay)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "ramp-finance", "display_name": "Ramp Corporate Card & AP Automation", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "airbase-spend", "display_name": "Airbase Spend Management Payables", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "navan-expense", "display_name": "Navan Expense & Corporate Travel", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "mra-malawi", "display_name": "Malawi MRA Electronic Fiscal Devices", "country_code": "MW", "syntax_family": "BOTH"},
    {"slug": "zra-zambia", "display_name": "Zambia ZRA Smart Invoice Portal", "country_code": "ZM", "syntax_family": "BOTH"},
    {"slug": "zimra-zimbabwe", "display_name": "Zimbabwe ZIMRA FDMS Portal", "country_code": "ZW", "syntax_family": "BOTH"},
    {"slug": "bocra-botswana", "display_name": "Botswana BURS Electronic Tax Filing", "country_code": "BW", "syntax_family": "BOTH"},
]

BATCH29_RULES = [
    # ── Brex: Financial OS (Card & Bill Pay) ───────────────────────────
    {
        "standard_slug": "brex-spend", "code": "BREX-LIMIT-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./BillPayment/AuthorizedAmount", "bt_reference": "BT-115",
        "summary": "Brex corporate spend limit exception: bill payment authorization exceeds vendor daily disbursement threshold.",
        "fix_hint": "Adjust AuthorizedAmount to remain within the configured account daily limit or request admin approval.",
        "sample_bad_xml": "<AuthorizedAmount>150000.00</AuthorizedAmount><DailyLimit>100000.00</DailyLimit>",
        "sample_fixed_xml": "<AuthorizedAmount>100000.00</AuthorizedAmount><DailyLimit>100000.00</DailyLimit>",
    },
    {
        "standard_slug": "brex-spend", "code": "BREX-ERP-SYNC-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./AccountingMapping/SubsidiaryEntityID", "bt_reference": "BT-10",
        "summary": "Brex accounting synchronization failure: subsidiary entity mapping missing for ERP general ledger bill export.",
        "fix_hint": "Assign the statutory SubsidiaryEntityID configured in Brex accounting integration settings.",
        "sample_bad_xml": "<AccountingMapping/>",
        "sample_fixed_xml": "<AccountingMapping><SubsidiaryEntityID>SUB_US_OPERATING</SubsidiaryEntityID></AccountingMapping>",
    },

    # ── Ramp: Corporate Card & AP Automation ───────────────────────────
    {
        "standard_slug": "ramp-finance", "code": "RAMP-POLICY-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./APBill/PolicyComplianceStatus", "bt_reference": "BT-24",
        "summary": "Ramp AP matching exception: invoice line item fails strict 2-way purchase order matching policy checks.",
        "fix_hint": "Verify the invoice unit price and line quantity against the approved PO in Ramp AP before approval.",
        "sample_bad_xml": "{\"status\": \"FLAGGED\", \"reason\": \"PRICE_TOLERANCE_EXCEEDED\"}",
        "sample_fixed_xml": "{\"status\": \"APPROVED\", \"policy_verified\": true}",
    },
    # ── Airbase: Spend Management Payables ─────────────────────────────
    {
        "standard_slug": "airbase-spend", "code": "AIRBASE-PO-AMNT-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./BillLine/CommittedAmountVariance", "bt_reference": "BT-131",
        "summary": "Airbase 3-way matching error: invoice line billed amount exceeds approved purchase order commitment threshold.",
        "fix_hint": "Adjust invoice line amount or amend the approved purchase order commitment in Airbase Spend Management.",
        "sample_bad_xml": "<BilledAmount>12000.00</BilledAmount><CommittedAmount>10000.00</CommittedAmount>",
        "sample_fixed_xml": "<BilledAmount>10000.00</BilledAmount><CommittedAmount>10000.00</CommittedAmount>",
    },
    {
        "standard_slug": "airbase-spend", "code": "AIRBASE-DEPARTMENT-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./BillLine/AccountingDimensions/Department", "bt_reference": "BT-19",
        "summary": "Airbase accounting validation exception: mandatory Department tag unassigned for non-PO expense line.",
        "fix_hint": "Provide a valid departmental cost center code configured in Airbase accounting parameters.",
        "sample_bad_xml": "<AccountingDimensions/>",
        "sample_fixed_xml": "<AccountingDimensions><Department>ENGINEERING</Department></AccountingDimensions>",
    },

    # ── Navan: Expense & Corporate Travel ──────────────────────────────
    {
        "standard_slug": "navan-expense", "code": "NAVAN-POLICY-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TravelExpense/PolicyAllowanceCeiling", "bt_reference": "BT-115",
        "summary": "Navan corporate expense exception: travel booking transaction violates enterprise out-of-policy spending cap.",
        "fix_hint": "Adjust booking allowance or obtain documented travel manager policy waiver in Navan.",
        "sample_bad_xml": "<BookingRate>450.00</BookingRate><PolicyCap>350.00</PolicyCap>",
        "sample_fixed_xml": "<BookingRate>350.00</BookingRate><PolicyCap>350.00</PolicyCap>",
    },
    {
        "standard_slug": "navan-expense", "code": "NAVAN-TAX-RECLAIM-02", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./TravelExpense/ReceiptAudit/VATOpticalCheck", "bt_reference": "BT-110",
        "summary": "Navan international VAT reclaim error: optical character recognition assertion failed for statutory receipt image.",
        "fix_hint": "Re-upload a clear, uncropped copy of the official itemized hotel or travel tax invoice.",
        "sample_bad_xml": "{\"status\": \"FAILED\", \"reason\": \"RECEIPT_IMAGE_UNREADABLE\"}",
        "sample_fixed_xml": "{\"status\": \"AUDITED\", \"vat_reclaim_eligible\": true}",
    },

    # ── Malawi: MRA Electronic Fiscal Devices (EFD) ────────────────────
    {
        "standard_slug": "mra-malawi", "code": "MW-TPIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FiscalReceipt/Taxpayer/TPIN", "bt_reference": "BT-31",
        "summary": "8-digit Taxpayer Identification Number (TPIN) validation check failed with Malawi Revenue Authority (MRA).",
        "fix_hint": "Supply the official 8-digit TPIN assigned to the registered business by the Malawi Revenue Authority.",
        "sample_bad_xml": "<TPIN>12345</TPIN>",
        "sample_fixed_xml": "<TPIN>10012345</TPIN>",
    },
    {
        "standard_slug": "mra-malawi", "code": "MW-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FiscalReceipt/Summary/VATAmount", "bt_reference": "BT-110",
        "summary": "Malawi Value Added Tax calculation at statutory 16.50% standard rate does not balance with taxable supplies.",
        "fix_hint": "Recalculate VATAmount = round(TaxableSupplies * 0.165, 2) according to the Malawi Value Added Tax Act.",
        "sample_bad_xml": "<VATAmount>15.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>16.50</VATAmount>",
    },

    # ── Zambia: ZRA Smart Invoice Portal ───────────────────────────────
    {
        "standard_slug": "zra-zambia", "code": "ZM-TPIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./SmartInvoice/Seller/TPIN", "bt_reference": "BT-31",
        "summary": "10-digit TPIN format verification failure in Zambia Revenue Authority (ZRA) Smart Invoice system.",
        "fix_hint": "Provide the registered 10-digit TPIN issued to the taxpayer by the Zambia Revenue Authority.",
        "sample_bad_xml": "<TPIN>12345678</TPIN>",
        "sample_fixed_xml": "<TPIN>1001234567</TPIN>",
    },
    {
        "standard_slug": "zra-zambia", "code": "ZM-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./SmartInvoice/Totals/VATAmount", "bt_reference": "BT-110",
        "summary": "Zambian Value Added Tax calculation at statutory 16.00% rate does not reconcile with taxable supply base.",
        "fix_hint": "Recalculate VATAmount = round(TaxableSupplies * 0.16, 2) in accordance with the Zambia Value Added Tax Act.",
        "sample_bad_xml": "<VATAmount>14.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>16.00</VATAmount>",
    },
    {
        "standard_slug": "ramp-finance", "code": "RAMP-CATEGORY-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./APBill/LineItems/LineItem/AccountingCategory", "bt_reference": "BT-19",
        "summary": "Ramp general ledger mapping error: expense category unmapped to buyer accounting chart of accounts.",
        "fix_hint": "Supply an active expense category mapped to the buyer's ERP (NetSuite, QuickBooks, Sage) ledger.",
        "sample_bad_xml": "<AccountingCategory>UNMAPPED_EXPENSE</AccountingCategory>",
        "sample_fixed_xml": "<AccountingCategory>SOFTWARE_SUBSCRIPTIONS</AccountingCategory>",
    },
    # ── Zimbabwe: ZIMRA FDMS Portal ────────────────────────────────────
    {
        "standard_slug": "zimra-zimbabwe", "code": "ZW-BP-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FiscalTaxInvoice/Seller/BusinessPartnerNumber", "bt_reference": "BT-31",
        "summary": "10-digit Business Partner (BP) tax identification check failed in Zimbabwe Revenue Authority (ZIMRA) FDMS.",
        "fix_hint": "Supply the official 10-digit Business Partner (BP) number issued by the Zimbabwe Revenue Authority.",
        "sample_bad_xml": "<BusinessPartnerNumber>123456</BusinessPartnerNumber>",
        "sample_fixed_xml": "<BusinessPartnerNumber>2001234567</BusinessPartnerNumber>",
    },
    {
        "standard_slug": "zimra-zimbabwe", "code": "ZW-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FiscalTaxInvoice/Summary/VATTotal", "bt_reference": "BT-110",
        "summary": "Zimbabwe Value Added Tax calculation at statutory 15.00% standard rate does not balance with taxable supplies.",
        "fix_hint": "Recalculate VATTotal = round(TaxableSupplies * 0.15, 2) according to the Zimbabwe Value Added Tax Act.",
        "sample_bad_xml": "<VATTotal>12.00</VATTotal>",
        "sample_fixed_xml": "<VATTotal>15.00</VATTotal>",
    },

    # ── Botswana: BURS Electronic Tax Filing ───────────────────────────
    {
        "standard_slug": "bocra-botswana", "code": "BW-BURS-REF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VATReturn/FilingReferenceNumber", "bt_reference": "BT-1",
        "summary": "BURS Electronic VAT return schedule document reference unmapped or invalid in Botswana tax portal.",
        "fix_hint": "Supply the valid BURS electronic tax filing schedule reference assigned in the BURS e-Services portal.",
        "sample_bad_xml": "<FilingReferenceNumber>123</FilingReferenceNumber>",
        "sample_fixed_xml": "<FilingReferenceNumber>BURS-VAT-2026-99182</FilingReferenceNumber>",
    },
    {
        "standard_slug": "bocra-botswana", "code": "BW-BURS-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./VATReturn/Totals/StandardRatedOutputVAT", "bt_reference": "BT-110",
        "summary": "Botswana statutory 14.00% output tax reconciliation against declared domestic supplies failed.",
        "fix_hint": "Recalculate StandardRatedOutputVAT = round(StandardRatedSupplies * 0.14, 2) per BURS return rules.",
        "sample_bad_xml": "<StandardRatedOutputVAT>10.00</StandardRatedOutputVAT>",
        "sample_fixed_xml": "<StandardRatedOutputVAT>14.00</StandardRatedOutputVAT>",
    },

    # ── High-Frequency Daily Rules: Peppol & Germany Deepening ─────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R033", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cbc:Percent", "bt_reference": "BT-152",
        "summary": "Each invoice line item tax category must assert an item tax rate percentage (BT-152) unless exempt.",
        "fix_hint": "Supply the applicable tax rate percentage in cac:ClassifiedTaxCategory/cbc:Percent (e.g. 20.00).",
        "sample_bad_xml": "<cac:ClassifiedTaxCategory><cbc:ID>S</cbc:ID></cac:ClassifiedTaxCategory>",
        "sample_fixed_xml": "<cac:ClassifiedTaxCategory><cbc:ID>S</cbc:ID><cbc:Percent>20.00</cbc:Percent></cac:ClassifiedTaxCategory>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R040", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AllowanceCharge[cbc:ChargeIndicator='false']/cbc:MultiplierFactorNumeric", "bt_reference": "BT-94",
        "summary": "Document-level allowance percentage multiplier (BT-94) must be positive and not exceed 100%.",
        "fix_hint": "Set MultiplierFactorNumeric between 0 and 100 (e.g. 5.0 for 5% discount).",
        "sample_bad_xml": "<cac:AllowanceCharge><cbc:MultiplierFactorNumeric>-10.0</cbc:MultiplierFactorNumeric></cac:AllowanceCharge>",
        "sample_fixed_xml": "<cac:AllowanceCharge><cbc:MultiplierFactorNumeric>10.0</cbc:MultiplierFactorNumeric></cac:AllowanceCharge>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-19", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:InvoiceLine/cac:SubInvoiceLine/cbc:LineExtensionAmount", "bt_reference": "BT-131",
        "summary": "German XRechnung sub-invoice line net amount must equal item unit price multiplied by sub-line quantity.",
        "fix_hint": "Recalculate SubInvoiceLine/LineExtensionAmount = round(SubQuantity * UnitPrice, 2).",
        "sample_bad_xml": "<cac:SubInvoiceLine><cbc:LineExtensionAmount currencyID=\"EUR\">110.00</cbc:LineExtensionAmount></cac:SubInvoiceLine>",
        "sample_fixed_xml": "<cac:SubInvoiceLine><cbc:LineExtensionAmount currencyID=\"EUR\">100.00</cbc:LineExtensionAmount></cac:SubInvoiceLine>",
    },
    # ── High-Frequency Daily Rules: France, Italy, Poland, Mexico, India 
    {
        "standard_slug": "factur-x", "code": "FX-DELIV-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ram:ApplicableHeaderTradeDelivery/ram:ActualDeliverySupplyChainEvent/ram:OccurrenceDateTime/udt:DateTimeString", "bt_reference": "BT-72",
        "summary": "Date de livraison réelle ou période de prestation obligatoire pour les livraisons de biens corporels.",
        "fix_hint": "Renseignez la date effective de livraison au format YYYYMMDD dans OccurrenceDateTime.",
        "sample_bad_xml": "<ram:ActualDeliverySupplyChainEvent/>",
        "sample_fixed_xml": "<ram:ActualDeliverySupplyChainEvent><ram:OccurrenceDateTime><udt:DateTimeString format=\"102\">20261229</udt:DateTimeString></ram:OccurrenceDateTime></ram:ActualDeliverySupplyChainEvent>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00452", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FatturaElettronicaBody/DatiGenerali/DatiGeneraliDocumento/DatiRitenuta/TipoRitenuta", "bt_reference": "BT-118",
        "summary": "TipoRitenuta non ammesso o incongruente per il tipo documento fattura verso la Pubblica Amministrazione.",
        "fix_hint": "Specificare il tipo di ritenuta corretto (RT01 ritenuta IRPEF per persone fisiche, RT02 per IRES persone giuridiche).",
        "sample_bad_xml": "<TipoRitenuta>RT03</TipoRitenuta>",
        "sample_fixed_xml": "<TipoRitenuta>RT01</TipoRitenuta>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-126", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Fa/FaZaliczkowa", "bt_reference": "BT-25",
        "summary": "Brak wymaganego węzła FaZaliczkowa dla faktury końcowej rozliczającej wcześniejsze płatności zaliczkowe.",
        "fix_hint": "Podaj numery KSeF wcześniejszych faktur zaliczkowych w węźle Fa/FaZaliczkowa/NrFaZaliczkowej.",
        "sample_bad_xml": "<Fa><P_1>2026-12-29</P_1></Fa>",
        "sample_fixed_xml": "<Fa><P_1>2026-12-29</P_1><FaZaliczkowa><NrFaZaliczkowej>5250000000-20261115-1234567890AB-01</NrFaZaliczkowej></FaZaliczkowa></Fa>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40156", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cfdi:Comprobante/@Total", "bt_reference": "BT-112",
        "summary": "Si el atributo TipoDeComprobante es 'T' (Traslado), el campo Total debe ser exactamente igual a 0.",
        "fix_hint": "Fijar Total='0' y SubTotal='0' para todos los comprobantes fiscales de tipo Traslado (Carta Porte).",
        "sample_bad_xml": "<cfdi:Comprobante TipoDeComprobante=\"T\" Total=\"500.00\" SubTotal=\"500.00\"/>",
        "sample_fixed_xml": "<cfdi:Comprobante TipoDeComprobante=\"T\" Total=\"0\" SubTotal=\"0\"/>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2164", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ItemList/Qty", "bt_reference": "BT-129",
        "summary": "Item quantity (Qty) cannot be zero or negative for merchandise supply line items with positive taxable amount.",
        "fix_hint": "Provide a positive decimal quantity in Qty for all invoiced goods and taxable services.",
        "sample_bad_xml": "<AssAmt>5000.00</AssAmt><Qty>0</Qty>",
        "sample_fixed_xml": "<AssAmt>5000.00</AssAmt><Qty>1.00</Qty>",
    },
    # ── High-Frequency Daily Rules: Saudi, Brazil, HIPAA, Vertex ────────
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-QR-10", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:ID", "bt_reference": "BT-118",
        "summary": "ZATCA tax category code must be either 'S' (Standard 15%) or 'Z' (Zero-rated) in accordance with KSA VAT laws.",
        "fix_hint": "Specify valid ZATCA tax category code 'S' (standard rated), 'Z' (zero rated), or 'E' (exempt).",
        "sample_bad_xml": "<cbc:ID>TAX_STD</cbc:ID>",
        "sample_fixed_xml": "<cbc:ID>S</cbc:ID>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-234", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./transp/transporta/IE", "bt_reference": "BT-48",
        "summary": "Rejeição SEFAZ 234: IE do transportador não informada para frete interestadual sujeito a ICMS sobre transporte.",
        "fix_hint": "Informar a Inscrição Estadual válida do transportador na tag transporta/IE ou indicar 'ISENTO'.",
        "sample_bad_xml": "<transporta><xNome>TRANSPORTADORA</xNome></transporta>",
        "sample_fixed_xml": "<transporta><xNome>TRANSPORTADORA</xNome><IE>ISENTO</IE></transporta>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-14", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Loop2010BA/DMG/DMG03", "bt_reference": "BT-48",
        "summary": "HIPAA 837 health claim rejection: Patient gender code (DMG03) missing or invalid (M, F, or U required).",
        "fix_hint": "Supply valid patient gender code (M for Male, F for Female, U for Unknown) in Loop 2010BA DMG03.",
        "sample_bad_xml": "DMG*D8*19800101*X~",
        "sample_fixed_xml": "DMG*D8*19800101*M~",
    },
    {
        "standard_slug": "vertex-tax", "code": "VERTEX-GEO-02", "rule_version": "9.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VertexEnvelope/QuotationRequest/LineItem/Destination/PostalCode", "bt_reference": "BT-55",
        "summary": "Vertex address cleansing error: destination postal code does not match statutory city name boundaries.",
        "fix_hint": "Ensure destination city name and 5-digit ZIP code match official USPS / international postal directory.",
        "sample_bad_xml": "<City>SAN FRANCISCO</City><PostalCode>90210</PostalCode>",
        "sample_fixed_xml": "<City>BEVERLY HILLS</City><PostalCode>90210</PostalCode>",
    },
]


def seed_batch29() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 29 FinTech spend platforms & Southern African mandates...")
        for std in BATCH29_STANDARDS:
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
        print("Upserting Batch 29 error codes...")
        seeded_codes = 0
        for rule in BATCH29_RULES:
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
        print(f"-> {seeded_codes} Batch 29 error codes upserted.")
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

When transmitting an electronic document, corporate card settlement, or statutory tax voucher under the **{std_name}** framework, tax authorities, clearance hubs, and financial platforms validate payload syntax against statutory business rules.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice or document generator emits invalid XML/JSON structure, fails corporate card spend policies, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

### Step-by-Step Remediation
1. **Locate the Target Element**: Inspect `{r['target_xpath'] or 'the corresponding element'}` in your document payload.
2. **Apply the Fix**: {r['fix_hint']}
3. **Pre-Flight Validation**: Test your repaired payload with the live in-memory checker above before transmitting to the clearance or ERP endpoint.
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
    seed_batch29()


