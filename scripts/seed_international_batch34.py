#!/usr/bin/env python3
"""Batch 34: Global Logistics & Energy E&P (INTTRA, CargoWise, FreightPay, OpenInvoice) + Caribbean/Central America (DO, HN, NI, GY) + Core Deepening."""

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

BATCH34_STANDARDS = [
    {"slug": "inttra-ocean", "display_name": "INTTRA Ocean Shipping Carrier EDI", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "cargowise-edi", "display_name": "WiseTech CargoWise Freight EDI", "country_code": "AU", "syntax_family": "BOTH"},
    {"slug": "freightpay", "display_name": "FreightPay Carrier Settlement EDI", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "oildex-openinvoice", "display_name": "Enverus OpenInvoice Energy E&P", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "dgii-dominican", "display_name": "Dominican Republic DGII e-CF", "country_code": "DO", "syntax_family": "BOTH"},
    {"slug": "dgi-honduras", "display_name": "Honduras SAR Factura Electrónica", "country_code": "HN", "syntax_family": "BOTH"},
    {"slug": "elemica-supply", "display_name": "Elemica Chemical Supply Chain Network", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "gra-guyana", "display_name": "Guyana Revenue Authority e-Invoicing", "country_code": "GY", "syntax_family": "BOTH"},
]

