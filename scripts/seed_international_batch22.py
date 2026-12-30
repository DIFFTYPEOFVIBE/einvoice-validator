#!/usr/bin/env python3
"""Batch 22: Crossing 700 URLs — Tier-1 ERPs (Oracle, Workday, Infor, Epicor) + Central America/Caribbean mandates (HN, SV, NI, DO) + Core Deepening."""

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

BATCH22_STANDARDS = [
    {"slug": "oracle-fusion", "display_name": "Oracle Fusion Cloud Payables", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "workday-procure", "display_name": "Workday Financial Management Procurement", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "infor-ln", "display_name": "Infor LN CloudSuite Industrial", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "epicor-kinetic", "display_name": "Epicor Kinetic ERP AP Automation", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "sat-honduras", "display_name": "Honduras SAR Factura Electrónica", "country_code": "HN", "syntax_family": "BOTH"},
    {"slug": "mh-elsalvador", "display_name": "El Salvador MH Factura Electrónica (DTE)", "country_code": "SV", "syntax_family": "BOTH"},
    {"slug": "dgi-nicaragua", "display_name": "Nicaragua DGI Factura Electrónica", "country_code": "NI", "syntax_family": "BOTH"},
    {"slug": "dgii-rd", "display_name": "Dominican Republic DGII e-CF Factura", "country_code": "DO", "syntax_family": "BOTH"},
]

