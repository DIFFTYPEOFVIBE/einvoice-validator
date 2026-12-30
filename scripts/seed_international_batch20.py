#!/usr/bin/env python3
"""Batch 20: Global procurement (Zycus, Esker, Jaggaer, Procserve) + LATAM statutory extensions (CO, EC, PE, UY) + Core Deepening."""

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

BATCH20_STANDARDS = [
    {"slug": "zycus-ap", "display_name": "Zycus Procure-to-Pay (Merlin AI)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "esker-ap", "display_name": "Esker On Demand AP Automation", "country_code": "FR", "syntax_family": "BOTH"},
    {"slug": "jaggaer-direct", "display_name": "Jaggaer Direct (OneAP)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "procserve-hub", "display_name": "Procserve Commerce Network", "country_code": "GB", "syntax_family": "UBL"},
    {"slug": "dian-nomina", "display_name": "Colombia DIAN Nómina Electrónica", "country_code": "CO", "syntax_family": "BOTH"},
    {"slug": "sri-retencion", "display_name": "Ecuador SRI Comprobantes de Retención", "country_code": "EC", "syntax_family": "BOTH"},
    {"slug": "sunat-guia", "display_name": "Peru SUNAT Guía de Remisión Electrónica", "country_code": "PE", "syntax_family": "BOTH"},
    {"slug": "dgi-cfei", "display_name": "Uruguay DGI CFE Factura Exportación", "country_code": "UY", "syntax_family": "BOTH"},
]

BATCH20_RULES = [
    # ── Zycus: Procure-to-Pay (Merlin AI) ──────────────────────────────
    {
        "standard_slug": "zycus-ap", "code": "ZYCUS-INV-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./InvoiceLine/LineMatching/QuantityTolerance", "bt_reference": "BT-129",
        "summary": "Zycus AP matching rejection: invoice line quantity variance exceeds enterprise procurement threshold.",
        "fix_hint": "Align invoiced quantity with approved goods receipt quantity in the Zycus Merlin matching portal.",
        "sample_bad_xml": "<QuantityVariance>15.00</QuantityVariance><Tolerance>5.00</Tolerance>",
        "sample_fixed_xml": "<QuantityVariance>0.00</QuantityVariance><Tolerance>5.00</Tolerance>",
    },
    {
        "standard_slug": "zycus-ap", "code": "ZYCUS-TAX-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./InvoiceLine/TaxDetails/TaxJurisdictionCode", "bt_reference": "BT-151",
        "summary": "Zycus tax determination error: tax jurisdiction code missing in line item accounting breakdown.",
        "fix_hint": "Provide statutory tax jurisdiction code mapped to buyer's Zycus chart of accounts.",
        "sample_bad_xml": "<TaxDetails><TaxPercent>20.00</TaxPercent></TaxDetails>",
        "sample_fixed_xml": "<TaxDetails><TaxJurisdictionCode>US_CA_01</TaxJurisdictionCode><TaxPercent>20.00</TaxPercent></TaxDetails>",
    },

    # ── Esker: On Demand AP Automation ─────────────────────────────────
    {
        "standard_slug": "esker-ap", "code": "ESKER-OCR-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./InvoiceData/InvoiceNumberConfidence", "bt_reference": "BT-1",
        "summary": "Esker AI touchless validation failure: invoice number optical confidence score below automation threshold.",
        "fix_hint": "Provide structured XML/UBL invoice data directly to bypass OCR character ambiguities.",
        "sample_bad_xml": "<InvoiceNumber>1NVO1CE?01</InvoiceNumber>",
        "sample_fixed_xml": "<InvoiceNumber>INV-2026-001</InvoiceNumber>",
    },
    # ── Jaggaer: Direct (OneAP) ────────────────────────────────────────
    {
        "standard_slug": "jaggaer-direct", "code": "JAGGAER-MATCH-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./InvoiceLine/PriceVariance", "bt_reference": "BT-146",
        "summary": "Jaggaer OneAP 3-way match failure: line item unit price exceeds contract maximum ceiling.",
        "fix_hint": "Adjust unit price to equal the approved master catalog pricing in Jaggaer Direct.",
        "sample_bad_xml": "<PriceVariance>25.00</PriceVariance><PriceCeiling>100.00</PriceCeiling>",
        "sample_fixed_xml": "<PriceVariance>0.00</PriceVariance><PriceCeiling>100.00</PriceCeiling>",
    },
    {
        "standard_slug": "jaggaer-direct", "code": "JAGGAER-ACCT-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./InvoiceLine/AccountingDistribution/CostCenter", "bt_reference": "BT-19",
        "summary": "Jaggaer accounting validation exception: cost center code missing for non-PO expense line.",
        "fix_hint": "Provide a valid accounting cost center code configured in buyer's Jaggaer ERP profile.",
        "sample_bad_xml": "<AccountingDistribution/>",
        "sample_fixed_xml": "<AccountingDistribution><CostCenter>CC_IT_OPS</CostCenter></AccountingDistribution>",
    },

    # ── Procserve: Commerce Network ────────────────────────────────────
    {
        "standard_slug": "procserve-hub", "code": "PROCSERVE-URN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cbc:CustomizationID", "bt_reference": "BT-24",
        "summary": "Procserve Commerce Network error: UK Public Sector invoice profile assertion mismatch.",
        "fix_hint": "Assert official Peppol BIS 3.0 specification URN in cbc:CustomizationID.",
        "sample_bad_xml": "<cbc:CustomizationID>urn:procserve:invoice:1.0</cbc:CustomizationID>",
        "sample_fixed_xml": "<cbc:CustomizationID>urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0</cbc:CustomizationID>",
    },
    {
        "standard_slug": "procserve-hub", "code": "PROCSERVE-ENDPOINT-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cbc:EndpointID/@schemeID", "bt_reference": "BT-49",
        "summary": "Procserve routing failure: recipient participant scheme identifier unresolvable in Peppol SMP.",
        "fix_hint": "Use official Peppol EAS scheme code (e.g. 9932 for UK VAT, 0088 for GLN).",
        "sample_bad_xml": "<cbc:EndpointID schemeID=\"LOCAL\">GB123456789</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"9932\">123456789</cbc:EndpointID>",
    },
    {
        "standard_slug": "esker-ap", "code": "ESKER-CLEAR-02", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./ClearanceProfile/PDPConnectorToken", "bt_reference": "BT-34",
        "summary": "Esker clearance gateway rejection: French PDP connector OAuth token expired or revoked.",
        "fix_hint": "Re-authenticate the PDP connector credentials in the Esker Administrator Portal.",
        "sample_bad_xml": "{\"status\": \"REJECTED\", \"error\": \"TOKEN_EXPIRED\"}",
        "sample_fixed_xml": "{\"status\": \"DELIVERED\", \"token_valid\": true}",
    },
    # ── Colombia: DIAN Nómina Electrónica ──────────────────────────────
    {
        "standard_slug": "dian-nomina", "code": "DIAN-CUNE-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./NominaIndividual/InformacionGeneral/@CUNE", "bt_reference": "BT-1",
        "summary": "Código Único de Nómina Electrónica (CUNE) no coincide con el cálculo criptográfico SHA-384 reglamentario de la DIAN.",
        "fix_hint": "Recalcular el hash CUNE concatenando Número + Fecha + Hora + Devengados + Deducciones + ComprobanteTotal + ClaveTécnica.",
        "sample_bad_xml": "<InformacionGeneral CUNE=\"invalid_cune_hash\"/>",
        "sample_fixed_xml": "<InformacionGeneral CUNE=\"9bca1234567890abcdef...sha384==\"/>",
    },
    {
        "standard_slug": "dian-nomina", "code": "DIAN-DEV-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./NominaIndividual/Totales/@ComprobanteTotal", "bt_reference": "BT-115",
        "summary": "ComprobanteTotal no cuadra: debe ser exactamente igual a DevengadosTotal menos DeduccionesTotal.",
        "fix_hint": "Recalcular ComprobanteTotal = round(DevengadosTotal - DeduccionesTotal, 2).",
        "sample_bad_xml": "<Totales DevengadosTotal=\"3000000.00\" DeduccionesTotal=\"500000.00\" ComprobanteTotal=\"2400000.00\"/>",
        "sample_fixed_xml": "<Totales DevengadosTotal=\"3000000.00\" DeduccionesTotal=\"500000.00\" ComprobanteTotal=\"2500000.00\"/>",
    },

    # ── Ecuador: SRI Comprobantes de Retención ──────────────────────────
    {
        "standard_slug": "sri-retencion", "code": "SRI-RET-01", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./comprobanteRetencion/infoTributaria/claveAcceso", "bt_reference": "BT-1",
        "summary": "Clave de acceso de 49 dígitos no válida: dígito verificador módulo 11 incorrecto según especificación del SRI.",
        "fix_hint": "Recalcular el dígito verificador ponderado con factores 2 a 7 mediante algoritmo módulo 11 del SRI.",
        "sample_bad_xml": "<claveAcceso>2912202607179001234500120010010000000011234567810</claveAcceso>",
        "sample_fixed_xml": "<claveAcceso>2912202607179001234500120010010000000011234567818</claveAcceso>",
    },
    {
        "standard_slug": "sri-retencion", "code": "SRI-PORCENTAJE-05", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./comprobanteRetencion/impuestos/impuesto/porcentajeRetener", "bt_reference": "BT-152",
        "summary": "Porcentaje de retención de IVA o Impuesto a la Renta no existe en la tabla 20 del catálogo oficial del SRI.",
        "fix_hint": "Seleccionar un porcentaje de retención oficial vigente (ej. 30%, 70%, 100% para IVA; 1.75%, 2.75% para Renta).",
        "sample_bad_xml": "<porcentajeRetener>45.00</porcentajeRetener>",
        "sample_fixed_xml": "<porcentajeRetener>70.00</porcentajeRetener>",
    },
    # ── Peru: SUNAT Guía de Remisión Electrónica ───────────────────────
    {
        "standard_slug": "sunat-guia", "code": "SUNAT-GRE-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./DespatchAdvice/cac:Shipment/cbc:HandlingCode", "bt_reference": "BT-23",
        "summary": "Código de motivo de traslado no válido según catálogo 20 de la SUNAT para Guía de Remisión Electrónica (GRE).",
        "fix_hint": "Utilizar un código de motivo de traslado oficial vigente (ej. 01 para venta, 04 para traslado entre establecimientos).",
        "sample_bad_xml": "<cbc:HandlingCode>99</cbc:HandlingCode>",
        "sample_fixed_xml": "<cbc:HandlingCode>01</cbc:HandlingCode>",
    },
    {
        "standard_slug": "sunat-guia", "code": "SUNAT-PESO-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./DespatchAdvice/cac:Shipment/cbc:GrossWeightMeasure/@unitCode", "bt_reference": "BT-130",
        "summary": "Unidad de medida del peso bruto total debe ser obligatoriamente KGM (Kilogramos) en la GRE remitente o transportista.",
        "fix_hint": "Especificar el atributo unitCode='KGM' en el elemento GrossWeightMeasure.",
        "sample_bad_xml": "<cbc:GrossWeightMeasure unitCode=\"LBR\">500.00</cbc:GrossWeightMeasure>",
        "sample_fixed_xml": "<cbc:GrossWeightMeasure unitCode=\"KGM\">226.80</cbc:GrossWeightMeasure>",
    },

    # ── Uruguay: DGI CFE Factura Exportación ───────────────────────────
    {
        "standard_slug": "dgi-cfei", "code": "DGI-UY-CAE-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./CFE/Encabezado/IdDoc/CAEData", "bt_reference": "BT-1",
        "summary": "Constancia de Autorización de Emisión (CAE) de la DGI vencida o rango de numeración CFE agotado.",
        "fix_hint": "Solicitar una nueva constancia CAE en el portal de Servicios en Línea de la DGI de Uruguay.",
        "sample_bad_xml": "<CAEData><CAE_ID>1122334455</CAE_ID><Vencimiento>2024-01-01</Vencimiento></CAEData>",
        "sample_fixed_xml": "<CAEData><CAE_ID>9988776655</CAE_ID><Vencimiento>2027-12-31</Vencimiento></CAEData>",
    },
    {
        "standard_slug": "dgi-cfei", "code": "DGI-UY-IVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./CFE/Totales/MntIVATasaBasica", "bt_reference": "BT-110",
        "summary": "Monto de IVA tasa básica no coincide con el cálculo del 22.00% sobre el monto gravado tasa básica.",
        "fix_hint": "Recalcular MntIVATasaBasica = round(MntNetoIVATasaBasica * 0.22, 2) según normativa de la DGI.",
        "sample_bad_xml": "<MntIVATasaBasica>200.00</MntIVATasaBasica>",
        "sample_fixed_xml": "<MntIVATasaBasica>220.00</MntIVATasaBasica>",
    },
    # ── High-Frequency Daily Rules: Peppol, Germany, France ────────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R011", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxableAmount", "bt_reference": "BT-116",
        "summary": "A VAT breakdown subtotal must provide a taxable amount (BT-116) for each applied tax category.",
        "fix_hint": "Supply the statutory TaxableAmount element within each TaxSubtotal node.",
        "sample_bad_xml": "<cac:TaxSubtotal><cbc:TaxAmount currencyID=\"EUR\">20.00</cbc:TaxAmount></cac:TaxSubtotal>",
        "sample_fixed_xml": "<cac:TaxSubtotal><cbc:TaxableAmount currencyID=\"EUR\">100.00</cbc:TaxableAmount><cbc:TaxAmount currencyID=\"EUR\">20.00</cbc:TaxAmount></cac:TaxSubtotal>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R012", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:ID", "bt_reference": "BT-118",
        "summary": "Each VAT breakdown subtotal must assert a valid statutory VAT category code (BT-118).",
        "fix_hint": "Specify the tax category code (e.g. S, Z, E, AE, K, G) under TaxSubtotal/TaxCategory/ID.",
        "sample_bad_xml": "<cac:TaxSubtotal><cbc:TaxableAmount currencyID=\"EUR\">100.00</cbc:TaxableAmount></cac:TaxSubtotal>",
        "sample_fixed_xml": "<cac:TaxSubtotal><cbc:TaxableAmount currencyID=\"EUR\">100.00</cbc:TaxableAmount><cac:TaxCategory><cbc:ID>S</cbc:ID><cbc:Percent>20.00</cbc:Percent></cac:TaxCategory></cac:TaxSubtotal>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-08", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cbc:EndpointID", "bt_reference": "BT-34",
        "summary": "German XRechnung rule BR-DE-08: Seller electronic address (BT-34) mandatory for electronic routing.",
        "fix_hint": "Provide seller's electronic address and statutory scheme identifier under AccountingSupplierParty/Party/EndpointID.",
        "sample_bad_xml": "<cac:AccountingSupplierParty><cac:Party><cac:PartyName><cbc:Name>Lieferant GmbH</cbc:Name></cac:PartyName></cac:Party></cac:AccountingSupplierParty>",
        "sample_fixed_xml": "<cac:AccountingSupplierParty><cac:Party><cbc:EndpointID schemeID=\"EM\">rechnung@lieferant.de</cbc:EndpointID><cac:PartyName><cbc:Name>Lieferant GmbH</cbc:Name></cac:PartyName></cac:Party></cac:AccountingSupplierParty>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-LEGAL-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./ram:ApplicableHeaderTradeAgreement/ram:SellerTradeParty/ram:Description", "bt_reference": "BT-33",
        "summary": "Mentions légales obligatoires manquantes: forme juridique et montant du capital social de la société émettrice.",
        "fix_hint": "Indiquez la forme juridique et le capital social (ex: SAS au capital de 50 000 EUR) dans SellerTradeParty/Description.",
        "sample_bad_xml": "<ram:SellerTradeParty/>",
        "sample_fixed_xml": "<ram:SellerTradeParty><ram:Description>SAS au capital de 50 000 EUR - RCS Paris 123 456 789</ram:Description></ram:SellerTradeParty>",
    },
    # ── High-Frequency Daily Rules: Italy, Poland, Mexico, India ───────
    {
        "standard_slug": "fatturapa", "code": "SDI-00425", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./FatturaElettronicaBody/DatiGenerali/DatiDDT/DataDDT", "bt_reference": "BT-16",
        "summary": "NumeroDDT presente ma senza la corrispondente data documento di trasporto (DataDDT) nel tracciato SDI.",
        "fix_hint": "Specificare DataDDT in formato YYYY-MM-DD qualora sia valorizzato il numero DDT di riferimento.",
        "sample_bad_xml": "<DatiDDT><NumeroDDT>123</NumeroDDT></DatiDDT>",
        "sample_fixed_xml": "<DatiDDT><NumeroDDT>123</NumeroDDT><DataDDT>2026-12-29</DataDDT></DatiDDT>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-106", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Platnosc/RachunekBankowy", "bt_reference": "BT-84",
        "summary": "Brak numeru rachunku bankowego sprzedawcy dla faktury objętej obowiązkowym mechanizmem podzielonej płatności (MPP).",
        "fix_hint": "Podaj poprawny 26-cyfrowy polski numer rachunku bankowego (IBAN z prefiksem PL) w węźle Platnosc/RachunekBankowy.",
        "sample_bad_xml": "<Platnosc><Zaplacono>0</Zaplacono></Platnosc>",
        "sample_fixed_xml": "<Platnosc><Zaplacono>0</Zaplacono><RachunekBankowy><NrRB>PL12345678901234567890123456</NrRB></RachunekBankowy></Platnosc>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40147", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cfdi:Comprobante/@FormaPago", "bt_reference": "BT-81",
        "summary": "El valor del atributo FormaPago no existe en el catálogo c_FormaPago publicado por el SAT.",
        "fix_hint": "Especifique una clave de forma de pago válida (ej. 01 para efectivo, 03 para transferencia, 04 para tarjeta, 99 por definir).",
        "sample_bad_xml": "<cfdi:Comprobante FormaPago=\"00\"/>",
        "sample_fixed_xml": "<cfdi:Comprobante FormaPago=\"03\"/>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2155", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./BuyerDtls/Gstin", "bt_reference": "BT-48",
        "summary": "Reverse charge indicator (RevChrg) is 'Y' but recipient GSTIN is missing in IRP payload.",
        "fix_hint": "Supply the registered recipient's 15-digit GSTIN whenever reverse charge applies under Section 9(3) / 9(4).",
        "sample_bad_xml": "<DocDtls><RevChrg>Y</RevChrg></DocDtls><BuyerDtls/>",
        "sample_fixed_xml": "<DocDtls><RevChrg>Y</RevChrg></DocDtls><BuyerDtls><Gstin>27AAPFU0939F1ZV</Gstin></BuyerDtls>",
    },
    # ── High-Frequency Daily Rules: Saudi, Brazil, HIPAA, ONESOURCE ────
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-QR-03", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:AdditionalDocumentReference[cbc:ID='QR']/cbc:EmbeddedDocumentBinaryObject", "bt_reference": "BT-1",
        "summary": "Cryptographic ECDSA digital signature tag 5 is missing or corrupted in the Base64 TLV QR code payload.",
        "fix_hint": "Generate ECDSA signature using secp256k1 curve over the canonical invoice hash and encode in QR tag 5.",
        "sample_bad_xml": "<cbc:EmbeddedDocumentBinaryObject>[TLV QR without tag 5]</cbc:EmbeddedDocumentBinaryObject>",
        "sample_fixed_xml": "<cbc:EmbeddedDocumentBinaryObject>[TLV QR containing tag 5 ECDSA signature]</cbc:EmbeddedDocumentBinaryObject>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-208", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./infNFe/dest/CNPJ", "bt_reference": "BT-48",
        "summary": "Rejeição SEFAZ 208: CNPJ do destinatário não informado para operação interestadual com pessoa jurídica.",
        "fix_hint": "Informar o CNPJ de 14 dígitos do destinatário na tag dest/CNPJ para operações interestaduais.",
        "sample_bad_xml": "<dest><xNome>EMPRESA DESTINATARIA</xNome></dest>",
        "sample_fixed_xml": "<dest><CNPJ>00000000000191</CNPJ><xNome>EMPRESA DESTINATARIA</xNome></dest>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-04", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Loop2310B/PRV/PRV03", "bt_reference": "BT-31",
        "summary": "HIPAA 837 claim error: Rendering provider healthcare taxonomy code missing or invalid in Loop 2310B PRV segment.",
        "fix_hint": "Supply the 10-character alphanumeric Healthcare Provider Taxonomy Code in PRV03.",
        "sample_bad_xml": "PRV*PE*PXC*~",
        "sample_fixed_xml": "PRV*PE*PXC*207Q00000X~",
    },
    {
        "standard_slug": "onesource-tax", "code": "ONESOURCE-LINE-03", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxDocument/LineItems/LineItem/GrossAmount", "bt_reference": "BT-131",
        "summary": "ONESOURCE line math error: GrossAmount does not equal line item UnitPrice multiplied by Quantity.",
        "fix_hint": "Recalculate GrossAmount = round(UnitPrice * Quantity, 2) in the tax determination request payload.",
        "sample_bad_xml": "<LineItem><UnitPrice>10.00</UnitPrice><Quantity>5</Quantity><GrossAmount>60.00</GrossAmount></LineItem>",
        "sample_fixed_xml": "<LineItem><UnitPrice>10.00</UnitPrice><Quantity>5</Quantity><GrossAmount>50.00</GrossAmount></LineItem>",
    },
]


def seed_batch20() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 20 global procurement & LATAM statutory extensions...")
        for std in BATCH20_STANDARDS:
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
        print("Upserting Batch 20 error codes...")
        seeded_codes = 0
        for rule in BATCH20_RULES:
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
        print(f"-> {seeded_codes} Batch 20 error codes upserted.")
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

When transmitting an electronic document, payroll slip, or clearance payload under the **{std_name}** framework, tax authorities, clearance hubs, and AP automation platforms validate payload syntax against statutory business rules.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice or document generator emits invalid XML/UBL structure, fails recipient channel routing, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

### Step-by-Step Remediation
1. **Locate the Target Element**: Inspect `{r['target_xpath'] or 'the corresponding element'}` in your document payload.
2. **Apply the Fix**: {r['fix_hint']}
3. **Pre-Flight Validation**: Test your repaired payload with the live in-memory checker above before transmitting to the clearance or procurement endpoint.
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
    seed_batch20()