BATCH34_RULES = [
    # ── INTTRA: Ocean Shipping Carrier EDI ─────────────────────────────
    {
        "standard_slug": "inttra-ocean", "code": "INTTRA-BK-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./OceanFreightInvoice/ChargeSummary/CurrencyCode", "bt_reference": "BT-5",
        "summary": "INTTRA ocean bill of lading freight charge currency mismatch against booking confirmation contract.",
        "fix_hint": "Align CurrencyCode with the agreed booking contract currency (e.g. USD or EUR) in ChargeSummary.",
        "sample_bad_xml": "<CurrencyCode>GBP</CurrencyCode>",
        "sample_fixed_xml": "<CurrencyCode>USD</CurrencyCode>",
    },
    {
        "standard_slug": "inttra-ocean", "code": "INTTRA-CN-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./OceanFreightInvoice/ContainerDetails/ContainerNumber", "bt_reference": "BT-18",
        "summary": "Ocean container equipment identification number check digit invalid according to ISO 6346 standard.",
        "fix_hint": "Supply the valid 11-character container number (4-letter owner prefix + 6 serial digits + 1 check digit).",
        "sample_bad_xml": "<ContainerNumber>MSCU1234560</ContainerNumber>",
        "sample_fixed_xml": "<ContainerNumber>MSCU1234568</ContainerNumber>",
    },

    # ── WiseTech CargoWise: Freight EDI ────────────────────────────────
    {
        "standard_slug": "cargowise-edi", "code": "CARGOWISE-JOB-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./UniversalShipment/JobCharge/ChargeCode", "bt_reference": "BT-151",
        "summary": "CargoWise shipment charge code unmapped to forwarding branch accounting ledger or revenue schedule.",
        "fix_hint": "Map the charge code to an active billing tariff in CargoWise Enterprise (e.g. OTH_DOC or TRK_FSC).",
        "sample_bad_xml": "<ChargeCode>MISC_UNKNOWN</ChargeCode>",
        "sample_fixed_xml": "<ChargeCode>TRK_FSC</ChargeCode>",
    },
    # ── FreightPay: Carrier Settlement EDI ─────────────────────────────
    {
        "standard_slug": "freightpay", "code": "FREIGHTPAY-DISP-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./FreightInvoice/AccessorialCharges/DetentionCharge", "bt_reference": "BT-115",
        "summary": "FreightPay detention or demurrage charge exceeds pre-approved threshold without attached electronic proof of delivery (ePOD).",
        "fix_hint": "Attach digital timestamped proof of delivery or driver signed bill of lading to authorize accessorial charges.",
        "sample_bad_xml": "<DetentionCharge amount=\"350.00\" proofOfDeliveryAttached=\"false\"/>",
        "sample_fixed_xml": "<DetentionCharge amount=\"350.00\" proofOfDeliveryAttached=\"true\" ePodRef=\"EPOD-99214\"/>",
    },
    {
        "standard_slug": "freightpay", "code": "FREIGHTPAY-RECON-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FreightInvoice/Totals/TotalPayableAmount", "bt_reference": "BT-115",
        "summary": "FreightPay remittance balance mismatch against agreed carrier line-haul mileage tariff schedule.",
        "fix_hint": "Recalculate TotalPayableAmount = LineHaulAmount + FuelSurcharge + ApprovedAccessorials.",
        "sample_bad_xml": "<TotalPayableAmount>2450.00</TotalPayableAmount><CalculatedContractAmount>2300.00</CalculatedContractAmount>",
        "sample_fixed_xml": "<TotalPayableAmount>2300.00</TotalPayableAmount><CalculatedContractAmount>2300.00</CalculatedContractAmount>",
    },

    # ── Enverus OpenInvoice: Energy E&P Invoicing ──────────────────────
    {
        "standard_slug": "oildex-openinvoice", "code": "OPENINV-AFE-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./InvoiceHeader/CostCenter/AFENumber", "bt_reference": "BT-19",
        "summary": "Enverus OpenInvoice rejection: Authority for Expenditure (AFE) well code unapproved, closed, or expired.",
        "fix_hint": "Supply an active and authorized AFE capital expenditure or operating expense (LOE) well code.",
        "sample_bad_xml": "<AFENumber>EXPIRED-2024-W10</AFENumber>",
        "sample_fixed_xml": "<AFENumber>AFE-2026-PERMIAN-442</AFENumber>",
    },
    {
        "standard_slug": "oildex-openinvoice", "code": "OPENINV-FIELD-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./InvoiceLine/FieldTicket/DigitalSignatureRef", "bt_reference": "BT-128",
        "summary": "Enverus OpenInvoice line rejection: Digital field ticket reference or company man approval signature missing.",
        "fix_hint": "Include the verified digital field ticket number and company representative approval ID in FieldTicket.",
        "sample_bad_xml": "<FieldTicket ticketNumber=\"FT-8812\" signedBy=\"\"/>",
        "sample_fixed_xml": "<FieldTicket ticketNumber=\"FT-8812\" signedBy=\"CMP-ENG-4910\"/>",
    },

    # ── Dominican Republic: DGII e-CF ──────────────────────────────────
    {
        "standard_slug": "dgii-dominican", "code": "DO-ENCF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ECF/Encabezado/IdDoc/eNCF", "bt_reference": "BT-1",
        "summary": "Número de Comprobante Fiscal Electrónico (e-NCF serie E31/E32) formato inválido o fuera del rango asignado por la DGII.",
        "fix_hint": "El e-NCF debe comenzar con la letra 'E', seguida de 2 dígitos de tipo (ej: 31 Factura de Crédito Fiscal) y 10 dígitos correlativos.",
        "sample_bad_xml": "<eNCF>B0100000001</eNCF>",
        "sample_fixed_xml": "<eNCF>E310000000001</eNCF>",
    },
    {
        "standard_slug": "dgii-dominican", "code": "DO-ITBIS-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ECF/Encabezado/Totales/MontoImpuestoAdicional", "bt_reference": "BT-110",
        "summary": "Cálculo del Impuesto a la Transferencia de Bienes Industrializados y Servicios (ITBIS) al 18.00% no coincide con la base imponible.",
        "fix_hint": "Recalcular MontoImpuestoAdicional = round(MontoGravadoTotal * 0.18, 2) según la normativa tributaria dominicana.",
        "sample_bad_xml": "<MontoImpuestoAdicional>150.00</MontoImpuestoAdicional>",
        "sample_fixed_xml": "<MontoImpuestoAdicional>180.00</MontoImpuestoAdicional>",
    },

    # ── Honduras: SAR Factura Electrónica ──────────────────────────────
    {
        "standard_slug": "dgi-honduras", "code": "HN-CAI-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FacturaElectronica/DatosFiscales/CAI", "bt_reference": "BT-3",
        "summary": "Código de Autorización de Emisión (CAI) vencido o fuera del rango y formato de 32 caracteres asignado por el SAR de Honduras.",
        "fix_hint": "Proporcione el CAI oficial vigente de 32 caracteres alfanuméricos agrupados en bloques asignados por el SAR.",
        "sample_bad_xml": "<CAI>INVALID-CAI</CAI>",
        "sample_fixed_xml": "<CAI>3B89F2-C54921-9842F1-A89210-C78129-F2</CAI>",
    },
    {
        "standard_slug": "dgi-honduras", "code": "HN-ISV-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FacturaElectronica/Totales/ImporteISV", "bt_reference": "BT-110",
        "summary": "Cálculo del Impuesto Sobre Ventas (ISV) al 15.00% no coincide con la base gravable en Honduras.",
        "fix_hint": "Recalcular ImporteISV = round(ImporteGravado * 0.15, 2) conforme a la legislación fiscal hondureña.",
        "sample_bad_xml": "<ImporteISV>120.00</ImporteISV>",
        "sample_fixed_xml": "<ImporteISV>150.00</ImporteISV>",
    },
    {
        "standard_slug": "cargowise-edi", "code": "CARGOWISE-MAWB-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./UniversalShipment/AirWaybill/MAWBNumber", "bt_reference": "BT-17",
        "summary": "Master Air Waybill (MAWB) 11-digit airway prefix check digit validation failure (IATA mod 7 checksum).",
        "fix_hint": "Verify the 3-digit airline prefix and ensure the 8th serial digit satisfies the IATA modulo 7 check digit formula.",
        "sample_bad_xml": "<MAWBNumber>016-12345678</MAWBNumber>",
        "sample_fixed_xml": "<MAWBNumber>016-12345675</MAWBNumber>",
    },
    # ── Elemica: Chemical Supply Chain Network ─────────────────────────
    {
        "standard_slug": "elemica-supply", "code": "ELEMICA-CIDX-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ChemIQ/HazardousClassification/UNNumber", "bt_reference": "BT-18",
        "summary": "Elemica CIDX Chem eStandards validation rejection: UN hazardous material substance classification invalid or unlisted.",
        "fix_hint": "Provide the official 4-digit UN hazardous goods classification code (e.g. UN1203) matching transport safety data.",
        "sample_bad_xml": "<UNNumber>9999</UNNumber>",
        "sample_fixed_xml": "<UNNumber>UN1203</UNNumber>",
    },
    {
        "standard_slug": "elemica-supply", "code": "ELEMICA-COA-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./ShipmentNotice/CertificateOfAnalysis/LotNumber", "bt_reference": "BT-158",
        "summary": "Elemica chemical interchange error: Certificate of Analysis (CoA) manufacturer lot number missing or unverified.",
        "fix_hint": "Include the verified production batch or manufacturer lot number matching bulk chemical delivery drums.",
        "sample_bad_xml": "<CertificateOfAnalysis lotNumber=\"\"/>",
        "sample_fixed_xml": "<CertificateOfAnalysis lotNumber=\"LOT-2026-CH-994\"/>",
    },

    # ── Guyana: GRA e-Invoicing ────────────────────────────────────────
    {
        "standard_slug": "gra-guyana", "code": "GY-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/Supplier/TIN", "bt_reference": "BT-31",
        "summary": "Taxpayer Identification Number (TIN) 9-digit format check validation failure with Guyana Revenue Authority.",
        "fix_hint": "Supply the registered 9-digit TIN assigned by the Guyana Revenue Authority (GRA).",
        "sample_bad_xml": "<TIN>12345</TIN>",
        "sample_fixed_xml": "<TIN>100123456</TIN>",
    },
    {
        "standard_slug": "gra-guyana", "code": "GY-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Summary/VATAmount", "bt_reference": "BT-110",
        "summary": "Statutory 14.00% standard Guyana Value-Added Tax (VAT) computation mismatch against taxable net total.",
        "fix_hint": "Recalculate VATAmount = round(TaxableSupplyAmount * 0.14, 2) in accordance with the Guyana Value-Added Tax Act.",
        "sample_bad_xml": "<VATAmount>100.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>140.00</VATAmount>",
    },
    # ── High-Frequency Daily Rules: Peppol, Germany, France ────────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R058", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:InvoiceLine/cac:Price/cbc:PriceAmount", "bt_reference": "BT-146",
        "summary": "Invoice line net price (BT-146) must equal gross price (BT-148) minus item price discount (BT-147).",
        "fix_hint": "Ensure PriceAmount = BaseAmount - AllowanceAmount when an item price discount is specified.",
        "sample_bad_xml": "<cac:Price><cbc:PriceAmount currencyID=\"EUR\">100.00</cbc:PriceAmount><cbc:BaseQuantity>1</cbc:BaseQuantity><cac:AllowanceCharge><cbc:Amount currencyID=\"EUR\">10.00</cbc:Amount><cbc:BaseAmount currencyID=\"EUR\">100.00</cbc:BaseAmount></cac:AllowanceCharge></cac:Price>",
        "sample_fixed_xml": "<cac:Price><cbc:PriceAmount currencyID=\"EUR\">90.00</cbc:PriceAmount><cbc:BaseQuantity>1</cbc:BaseQuantity><cac:AllowanceCharge><cbc:Amount currencyID=\"EUR\">10.00</cbc:Amount><cbc:BaseAmount currencyID=\"EUR\">100.00</cbc:BaseAmount></cac:AllowanceCharge></cac:Price>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R059", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:PaymentTerms/cbc:Note", "bt_reference": "BT-20",
        "summary": "Payment terms note length (BT-20) cannot exceed statutory EN 16931 maximum length of 250 characters.",
        "fix_hint": "Truncate the PaymentTerms/Note narrative text to 250 characters or less.",
        "sample_bad_xml": "<cac:PaymentTerms><cbc:Note>[Narrative text exceeding 250 characters statutory length limit...]</cbc:Note></cac:PaymentTerms>",
        "sample_fixed_xml": "<cac:PaymentTerms><cbc:Note>Net 30 days payment due upon receipt.</cbc:Note></cac:PaymentTerms>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-27", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID/@schemeID", "bt_reference": "BT-30",
        "summary": "German XRechnung rule BR-DE-27: Seller legal entity registration schemeID attribute mandatory when CompanyID is present.",
        "fix_hint": "Specify the appropriate ISO 6523 scheme ID code (e.g. 0204 for German Commercial Register) on CompanyID.",
        "sample_bad_xml": "<cbc:CompanyID>HRB12345</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID schemeID=\"0204\">HRB12345</cbc:CompanyID>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-CURRENCY-04", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ram:IncludedSupplyChainTradeLineItem/ram:SpecifiedLineTradeAgreement/ram:NetPriceProductTradePrice/ram:ChargeAmount/@currencyID", "bt_reference": "BT-146",
        "summary": "Line item trade pricing currency identifiers must be identical to the invoice header billing currency.",
        "fix_hint": "Align the currencyID attribute on all line item price elements with the invoice level TaxCurrencyCode/InvoiceCurrencyCode.",
        "sample_bad_xml": "<ram:ChargeAmount currencyID=\"USD\">100.00</ram:ChargeAmount>",
        "sample_fixed_xml": "<ram:ChargeAmount currencyID=\"EUR\">100.00</ram:ChargeAmount>",
    },
    # ── High-Frequency Daily Rules: Italy, Poland, Mexico, India ───────
    {
        "standard_slug": "fatturapa", "code": "SDI-00462", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FatturaElettronicaHeader/DatiTrasmissione/FormatoTrasmissione", "bt_reference": "BT-24",
        "summary": "FormatoTrasmissione FPA12 deve essere utilizzato esclusivamente per fatture verso la Pubblica Amministrazione.",
        "fix_hint": "Impostare FormatoTrasmissione a FPR12 per fatture verso privati e B2B (oppure FPA12 se il destinatario è un ente pubblico).",
        "sample_bad_xml": "<FormatoTrasmissione>FPA12</FormatoTrasmissione><CodiceDestinatario>ABC1234</CodiceDestinatario>",
        "sample_fixed_xml": "<FormatoTrasmissione>FPR12</FormatoTrasmissione><CodiceDestinatario>ABC1234</CodiceDestinatario>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-137", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Fa/P_13_1", "bt_reference": "BT-109",
        "summary": "Suma wartości sprzedaży netto P_13_1 różni się od sumy pozycji o więcej niż dopuszczalny błąd zaokrąglenia.",
        "fix_hint": "Przelicz wartość sprzedaży netto P_13_1 jako dokładną sumę kwot netto ze wszystkich pozycji faktury.",
        "sample_bad_xml": "<P_13_1>999.00</P_13_1>",
        "sample_fixed_xml": "<P_13_1>1000.00</P_13_1>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40161", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cfdi:Complemento/cce11:ComercioExterior", "bt_reference": "BT-24",
        "summary": "Factura con clave de exportación '02' (definitiva con clave A1) requiere obligatoriamente el complemento de Comercio Exterior.",
        "fix_hint": "Incorporar el nodo cfdi:Complemento/cce11:ComercioExterior con versión 1.1 cuando Exportacion='02'.",
        "sample_bad_xml": "<cfdi:Comprobante Exportacion=\"02\"/>",
        "sample_fixed_xml": "<cfdi:Comprobante Exportacion=\"02\"><cfdi:Complemento><cce11:ComercioExterior Version=\"1.1\"/></cfdi:Complemento></cfdi:Comprobante>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2169", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./DocDtls/PortCode", "bt_reference": "BT-24",
        "summary": "Export invoice with tax payment (ExpTyp='WPAY') requires a valid 6-character ICEGATE Indian port code.",
        "fix_hint": "Specify a valid 6-character port code (e.g. INNSA1 for Nhava Sheva) in DocDtls/PortCode.",
        "sample_bad_xml": "<DocDtls><Typ>EXP</Typ><PortCode></PortCode></DocDtls>",
        "sample_fixed_xml": "<DocDtls><Typ>EXP</Typ><PortCode>INNSA1</PortCode></DocDtls>",
    },
    # ── High-Frequency Daily Rules: Saudi, Brazil, HIPAA, Vertex ────────
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-INV-16", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ext:UBLExtensions//ds:X509Data/ds:X509Certificate", "bt_reference": "BT-34",
        "summary": "Cryptographic certificate digest in X509Data does not match the leaf X.509 certificate public key.",
        "fix_hint": "Re-extract and embed the base64-encoded leaf X.509 cryptographic certificate matching the signing private key.",
        "sample_bad_xml": "<ds:X509Certificate>MIIB...mismatched_cert==</ds:X509Certificate>",
        "sample_fixed_xml": "<ds:X509Certificate>MIIE...valid_zatca_leaf_cert==</ds:X509Certificate>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-243", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./imposto/ICMS/ICMSUFDest/pFCPUFDest", "bt_reference": "BT-152",
        "summary": "Rejeição SEFAZ 243: Alíquota do ICMS interestadual com o Fundo de Combate à Pobreza (FCP) inválida para a UF de destino.",
        "fix_hint": "Informar a alíquota vigente do FCP da UF de destino (geralmente entre 1.00% e 2.00%) em pFCPUFDest.",
        "sample_bad_xml": "<pFCPUFDest>5.00</pFCPUFDest>",
        "sample_fixed_xml": "<pFCPUFDest>2.00</pFCPUFDest>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-19", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Loop2300/REF[REF01='G1']/REF02", "bt_reference": "BT-12",
        "summary": "HIPAA 837 health claim rejection: Prior authorization number (REF segment with G1 qualifier) missing when required by payer.",
        "fix_hint": "Supply the approved prior authorization number in Loop 2300 REF02 with qualifier 'G1'.",
        "sample_bad_xml": "CLM*12345*500.00~",
        "sample_fixed_xml": "CLM*12345*500.00~REF*G1*PA987654321~",
    },
    {
        "standard_slug": "vertex-tax", "code": "VERTEX-GEO-07", "rule_version": "9.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VertexEnvelope/QuotationRequest/TaxRegistration/Jurisdiction/GeoCode", "bt_reference": "BT-158",
        "summary": "Vertex indirect tax engine error: GeoCode tax jurisdiction state or postal boundary ambiguity detected.",
        "fix_hint": "Provide a complete 9-digit postal ZIP code or standard 9-digit Vertex GeoCode to resolve municipal boundary ambiguity.",
        "sample_bad_xml": "<GeoCode>90210</GeoCode>",
        "sample_fixed_xml": "<GeoCode>060370000</GeoCode>",
    },
]


def seed_batch34() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 34 logistics, energy & Caribbean/Central American standards...")
        for std in BATCH34_STANDARDS:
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
        print("Upserting Batch 34 error codes...")
        seeded_codes = 0
        for rule in BATCH34_RULES:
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
        print(f"-> {seeded_codes} Batch 34 error codes upserted.")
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

When transmitting an electronic document, logistics bill of lading, energy voucher, or statutory tax invoice under the **{std_name}** framework, clearinghouses, tax authorities, and ERP systems validate transaction payload syntax against business rules.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice or document generator emits invalid XML/EDI structure, fails statutory tax agency rules, exceeds container/milestone ceilings, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
    seed_batch34()


