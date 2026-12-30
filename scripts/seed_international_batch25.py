#!/usr/bin/env python3
"""Batch 25: Crossing 800 URLs — Global enterprise ERPs (PeopleSoft, Sage X3, BisTrack, Ross) + Caribbean mandates (BS, BB, TT, JM) + Core Deepening."""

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

BATCH25_STANDARDS = [
    {"slug": "oracle-peoplesoft", "display_name": "Oracle PeopleSoft Financials (eSettlements)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "sage-x3", "display_name": "Sage X3 Enterprise Management", "country_code": "FR", "syntax_family": "BOTH"},
    {"slug": "epicor-bistrack", "display_name": "Epicor BisTrack Supply Chain", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "ross-erp", "display_name": "Aptean Ross ERP Process Manufacturing", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "bahamas-vat", "display_name": "Bahamas DIR Electronic Tax Portal", "country_code": "BS", "syntax_family": "BOTH"},
    {"slug": "barbados-tamis", "display_name": "Barbados BRA TAMIS e-Services", "country_code": "BB", "syntax_family": "BOTH"},
    {"slug": "trinidad-bir", "display_name": "Trinidad and Tobago BIR e-Tax", "country_code": "TT", "syntax_family": "BOTH"},
    {"slug": "jamaica-rajs", "display_name": "Jamaica TAJ RAiS e-Services (GCT)", "country_code": "JM", "syntax_family": "BOTH"},
]

BATCH25_RULES = [
    # ── Oracle PeopleSoft: Financials (eSettlements) ───────────────────
    {
        "standard_slug": "oracle-peoplesoft", "code": "PEOPLESOFT-MATCH-01", "rule_version": "9.2", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Voucher/VoucherLine/MatchedAmountVariance", "bt_reference": "BT-131",
        "summary": "PeopleSoft Payables matching failure: voucher line amount exceeds PO and receiver tolerance.",
        "fix_hint": "Align voucher line merchandise amount with the matched purchase order schedule in PeopleSoft Payables.",
        "sample_bad_xml": "<MatchedAmountVariance>25.00</MatchedAmountVariance><ToleranceRule>ZERO</ToleranceRule>",
        "sample_fixed_xml": "<MatchedAmountVariance>0.00</MatchedAmountVariance><ToleranceRule>ZERO</ToleranceRule>",
    },
    {
        "standard_slug": "oracle-peoplesoft", "code": "PEOPLESOFT-CHART-02", "rule_version": "9.2", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Voucher/VoucherLine/ChartFieldCombination/OperatingUnit", "bt_reference": "BT-19",
        "summary": "PeopleSoft ChartField combination editing error: Operating Unit or Department invalid for general ledger business unit.",
        "fix_hint": "Supply an active ChartField string combination configured in PeopleSoft Combination Editing rules.",
        "sample_bad_xml": "<ChartFieldCombination><OperatingUnit>0000</OperatingUnit></ChartFieldCombination>",
        "sample_fixed_xml": "<ChartFieldCombination><OperatingUnit>CORP_OPS_10</OperatingUnit><DeptID>10000</DeptID></ChartFieldCombination>",
    },

    # ── Sage X3: Enterprise Management ────────────────────────────────
    {
        "standard_slug": "sage-x3", "code": "SAGE-X3-DIM-01", "rule_version": "V12", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./SalesInvoice/InvoiceLine/AnalyticalDimension", "bt_reference": "BT-19",
        "summary": "Sage X3 analytical accounting validation failure: dimension pyramid balance check failed for invoice line.",
        "fix_hint": "Provide valid analytical dimension codes (CCE) for all mandatory dimension views defined on the account.",
        "sample_bad_xml": "<AnalyticalDimension/>",
        "sample_fixed_xml": "<AnalyticalDimension><DimensionType>CC</DimensionType><DimensionCode>DIR_FIN</DimensionCode></AnalyticalDimension>",
    },
    # ── Epicor BisTrack: Supply Chain ──────────────────────────────────
    {
        "standard_slug": "epicor-bistrack", "code": "BISTRACK-DELIV-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./DeliveryTicket/TicketNumber", "bt_reference": "BT-16",
        "summary": "Epicor BisTrack supply chain invoice error: signed Proof of Delivery (POD) ticket unlinked from sales order.",
        "fix_hint": "Supply the active delivery ticket number confirming physical receipt in the Epicor BisTrack yard management module.",
        "sample_bad_xml": "<DeliveryTicket/>",
        "sample_fixed_xml": "<DeliveryTicket><TicketNumber>POD-2026-99128</TicketNumber></DeliveryTicket>",
    },
    {
        "standard_slug": "epicor-bistrack", "code": "BISTRACK-SURCHARGE-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./InvoiceLine/FuelSurchargeAmount", "bt_reference": "BT-107",
        "summary": "Epicor BisTrack logistics billing exception: dynamic fuel surcharge rate calculation mismatch against regional index.",
        "fix_hint": "Recalculate FuelSurchargeAmount using the active regional Department of Energy weekly diesel price table.",
        "sample_bad_xml": "<FuelSurchargeAmount>18.50</FuelSurchargeAmount>",
        "sample_fixed_xml": "<FuelSurchargeAmount>21.00</FuelSurchargeAmount>",
    },

    # ── Aptean Ross: ERP Process Manufacturing ─────────────────────────
    {
        "standard_slug": "ross-erp", "code": "ROSS-BATCH-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ProcessLine/LotBatchNumber", "bt_reference": "BT-158",
        "summary": "Aptean Ross ERP traceability error: mandatory chemical or pharmaceutical manufacturing batch number missing.",
        "fix_hint": "Provide statutory lot/batch number in LotBatchNumber conforming to FDA/cGMP serialization regulations.",
        "sample_bad_xml": "<LotBatchNumber/>",
        "sample_fixed_xml": "<LotBatchNumber>LOT-2026-X8812</LotBatchNumber>",
    },
    {
        "standard_slug": "ross-erp", "code": "ROSS-UOM-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ProcessLine/CatchWeightVariance", "bt_reference": "BT-129",
        "summary": "Aptean Ross dual unit of measure exception: Catch Weight variance exceeds statutory packaging tolerance.",
        "fix_hint": "Align secondary invoiced weight (LBS/KGM) with primary unit quantity (Cases/Pails) in Ross Inventory Control.",
        "sample_bad_xml": "<CatchWeightVariance>12.00</CatchWeightVariance><Tolerance>2.50</Tolerance>",
        "sample_fixed_xml": "<CatchWeightVariance>0.00</CatchWeightVariance><Tolerance>2.50</Tolerance>",
    },

    # ── Bahamas: DIR Electronic Tax Portal ─────────────────────────────
    {
        "standard_slug": "bahamas-vat", "code": "BS-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/Supplier/TIN", "bt_reference": "BT-31",
        "summary": "10-digit Tax Identification Number (TIN) validation error in Bahamas Department of Inland Revenue (DIR) registry.",
        "fix_hint": "Supply the statutory 10-digit TIN assigned to the registered registrant by the Bahamas Department of Inland Revenue.",
        "sample_bad_xml": "<TIN>12345</TIN>",
        "sample_fixed_xml": "<TIN>1001234567</TIN>",
    },
    {
        "standard_slug": "bahamas-vat", "code": "BS-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Totals/TotalVAT", "bt_reference": "BT-110",
        "summary": "Value Added Tax (VAT) calculation at standard 10.00% rate does not balance with taxable supplies.",
        "fix_hint": "Recalculate TotalVAT = round(TaxableSupplies * 0.10, 2) according to the Bahamas Value Added Tax Act.",
        "sample_bad_xml": "<TotalVAT>12.00</TotalVAT>",
        "sample_fixed_xml": "<TotalVAT>10.00</TotalVAT>",
    },

    # ── Barbados: BRA TAMIS e-Services ─────────────────────────────────
    {
        "standard_slug": "barbados-tamis", "code": "BB-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VATInvoice/Supplier/TIN", "bt_reference": "BT-31",
        "summary": "13-digit TAMIS Tax Identification Number format verification check failed with Barbados Revenue Authority (BRA).",
        "fix_hint": "Provide official 13-digit TAMIS TIN (e.g. 1000-0000-00000) assigned by the Barbados Revenue Authority.",
        "sample_bad_xml": "<TIN>10001234</TIN>",
        "sample_fixed_xml": "<TIN>1000123456789</TIN>",
    },
    {
        "standard_slug": "barbados-tamis", "code": "BB-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./VATInvoice/Totals/VATAmount", "bt_reference": "BT-110",
        "summary": "Barbados standard Value Added Tax calculation at 17.50% rate does not reconcile with taxable supply base.",
        "fix_hint": "Recalculate VATAmount = round(TaxableSupplies * 0.175, 2) in accordance with the Barbados Value Added Tax Act.",
        "sample_bad_xml": "<VATAmount>15.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>17.50</VATAmount>",
    },
    {
        "standard_slug": "sage-x3", "code": "SAGE-X3-TAX-02", "rule_version": "V12", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./SalesInvoice/TaxRegime/RegimeCode", "bt_reference": "BT-151",
        "summary": "Sage X3 tax determination exception: statutory tax regime code unmapped for export sales transaction.",
        "fix_hint": "Assign the appropriate statutory tax regime code (e.g. EXPORT_NON_EU) configured in Sage X3 Tax Determination.",
        "sample_bad_xml": "<RegimeCode>UNKNOWN</RegimeCode>",
        "sample_fixed_xml": "<RegimeCode>EXPORT_TAX_FREE</RegimeCode>",
    },
    # ── Trinidad and Tobago: BIR e-Tax Portal ──────────────────────────
    {
        "standard_slug": "trinidad-bir", "code": "TT-BIR-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/Seller/BIRNumber", "bt_reference": "BT-31",
        "summary": "Board of Inland Revenue (BIR) 8-digit tax reference number verification failure in Trinidad & Tobago e-Tax.",
        "fix_hint": "Supply the official 8-digit BIR registration number issued by the Inland Revenue Division of Trinidad and Tobago.",
        "sample_bad_xml": "<BIRNumber>12345</BIRNumber>",
        "sample_fixed_xml": "<BIRNumber>10012345</BIRNumber>",
    },
    {
        "standard_slug": "trinidad-bir", "code": "TT-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Summary/VATTotal", "bt_reference": "BT-110",
        "summary": "Trinidad & Tobago Value Added Tax calculation at standard 12.50% rate does not match taxable sales total.",
        "fix_hint": "Recalculate VATTotal = round(TaxableSales * 0.125, 2) in accordance with the Value Added Tax Act of Trinidad and Tobago.",
        "sample_bad_xml": "<VATTotal>10.00</VATTotal>",
        "sample_fixed_xml": "<VATTotal>12.50</VATTotal>",
    },

    # ── Jamaica: TAJ RAiS e-Services (GCT) ─────────────────────────────
    {
        "standard_slug": "jamaica-rajs", "code": "JM-TRN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/Supplier/TRN", "bt_reference": "BT-31",
        "summary": "9-digit Taxpayer Registration Number (TRN) checksum verification failure in Tax Administration Jamaica (TAJ) registry.",
        "fix_hint": "Provide a valid 9-digit TRN assigned to the registered business by Tax Administration Jamaica.",
        "sample_bad_xml": "<TRN>12345678</TRN>",
        "sample_fixed_xml": "<TRN>100123456</TRN>",
    },
    {
        "standard_slug": "jamaica-rajs", "code": "JM-GCT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Totals/GCTAmount", "bt_reference": "BT-110",
        "summary": "General Consumption Tax (GCT) calculation at statutory 15.00% standard rate does not reconcile with taxable consideration.",
        "fix_hint": "Recalculate GCTAmount = round(TaxableAmount * 0.15, 2) in accordance with the General Consumption Tax Act of Jamaica.",
        "sample_bad_xml": "<GCTAmount>12.00</GCTAmount>",
        "sample_fixed_xml": "<GCTAmount>15.00</GCTAmount>",
    },

    # ── High-Frequency Daily Rules: Peppol & Germany Deepening ─────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R024", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:InvoiceLine/cbc:InvoicedQuantity", "bt_reference": "BT-129",
        "summary": "Each invoice line must assert an invoiced quantity (BT-129) with non-zero or positive decimal value.",
        "fix_hint": "Specify the invoiced quantity under cac:InvoiceLine/cbc:InvoicedQuantity.",
        "sample_bad_xml": "<cac:InvoiceLine><cbc:LineExtensionAmount currencyID=\"EUR\">100.00</cbc:LineExtensionAmount></cac:InvoiceLine>",
        "sample_fixed_xml": "<cac:InvoiceLine><cbc:InvoicedQuantity unitCode=\"C62\">1</cbc:InvoicedQuantity><cbc:LineExtensionAmount currencyID=\"EUR\">100.00</cbc:LineExtensionAmount></cac:InvoiceLine>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R025", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:InvoiceLine/cbc:LineExtensionAmount", "bt_reference": "BT-131",
        "summary": "Invoice line net amount must not be negative in a standard commercial tax invoice (type code 380).",
        "fix_hint": "Ensure LineExtensionAmount is zero or positive, or issue a credit note (type code 381) for negative adjustments.",
        "sample_bad_xml": "<cbc:LineExtensionAmount currencyID=\"EUR\">-50.00</cbc:LineExtensionAmount>",
        "sample_fixed_xml": "<cbc:LineExtensionAmount currencyID=\"EUR\">50.00</cbc:LineExtensionAmount>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-14", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cbc:BuyerReference", "bt_reference": "BT-10",
        "summary": "German XRechnung rule BR-DE-14: Buyer reference Leitweg-ID mandatory when recipient is a German public authority.",
        "fix_hint": "Supply the statutory Leitweg-ID assigned by the federal or state coordination agency (KoSIT).",
        "sample_bad_xml": "<cbc:BuyerReference/>",
        "sample_fixed_xml": "<cbc:BuyerReference>991-12345-12</cbc:BuyerReference>",
    },
    # ── High-Frequency Daily Rules: France, Italy, Poland, Mexico, India 
    {
        "standard_slug": "factur-x", "code": "FX-TOTAL-03", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:ChargeTotalAmount", "bt_reference": "BT-108",
        "summary": "Montant total des frais annexes du document (ChargeTotalAmount) non conforme à la somme des frais document.",
        "fix_hint": "Recalculez ChargeTotalAmount = somme de tous les montants SpecifiedTradeAllowanceCharge où ChargeIndicator=true.",
        "sample_bad_xml": "<ram:ChargeTotalAmount>25.00</ram:ChargeTotalAmount>",
        "sample_fixed_xml": "<ram:ChargeTotalAmount>30.00</ram:ChargeTotalAmount>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00448", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FatturaElettronicaBody/DatiBeniServizi/DatiRiepilogo/ImponibileImporto", "bt_reference": "BT-116",
        "summary": "ImponibileImporto nei DatiRiepilogo non coerente con la somma degli imponibili delle singole righe di dettaglio per aliquota IVA.",
        "fix_hint": "Ricalcolare ImponibileImporto = somma di tutti i PrezzoTotale delle righe associate alla medesima AliquotaIVA.",
        "sample_bad_xml": "<ImponibileImporto>950.00</ImponibileImporto>",
        "sample_fixed_xml": "<ImponibileImporto>1000.00</ImponibileImporto>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-118", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Platnosc/RachunekBankowy/NrRB", "bt_reference": "BT-84",
        "summary": "Niepoprawny format identyfikatora rachunku bankowego (NrRB): polski numer IBAN musi zawierać dokładnie 26 cyfr lub 28 znaków z prefiksem PL.",
        "fix_hint": "Podaj 26-cyfrowy rachunek bankowy zgodny ze standardem NRB bez spacji i znaków specjalnych.",
        "sample_bad_xml": "<NrRB>1234567890</NrRB>",
        "sample_fixed_xml": "<NrRB>PL10101010101010101010101010</NrRB>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40152", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cfdi:Conceptos/cfdi:Concepto/@ClaveProdServ", "bt_reference": "BT-158",
        "summary": "Si el comprobante contiene el complemento Carta Porte versión 3.0, la clave ClaveProdServ debe pertenecer a servicios de transporte.",
        "fix_hint": "Seleccionar una clave de producto/servicio de transporte válida en el catálogo c_ClaveProdServ (ej. 78101800 para transporte de carga).",
        "sample_bad_xml": "<cfdi:Concepto ClaveProdServ=\"81111508\"/>",
        "sample_fixed_xml": "<cfdi:Concepto ClaveProdServ=\"78101802\"/>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2160", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ValDtls/IgstVal", "bt_reference": "BT-110",
        "summary": "Integrated GST (IgstVal) is mandatory and CgstVal/SgstVal must be zero for inter-state supplies where Supplier State != Place of Supply.",
        "fix_hint": "Calculate IgstVal = AssVal * IgstRate / 100 and set CgstVal and SgstVal to 0.00 for inter-state supplies.",
        "sample_bad_xml": "<CgstVal>90.00</CgstVal><SgstVal>90.00</SgstVal><IgstVal>0.00</IgstVal>",
        "sample_fixed_xml": "<CgstVal>0.00</CgstVal><SgstVal>0.00</SgstVal><IgstVal>180.00</IgstVal>",
    },
    # ── High-Frequency Daily Rules: Saudi, Brazil, HIPAA, Vertex ────────
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-QR-06", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:AdditionalDocumentReference[cbc:ID='QR']/cbc:EmbeddedDocumentBinaryObject", "bt_reference": "BT-1",
        "summary": "Cryptographic ECDSA public key byte length in TLV tag 4 must be exactly 65 bytes in uncompressed SEC1 format.",
        "fix_hint": "Encode uncompressed ECDSA public key (0x04 prefix + 32-byte X + 32-byte Y) into QR tag 4.",
        "sample_bad_xml": "<cbc:EmbeddedDocumentBinaryObject>[TLV tag 4 with invalid key length]</cbc:EmbeddedDocumentBinaryObject>",
        "sample_fixed_xml": "<cbc:EmbeddedDocumentBinaryObject>[TLV tag 4 with standard 65-byte uncompressed public key]</cbc:EmbeddedDocumentBinaryObject>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-220", "rule_version": "4.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./evento/infEvento/dhEvento", "bt_reference": "BT-2",
        "summary": "Rejeição SEFAZ 220: Prazo de cancelamento superior ao limite permitido pela legislação estadual (geralmente 24 horas).",
        "fix_hint": "Emitir uma NF-e de estorno ou devolução com finalidade de ajuste (finNFe=3) caso o prazo de cancelamento tenha expirado.",
        "sample_bad_xml": "<tpEvento>110111</tpEvento><cStat>220</cStat>",
        "sample_fixed_xml": "<finNFe>3</finNFe><cStat>100</cStat>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-10", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Loop2310A/NM1/NM109", "bt_reference": "BT-31",
        "summary": "HIPAA 837 claim error: Referring provider National Provider Identifier (NPI) missing in Loop 2310A NM109.",
        "fix_hint": "Supply the referring physician's 10-digit NPI in Loop 2310A NM109 when referral is required.",
        "sample_bad_xml": "NM1*DN*1*PHYSICIAN*****XX*~",
        "sample_fixed_xml": "NM1*DN*1*PHYSICIAN*****XX*1982736450~",
    },
    {
        "standard_slug": "vertex-tax", "code": "VERTEX-FLEX-03", "rule_version": "9.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VertexEnvelope/QuotationRequest/LineItem/FlexibleFields/FlexibleNumericField", "bt_reference": "BT-158",
        "summary": "Vertex indirect tax calculation exception: flex numeric parameter value out of valid statutory range.",
        "fix_hint": "Provide a valid numeric decimal percentage or integer unit count conforming to Vertex flex rule specifications.",
        "sample_bad_xml": "<FlexibleNumericField fieldId=\"1\">-999.00</FlexibleNumericField>",
        "sample_fixed_xml": "<FlexibleNumericField fieldId=\"1\">1.00</FlexibleNumericField>",
    },
]


def seed_batch25() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 25 global ERPs & Caribbean statutory mandates...")
        for std in BATCH25_STANDARDS:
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
        print("Upserting Batch 25 error codes...")
        seeded_codes = 0
        for rule in BATCH25_RULES:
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
        print(f"-> {seeded_codes} Batch 25 error codes upserted.")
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

When transmitting an electronic document, ERP invoice voucher, or statutory tax receipt under the **{std_name}** framework, tax authorities, clearance hubs, and financial platforms validate payload syntax against statutory business rules.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice or document generator emits invalid XML/JSON structure, fails ChartField or line item reconciliations, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
    seed_batch25()


