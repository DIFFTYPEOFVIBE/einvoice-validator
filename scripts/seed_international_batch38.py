#!/usr/bin/env python3
"""Batch 38: Crossing the 1,000 Milestone! 11 Rail/Cargo/Island Standards (300 Total) + 37 Rules (1,000 Published Error Guides & 1,301 URLs)."""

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

BATCH38_STANDARDS = [
    {"slug": "bnsf-rail-edi", "display_name": "BNSF Railway Freight EDI", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "union-pacific-edi", "display_name": "Union Pacific Intermodal EDI", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "csx-transport-edi", "display_name": "CSX Transportation Rail EDI", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "norfolk-southern-edi", "display_name": "Norfolk Southern Rail Freight EDI", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "lufthansa-cargo-edi", "display_name": "Lufthansa Cargo e-AWB Freight EDI", "country_code": "DE", "syntax_family": "BOTH"},
    {"slug": "emirates-skycargo-edi", "display_name": "Emirates SkyCargo Freight EDI", "country_code": "AE", "syntax_family": "BOTH"},
    {"slug": "fedex-freight-edi", "display_name": "FedEx Freight Billing EDI", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "ird-antigua", "display_name": "Antigua & Barbuda Inland Revenue e-Tax", "country_code": "AG", "syntax_family": "BOTH"},
    {"slug": "ird-dominica", "display_name": "Dominica Inland Revenue e-Tax", "country_code": "DM", "syntax_family": "BOTH"},
    {"slug": "skn-inland-revenue", "display_name": "Saint Kitts & Nevis Inland Revenue", "country_code": "KN", "syntax_family": "BOTH"},
    {"slug": "mira-maldives", "display_name": "Maldives Inland Revenue Authority (MIRA)", "country_code": "MV", "syntax_family": "BOTH"},
]