BATCH22_RULES = [
    # ── Oracle Fusion Cloud: Payables ──────────────────────────────────
    {
        "standard_slug": "oracle-fusion", "code": "ORACLE-MATCH-01", "rule_version": "24B", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./InvoiceLines/InvoiceLine/MatchingVariance", "bt_reference": "BT-129",
        "summary": "Oracle Payables 4-way matching failure: invoice line quantity or price variance exceeds PO tolerance threshold.",
        "fix_hint": "Align invoiced quantity and unit price with approved receipt and inspection status in Oracle Cloud Procurement.",
        "sample_bad_xml": "<MatchingVariance>10.00</MatchingVariance><Tolerance>2.00</Tolerance>",
        "sample_fixed_xml": "<MatchingVariance>0.00</MatchingVariance><Tolerance>2.00</Tolerance>",
    },
    {
        "standard_slug": "oracle-fusion", "code": "ORACLE-DIST-02", "rule_version": "24B", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./InvoiceLines/InvoiceLine/InvoiceDistributions/AccountingCombination", "bt_reference": "BT-19",
        "summary": "Oracle GL accounting distribution error: chart of accounts segment combination invalid or closed.",
        "fix_hint": "Supply an active, valid GL accounting combination code conforming to the enterprise chart of accounts structure.",
        "sample_bad_xml": "<AccountingCombination>01-000-0000-0000</AccountingCombination>",
        "sample_fixed_xml": "<AccountingCombination>01-100-5200-0000</AccountingCombination>",
    },

    # ── Workday: Financial Management Procurement ──────────────────────
    {
        "standard_slug": "workday-procure", "code": "WORKDAY-SUPP-01", "rule_version": "2026R1", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Supplier_Invoice_Data/Supplier_Reference/ID[@type='Supplier_ID']", "bt_reference": "BT-31",
        "summary": "Workday AP integration rejection: supplier reference ID inactive or unmapped in Workday tenant.",
        "fix_hint": "Verify the Supplier_ID reference matches the active vendor master record in Workday Financial Management.",
        "sample_bad_xml": "<ID type=\"Supplier_ID\">SUPP_UNKNOWN</ID>",
        "sample_fixed_xml": "<ID type=\"Supplier_ID\">SUPP-10029</ID>",
    },
    # ── Infor: LN CloudSuite Industrial ────────────────────────────────
    {
        "standard_slug": "infor-ln", "code": "INFOR-LN-MATCH-01", "rule_version": "10.7", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./InvoiceLine/PurchaseContractPriceVariance", "bt_reference": "BT-146",
        "summary": "Infor LN procurement matching variance: invoice line price differs from master purchase contract schedule.",
        "fix_hint": "Align line item unit price with the active Infor LN purchase contract line price matrix.",
        "sample_bad_xml": "<PriceVariance>12.50</PriceVariance><ContractPrice>85.00</ContractPrice>",
        "sample_fixed_xml": "<PriceVariance>0.00</PriceVariance><ContractPrice>85.00</ContractPrice>",
    },
    {
        "standard_slug": "infor-ln", "code": "INFOR-TAX-02", "rule_version": "10.7", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./InvoiceLine/TaxCodeDetails/TaxRateCode", "bt_reference": "BT-151",
        "summary": "Infor LN tax determination failure: tax rate code unmapped in enterprise tax handling parameters.",
        "fix_hint": "Supply an active statutory tax rate code configured in Infor LN Common Tax Parameters.",
        "sample_bad_xml": "<TaxRateCode>UNKNOWN</TaxRateCode>",
        "sample_fixed_xml": "<TaxRateCode>VAT_STD_20</TaxRateCode>",
    },

    # ── Epicor: Kinetic ERP AP Automation ──────────────────────────────
    {
        "standard_slug": "epicor-kinetic", "code": "EPICOR-AP-01", "rule_version": "2024.1", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./APInvoice/TermsCode", "bt_reference": "BT-20",
        "summary": "Epicor Kinetic AP loader rejection: vendor terms code or discount date calculation invalid.",
        "fix_hint": "Specify a valid terms code (e.g. 210NET30) defined in Epicor Kinetic Accounts Payable master tables.",
        "sample_bad_xml": "<TermsCode>NET90_CUSTOM</TermsCode>",
        "sample_fixed_xml": "<TermsCode>210NET30</TermsCode>",
    },
    {
        "standard_slug": "epicor-kinetic", "code": "EPICOR-GL-02", "rule_version": "2024.1", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./APInvoiceLine/GLAccount/NaturalAccount", "bt_reference": "BT-19",
        "summary": "Epicor Kinetic general ledger error: natural account segment suspended or inactive for current financial period.",
        "fix_hint": "Provide an active natural expense account segment within the active Epicor fiscal calendar.",
        "sample_bad_xml": "<NaturalAccount>0000</NaturalAccount>",
        "sample_fixed_xml": "<NaturalAccount>6010</NaturalAccount>",
    },

    # ── Honduras: SAR Factura Electrónica ──────────────────────────────
    {
        "standard_slug": "sat-honduras", "code": "HN-CAI-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./Factura/CAI", "bt_reference": "BT-1",
        "summary": "Código de Autorización de Emisión (CAI) vencido o rango de numeración límite autorizado por el SAR agotado.",
        "fix_hint": "Solicitar un nuevo CAI y rango de facturación vigente a través de la oficina virtual del SAR de Honduras.",
        "sample_bad_xml": "<CAI>EXPIRED_CAI_CODE</CAI>",
        "sample_fixed_xml": "<CAI>3B8A12-4C5D6E-7F8A9B-0C1D2E-3F4A5B-6C</CAI>",
    },
    {
        "standard_slug": "sat-honduras", "code": "HN-ISV-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Factura/Totales/TotalISV15", "bt_reference": "BT-110",
        "summary": "Impuesto Sobre Ventas (ISV) tasa general del 15.00% no coincide con la base imponible de los bienes facturados.",
        "fix_hint": "Recalcular TotalISV15 = round(ImporteGravado15 * 0.15, 2) según la Ley del Impuesto Sobre Ventas de Honduras.",
        "sample_bad_xml": "<TotalISV15>12.00</TotalISV15>",
        "sample_fixed_xml": "<TotalISV15>15.00</TotalISV15>",
    },

    # ── El Salvador: MH Factura Electrónica (DTE) ──────────────────────
    {
        "standard_slug": "mh-elsalvador", "code": "SV-DTE-UUID-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./identificacion/codigoGeneracion", "bt_reference": "BT-1",
        "summary": "Código de Generación (UUIDv4) en mayúsculas no cumple con el esquema oficial del Ministerio de Hacienda de El Salvador.",
        "fix_hint": "Generar un UUID versión 4 en formato canónico de 36 caracteres en mayúsculas sin llaves ni espacios.",
        "sample_bad_xml": "<codigoGeneracion>invalid-code</codigoGeneracion>",
        "sample_fixed_xml": "<codigoGeneracion>D1E2F3A4-B5C6-4D7E-8F9A-0B1C2D3E4F5A</codigoGeneracion>",
    },
    {
        "standard_slug": "mh-elsalvador", "code": "SV-DTE-IVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./resumen/totalIva", "bt_reference": "BT-110",
        "summary": "Impuesto a la Transferencia de Bienes Muebles y Prestación de Servicios (IVA) 13.00% no cuadra con el subtotal gravado.",
        "fix_hint": "Recalcular totalIva = round(totalGravada * 0.13, 2) según la normativa de DTE del Ministerio de Hacienda.",
        "sample_bad_xml": "<totalIva>10.00</totalIva>",
        "sample_fixed_xml": "<totalIva>13.00</totalIva>",
    },
    {
        "standard_slug": "workday-procure", "code": "WORKDAY-WORKTAG-02", "rule_version": "2026R1", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Invoice_Line_Data/Worktag_Reference/ID[@type='Cost_Center_ID']", "bt_reference": "BT-19",
        "summary": "Workday accounting exception: mandatory custom worktag (Cost Center, Grant, or Program) missing on invoice line.",
        "fix_hint": "Provide required enterprise accounting worktags configured in the Workday transaction dimension rules.",
        "sample_bad_xml": "<Worktag_Reference/>",
        "sample_fixed_xml": "<Worktag_Reference><ID type=\"Cost_Center_ID\">CC100_FINANCE</ID></Worktag_Reference>",
    },
    # ── Nicaragua: DGI Factura Electrónica ─────────────────────────────
    {
        "standard_slug": "dgi-nicaragua", "code": "NI-RUC-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FacturaElectronica/Emisor/RUC", "bt_reference": "BT-31",
        "summary": "Registro Único del Contribuyente (RUC) de 14 caracteres con letra final no coincide con el padrón fiscal de la DGI.",
        "fix_hint": "Proporcionar el RUC de 14 dígitos más la letra de control asignada por la Dirección General de Ingresos de Nicaragua.",
        "sample_bad_xml": "<RUC>0012345678901</RUC>",
        "sample_fixed_xml": "<RUC>0012345678901A</RUC>",
    },
    {
        "standard_slug": "dgi-nicaragua", "code": "NI-IVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FacturaElectronica/Totales/TotalIVA", "bt_reference": "BT-110",
        "summary": "Impuesto al Valor Agregado (IVA) al 15.00% no coincide con la liquidación sobre el subtotal gravado.",
        "fix_hint": "Recalcular TotalIVA = round(SubtotalGravado * 0.15, 2) de acuerdo con la Ley de Concertación Tributaria de Nicaragua.",
        "sample_bad_xml": "<TotalIVA>12.00</TotalIVA>",
        "sample_fixed_xml": "<TotalIVA>15.00</TotalIVA>",
    },

    # ── Dominican Republic: DGII e-CF Factura Electrónica ──────────────
    {
        "standard_slug": "dgii-rd", "code": "DO-ENCF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./eCF/Encabezado/IdDoc/eNCF", "bt_reference": "BT-1",
        "summary": "Número de Comprobante Fiscal electrónico (e-NCF serie E) con rango no asignado o fecha de vigencia vencida ante la DGII.",
        "fix_hint": "Especificar un e-NCF válido con serie E seguida de tipo de comprobante de 2 dígitos y secuencial de 10 dígitos (ej. E310000000001).",
        "sample_bad_xml": "<eNCF>B0100000001</eNCF>",
        "sample_fixed_xml": "<eNCF>E310000000001</eNCF>",
    },
    {
        "standard_slug": "dgii-rd", "code": "DO-ITBIS-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./eCF/Encabezado/Totales/TotalITBIS", "bt_reference": "BT-110",
        "summary": "Impuesto sobre Transferencias de Bienes Industrializados y Servicios (ITBIS) al 18.00% no concuerda con la base gravada.",
        "fix_hint": "Recalcular TotalITBIS = round(MontoGravadoTotal * 0.18, 2) según normativa de e-CF de la DGII.",
        "sample_bad_xml": "<TotalITBIS>16.00</TotalITBIS>",
        "sample_fixed_xml": "<TotalITBIS>18.00</TotalITBIS>",
    },

    # ── High-Frequency Daily Rules: Peppol & Germany Deepening ─────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R016", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:PaymentMeans/cbc:PaymentMeansCode", "bt_reference": "BT-81",
        "summary": "Payment means code must be taken from the statutory UNCL 4461 code list in Peppol BIS 3.0.",
        "fix_hint": "Specify a valid UNCL 4461 payment means code (e.g. 30 for credit transfer, 48 for card, 49 for direct debit).",
        "sample_bad_xml": "<cbc:PaymentMeansCode>WIRE</cbc:PaymentMeansCode>",
        "sample_fixed_xml": "<cbc:PaymentMeansCode>30</cbc:PaymentMeansCode>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R021", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AllowanceCharge[cbc:ChargeIndicator='true']/cbc:AllowanceChargeReason", "bt_reference": "BT-104",
        "summary": "Document-level charge reason (BT-104) or reason code (BT-105) must be specified when a charge is applied.",
        "fix_hint": "Provide a descriptive charge reason or statutory reason code under cac:AllowanceCharge.",
        "sample_bad_xml": "<cac:AllowanceCharge><cbc:ChargeIndicator>true</cbc:ChargeIndicator><cbc:Amount currencyID=\"EUR\">15.00</cbc:Amount></cac:AllowanceCharge>",
        "sample_fixed_xml": "<cac:AllowanceCharge><cbc:ChargeIndicator>true</cbc:ChargeIndicator><cbc:AllowanceChargeReason>Freight Delivery Fee</cbc:AllowanceChargeReason><cbc:Amount currencyID=\"EUR\">15.00</cbc:Amount></cac:AllowanceCharge>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-10", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:Contact/cbc:Name", "bt_reference": "BT-41",
        "summary": "German XRechnung rule BR-DE-10: Contact person or department name (BT-41) mandatory in supplier contact details.",
        "fix_hint": "Supply the contact person or department name under AccountingSupplierParty/Party/Contact/Name.",
        "sample_bad_xml": "<cac:Contact><cbc:Telephone>+49 30 12345</cbc:Telephone></cac:Contact>",
        "sample_fixed_xml": "<cac:Contact><cbc:Name>Kreditorenbuchhaltung</cbc:Name><cbc:Telephone>+49 30 12345</cbc:Telephone></cac:Contact>",
    },
    # ── High-Frequency Daily Rules: France, Italy, Poland, Mexico, India 
    {
        "standard_slug": "factur-x", "code": "FX-TVA-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax/ram:CalculatedAmount", "bt_reference": "BT-117",
        "summary": "Montant de TVA par ventilation (CalculatedAmount) non conforme à la formule BaseTaxable * Taux / 100.",
        "fix_hint": "Recalculez CalculatedAmount = round(BasisAmount * RateApplicablePercent / 100, 2) pour chaque taxe.",
        "sample_bad_xml": "<ram:CalculatedAmount>18.00</ram:CalculatedAmount><ram:BasisAmount>100.00</ram:BasisAmount><ram:RateApplicablePercent>20.00</ram:RateApplicablePercent>",
        "sample_fixed_xml": "<ram:CalculatedAmount>20.00</ram:CalculatedAmount><ram:BasisAmount>100.00</ram:BasisAmount><ram:RateApplicablePercent>20.00</ram:RateApplicablePercent>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00471", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FatturaElettronicaBody/DatiGenerali/DatiGeneraliDocumento/DatiRitenuta/TipoRitenuta", "bt_reference": "BT-118",
        "summary": "DatiRitenuta presente ma TipoRitenuta non valido nel tracciato SDI (ammessi solo RT01 ritenuta persone fisiche o RT02 persone giuridiche).",
        "fix_hint": "Impostare TipoRitenuta su RT01 (persone fisiche) o RT02 (persone giuridiche) secondo la natura del prestatore.",
        "sample_bad_xml": "<TipoRitenuta>RT99</TipoRitenuta>",
        "sample_fixed_xml": "<TipoRitenuta>RT01</TipoRitenuta>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-112", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Podmiot2/DaneIdentyfikacyjne/PrefiksPodatnika", "bt_reference": "BT-48",
        "summary": "Brak 2-literowego prefiksu kraju UE (PrefiksPodatnika) dla nabywcy przy wewnątrzwspólnotowej dostawie towarów (WDT).",
        "fix_hint": "Podaj 2-literowy kod kraju członkowskiego UE (np. DE, FR, IT) w polu PrefiksPodatnika w danych nabywcy.",
        "sample_bad_xml": "<DaneIdentyfikacyjne><NIP>123456789</NIP></DaneIdentyfikacyjne>",
        "sample_fixed_xml": "<DaneIdentyfikacyjne><PrefiksPodatnika>DE</PrefiksPodatnika><NrVatUE>123456789</NrVatUE></DaneIdentyfikacyjne>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40149", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cfdi:Comprobante/@TipoCambio", "bt_reference": "BT-111",
        "summary": "Si el campo Moneda es MXN, el campo TipoCambio no debe registrarse o debe ser exactamente igual a 1.",
        "fix_hint": "Omitir el atributo TipoCambio o fijarlo en '1' cuando la moneda del comprobante CFDI sea 'MXN'.",
        "sample_bad_xml": "<cfdi:Comprobante Moneda=\"MXN\" TipoCambio=\"17.50\"/>",
        "sample_fixed_xml": "<cfdi:Comprobante Moneda=\"MXN\" TipoCambio=\"1\"/>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2157", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ItemList/UnitPrice", "bt_reference": "BT-146",
        "summary": "Item unit price (UnitPrice) cannot be negative in Indian GST electronic invoice payload.",
        "fix_hint": "Provide a non-negative UnitPrice and reflect any price reductions as explicit line-level discounts (Discount).",
        "sample_bad_xml": "<UnitPrice>-50.00</UnitPrice>",
        "sample_fixed_xml": "<UnitPrice>50.00</UnitPrice>",
    },
    # ── High-Frequency Daily Rules: Saudi, Brazil, HIPAA, Enterprise ───
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-INV-TYPE", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cbc:InvoiceTypeCode/@name", "bt_reference": "BT-3",
        "summary": "ZATCA invoice type subtype (Tag name attribute) must identify standard tax invoice (0100000) or simplified (0200000).",
        "fix_hint": "Specify name='0100000' for B2B standard clearance invoices or '0200000' for B2C simplified reporting invoices.",
        "sample_bad_xml": "<cbc:InvoiceTypeCode name=\"0000000\">388</cbc:InvoiceTypeCode>",
        "sample_fixed_xml": "<cbc:InvoiceTypeCode name=\"0100000\">388</cbc:InvoiceTypeCode>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-212", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./infNFe/ide/dhEmi", "bt_reference": "BT-2",
        "summary": "Rejeição SEFAZ 212: Data de emissão da NF-e posterior à data de recebimento nos servidores da SEFAZ.",
        "fix_hint": "Ajustar o fuso horário (dhEmi) para o horário oficial de Brasília evitando adiantar o relógio do emissor.",
        "sample_bad_xml": "<dhEmi>2099-12-31T23:59:59-03:00</dhEmi>",
        "sample_fixed_xml": "<dhEmi>2026-12-29T14:30:00-03:00</dhEmi>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-07", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Loop2300/CR1/CR101", "bt_reference": "BT-158",
        "summary": "HIPAA 837 health claim error: Ambulance transport destination code missing or unmapped in Loop 2300 CR1 segment.",
        "fix_hint": "Supply valid ambulance transport code (e.g. D for diagnostic facility, E for residential, H for hospital) in CR101.",
        "sample_bad_xml": "CR1****~",
        "sample_fixed_xml": "CR1**H**HOSPITAL~",
    },
    {
        "standard_slug": "vertex-tax", "code": "VERTEX-TAX-03", "rule_version": "9.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./VertexEnvelope/QuotationRequest/LineItem/ProductTaxCategory", "bt_reference": "BT-158",
        "summary": "Vertex O Series product taxability exception: commodity tax category code unmapped in enterprise tax matrix.",
        "fix_hint": "Provide a valid ProductTaxCategory code defined in Vertex Central for indirect sales and use tax calculation.",
        "sample_bad_xml": "<ProductTaxCategory>UNMAPPED</ProductTaxCategory>",
        "sample_fixed_xml": "<ProductTaxCategory>SOFTWARE_SAAS_DIGITAL</ProductTaxCategory>",
    },
    {
        "standard_slug": "avalara-mandates", "code": "AVALARA-MAND-03", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./MandateResponse/GatewayStatus", "bt_reference": "BT-34",
        "summary": "Avalara mandate gateway timeout: statutory tax authority clearance API unresponsive during real-time dispatch.",
        "fix_hint": "Configure Avalara automated retry policy or submit in asynchronous batch clearance mode.",
        "sample_bad_xml": "{\"status\": \"TIMEOUT\", \"error\": \"TAX_AUTHORITY_DOWN\"}",
        "sample_fixed_xml": "{\"status\": \"QUEUED_FOR_RETRY\", \"retry_scheduled\": true}",
    },
    {
        "standard_slug": "tradeshift-network", "code": "TRADESHIFT-TAX-03", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:ID", "bt_reference": "BT-118",
        "summary": "Tradeshift invoice dispatch validation error: line tax category code does not match Tradeshift standard VAT categories.",
        "fix_hint": "Use standard UNTDID 5305 tax category codes (S, Z, E, AE) recognized by the Tradeshift validation engine.",
        "sample_bad_xml": "<cac:TaxCategory><cbc:ID>TAX_STD</cbc:ID></cac:TaxCategory>",
        "sample_fixed_xml": "<cac:TaxCategory><cbc:ID>S</cbc:ID><cbc:Percent>20.00</cbc:Percent></cac:TaxCategory>",
    },
]


def seed_batch22() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 22 Tier-1 ERPs & Central American/Caribbean mandates...")
        for std in BATCH22_STANDARDS:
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
        print("Upserting Batch 22 error codes...")
        seeded_codes = 0
        for rule in BATCH22_RULES:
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
        print(f"-> {seeded_codes} Batch 22 error codes upserted.")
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

When transmitting an electronic document, ERP invoice distribution, or statutory clearance payload under the **{std_name}** framework, tax authorities, clearance portals, and ERP engines validate payload syntax against statutory business rules.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice or document generator emits invalid XML/JSON structure, fails account distribution combination checks, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
    seed_batch22()


