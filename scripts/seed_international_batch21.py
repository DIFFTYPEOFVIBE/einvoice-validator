#!/usr/bin/env python3
"""Batch 21: Global fintech AP & logistics (Concur, Tipalti, AvidXchange, SDV) + LATAM mandates (GT, PA, PY, BO) + Core Deepening."""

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

BATCH21_STANDARDS = [
    {"slug": "concur-invoice", "display_name": "SAP Concur Invoice", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "tipalti-ap", "display_name": "Tipalti Global AP & Mass Payments", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "avid-invoice", "display_name": "AvidXchange (AvidInvoice)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "sdv-edi", "display_name": "Bolloré Logistics Freight EDI", "country_code": "FR", "syntax_family": "BOTH"},
    {"slug": "sat-guatemala", "display_name": "Guatemala SAT FEL (Factura Electrónica)", "country_code": "GT", "syntax_family": "BOTH"},
    {"slug": "dgi-panama", "display_name": "Panama DGI Factura Electrónica (SFEP)", "country_code": "PA", "syntax_family": "BOTH"},
    {"slug": "set-paraguay", "display_name": "Paraguay SET e-Kuatia (SIFEN)", "country_code": "PY", "syntax_family": "BOTH"},
    {"slug": "sin-bolivia", "display_name": "Bolivia SIN Facturación Electrónica en Línea", "country_code": "BO", "syntax_family": "BOTH"},
]

BATCH21_RULES = [
    # ── SAP Concur: Invoice ────────────────────────────────────────────
    {
        "standard_slug": "concur-invoice", "code": "CONCUR-INV-01", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./PaymentRequest/VendorRemitAddressID", "bt_reference": "BT-57",
        "summary": "SAP Concur AP rejection: vendor remittance address ID unmapped in Concur Financial Integration service.",
        "fix_hint": "Supply the active VendorRemitAddressID configured in the SAP Concur Vendor Master directory.",
        "sample_bad_xml": "<VendorRemitAddressID>UNKNOWN</VendorRemitAddressID>",
        "sample_fixed_xml": "<VendorRemitAddressID>REMIT_US_001</VendorRemitAddressID>",
    },
    {
        "standard_slug": "concur-invoice", "code": "CONCUR-POLINE-02", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./PaymentRequest/LineItem/QuantityRemaining", "bt_reference": "BT-129",
        "summary": "SAP Concur 3-way matching error: line item quantity invoiced exceeds purchase order receiving balance.",
        "fix_hint": "Correct invoice line quantity to not exceed approved receiving quantity in Concur PO matching module.",
        "sample_bad_xml": "<InvoicedQuantity>20</InvoicedQuantity><QuantityRemaining>15</QuantityRemaining>",
        "sample_fixed_xml": "<InvoicedQuantity>15</InvoicedQuantity><QuantityRemaining>15</QuantityRemaining>",
    },

    # ── Tipalti: Global AP & Mass Payments ─────────────────────────────
    {
        "standard_slug": "tipalti-ap", "code": "TIPALTI-PAY-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./PayeeDetails/TaxComplianceStatus", "bt_reference": "BT-31",
        "summary": "Tipalti payout hold: payee tax documentation (W-9 / W-8BEN) missing or uncertified for digital disbursement.",
        "fix_hint": "Prompt payee to submit and certify statutory tax forms in the Tipalti Payee Portal before payment release.",
        "sample_bad_xml": "{\"status\": \"ON_HOLD\", \"reason\": \"W9_FORM_MISSING\"}",
        "sample_fixed_xml": "{\"status\": \"PAYABLE\", \"tax_form_certified\": true}",
    },
    # ── AvidXchange: AvidInvoice ───────────────────────────────────────
    {
        "standard_slug": "avid-invoice", "code": "AVID-ACC-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./InvoiceHeader/AccountingWorkflowID", "bt_reference": "BT-19",
        "summary": "AvidInvoice workflow error: general ledger accounting code unapproved or accounting division code unmapped.",
        "fix_hint": "Supply the active AvidXchange workflow code matching buyer's general ledger integration profile.",
        "sample_bad_xml": "<AccountingWorkflowID>UNMAPPED</AccountingWorkflowID>",
        "sample_fixed_xml": "<AccountingWorkflowID>WF_AP_CORP_01</AccountingWorkflowID>",
    },
    {
        "standard_slug": "avid-invoice", "code": "AVID-VEND-02", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./InvoiceHeader/InvoiceNumber", "bt_reference": "BT-1",
        "summary": "AvidXchange duplicate detection: invoice number already processed for this vendor ID and buyer company.",
        "fix_hint": "Verify whether this invoice was previously ingested or increment the invoice number for a new billing cycle.",
        "sample_bad_xml": "<InvoiceNumber>INV-1001</InvoiceNumber><Status>DUPLICATE</Status>",
        "sample_fixed_xml": "<InvoiceNumber>INV-1002</InvoiceNumber><Status>ACCEPTED</Status>",
    },

    # ── Bolloré Logistics / SDV: Freight EDI ───────────────────────────
    {
        "standard_slug": "sdv-edi", "code": "SDV-AWB-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FreightInvoice/AirWaybillNumber", "bt_reference": "BT-13",
        "summary": "Freight invoice rejection: Master Air Waybill (MAWB) or Ocean Bill of Lading (B/L) missing in shipment details.",
        "fix_hint": "Supply the 11-digit IATA standard Air Waybill number (3-digit airline prefix + 8-digit serial) in AirWaybillNumber.",
        "sample_bad_xml": "<AirWaybillNumber>12345</AirWaybillNumber>",
        "sample_fixed_xml": "<AirWaybillNumber>057-12345675</AirWaybillNumber>",
    },
    {
        "standard_slug": "sdv-edi", "code": "SDV-CUSTOMS-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FreightInvoice/ShipmentLine/HarmonizedCode", "bt_reference": "BT-158",
        "summary": "Customs clearance EDI error: Harmonized Tariff Schedule (HTS / HS) 6-10 digit classification code missing.",
        "fix_hint": "Specify the statutory 6-digit WCO Harmonized System commodity classification code for each cargo item.",
        "sample_bad_xml": "<HarmonizedCode>UNKNOWN</HarmonizedCode>",
        "sample_fixed_xml": "<HarmonizedCode>8517620000</HarmonizedCode>",
    },

    # ── Guatemala: SAT FEL (Factura Electrónica) ───────────────────────
    {
        "standard_slug": "sat-guatemala", "code": "GT-FEL-UUID-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./dte:GTDocumento/dte:SAT/dte:DTE/dte:Certificacion/dte:NumeroAutorizacion", "bt_reference": "BT-1",
        "summary": "Número de Autorización (UUID) no coincide con la firma digital emitida por el certificador autorizado por la SAT.",
        "fix_hint": "Verificar el UUID generado en formato canónico de 36 caracteres emitido por el Certificador DTE de la SAT.",
        "sample_bad_xml": "<NumeroAutorizacion>invalid-uuid</NumeroAutorizacion>",
        "sample_fixed_xml": "<NumeroAutorizacion>8F8A9876-1234-4ABC-DEF0-123456789ABC</NumeroAutorizacion>",
    },
    {
        "standard_slug": "sat-guatemala", "code": "GT-FEL-IVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./dte:Totales/dte:TotalImpuestos/dte:TotalImpuesto[@NombreCorto='IVA']/@MontoImpuesto", "bt_reference": "BT-110",
        "summary": "Cálculo del Impuesto al Valor Agregado (IVA) no coincide con la tarifa general del 12.00% vigente en Guatemala.",
        "fix_hint": "Recalcular MontoImpuesto = round(MontoGravable * 0.12, 2) según la Ley del IVA de Guatemala.",
        "sample_bad_xml": "<TotalImpuesto NombreCorto=\"IVA\" MontoImpuesto=\"10.00\"/>",
        "sample_fixed_xml": "<TotalImpuesto NombreCorto=\"IVA\" MontoImpuesto=\"12.00\"/>",
    },

    # ── Panama: DGI Factura Electrónica (SFEP) ─────────────────────────
    {
        "standard_slug": "dgi-panama", "code": "PA-CUFE-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./rFE/dGen/dCufe", "bt_reference": "BT-1",
        "summary": "Código Único de Factura Electrónica (CUFE) no coincide con el resumen criptográfico SHA-256 reglamentario de la DGI.",
        "fix_hint": "Calcular el CUFE aplicando SHA-256 sobre la cadena concatenada de RUC + DV + TipoDoc + NroDoc + Fecha + MontoTotal.",
        "sample_bad_xml": "<dCufe>invalid_cufe_hash</dCufe>",
        "sample_fixed_xml": "<dCufe>FE01200000001234567890abcdef1234567890abcdef1234567890abcdef12</dCufe>",
    },
    {
        "standard_slug": "dgi-panama", "code": "PA-ITBMS-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./rFE/dTots/dTotItbms", "bt_reference": "BT-110",
        "summary": "Cálculo del Impuesto de Transferencia de Bienes Muebles y Servicios (ITBMS) no coincide con la tarifa del 7.00%.",
        "fix_hint": "Recalcular dTotItbms = round(dTotGrav * 0.07, 2) de acuerdo con el Código Fiscal de la República de Panamá.",
        "sample_bad_xml": "<dTotItbms>5.00</dTotItbms>",
        "sample_fixed_xml": "<dTotItbms>7.00</dTotItbms>",
    },
    {
        "standard_slug": "tipalti-ap", "code": "TIPALTI-BANK-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./PayeePaymentDetails/RoutingNumber", "bt_reference": "BT-84",
        "summary": "Tipalti validation error: payee bank routing identifier (ABA / BIC / SWIFT) failed checksum verification.",
        "fix_hint": "Supply a valid 9-digit Fedwire/ABA routing number or statutory BIC code matching payee bank branch.",
        "sample_bad_xml": "<RoutingNumber>12345678</RoutingNumber>",
        "sample_fixed_xml": "<RoutingNumber>021000021</RoutingNumber>",
    },
    # ── Paraguay: SET e-Kuatia (SIFEN) ─────────────────────────────────
    {
        "standard_slug": "set-paraguay", "code": "PY-CDC-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./rDE/dDVId", "bt_reference": "BT-1",
        "summary": "Código de Control (CDC) de 44 dígitos no coincide con la cadena canónica del Documento Electrónico del SIFEN.",
        "fix_hint": "Recalcular el CDC concatenando TipoDE + RUC + DV + Timbrado + Establecimiento + PuntoExpedicion + Numero + Fecha + CodigoSeguridad.",
        "sample_bad_xml": "<dDVId>01800123450001001000000120261229123456780</dDVId>",
        "sample_fixed_xml": "<dDVId>01800123450001001000000120261229123456789</dDVId>",
    },
    {
        "standard_slug": "set-paraguay", "code": "PY-IVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./rDE/gTotSub/dTotIVA", "bt_reference": "BT-110",
        "summary": "Liquidación del Impuesto al Valor Agregado (IVA) al 10.00% no coincide con la base imponible declarada.",
        "fix_hint": "Recalcular dTotIVA = round(dSub10 / 11, 0) según la fórmula de liquidación de IVA general de la SET de Paraguay.",
        "sample_bad_xml": "<dTotIVA>90000</dTotIVA>",
        "sample_fixed_xml": "<dTotIVA>100000</dTotIVA>",
    },

    # ── Bolivia: SIN Facturación Electrónica en Línea ──────────────────
    {
        "standard_slug": "sin-bolivia", "code": "BO-CUFD-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./facturaElectronica/cabecera/cufd", "bt_reference": "BT-1",
        "summary": "Código Único de Facturación Diaria (CUFD) caducado o no vigente en el Servicio de Impuestos Nacionales (SIN).",
        "fix_hint": "Obtener un nuevo CUFD vigente a través del servicio web de obtención de códigos de facturación del SIN.",
        "sample_bad_xml": "<cufd>EXPIRED_CUFD_CODE</cufd>",
        "sample_fixed_xml": "<cufd>B1C2D3E4F5A6B7C8D9E0F1A2B3C4D5E6F7A8B9C0</cufd>",
    },
    {
        "standard_slug": "sin-bolivia", "code": "BO-IVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./facturaElectronica/cabecera/montoTotalSujetoIva", "bt_reference": "BT-110",
        "summary": "Monto total sujeto a IVA no concuerda: debe ser igual al montoTotal menos descuentos e importes no sujetos a crédito fiscal.",
        "fix_hint": "Recalcular montoTotalSujetoIva = round(montoTotal - descuentoAdicional, 2) según normativa del SIN.",
        "sample_bad_xml": "<montoTotal>1000.00</montoTotal><descuentoAdicional>100.00</descuentoAdicional><montoTotalSujetoIva>1000.00</montoTotalSujetoIva>",
        "sample_fixed_xml": "<montoTotal>1000.00</montoTotal><descuentoAdicional>100.00</descuentoAdicional><montoTotalSujetoIva>900.00</montoTotalSujetoIva>",
    },

    # ── High-Frequency Daily Rules: Peppol & Germany Deepening ─────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R013", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:InvoiceLine/cbc:InvoicedQuantity/@unitCode", "bt_reference": "BT-130",
        "summary": "Invoiced quantity unit code must be taken from the statutory UNECE Recommendation 20 and 21 code lists.",
        "fix_hint": "Specify a valid UNECE common code (e.g. C62 for piece, KGM for kilogram, HUR for hour, DAY for day).",
        "sample_bad_xml": "<cbc:InvoicedQuantity unitCode=\"PIECE\">10</cbc:InvoicedQuantity>",
        "sample_fixed_xml": "<cbc:InvoicedQuantity unitCode=\"C62\">10</cbc:InvoicedQuantity>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R015", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:InvoiceLine/cbc:LineExtensionAmount", "bt_reference": "BT-131",
        "summary": "Invoice line net amount must equal (InvoicedQuantity * ItemPrice) - LineAllowances + LineCharges.",
        "fix_hint": "Recalculate LineExtensionAmount = round(InvoicedQuantity * PriceAmount - AllowanceTotal + ChargeTotal, 2).",
        "sample_bad_xml": "<cbc:LineExtensionAmount currencyID=\"EUR\">105.00</cbc:LineExtensionAmount>",
        "sample_fixed_xml": "<cbc:LineExtensionAmount currencyID=\"EUR\">100.00</cbc:LineExtensionAmount>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-09", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cbc:BuyerReference", "bt_reference": "BT-10",
        "summary": "German XRechnung rule BR-DE-09: Buyer reference Leitweg-ID must comply with statutory routing check digit format.",
        "fix_hint": "Provide a valid Leitweg-ID (up to 32 characters, format: XX-XXXXX-XX) with correct Luhn check digit.",
        "sample_bad_xml": "<cbc:BuyerReference>12345</cbc:BuyerReference>",
        "sample_fixed_xml": "<cbc:BuyerReference>04011000-1234512345-06</cbc:BuyerReference>",
    },
    # ── High-Frequency Daily Rules: France, Italy, Poland, Mexico, India 
    {
        "standard_slug": "factur-x", "code": "FX-SIRET-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ram:ApplicableHeaderTradeAgreement/ram:SellerTradeParty/ram:SpecifiedLegalOrganization/ram:ID[@schemeID='0009']", "bt_reference": "BT-30",
        "summary": "Numéro SIRET à 14 chiffres de l'établissement vendeur invalide ou non conforme à la clé Luhn de l'INSEE.",
        "fix_hint": "Fournissez le numéro SIRET officiel à 14 chiffres de l'établissement d'émission dans l'annuaire des entreprises.",
        "sample_bad_xml": "<ram:ID schemeID=\"0009\">1234567890001</ram:ID>",
        "sample_fixed_xml": "<ram:ID schemeID=\"0009\">73282932000074</ram:ID>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00438", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FatturaElettronicaBody/DatiGenerali/DatiGeneraliDocumento/DatiBollo/ImportoBollo", "bt_reference": "BT-115",
        "summary": "BolloVirtuale valorizzato con 'SI' ma ImportoBollo assente o non conforme all'importo legale standard di 2.00 EUR.",
        "fix_hint": "Specificare ImportoBollo impostato a 2.00 qualora il campo BolloVirtuale sia valorizzato con 'SI'.",
        "sample_bad_xml": "<DatiBollo><BolloVirtuale>SI</BolloVirtuale></DatiBollo>",
        "sample_fixed_xml": "<DatiBollo><BolloVirtuale>SI</BolloVirtuale><ImportoBollo>2.00</ImportoBollo></DatiBollo>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-108", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Fa/P_6", "bt_reference": "BT-72",
        "summary": "Błędna data sprzedaży w polu P_6: data dokonania dostawy towarów nie może być późniejsza niż data wystawienia faktury P_1.",
        "fix_hint": "Ustaw datę sprzedaży P_6 na dzień faktycznej dostawy towarów lub wykonania usługi (P_6 <= P_1).",
        "sample_bad_xml": "<Fa><P_1>2026-12-29</P_1><P_6>2027-01-15</P_6></Fa>",
        "sample_fixed_xml": "<Fa><P_1>2026-12-29</P_1><P_6>2026-12-28</P_6></Fa>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40148", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cfdi:Comprobante/@Exportacion", "bt_reference": "BT-23",
        "summary": "El valor del atributo Exportacion debe corresponder a una clave del catálogo c_Exportacion del SAT (01, 02, 03, 04).",
        "fix_hint": "Especifique '01' si no aplica exportación o '02' para exportación definitiva con pedimento A1.",
        "sample_bad_xml": "<cfdi:Comprobante Exportacion=\"00\"/>",
        "sample_fixed_xml": "<cfdi:Comprobante Exportacion=\"01\"/>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2156", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ItemList/HsnCd", "bt_reference": "BT-158",
        "summary": "HSN code must contain at least 6 digits for taxpayers with aggregate annual turnover (AATO) exceeding ₹5 Crores.",
        "fix_hint": "Provide statutory 6-digit or 8-digit Harmonized System of Nomenclature (HSN) code in HsnCd.",
        "sample_bad_xml": "<HsnCd>1001</HsnCd>",
        "sample_fixed_xml": "<HsnCd>100190</HsnCd>",
    },
    # ── High-Frequency Daily Rules: Saudi, Brazil, HIPAA, Sovos ────────
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-UUID-01", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cbc:UUID", "bt_reference": "BT-1",
        "summary": "Invoice universal unique identifier (UUID) must strictly comply with RFC 4122 version 4 layout specification.",
        "fix_hint": "Generate a compliant 128-bit UUIDv4 (e.g. 8-4-4-4-12 hex string) under the cbc:UUID element.",
        "sample_bad_xml": "<cbc:UUID>12345678-ABCD-0000-000000000000</cbc:UUID>",
        "sample_fixed_xml": "<cbc:UUID>4a7b5398-3482-41b9-a9a3-5a0b7f77ac3c</cbc:UUID>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-210", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./infNFe/dest/IE", "bt_reference": "BT-48",
        "summary": "Rejeição SEFAZ 210: Inscrição Estadual (IE) do destinatário inválida para a Unidade Federativa indicada.",
        "fix_hint": "Verificar a Inscrição Estadual no Cadastro Centralizado de Contribuintes (CCC) da SEFAZ do estado do destinatário.",
        "sample_bad_xml": "<dest><UF>SP</UF><IE>1234567</IE></dest>",
        "sample_fixed_xml": "<dest><UF>SP</UF><IE>110042490114</IE></dest>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-06", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Loop2300/HI/HI01-2", "bt_reference": "BT-158",
        "summary": "HIPAA 837 health claim error: Principal diagnosis code (ICD-10-CM) format invalid or missing period in HI segment.",
        "fix_hint": "Supply valid ICD-10-CM diagnosis code with ABK/BK qualifier without dots or invalid characters.",
        "sample_bad_xml": "HI*BK:I10.0~",
        "sample_fixed_xml": "HI*BK:I10~",
    },
    {
        "standard_slug": "sovos-compliance", "code": "SOVOS-TAX-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./TaxDocument/ExemptionCertificateNumber", "bt_reference": "BT-48",
        "summary": "Sovos tax determination exception: exemption certificate number missing for statutory tax-exempt customer.",
        "fix_hint": "Provide the active state/national sales tax exemption certificate identifier in ExemptionCertificateNumber.",
        "sample_bad_xml": "<TaxDocument><CustomerExemptionCode>EXEMPT</CustomerExemptionCode></TaxDocument>",
        "sample_fixed_xml": "<TaxDocument><CustomerExemptionCode>EXEMPT</CustomerExemptionCode><ExemptionCertificateNumber>CERT-CA-2026-991</ExemptionCertificateNumber></TaxDocument>",
    },
]


def seed_batch21() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 21 global fintech AP, logistics & LATAM mandates...")
        for std in BATCH21_STANDARDS:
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
        print("Upserting Batch 21 error codes...")
        seeded_codes = 0
        for rule in BATCH21_RULES:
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
        print(f"-> {seeded_codes} Batch 21 error codes upserted.")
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

When transmitting an electronic document, AP voucher, or logistics freight payload under the **{std_name}** framework, tax authorities, clearance portals, and payment networks validate payload syntax against statutory business rules.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice or document generator emits invalid XML/EDI structure, fails recipient channel routing, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
    seed_batch21()


