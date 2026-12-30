#!/usr/bin/env python3
"""Batch 27: Mainstream SMB & accounting engines (Dynamics NAV, Sage 50, Xero, QuickBooks) + South Asian mandates (LK, NP, BD, BB) + Core Deepening."""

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

BATCH27_STANDARDS = [
    {"slug": "microsoft-nav", "display_name": "Microsoft Dynamics NAV / Business Central", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "sage-50-cloud", "display_name": "Sage 50cloud Accounts", "country_code": "GB", "syntax_family": "BOTH"},
    {"slug": "xero-einvoice", "display_name": "Xero e-Invoicing (Peppol B2B)", "country_code": "NZ", "syntax_family": "UBL"},
    {"slug": "quickbooks-online", "display_name": "Intuit QuickBooks Online e-Invoicing", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "bra-barbados", "display_name": "Barbados BRA TAMIS e-Tax Filing", "country_code": "BB", "syntax_family": "BOTH"},
    {"slug": "sri-srilanka", "display_name": "Sri Lanka RAMIS IRD e-Services", "country_code": "LK", "syntax_family": "BOTH"},
    {"slug": "ird-nepal", "display_name": "Nepal IRD Central Billing Monitoring", "country_code": "NP", "syntax_family": "BOTH"},
    {"slug": "nbr-bangladesh", "display_name": "Bangladesh NBR Mushak e-VAT Portal", "country_code": "BD", "syntax_family": "BOTH"},
]

