#!/usr/bin/env python3
"""Batch 23: Global enterprise ERPs (Intacct, Acumatica, Deltek, Cegid) + LATAM statutory extensions (CO, EC, PE, UY) + Core Deepening."""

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

BATCH23_STANDARDS = [
    {"slug": "sage-intacct", "display_name": "Sage Intacct Cloud Financials", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "acumatica-cloud", "display_name": "Acumatica Cloud ERP", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "deltek-costpoint", "display_name": "Deltek Costpoint (GovCon AP)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "cegid-tax", "display_name": "Cegid Loop / XRP Ultimate", "country_code": "FR", "syntax_family": "BOTH"},
    {"slug": "dian-factura", "display_name": "Colombia DIAN Factura Electrónica", "country_code": "CO", "syntax_family": "BOTH"},
    {"slug": "sri-factura", "display_name": "Ecuador SRI Facturación Electrónica", "country_code": "EC", "syntax_family": "BOTH"},
    {"slug": "sunat-boleta", "display_name": "Peru SUNAT Boleta de Venta Electrónica", "country_code": "PE", "syntax_family": "BOTH"},
    {"slug": "dgi-cfe-ticket", "display_name": "Uruguay DGI e-Ticket Electrónico", "country_code": "UY", "syntax_family": "BOTH"},
]

BATCH23_RULES = [
    # ── Sage Intacct: Cloud Financials ─────────────────────────────────
    {
        "standard_slug": "sage-intacct", "code": "INTACCT-DIM-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./BillLine/Dimension/DepartmentID", "bt_reference": "BT-19",
        "summary": "Sage Intacct AP bill loader rejection: mandatory dimension (DepartmentID or LocationID) unmapped.",
        "fix_hint": "Supply the active DepartmentID or LocationID configured as required in Sage Intacct AP preferences.",
        "sample_bad_xml": "<BillLine><GLAccountNumber>6000</GLAccountNumber></BillLine>",
        "sample_fixed_xml": "<BillLine><GLAccountNumber>6000</GLAccountNumber><Dimension><DepartmentID>DEP_ENG_10</DepartmentID></Dimension></BillLine>",
    },
    {
        "standard_slug": "sage-intacct", "code": "INTACCT-VENDOR-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./BillHeader/VendorID", "bt_reference": "BT-31",
        "summary": "Sage Intacct vendor validation failure: VendorID is suspended, inactive, or missing 1099 classification.",
        "fix_hint": "Verify VendorID is active and configure 1099 tax reportable classification in Sage Intacct Vendor Master.",
        "sample_bad_xml": "<VendorID>VEND_INACTIVE</VendorID>",
        "sample_fixed_xml": "<VendorID>VEND_ACTIVE_001</VendorID>",
    },

    # ── Acumatica: Cloud ERP ───────────────────────────────────────────
    {
        "standard_slug": "acumatica-cloud", "code": "ACUMATICA-SUB-01", "rule_version": "2024R1", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./APInvoice/Detail/Subaccount", "bt_reference": "BT-19",
        "summary": "Acumatica GL error: subaccount segment combination invalid or unmapped in general ledger chart of accounts.",
        "fix_hint": "Provide a valid subaccount segment string (e.g. 00-000-000) matching Acumatica Segmented Keys structure.",
        "sample_bad_xml": "<Subaccount>INVALID_SUB</Subaccount>",
        "sample_fixed_xml": "<Subaccount>01-100-000</Subaccount>",
    },
    # ── Deltek: Costpoint (GovCon AP) ──────────────────────────────────
    {
        "standard_slug": "deltek-costpoint", "code": "DELTEK-CLIN-01", "rule_version": "8.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VoucherLine/ContractLineItemNumber", "bt_reference": "BT-132",
        "summary": "Deltek Costpoint GovCon AP rejection: Contract Line Item Number (CLIN) or ACRN funding balance variance.",
        "fix_hint": "Verify 4-digit CLIN number and ensure billing amount balances with approved ACRN government contract funds.",
        "sample_bad_xml": "<ContractLineItemNumber>1</ContractLineItemNumber>",
        "sample_fixed_xml": "<ContractLineItemNumber>0001</ContractLineItemNumber>",
    },
    {
        "standard_slug": "deltek-costpoint", "code": "DELTEK-PO-02", "rule_version": "8.2", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./VoucherHeader/FARComplianceStatement", "bt_reference": "BT-24",
        "summary": "Deltek Costpoint compliance check failure: mandatory FAR/DFARS flow-down compliance clause missing.",
        "fix_hint": "Include the statutory FAR compliance clause assertion in the government subcontract voucher header.",
        "sample_bad_xml": "<VoucherHeader/>",
        "sample_fixed_xml": "<VoucherHeader><FARComplianceStatement>COMPLIANT_FAR_52_216_7</FARComplianceStatement></VoucherHeader>",
    },

    # ── Cegid: Loop / XRP Ultimate ─────────────────────────────────────
    {
        "standard_slug": "cegid-tax", "code": "CEGID-FEC-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./EcritureComptable/DateLettrage", "bt_reference": "BT-2",
        "summary": "Erreur de conformité FEC (Fichier des Écritures Comptables): format de date invalide (AAAA-MM-JJ obligatoire).",
        "fix_hint": "Formater toutes les dates d'écritures comptables au format légal ISO AAAA-MM-JJ selon les exigences de la DGFIP.",
        "sample_bad_xml": "<DateLettrage>29/12/2026</DateLettrage>",
        "sample_fixed_xml": "<DateLettrage>2026-12-29</DateLettrage>",
    },
    {
        "standard_slug": "cegid-tax", "code": "CEGID-PDP-02", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./ConnexionPDP/StatutJeton", "bt_reference": "BT-34",
        "summary": "Rejet passerelle Cegid Facturation: certificat d'accès sécurisé à la PDP partenaire expiré ou non homologué.",
        "fix_hint": "Renouveler le certificat électronique ou le jeton d'authentification API de la PDP dans les paramètres Cegid.",
        "sample_bad_xml": "{\"statut\": \"ERREUR\", \"message\": \"CERTIFICAT_EXPIRE\"}",
        "sample_fixed_xml": "{\"statut\": \"CONNECTE\", \"message\": \"CERTIFICAT_VALIDE\"}",
    },

    # ── Colombia: DIAN Factura Electrónica ─────────────────────────────
    {
        "standard_slug": "dian-factura", "code": "DIAN-CUFE-01", "rule_version": "2.1", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cbc:UUID[@schemeName='CUFE-SHA384']", "bt_reference": "BT-1",
        "summary": "Código Único de Factura Electrónica (CUFE) no coincide con el cálculo criptográfico SHA-384 reglamentario de la DIAN.",
        "fix_hint": "Recalcular el CUFE aplicando SHA-384 sobre NumFac + FecFac + HorFac + ValFac + CodImp1 + ValImp1 + ValTot + ClaveTecnica.",
        "sample_bad_xml": "<cbc:UUID schemeName=\"CUFE-SHA384\">invalid_cufe_hash</cbc:UUID>",
        "sample_fixed_xml": "<cbc:UUID schemeName=\"CUFE-SHA384\">a1b2c3d4e5f6...sha384_valid==</cbc:UUID>",
    },
    {
        "standard_slug": "dian-factura", "code": "DIAN-IVA-05", "rule_version": "2.1", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal[cac:TaxCategory/cac:TaxScheme/cbc:ID='01']/cbc:TaxAmount", "bt_reference": "BT-110",
        "summary": "El cálculo del IVA a la tarifa general del 19.00% no coincide con la base imponible gravada en el tramo de impuestos.",
        "fix_hint": "Recalcular TaxAmount = round(TaxableAmount * 0.19, 2) según las reglas de redondeo técnico de la DIAN.",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"COP\">18000.00</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"COP\">19000.00</cbc:TaxAmount>",
    },

    # ── Ecuador: SRI Facturación Electrónica ───────────────────────────
    {
        "standard_slug": "sri-factura", "code": "SRI-CLAVE-01", "rule_version": "2.1", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./factura/infoTributaria/tipoEmision", "bt_reference": "BT-23",
        "summary": "Tipo de emisión en la clave de acceso de 49 dígitos no autorizado para ambiente de producción del SRI (debe ser 1: Emisión Normal).",
        "fix_hint": "Establecer tipoEmision en '1' (Emisión Normal) en la clave de acceso y en infoTributaria.",
        "sample_bad_xml": "<tipoEmision>2</tipoEmision>",
        "sample_fixed_xml": "<tipoEmision>1</tipoEmision>",
    },
    {
        "standard_slug": "sri-factura", "code": "SRI-IVA-05", "rule_version": "2.1", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./factura/infoFactura/totalConImpuestos/totalImpuesto[codigoPorcentaje='4']/valor", "bt_reference": "BT-110",
        "summary": "Liquidación del IVA a la tarifa general del 15.00% no coincide con la base imponible declarada ante el SRI.",
        "fix_hint": "Recalcular valor = round(baseImponible * 0.15, 2) según la tarifa oficial de IVA del 15% vigente en Ecuador.",
        "sample_bad_xml": "<valor>12.00</valor>",
        "sample_fixed_xml": "<valor>15.00</valor>",
    },
    {
        "standard_slug": "acumatica-cloud", "code": "ACUMATICA-TAX-02", "rule_version": "2024R1", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./APInvoice/Detail/TaxCategoryID", "bt_reference": "BT-151",
        "summary": "Acumatica tax calculation failure: line item TaxCategoryID unmapped in the Tax Agency configuration.",
        "fix_hint": "Assign an active TaxCategoryID (e.g. TAXABLE, EXEMPT) configured in Acumatica Taxes module.",
        "sample_bad_xml": "<TaxCategoryID>UNKNOWN</TaxCategoryID>",
        "sample_fixed_xml": "<TaxCategoryID>TAXABLE</TaxCategoryID>",
    },
    # ── Peru: SUNAT Boleta de Venta Electrónica ────────────────────────
    {
        "standard_slug": "sunat-boleta", "code": "SUNAT-BVE-01", "rule_version": "2.1", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cac:PartyIdentification/cbc:ID", "bt_reference": "BT-48",
        "summary": "Para boletas de venta con importe total igual o superior a 700 PEN, el DNI de 8 dígitos del adquirente es obligatorio.",
        "fix_hint": "Identificar al adquirente con su DNI de 8 dígitos verificado ante el RENIEC cuando el monto supere los 700 soles.",
        "sample_bad_xml": "<cbc:ID schemeID=\"0\">00000000</cbc:ID>",
        "sample_fixed_xml": "<cbc:ID schemeID=\"1\">12345678</cbc:ID>",
    },
    {
        "standard_slug": "sunat-boleta", "code": "SUNAT-IGV-05", "rule_version": "2.1", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal[cac:TaxCategory/cac:TaxScheme/cbc:ID='1000']/cbc:TaxAmount", "bt_reference": "BT-110",
        "summary": "Cálculo del Impuesto General a las Ventas (IGV) al 18.00% no coincide con la base imponible de operaciones gravadas.",
        "fix_hint": "Recalcular TaxAmount = round(TaxableAmount * 0.18, 2) según el catálogo 07 de la SUNAT.",
        "sample_bad_xml": "<cbc:TaxAmount currencyID=\"PEN\">15.00</cbc:TaxAmount>",
        "sample_fixed_xml": "<cbc:TaxAmount currencyID=\"PEN\">18.00</cbc:TaxAmount>",
    },

    # ── Uruguay: DGI e-Ticket Electrónico (B2C) ────────────────────────
    {
        "standard_slug": "dgi-cfe-ticket", "code": "DGI-UY-TICKET-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./CFE/Encabezado/Receptor/DocRecep", "bt_reference": "BT-48",
        "summary": "Cédula de Identidad uruguaya del receptor del e-Ticket no supera la validación del dígito verificador módulo 10.",
        "fix_hint": "Verificar la Cédula de Identidad con algoritmo módulo 10 de la Dirección Nacional de Identificación Civil de Uruguay.",
        "sample_bad_xml": "<DocRecep>12345678</DocRecep>",
        "sample_fixed_xml": "<DocRecep>12345672</DocRecep>",
    },
    {
        "standard_slug": "dgi-cfe-ticket", "code": "DGI-UY-MNT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./CFE/Totales/MntTotal", "bt_reference": "BT-115",
        "summary": "Monto total a pagar en el e-Ticket no coincide con la suma de montos netos gravados más impuestos y percepciones.",
        "fix_hint": "Recalcular MntTotal = round(MntNetoIVATasaBasica + MntIVATasaBasica + MntNetoIVATasaMin + MntIVATasaMin + MntTotalNoGravado, 2).",
        "sample_bad_xml": "<MntTotal>1000.00</MntTotal>",
        "sample_fixed_xml": "<MntTotal>1220.00</MntTotal>",
    },

    # ── High-Frequency Daily Rules: Peppol & Germany Deepening ─────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R017", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:PaymentTerms/cbc:Note", "bt_reference": "BT-20",
        "summary": "Payment terms description or payment due date must be provided in all Peppol BIS 3.0 invoices.",
        "fix_hint": "Provide statutory payment terms description in PaymentTerms/Note or explicit cbc:DueDate.",
        "sample_bad_xml": "<cac:PaymentTerms/>",
        "sample_fixed_xml": "<cac:PaymentTerms><cbc:Note>Payment due within 30 days of receipt.</cbc:Note></cac:PaymentTerms>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R018", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:InvoiceLine/cac:Item/cbc:Name", "bt_reference": "BT-153",
        "summary": "Each invoice line item must assert an item name (BT-153) describing the goods or services provided.",
        "fix_hint": "Specify the item description or product name in cac:InvoiceLine/cac:Item/cbc:Name.",
        "sample_bad_xml": "<cac:Item><cbc:Description/></cac:Item>",
        "sample_fixed_xml": "<cac:Item><cbc:Name>Professional Consulting Services</cbc:Name></cac:Item>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-11", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:ProjectReference/cbc:ID", "bt_reference": "BT-11",
        "summary": "German XRechnung rule BR-DE-11: Project reference identifier (BT-11) format invalid when project reference is asserted.",
        "fix_hint": "Supply the valid public procurement project reference code under ProjectReference/ID.",
        "sample_bad_xml": "<cac:ProjectReference><cbc:ID/></cac:ProjectReference>",
        "sample_fixed_xml": "<cac:ProjectReference><cbc:ID>PRJ-BUND-2026-991</cbc:ID></cac:ProjectReference>",
    },
    # ── High-Frequency Daily Rules: France, Italy, Poland, Mexico, India 
    {
        "standard_slug": "factur-x", "code": "FX-TOTAL-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:DuePayableAmount", "bt_reference": "BT-115",
        "summary": "Montant net à payer (DuePayableAmount) non conforme à la formule MontantTotalTTC - AcomptesVerses + MontantArrondi.",
        "fix_hint": "Recalculez DuePayableAmount = round(GrandTotalAmount - PrepaidAmount + RoundingAmount, 2).",
        "sample_bad_xml": "<ram:DuePayableAmount>120.00</ram:DuePayableAmount><ram:GrandTotalAmount>120.00</ram:GrandTotalAmount><ram:PrepaidAmount>20.00</ram:PrepaidAmount>",
        "sample_fixed_xml": "<ram:DuePayableAmount>100.00</ram:DuePayableAmount><ram:GrandTotalAmount>120.00</ram:GrandTotalAmount><ram:PrepaidAmount>20.00</ram:PrepaidAmount>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00435", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FatturaElettronicaBody/DatiGenerali/DatiGeneraliDocumento/Causale", "bt_reference": "BT-22",
        "summary": "Causale documento non valida o supera la lunghezza massima consentita di 200 caratteri per riga nel tracciato SDI.",
        "fix_hint": "Suddividere il testo della causale in più elementi <Causale> ciascuno di lunghezza massima non superiore a 200 caratteri.",
        "sample_bad_xml": "<Causale>[Testo superiore a 200 caratteri continui]</Causale>",
        "sample_fixed_xml": "<Causale>Prestazione di consulenza informatica mese di dicembre 2026</Causale>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-114", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Podmiot2/DaneIdentyfikacyjne/NIP", "bt_reference": "BT-48",
        "summary": "Błędna suma kontrolna numeru NIP nabywcy w transakcji krajowej objętej podatkiem VAT w strukturze FA(2).",
        "fix_hint": "Podaj prawidłowy 10-cyfrowy NIP nabywcy zweryfikowany z algorytmem sumy kontrolnej MF (wagi 6,5,7,2,3,4,5,6,7).",
        "sample_bad_xml": "<NIP>1234567890</NIP>",
        "sample_fixed_xml": "<NIP>5252445700</NIP>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40150", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cfdi:Conceptos/cfdi:Concepto/@ObjetoImp", "bt_reference": "BT-151",
        "summary": "El concepto contiene impuestos trasladados pero el atributo ObjetoImp está definido como '01' (No objeto de impuesto).",
        "fix_hint": "Cambiar el atributo ObjetoImp a '02' (Sí objeto de impuesto) cuando existan nodos de impuestos trasladados o retenidos.",
        "sample_bad_xml": "<cfdi:Concepto ObjetoImp=\"01\"><cfdi:Impuestos><cfdi:Traslados/></cfdi:Impuestos></cfdi:Concepto>",
        "sample_fixed_xml": "<cfdi:Concepto ObjetoImp=\"02\"><cfdi:Impuestos><cfdi:Traslados/></cfdi:Impuestos></cfdi:Concepto>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2158", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./BuyerDtls/Pin", "bt_reference": "BT-53",
        "summary": "Recipient PIN code must be a valid 6-digit postal code whose prefix matches the 2-digit Place of Supply (POS) state code.",
        "fix_hint": "Provide a valid 6-digit postal PIN code in BuyerDtls/Pin matching the buyer's statutory state jurisdiction.",
        "sample_bad_xml": "<Pin>000000</Pin>",
        "sample_fixed_xml": "<Pin>400001</Pin>",
    },
    # ── High-Frequency Daily Rules: Saudi, Brazil, HIPAA, ONESOURCE ────
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-QR-04", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:AdditionalDocumentReference[cbc:ID='QR']/cbc:EmbeddedDocumentBinaryObject", "bt_reference": "BT-1",
        "summary": "Cryptographic public key bytes tag 6 or ECDSA signature tag 5 missing in Base64 TLV QR code payload.",
        "fix_hint": "Ensure all 8 mandatory TLV tags for Phase 2 clearance invoices are present in the Base64 QR code stream.",
        "sample_bad_xml": "<cbc:EmbeddedDocumentBinaryObject>[TLV QR missing tag 6]</cbc:EmbeddedDocumentBinaryObject>",
        "sample_fixed_xml": "<cbc:EmbeddedDocumentBinaryObject>[Full 8-tag TLV QR payload]</cbc:EmbeddedDocumentBinaryObject>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-215", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./infNFe", "bt_reference": "BT-1",
        "summary": "Rejeição SEFAZ 215: Falha no schema XML da NF-e (elemento inesperado, ordem inválida ou tag obrigatória ausente).",
        "fix_hint": "Validar o arquivo XML contra o arquivo XSD oficial do layout da NF-e versão 4.00 antes da transmissão assíncrona.",
        "sample_bad_xml": "<infNFe><dest/><emit/></infNFe>",
        "sample_fixed_xml": "<infNFe><ide/><emit/><dest/></infNFe>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-08", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Loop2000B/SBR/SBR02", "bt_reference": "BT-48",
        "summary": "HIPAA 837 health claim rejection: Individual relationship code missing or invalid in Loop 2000B SBR02 segment.",
        "fix_hint": "Supply valid relationship code (e.g. 18 for self, 01 for spouse, 19 for child) under SBR02.",
        "sample_bad_xml": "SBR*P**GROUP01******~",
        "sample_fixed_xml": "SBR*P*18*GROUP01******~",
    },
    {
        "standard_slug": "onesource-tax", "code": "ONESOURCE-LINE-04", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxDocument/LineItems/LineItem/ShipFromAddress/State", "bt_reference": "BT-55",
        "summary": "ONESOURCE indirect tax engine error: Ship-from 2-letter state code invalid for interstate sales tax calculation.",
        "fix_hint": "Provide a valid 2-letter postal abbreviation (e.g. CA, NY, TX) in ShipFromAddress/State.",
        "sample_bad_xml": "<ShipFromAddress><State>CALIFORNIA</State></ShipFromAddress>",
        "sample_fixed_xml": "<ShipFromAddress><State>CA</State></ShipFromAddress>",
    },
]


def seed_batch23() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 23 global ERPs & LATAM statutory extensions...")
        for std in BATCH23_STANDARDS:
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
        print("Upserting Batch 23 error codes...")
        seeded_codes = 0
        for rule in BATCH23_RULES:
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
        print(f"-> {seeded_codes} Batch 23 error codes upserted.")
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

When transmitting an electronic document, ERP ledger entry, or statutory sales receipt under the **{std_name}** framework, tax authorities, clearance hubs, and financial platforms validate payload syntax against statutory business rules.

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
    seed_batch23()