BATCH38_RULES = [
    # ── BNSF: Railway Freight EDI ──────────────────────────────────────
    {
        "standard_slug": "bnsf-rail-edi", "code": "BNSF-EQUIP-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./RailWaybill/EquipmentDetails/RailcarInitialNumber", "bt_reference": "BT-18",
        "summary": "BNSF freight billing rejection: Railcar reporting mark initial and equipment serial number invalid or unmapped in UMLER registry.",
        "fix_hint": "Verify the railcar initial reporting marks (2-4 letters) and serial number against the official Railinc UMLER file.",
        "sample_bad_xml": "<RailcarInitialNumber>BNSF999999999</RailcarInitialNumber>",
        "sample_fixed_xml": "<RailcarInitialNumber>BNSF482910</RailcarInitialNumber>",
    },
    {
        "standard_slug": "bnsf-rail-edi", "code": "BNSF-WAYBILL-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./RailWaybill/WaybillHeader/WaybillDate", "bt_reference": "BT-2",
        "summary": "BNSF EDI 410 freight billing error: Electronic waybill date precedes the original line interchange transit timestamp.",
        "fix_hint": "Ensure WaybillDate is on or after the certified railcar interchange inspection timestamp.",
        "sample_bad_xml": "<WaybillDate>2026-12-01</WaybillDate><InterchangeDate>2026-12-20</InterchangeDate>",
        "sample_fixed_xml": "<WaybillDate>2026-12-20</WaybillDate><InterchangeDate>2026-12-20</InterchangeDate>",
    },

    # ── Union Pacific: Intermodal Rail EDI ─────────────────────────────
    {
        "standard_slug": "union-pacific-edi", "code": "UP-INTER-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./IntermodalRampBilling/GateReceipt/CutoffTime", "bt_reference": "BT-73",
        "summary": "Union Pacific intermodal ramp exception: Drayage container in-gate timestamp exceeded block train cutoff schedule.",
        "fix_hint": "Reschedule booking to the next available intermodal train corridor service window.",
        "sample_bad_xml": "<GateInTime>19:45:00</GateInTime><CutoffTime>18:00:00</CutoffTime>",
        "sample_fixed_xml": "<GateInTime>17:30:00</GateInTime><CutoffTime>18:00:00</CutoffTime>",
    },
    # ── CSX Transportation: Rail EDI ──────────────────────────────────
    {
        "standard_slug": "csx-transport-edi", "code": "CSX-STCC-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./RailFreightBill/Commodity/STCCCode", "bt_reference": "BT-158",
        "summary": "CSX freight billing rejection: Standard Transportation Commodity Code (STCC) 7-digit code invalid or unlisted.",
        "fix_hint": "Supply the registered 7-digit numeric STCC code (e.g. 2812120 for industrial chemicals) in STCCCode.",
        "sample_bad_xml": "<STCCCode>1234</STCCCode>",
        "sample_fixed_xml": "<STCCCode>2812120</STCCCode>",
    },
    {
        "standard_slug": "csx-transport-edi", "code": "CSX-JUNCTION-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./RailFreightBill/Interchange/CarrierSCAC", "bt_reference": "BT-34",
        "summary": "CSX interline settlement error: Rule 260 junction settlement connecting carrier SCAC code invalid or unmapped.",
        "fix_hint": "Provide a valid 2-4 letter carrier Standard Carrier Alpha Code (SCAC) registered with the NMFTA.",
        "sample_bad_xml": "<CarrierSCAC>1234</CarrierSCAC>",
        "sample_fixed_xml": "<CarrierSCAC>NS</CarrierSCAC>",
    },

    # ── Norfolk Southern: Rail Freight EDI ─────────────────────────────
    {
        "standard_slug": "norfolk-southern-edi", "code": "NS-WEIGHT-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./RailFreightInvoice/WeightDetails/ActualGrossWeight", "bt_reference": "BT-129",
        "summary": "Norfolk Southern track safety limit violation: Railcar actual gross weight exceeds allowable line segment weight limit.",
        "fix_hint": "Ensure ActualGrossWeight does not exceed the line track capacity (e.g. 286,000 lbs max gross weight).",
        "sample_bad_xml": "<ActualGrossWeight unit=\"LBR\">295000</ActualGrossWeight><LineWeightLimit>286000</LineWeightLimit>",
        "sample_fixed_xml": "<ActualGrossWeight unit=\"LBR\">285000</ActualGrossWeight><LineWeightLimit>286000</LineWeightLimit>",
    },
    {
        "standard_slug": "norfolk-southern-edi", "code": "NS-ROUTING-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./RailFreightInvoice/RoutingSequence/JunctionCode", "bt_reference": "BT-60",
        "summary": "Norfolk Southern interline routing exception: Junction interchange point code mismatch against Railinc ERPC directory.",
        "fix_hint": "Supply the official 5-character Rule 260 junction abbreviation (e.g. CHIGO for Chicago).",
        "sample_bad_xml": "<JunctionCode>CHI_INVALID</JunctionCode>",
        "sample_fixed_xml": "<JunctionCode>CHIGO</JunctionCode>",
    },
    {
        "standard_slug": "union-pacific-edi", "code": "UP-RATE-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./FreightInvoice/RateAuthority/AgreementNumber", "bt_reference": "BT-12",
        "summary": "Union Pacific freight rating error: Rail haulage confidential contract agreement number expired or unassigned.",
        "fix_hint": "Supply the active UP confidential contract tariff agreement code (e.g. UP-CIRC-99214).",
        "sample_bad_xml": "<AgreementNumber>EXPIRED_2024</AgreementNumber>",
        "sample_fixed_xml": "<AgreementNumber>UP-CIRC-99214</AgreementNumber>",
    },
    # ── Lufthansa Cargo: e-AWB Freight EDI ─────────────────────────────
    {
        "standard_slug": "lufthansa-cargo-edi", "code": "LH-EAWB-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./CargoXML/Waybill/SecurityStatus/ScreeningMethod", "bt_reference": "BT-158",
        "summary": "Lufthansa Cargo e-AWB rejection: IATA Cargo-XML civil aviation consignment security screening status declaration missing.",
        "fix_hint": "Include the mandatory air cargo security screening method code (e.g. XRY for X-ray equipment) in ScreeningMethod.",
        "sample_bad_xml": "<SecurityStatus status=\"SPX\" screeningMethod=\"\"/>",
        "sample_fixed_xml": "<SecurityStatus status=\"SPX\" screeningMethod=\"XRY\"/>",
    },
    {
        "standard_slug": "lufthansa-cargo-edi", "code": "LH-WEIGHT-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./CargoXML/Waybill/ChargeableWeight", "bt_reference": "BT-129",
        "summary": "Lufthansa Cargo freight rating error: Chargeable weight calculation mismatch against IATA 1:6000 volumetric ratio.",
        "fix_hint": "Set ChargeableWeight to max(GrossWeight, VolumeInCubicMeters * 167) strictly according to IATA Cargo rules.",
        "sample_bad_xml": "<GrossWeight>100.0</GrossWeight><VolumeWeight>150.0</VolumeWeight><ChargeableWeight>100.0</ChargeableWeight>",
        "sample_fixed_xml": "<GrossWeight>100.0</GrossWeight><VolumeWeight>150.0</VolumeWeight><ChargeableWeight>150.0</ChargeableWeight>",
    },

    # ── Emirates SkyCargo: Freight EDI ─────────────────────────────────
    {
        "standard_slug": "emirates-skycargo-edi", "code": "EK-ULD-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./SkyCargoInvoice/ULDDetails/ContourCode", "bt_reference": "BT-18",
        "summary": "Emirates SkyCargo aircraft loading incompatibility: ULD container contour code incompatible with booked aircraft lower deck.",
        "fix_hint": "Verify ULD container type (e.g. AKE or PMC) conforms to the aircraft cargo compartment specifications (e.g. B777F).",
        "sample_bad_xml": "<ContourCode>INCOMPATIBLE_CONTOUR</ContourCode>",
        "sample_fixed_xml": "<ContourCode>AKE_LD3</ContourCode>",
    },
    {
        "standard_slug": "emirates-skycargo-edi", "code": "EK-CUSTOMS-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./SkyCargoInvoice/CustomsManifest/PreClearanceReference", "bt_reference": "BT-17",
        "summary": "Emirates SkyCargo transit error: Dubai Customs Mirsal 2 import/transit pre-clearance declaration number unverified.",
        "fix_hint": "Include the verified Dubai Customs Mirsal declaration registration number in CustomsManifest.",
        "sample_bad_xml": "<PreClearanceReference/>",
        "sample_fixed_xml": "<PreClearanceReference>M2-2026-DXB-99214</PreClearanceReference>",
    },
    # ── FedEx Freight: LTL Billing EDI ─────────────────────────────────
    {
        "standard_slug": "fedex-freight-edi", "code": "FXF-PRO-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FreightShipment/Tracking/PRONumber", "bt_reference": "BT-18",
        "summary": "FedEx Freight progressive tracking number (PRO number) check digit invalid (modulo 7 validation failure).",
        "fix_hint": "Supply the valid 9-digit or 10-digit PRO tracking number with correct mod 7 check digit.",
        "sample_bad_xml": "<PRONumber>1234567890</PRONumber>",
        "sample_fixed_xml": "<PRONumber>1234567897</PRONumber>",
    },
    {
        "standard_slug": "fedex-freight-edi", "code": "FXF-NMFC-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./FreightShipment/LineItem/NMFCItemNumber", "bt_reference": "BT-158",
        "summary": "FedEx Freight LTL rating rejection: National Motor Freight Classification (NMFC) commodity code missing from freight bill.",
        "fix_hint": "Include the official NMFC item number (e.g. 156600 for plastic materials) and class rating.",
        "sample_bad_xml": "<NMFCItemNumber/>",
        "sample_fixed_xml": "<NMFCItemNumber class=\"70\">156600</NMFCItemNumber>",
    },

    # ── Antigua & Barbuda: Inland Revenue e-Tax ────────────────────────
    {
        "standard_slug": "ird-antigua", "code": "AG-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/Supplier/TIN", "bt_reference": "BT-31",
        "summary": "Antigua and Barbuda 7-digit Taxpayer Identification Number (TIN) validation error with Inland Revenue Department.",
        "fix_hint": "Supply the official 7-digit TIN assigned by the Antigua and Barbuda Inland Revenue Department.",
        "sample_bad_xml": "<TIN>1234</TIN>",
        "sample_fixed_xml": "<TIN>1001234</TIN>",
    },
    {
        "standard_slug": "ird-antigua", "code": "AG-ABST-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Totals/ABSTAmount", "bt_reference": "BT-110",
        "summary": "Statutory 15.00% Antigua and Barbuda Sales Tax (ABST) computation mismatch against taxable net total.",
        "fix_hint": "Recalculate ABSTAmount = round(TaxableSupplyTotal * 0.15, 2) according to the ABST Act.",
        "sample_bad_xml": "<ABSTAmount>12.00</ABSTAmount>",
        "sample_fixed_xml": "<ABSTAmount>15.00</ABSTAmount>",
    },

    # ── Dominica: Inland Revenue e-Tax ─────────────────────────────────
    {
        "standard_slug": "ird-dominica", "code": "DM-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/Supplier/TIN", "bt_reference": "BT-31",
        "summary": "Commonwealth of Dominica 7-digit Tax Identification Number (TIN) format verification failure with Inland Revenue.",
        "fix_hint": "Supply the registered 7-digit TIN assigned by the Inland Revenue Division of Dominica.",
        "sample_bad_xml": "<TIN>1234</TIN>",
        "sample_fixed_xml": "<TIN>1001234</TIN>",
    },
    {
        "standard_slug": "ird-dominica", "code": "DM-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Totals/VATAmount", "bt_reference": "BT-110",
        "summary": "Statutory 15.00% standard Dominica Value Added Tax (VAT) computation mismatch against taxable supplies.",
        "fix_hint": "Recalculate VATAmount = round(TaxableSupplyAmount * 0.15, 2) in accordance with the Dominica Value Added Tax Act.",
        "sample_bad_xml": "<VATAmount>12.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>15.00</VATAmount>",
    },

    # ── Saint Kitts & Nevis: Inland Revenue e-Tax ──────────────────────
    {
        "standard_slug": "skn-inland-revenue", "code": "KN-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/Supplier/TIN", "bt_reference": "BT-31",
        "summary": "Saint Kitts and Nevis Inland Revenue Department 6-digit to 8-digit Taxpayer Identification Number check failure.",
        "fix_hint": "Supply the registered TIN assigned by the Saint Kitts and Nevis Inland Revenue Department.",
        "sample_bad_xml": "<TIN>123</TIN>",
        "sample_fixed_xml": "<TIN>1001234</TIN>",
    },
    {
        "standard_slug": "skn-inland-revenue", "code": "KN-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Totals/VATAmount", "bt_reference": "BT-110",
        "summary": "Statutory 17.00% standard Saint Kitts and Nevis Value Added Tax (VAT) computation mismatch against taxable net total.",
        "fix_hint": "Recalculate VATAmount = round(TaxableNetTotal * 0.17, 2) according to the SKN Value Added Tax Act.",
        "sample_bad_xml": "<VATAmount>15.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>17.00</VATAmount>",
    },
    # ── Maldives: Inland Revenue Authority (MIRA) ──────────────────────
    {
        "standard_slug": "mira-maldives", "code": "MV-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/Taxpayer/TIN", "bt_reference": "BT-31",
        "summary": "Maldives Inland Revenue Authority (MIRA) 7-digit Taxpayer Identification Number format verification failure.",
        "fix_hint": "Supply the official 7-digit TIN registered with the Maldives Inland Revenue Authority.",
        "sample_bad_xml": "<TIN>1234</TIN>",
        "sample_fixed_xml": "<TIN>1001234</TIN>",
    },
    {
        "standard_slug": "mira-maldives", "code": "MV-GST-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Totals/GSTAmount", "bt_reference": "BT-110",
        "summary": "Statutory 8.00% general Goods and Services Tax (GST) computation mismatch against taxable supplies in Maldives.",
        "fix_hint": "Recalculate GSTAmount = round(TaxableSupplyTotal * 0.08, 2) in accordance with the Maldives Goods and Services Tax Act.",
        "sample_bad_xml": "<GSTAmount>6.00</GSTAmount>",
        "sample_fixed_xml": "<GSTAmount>8.00</GSTAmount>",
    },

    # ── High-Frequency Daily Rules: Peppol, Germany, France ────────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R066", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxableAmount", "bt_reference": "BT-116",
        "summary": "Tax category taxable amount (BT-116) must equal sum of line net amounts plus allowances minus charges in that tax category.",
        "fix_hint": "Recalculate TaxableAmount as sum(LineExtensionAmount) + sum(AllowanceAmount) - sum(ChargeAmount) for this tax category.",
        "sample_bad_xml": "<cac:TaxSubtotal><cbc:TaxableAmount currencyID=\"EUR\">950.00</cbc:TaxableAmount></cac:TaxSubtotal>",
        "sample_fixed_xml": "<cac:TaxSubtotal><cbc:TaxableAmount currencyID=\"EUR\">1000.00</cbc:TaxableAmount></cac:TaxSubtotal>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R067", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:InvoiceLine/cac:Item/cac:CommodityClassification/cbc:ItemClassificationCode/@listID", "bt_reference": "BT-158",
        "summary": "Item classification code list identifier (BT-158) must strictly follow an approved EN 16931 taxonomy scheme (e.g. UNSPSC or CPV).",
        "fix_hint": "Specify listID attribute as an approved code list (e.g. 'TST' for UNSPSC or 'CPV' for Common Procurement Vocabulary).",
        "sample_bad_xml": "<cbc:ItemClassificationCode>43211503</cbc:ItemClassificationCode>",
        "sample_fixed_xml": "<cbc:ItemClassificationCode listID=\"TST\">43211503</cbc:ItemClassificationCode>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-31", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:Delivery/cbc:ActualDeliveryDate", "bt_reference": "BT-72",
        "summary": "German XRechnung rule BR-DE-31: Delivery date or delivery period must be specified in the invoice header or invoice lines.",
        "fix_hint": "Supply ActualDeliveryDate (BT-72) or Delivery/InvoicePeriod (BT-73/BT-74) in the invoice payload.",
        "sample_bad_xml": "<cac:Delivery/>",
        "sample_fixed_xml": "<cac:Delivery><cbc:ActualDeliveryDate>2026-12-30</cbc:ActualDeliveryDate></cac:Delivery>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-TOTAL-08", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:DuePayableAmount", "bt_reference": "BT-115",
        "summary": "Montant net à payer (DuePayableAmount) doit être égal au total TTC moins le montant déjà payé (PrepaidAmount).",
        "fix_hint": "Recalculez DuePayableAmount = GrandTotalAmount - PrepaidAmount.",
        "sample_bad_xml": "<ram:GrandTotalAmount currencyID=\"EUR\">1200.00</ram:GrandTotalAmount><ram:PrepaidAmount currencyID=\"EUR\">200.00</ram:PrepaidAmount><ram:DuePayableAmount currencyID=\"EUR\">1200.00</ram:DuePayableAmount>",
        "sample_fixed_xml": "<ram:GrandTotalAmount currencyID=\"EUR\">1200.00</ram:GrandTotalAmount><ram:PrepaidAmount currencyID=\"EUR\">200.00</ram:PrepaidAmount><ram:DuePayableAmount currencyID=\"EUR\">1000.00</ram:DuePayableAmount>",
    },
    # ── High-Frequency Daily Rules: Italy, Poland, Mexico, India, Saudi ─
    {
        "standard_slug": "fatturapa", "code": "SDI-00466", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FatturaElettronicaHeader/CedentePrestatore/DatiAnagrafici/RegimeFiscale", "bt_reference": "BT-31",
        "summary": "RegimeFiscale non valido: deve essere valorizzato con uno dei codici ammessi dall'Agenzia delle Entrate (da RF01 a RF19).",
        "fix_hint": "Impostare RegimeFiscale con un codice valido (es: RF01 per ordinario, o RF19 per forfettario).",
        "sample_bad_xml": "<RegimeFiscale>RF00</RegimeFiscale>",
        "sample_fixed_xml": "<RegimeFiscale>RF01</RegimeFiscale>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-141", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Fa/P_14_1", "bt_reference": "BT-117",
        "summary": "Suma kwot podatku P_14_1 nie odpowiada iloczynowi podstawy opodatkowania P_13_1 i stawki podatku podstawowego 23%.",
        "fix_hint": "Przelicz P_14_1 = round(P_13_1 * 0.23, 2) zgodnie z polską ustawą o VAT.",
        "sample_bad_xml": "<P_13_1>1000.00</P_13_1><P_14_1>200.00</P_14_1>",
        "sample_fixed_xml": "<P_13_1>1000.00</P_13_1><P_14_1>230.00</P_14_1>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40165", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cfdi:Comprobante/@Sello", "bt_reference": "BT-34",
        "summary": "El sello digital Sello del comprobante fiscal no corresponde con el certificado de sello digital (CSD) reportado.",
        "fix_hint": "Regenerar la cadena original y firmar digitalmente utilizando la llave privada correspondiente al CSD activo.",
        "sample_bad_xml": "<cfdi:Comprobante Sello=\"corrupted_or_mismatched_rsa_signature\"/>",
        "sample_fixed_xml": "<cfdi:Comprobante Sello=\"valid_pkcs1_rsa_sha256_signature_hash==\"/>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2173", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ItemList/Item/HsnCd", "bt_reference": "BT-158",
        "summary": "HSN code must be at least 6 digits for taxpayers with aggregate turnover exceeding statutory threshold.",
        "fix_hint": "Provide a compliant 6-digit or 8-digit HSN commodity classification code in ItemList/Item/HsnCd.",
        "sample_bad_xml": "<HsnCd>1001</HsnCd>",
        "sample_fixed_xml": "<HsnCd>10011900</HsnCd>",
    },
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-QR-17", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AdditionalDocumentReference[cbc:ID='QR']/cbc:EmbeddedDocumentBinaryObject", "bt_reference": "BT-1",
        "summary": "QR code TLV encoding error: Length byte indicator does not match actual length of tag payload in bytes.",
        "fix_hint": "Ensure the TLV length byte of each tag (tags 1 through 9) strictly matches the byte length of its UTF-8 value.",
        "sample_bad_xml": "<cbc:EmbeddedDocumentBinaryObject>[QR with mismatched TLV tag length byte]</cbc:EmbeddedDocumentBinaryObject>",
        "sample_fixed_xml": "<cbc:EmbeddedDocumentBinaryObject>[QR with exact TLV tag length byte matching UTF-8 string]</cbc:EmbeddedDocumentBinaryObject>",
    },
    # ── High-Frequency Daily Rules: Brazil, HIPAA, Vertex, Ariba, Coupa, Tradeshift
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-247", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ide/cUF", "bt_reference": "BT-24",
        "summary": "Rejeição SEFAZ 247: Sigla da UF do emitente diverge da UF autorizadora do web service SEFAZ.",
        "fix_hint": "Alinear cUF com o código IBGE do estado do emitente (ex: 35 para SP, 33 para RJ, 31 para MG).",
        "sample_bad_xml": "<cUF>35</cUF><xNome>EMITENTE DO RIO DE JANEIRO</xNome>",
        "sample_fixed_xml": "<cUF>33</cUF><xNome>EMITENTE DO RIO DE JANEIRO</xNome>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-23", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Loop2300/CLM/CLM01", "bt_reference": "BT-1",
        "summary": "HIPAA 837 health claim rejection: Patient control number (CLM01) exceeds statutory maximum length of 20 characters.",
        "fix_hint": "Truncate the patient account identifier or claim control number in CLM01 to 20 characters or less.",
        "sample_bad_xml": "CLM*PATIENT_CONTROL_NUMBER_EXCEEDING_20_CHARS*500.00~",
        "sample_fixed_xml": "CLM*PAT-2026-992140*500.00~",
    },
    {
        "standard_slug": "vertex-tax", "code": "VERTEX-DISC-11", "rule_version": "9.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./VertexEnvelope/QuotationRequest/LineItem/Discount/DiscountAmount", "bt_reference": "BT-147",
        "summary": "Vertex indirect tax calculation mismatch: Prompt payment cash discount improperly deducted from taxable basis in gross tax state.",
        "fix_hint": "In gross tax jurisdictions, cash payment discounts do not reduce the sales tax taxable base.",
        "sample_bad_xml": "<TaxableBasis>950.00</TaxableBasis><PromptPaymentDiscount>50.00</PromptPaymentDiscount>",
        "sample_fixed_xml": "<TaxableBasis>1000.00</TaxableBasis><PromptPaymentDiscount>50.00</PromptPaymentDiscount>",
    },
    {
        "standard_slug": "ariba-cxml", "code": "ARIBA-PO-08", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cXML/Request/InvoiceDetailRequest/InvoiceDetailOrder/InvoiceDetailItem/InvoiceDetailItemReference/@requestedDeliveryDate", "bt_reference": "BT-73",
        "summary": "SAP Ariba supplier network rule rejection: Invoiced delivery date cannot be prior to the purchase order issue date.",
        "fix_hint": "Ensure requestedDeliveryDate on line item references is on or after the original PO issue date.",
        "sample_bad_xml": "<InvoiceDetailItemReference requestedDeliveryDate=\"2026-11-01T00:00:00Z\"/>",
        "sample_fixed_xml": "<InvoiceDetailItemReference requestedDeliveryDate=\"2026-12-30T00:00:00Z\"/>",
    },
    {
        "standard_slug": "coupa-cxml", "code": "COUPA-MATCH-07", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./InvoiceDetailShipping/Money", "bt_reference": "BT-115",
        "summary": "Coupa AP invoice tolerance rejection: Invoiced shipping freight charge exceeds pre-approved purchase order shipping tolerance ceiling.",
        "fix_hint": "Align InvoiceDetailShipping/Money with the shipping freight cap approved on the Coupa PO.",
        "sample_bad_xml": "<InvoiceDetailShipping><Money currency=\"USD\">250.00</Money></InvoiceDetailShipping><CoupaToleranceCap>100.00</CoupaToleranceCap>",
        "sample_fixed_xml": "<InvoiceDetailShipping><Money currency=\"USD\">100.00</Money></InvoiceDetailShipping><CoupaToleranceCap>100.00</CoupaToleranceCap>",
    },
    {
        "standard_slug": "tradeshift-network", "code": "TRADESHIFT-TAX-06", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cac:TaxScheme/cbc:ID", "bt_reference": "BT-158",
        "summary": "Tradeshift validation engine rejection: Multiple conflicting tax scheme identifiers asserted on a single invoice line item.",
        "fix_hint": "Specify exactly one statutory TaxScheme ID (e.g. 'VAT' or 'GST') per ClassifiedTaxCategory.",
        "sample_bad_xml": "<cac:ClassifiedTaxCategory><cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme><cac:TaxScheme><cbc:ID>GST</cbc:ID></cac:TaxScheme></cac:ClassifiedTaxCategory>",
        "sample_fixed_xml": "<cac:ClassifiedTaxCategory><cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme></cac:ClassifiedTaxCategory>",
    },
]


def seed_batch38() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 38 standards (300 Milestone!)...")
        for std in BATCH38_STANDARDS:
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
        print("Upserting Batch 38 error codes...")
        seeded_codes = 0
        for rule in BATCH38_RULES:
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
        print(f"-> {seeded_codes} Batch 38 error codes upserted.")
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

When transmitting an electronic document, rail freight bill, air cargo waybill, procurement order, or statutory tax invoice under the **{std_name}** framework, carrier clearinghouses, tax authorities, and enterprise ERP systems validate payload syntax against business rules.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice or document generator emits invalid XML/EDI structure, fails statutory tax agency rules, exceeds container gross mass thresholds, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
                        else f"No, {code} requires verifying your master operational, contract, or tax authority records."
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
    seed_batch38()