BATCH27_RULES = [
    # ── Microsoft Dynamics: NAV / Business Central ─────────────────────
    {
        "standard_slug": "microsoft-nav", "code": "NAV-VAT-ENTRY-01", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./PurchaseLine/VATPostingSetup/VATBusPostingGroup", "bt_reference": "BT-151",
        "summary": "Dynamics Business Central posting error: VAT Posting Setup combination invalid for VAT Bus. Posting Group and Prod. Group.",
        "fix_hint": "Supply a valid VAT Posting Setup combination configured in Business Central VAT Setup tables.",
        "sample_bad_xml": "<VATBusPostingGroup>DOMESTIC</VATBusPostingGroup><VATProdPostingGroup>UNKNOWN</VATProdPostingGroup>",
        "sample_fixed_xml": "<VATBusPostingGroup>DOMESTIC</VATBusPostingGroup><VATProdPostingGroup>STANDARD</VATProdPostingGroup>",
    },
    {
        "standard_slug": "microsoft-nav", "code": "NAV-DIM-VAL-02", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./PurchaseLine/DimensionSetEntry/DimensionValueCode", "bt_reference": "BT-19",
        "summary": "Dynamics NAV dimension block: Global Dimension 1 (Department) or 2 (Project) code unmapped or blocked.",
        "fix_hint": "Provide an active dimension value code matching the Business Central Dimension Value master table.",
        "sample_bad_xml": "<DimensionValueCode>BLOCKED_DEPT</DimensionValueCode>",
        "sample_fixed_xml": "<DimensionValueCode>DEPT_SALES</DimensionValueCode>",
    },

    # ── Sage: 50cloud Accounts ─────────────────────────────────────────
    {
        "standard_slug": "sage-50-cloud", "code": "SAGE50-TAX-CODE-01", "rule_version": "v30", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./SalesInvoiceLine/TaxCode", "bt_reference": "BT-151",
        "summary": "Sage 50cloud VAT rate exception: tax code T1 (20.00% standard) or T9 (non-vatable) syntax mismatch.",
        "fix_hint": "Map invoice line tax code to standard Sage 50 tax codes (T0 zero-rated, T1 standard 20%, T9 non-vatable).",
        "sample_bad_xml": "<TaxCode>UNKNOWN</TaxCode>",
        "sample_fixed_xml": "<TaxCode>T1</TaxCode>",
    },
    # ── Xero: e-Invoicing (Peppol B2B) ─────────────────────────────────
    {
        "standard_slug": "xero-einvoice", "code": "XERO-PEPPOL-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Contact/EndpointIdentifier", "bt_reference": "BT-49",
        "summary": "Xero e-invoicing transmission error: recipient organization Peppol participant identifier unlinked in Xero network.",
        "fix_hint": "Supply the contact's Peppol endpoint (e.g. 0151:123456789 for Australia ABN, 0088 for GLN) in Xero contact settings.",
        "sample_bad_xml": "<EndpointIdentifier>UNLINKED_CONTACT</EndpointIdentifier>",
        "sample_fixed_xml": "<EndpointIdentifier schemeID=\"0151\">12345678901</EndpointIdentifier>",
    },
    {
        "standard_slug": "xero-einvoice", "code": "XERO-ACC-TYPE-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./LineItem/AccountCode", "bt_reference": "BT-19",
        "summary": "Xero bills import failure: line item general ledger account code does not exist in organizational chart of accounts.",
        "fix_hint": "Provide a valid active account code (e.g. 200 for sales, 400 for advertising) configured in Xero.",
        "sample_bad_xml": "<AccountCode>9999</AccountCode>",
        "sample_fixed_xml": "<AccountCode>200</AccountCode>",
    },

    # ── Intuit: QuickBooks Online e-Invoicing ──────────────────────────
    {
        "standard_slug": "quickbooks-online", "code": "QBO-TAX-AGENCY-01", "rule_version": "V3", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./TxnTaxDetail/TaxLine/TaxLineDetail/TaxRateRef", "bt_reference": "BT-151",
        "summary": "QuickBooks Online automated sales tax error: TaxRateRef or TaxCodeRef missing on taxable sales transaction.",
        "fix_hint": "Specify the statutory TaxRateRef or enable QuickBooks Automated Sales Tax (AST) geolocation lookup.",
        "sample_bad_xml": "<TaxLineDetail/>",
        "sample_fixed_xml": "<TaxLineDetail><TaxRateRef name=\"State Tax\">1</TaxRateRef></TaxLineDetail>",
    },
    {
        "standard_slug": "quickbooks-online", "code": "QBO-ITEM-CLASS-02", "rule_version": "V3", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Line/SalesItemLineDetail/ClassRef", "bt_reference": "BT-19",
        "summary": "QuickBooks Online tracking error: mandatory ClassRef unassigned for enterprise division tracking.",
        "fix_hint": "Assign an active ClassRef name or internal ID when class tracking is set to required in QBO preferences.",
        "sample_bad_xml": "<SalesItemLineDetail/>",
        "sample_fixed_xml": "<SalesItemLineDetail><ClassRef name=\"Commercial Sales\">100000001</ClassRef></SalesItemLineDetail>",
    },

    # ── Barbados: BRA TAMIS e-Tax Filing ───────────────────────────────
    {
        "standard_slug": "bra-barbados", "code": "BRA-BB-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VATReturn/Taxpayer/TIN", "bt_reference": "BT-31",
        "summary": "13-digit TAMIS Tax Identification Number format check failed with Barbados Revenue Authority (BRA) portal.",
        "fix_hint": "Supply the official 13-digit TAMIS TIN (format: 1000-0000-00000) assigned by the Barbados Revenue Authority.",
        "sample_bad_xml": "<TIN>1000123</TIN>",
        "sample_fixed_xml": "<TIN>1000123456789</TIN>",
    },
    {
        "standard_slug": "bra-barbados", "code": "BRA-BB-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./VATReturn/Summary/OutputTax", "bt_reference": "BT-110",
        "summary": "Barbados standard Value Added Tax calculation at statutory 17.50% rate does not reconcile with taxable supply base.",
        "fix_hint": "Recalculate OutputTax = round(TaxableSupplies * 0.175, 2) in accordance with the Barbados Value Added Tax Act.",
        "sample_bad_xml": "<OutputTax>15.00</OutputTax>",
        "sample_fixed_xml": "<OutputTax>17.50</OutputTax>",
    },

    # ── Sri Lanka: RAMIS IRD e-Services ────────────────────────────────
    {
        "standard_slug": "sri-srilanka", "code": "LK-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/Supplier/TIN", "bt_reference": "BT-31",
        "summary": "9-digit Taxpayer Identification Number format verification check failed with Inland Revenue Department (IRD) Sri Lanka.",
        "fix_hint": "Provide the registered 9-digit TIN issued by the Inland Revenue Department of Sri Lanka.",
        "sample_bad_xml": "<TIN>12345</TIN>",
        "sample_fixed_xml": "<TIN>100123456</TIN>",
    },
    {
        "standard_slug": "sri-srilanka", "code": "LK-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Totals/VATAmount", "bt_reference": "BT-110",
        "summary": "Sri Lankan Value Added Tax calculation at statutory 18.00% standard rate does not balance with taxable supplies.",
        "fix_hint": "Recalculate VATAmount = round(TaxableValue * 0.18, 2) according to the Sri Lanka Value Added Tax Act.",
        "sample_bad_xml": "<VATAmount>15.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>18.00</VATAmount>",
    },
    {
        "standard_slug": "sage-50-cloud", "code": "SAGE50-NOMINAL-02", "rule_version": "v30", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./SalesInvoiceLine/NominalCode", "bt_reference": "BT-19",
        "summary": "Sage 50 general ledger error: 4-digit nominal ledger account code unmapped in chart of accounts.",
        "fix_hint": "Supply a valid 4-digit nominal code (e.g. 4000 for sales, 5000 for materials) defined in Sage 50.",
        "sample_bad_xml": "<NominalCode>123</NominalCode>",
        "sample_fixed_xml": "<NominalCode>4000</NominalCode>",
    },
    # ── Nepal: IRD Central Billing Monitoring (CBMS) ───────────────────
    {
        "standard_slug": "ird-nepal", "code": "NP-PAN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./BillingDocument/Seller/PAN", "bt_reference": "BT-31",
        "summary": "9-digit Permanent Account Number (PAN) validation failure with Inland Revenue Department (IRD) Nepal registry.",
        "fix_hint": "Supply the registered 9-digit PAN issued to the business entity by the Inland Revenue Department of Nepal.",
        "sample_bad_xml": "<PAN>12345</PAN>",
        "sample_fixed_xml": "<PAN>300123456</PAN>",
    },
    {
        "standard_slug": "ird-nepal", "code": "NP-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./BillingDocument/Summary/VATAmount", "bt_reference": "BT-110",
        "summary": "Nepal Value Added Tax calculation at statutory 13.00% rate does not match taxable billing amount.",
        "fix_hint": "Recalculate VATAmount = round(TaxableAmount * 0.13, 2) in accordance with the Value Added Tax Act of Nepal.",
        "sample_bad_xml": "<VATAmount>10.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>13.00</VATAmount>",
    },

    # ── Bangladesh: NBR Mushak e-VAT Portal ────────────────────────────
    {
        "standard_slug": "nbr-bangladesh", "code": "BD-BIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./MushakInvoice/Supplier/BIN", "bt_reference": "BT-31",
        "summary": "Business Identification Number (BIN) 9-digit or 13-digit format check failed in NBR Mushak e-VAT system.",
        "fix_hint": "Provide the official 9-digit or 13-digit BIN registered with the National Board of Revenue of Bangladesh.",
        "sample_bad_xml": "<BIN>1234</BIN>",
        "sample_fixed_xml": "<BIN>0001234560101</BIN>",
    },
    {
        "standard_slug": "nbr-bangladesh", "code": "BD-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./MushakInvoice/Summary/VATAmount", "bt_reference": "BT-110",
        "summary": "Bangladesh standard Value Added Tax calculation at 15.00% rate does not balance with taxable supplies.",
        "fix_hint": "Recalculate VATAmount = round(TaxableSupplies * 0.15, 2) according to the Value Added Tax and Supplementary Duty Act of Bangladesh.",
        "sample_bad_xml": "<VATAmount>12.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>15.00</VATAmount>",
    },

    # ── High-Frequency Daily Rules: Peppol & Germany Deepening ─────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R028", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:InvoiceLine/cbc:LineExtensionAmount", "bt_reference": "BT-131",
        "summary": "LineExtensionAmount must equal (InvoicedQuantity * ItemPrice) when no line allowances or charges are applied.",
        "fix_hint": "Recalculate LineExtensionAmount = round(InvoicedQuantity * (PriceAmount / BaseQuantity), 2).",
        "sample_bad_xml": "<cbc:LineExtensionAmount currencyID=\"EUR\">105.00</cbc:LineExtensionAmount>",
        "sample_fixed_xml": "<cbc:LineExtensionAmount currencyID=\"EUR\">100.00</cbc:LineExtensionAmount>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R030", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:InvoiceLine/cbc:ID", "bt_reference": "BT-126",
        "summary": "Each invoice line must assert an invoice line identifier (BT-126) unique within the invoice document.",
        "fix_hint": "Provide a sequential line number (e.g. 1, 2, 3) under cac:InvoiceLine/cbc:ID.",
        "sample_bad_xml": "<cac:InvoiceLine><cbc:LineExtensionAmount currencyID=\"EUR\">50.00</cbc:LineExtensionAmount></cac:InvoiceLine>",
        "sample_fixed_xml": "<cac:InvoiceLine><cbc:ID>1</cbc:ID><cbc:LineExtensionAmount currencyID=\"EUR\">50.00</cbc:LineExtensionAmount></cac:InvoiceLine>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-16", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:PaymentTerms/cbc:Note", "bt_reference": "BT-20",
        "summary": "German XRechnung rule BR-DE-16: Payment terms text must not contain prohibited HTML formatting tags or executable script.",
        "fix_hint": "Strip all HTML tags (<p>, <br>, <b>, etc.) and provide plain-text payment terms under PaymentTerms/Note.",
        "sample_bad_xml": "<cac:PaymentTerms><cbc:Note><b>Zahlbar sofort</b></cbc:Note></cac:PaymentTerms>",
        "sample_fixed_xml": "<cac:PaymentTerms><cbc:Note>Zahlbar sofort</cbc:Note></cac:PaymentTerms>",
    },
    # ── High-Frequency Daily Rules: France, Italy, Poland, Mexico, India 
    {
        "standard_slug": "factur-x", "code": "FX-ITEM-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./ram:IncludedSupplyChainTradeLineItem/ram:SpecifiedTradeProduct/ram:Name", "bt_reference": "BT-153",
        "summary": "Nom ou désignation de l'article (ram:Name) obligatoire pour chaque ligne de facture Factur-X / Chorus Pro.",
        "fix_hint": "Renseignez la description commerciale ou la désignation de l'article dans SpecifiedTradeProduct/Name.",
        "sample_bad_xml": "<ram:SpecifiedTradeProduct><ram:SellerAssignedID>ART-01</ram:SellerAssignedID></ram:SpecifiedTradeProduct>",
        "sample_fixed_xml": "<ram:SpecifiedTradeProduct><ram:SellerAssignedID>ART-01</ram:SellerAssignedID><ram:Name>Prestation de support informatique</ram:Name></ram:SpecifiedTradeProduct>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00450", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FatturaElettronicaBody/DatiBeniServizi/DatiRiepilogo/AliquotaIVA", "bt_reference": "BT-118",
        "summary": "AliquotaIVA maggiore di zero su operazione riepilogata con codice Natura N1, N2, N3, N4, N5, N6 o N7 (non imponibile).",
        "fix_hint": "Impostare AliquotaIVA a 0.00 ogni volta che la riga o il riepilogo presenta un codice di esenzione/esclusione Natura.",
        "sample_bad_xml": "<AliquotaIVA>22.00</AliquotaIVA><Natura>N4</Natura>",
        "sample_fixed_xml": "<AliquotaIVA>0.00</AliquotaIVA><Natura>N4</Natura>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-122", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Naglowek/DataWytworzeniaFa", "bt_reference": "BT-2",
        "summary": "Niepoprawny format znacznika czasu DataWytworzeniaFa w nagłówku faktury KSeF (wymagany format ISO 8601 UTC).",
        "fix_hint": "Podaj datę i czas wytworzenia faktury w pełnym formacie ISO 8601 (np. YYYY-MM-DDTHH:MM:SSZ).",
        "sample_bad_xml": "<DataWytworzeniaFa>2026-12-29</DataWytworzeniaFa>",
        "sample_fixed_xml": "<DataWytworzeniaFa>2026-12-29T12:00:00Z</DataWytworzeniaFa>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40154", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cfdi:Comprobante/@Total", "bt_reference": "BT-112",
        "summary": "El valor del campo Total no puede ser negativo cuando el atributo TipoDeComprobante es 'I' (Ingreso) o 'E' (Egreso).",
        "fix_hint": "Asegurar que el Total del comprobante CFDI sea mayor o igual a cero.",
        "sample_bad_xml": "<cfdi:Comprobante TipoDeComprobante=\"I\" Total=\"-100.00\"/>",
        "sample_fixed_xml": "<cfdi:Comprobante TipoDeComprobante=\"I\" Total=\"100.00\"/>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2162", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ValDtls/TotVal", "bt_reference": "BT-112",
        "summary": "Total invoice value (TotVal) variance exceeds ₹1 rounding tolerance against AssVal + Taxes + Charges - Discount.",
        "fix_hint": "Recalculate TotVal ensuring total matches exact sum of taxable values and tax subtotals within ±1.00 INR.",
        "sample_bad_xml": "<AssVal>1000.00</AssVal><IgstVal>180.00</IgstVal><TotVal>1200.00</TotVal>",
        "sample_fixed_xml": "<AssVal>1000.00</AssVal><IgstVal>180.00</IgstVal><TotVal>1180.00</TotVal>",
    },
    # ── High-Frequency Daily Rules: Saudi, Brazil, HIPAA, Vertex ────────
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-QR-08", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AdditionalDocumentReference[cbc:ID='QR']/cbc:EmbeddedDocumentBinaryObject", "bt_reference": "BT-31",
        "summary": "Supplier VAT registration number in QR code tag 2 does not strictly match PartyTaxScheme/CompanyID in invoice XML.",
        "fix_hint": "Ensure the 15-digit VAT number (starting and ending with 3) encoded in QR tag 2 is identical to the XML supplier VAT ID.",
        "sample_bad_xml": "<cbc:EmbeddedDocumentBinaryObject>[QR Tag 2 mismatch]</cbc:EmbeddedDocumentBinaryObject>",
        "sample_fixed_xml": "<cbc:EmbeddedDocumentBinaryObject>[QR Tag 2 synchronized with CompanyID]</cbc:EmbeddedDocumentBinaryObject>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-230", "rule_version": "4.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./infNFe/emit/IE", "bt_reference": "BT-31",
        "summary": "Rejeição SEFAZ 230: Inscrição Estadual (IE) do emitente não cadastrada ou em situação irregular perante o fisco estadual.",
        "fix_hint": "Regularizar a situação cadastral da empresa no Sintegra / Cadastro Centralizado de Contribuintes da SEFAZ.",
        "sample_bad_xml": "<emit><IE>000000000000</IE></emit>",
        "sample_fixed_xml": "<emit><IE>110042490114</IE></emit>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-12", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Loop2310C/NM1/NM109", "bt_reference": "BT-55",
        "summary": "HIPAA 837 claim error: Service facility location NPI missing or invalid in Loop 2310C NM1 segment.",
        "fix_hint": "Provide the 10-digit National Provider Identifier (NPI) of the location where services were rendered.",
        "sample_bad_xml": "NM1*FA*2*CLINIC*****XX*~",
        "sample_fixed_xml": "NM1*FA*2*CLINIC*****XX*1293847561~",
    },
    {
        "standard_slug": "vertex-tax", "code": "VERTEX-TAX-04", "rule_version": "9.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VertexEnvelope/QuotationRequest/LineItem/PostingDate", "bt_reference": "BT-2",
        "summary": "Vertex indirect tax engine error: invoice line transaction date falls outside effective date range of statutory tax ruleset.",
        "fix_hint": "Align PostingDate or OrderDate with current tax update release dates in Vertex Central.",
        "sample_bad_xml": "<PostingDate>2010-01-01</PostingDate>",
        "sample_fixed_xml": "<PostingDate>2026-12-29</PostingDate>",
    },
]


def seed_batch27() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 27 SMB & accounting engines & South Asian mandates...")
        for std in BATCH27_STANDARDS:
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
        print("Upserting Batch 27 error codes...")
        seeded_codes = 0
        for rule in BATCH27_RULES:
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
        print(f"-> {seeded_codes} Batch 27 error codes upserted.")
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

When transmitting an electronic document, accounting entry, or statutory tax voucher under the **{std_name}** framework, tax authorities, clearance portals, and financial platforms validate payload syntax against statutory business rules.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice or document generator emits invalid XML/JSON structure, fails account dimension validations, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
    seed_batch27()


