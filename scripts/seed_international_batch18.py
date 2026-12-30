#!/usr/bin/env python3
"""Batch 18: Global enterprise procurement (Ariba, Ivalua, Taulia, GEP) + XK, MD, GE, AM + Core Deepening."""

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

BATCH18_STANDARDS = [
    {"slug": "ariba-cxml", "display_name": "SAP Ariba cXML (SAP Business Network)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "ivalua-ap", "display_name": "Ivalua Procurement & AP Automation", "country_code": "FR", "syntax_family": "BOTH"},
    {"slug": "taulia-einvoice", "display_name": "Taulia Working Capital & Invoicing", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "gep-smart", "display_name": "GEP SMART Procure-to-Pay", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "fiskal-ks", "display_name": "Kosovo ATK Fiskalizimi", "country_code": "XK", "syntax_family": "BOTH"},
    {"slug": "efactura-md", "display_name": "Moldova SFS e-Factura", "country_code": "MD", "syntax_family": "BOTH"},
    {"slug": "rsge-invoice", "display_name": "Georgia RS.ge e-Invoice", "country_code": "GE", "syntax_family": "BOTH"},
    {"slug": "taxservice-am", "display_name": "Armenia SRC e-Invoicing", "country_code": "AM", "syntax_family": "BOTH"},
]

BATCH18_RULES = [
    # ── SAP Ariba: cXML (SAP Business Network) ─────────────────────────
    {
        "standard_slug": "ariba-cxml", "code": "ARIBA-CXML-01", "rule_version": "1.2", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cXML/Header/From/Credential/Identity", "bt_reference": "BT-34",
        "summary": "SAP Business Network rejection: sender Ariba Network ID (ANID) credential unmapped or unauthorized for buyer.",
        "fix_hint": "Supply the registered Ariba Network ID in cXML/Header/From/Credential with domain='NetworkID'.",
        "sample_bad_xml": "<Credential domain=\"NetworkID\"><Identity>AN_UNMAPPED</Identity></Credential>",
        "sample_fixed_xml": "<Credential domain=\"NetworkID\"><Identity>AN01000000001</Identity></Credential>",
    },
    {
        "standard_slug": "ariba-cxml", "code": "ARIBA-POLINE-02", "rule_version": "1.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./InvoiceDetailItem/InvoiceDetailItemReference/@lineNumber", "bt_reference": "BT-132",
        "summary": "Ariba PO-flip matching failure: line item does not reference a valid purchase order line number.",
        "fix_hint": "Reference the approved purchase order line item number under InvoiceDetailItemReference lineNumber attribute.",
        "sample_bad_xml": "<InvoiceDetailItem lineNumber=\"1\"><InvoiceDetailItemReference/></InvoiceDetailItem>",
        "sample_fixed_xml": "<InvoiceDetailItem lineNumber=\"1\"><InvoiceDetailItemReference lineNumber=\"1\"/></InvoiceDetailItem>",
    },

    # ── Ivalua: Procurement & AP Automation ────────────────────────────
    {
        "standard_slug": "ivalua-ap", "code": "IVALUA-MATCH-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./InvoiceLine/LineUnitPrice", "bt_reference": "BT-146",
        "summary": "Ivalua 3-way matching rejection: line unit price exceeds contract and purchase order matching tolerance.",
        "fix_hint": "Align line item unit price to the approved purchase order rate configured in buyer's Ivalua instance.",
        "sample_bad_xml": "<LineUnitPrice>150.00</LineUnitPrice><POUnitPrice>120.00</POUnitPrice>",
        "sample_fixed_xml": "<LineUnitPrice>120.00</LineUnitPrice><POUnitPrice>120.00</POUnitPrice>",
    },
    # ── Taulia: Working Capital & Invoicing ────────────────────────────
    {
        "standard_slug": "taulia-einvoice", "code": "TAULIA-DISPATCH-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./InvoiceHeader/SupplierId", "bt_reference": "BT-31",
        "summary": "Taulia platform error: supplier vendor profile is not verified or inactive for digital invoice submission.",
        "fix_hint": "Complete electronic invoicing enrollment and bank verification in the Taulia Supplier Portal.",
        "sample_bad_xml": "{\"status\": \"REJECTED\", \"error\": \"SUPPLIER_NOT_ACTIVE\"}",
        "sample_fixed_xml": "{\"status\": \"DELIVERED\", \"supplier_verified\": true, \"invoice_id\": \"TAU-10029\"}",
    },
    {
        "standard_slug": "taulia-einvoice", "code": "TAULIA-TERMS-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./InvoiceHeader/PaymentTermsCode", "bt_reference": "BT-20",
        "summary": "Taulia early payment matching exception: dynamic discounting payment terms syntax mismatch.",
        "fix_hint": "Supply the standard payment term code agreed in buyer's Taulia Early Payment program (e.g. 2_10_NET_30).",
        "sample_bad_xml": "<PaymentTermsCode>IMMEDIATE</PaymentTermsCode>",
        "sample_fixed_xml": "<PaymentTermsCode>2_10_NET_30</PaymentTermsCode>",
    },

    # ── GEP SMART: Procure-to-Pay ──────────────────────────────────────
    {
        "standard_slug": "gep-smart", "code": "GEP-CXML-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cXML/Request/InvoiceDetailRequest/InvoiceDetailRequestHeader/@companyCode", "bt_reference": "BT-10",
        "summary": "GEP SMART AP dispatch error: buyer business entity identifier (companyCode) invalid or unmapped.",
        "fix_hint": "Verify buyer's 4-character company code registered in the GEP SMART enterprise organization hierarchy.",
        "sample_bad_xml": "<InvoiceDetailRequestHeader companyCode=\"9999\">",
        "sample_fixed_xml": "<InvoiceDetailRequestHeader companyCode=\"1000\">",
    },
    {
        "standard_slug": "gep-smart", "code": "GEP-APPROVAL-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./InvoiceDetailItem/Distribution/Accounting/@costCenter", "bt_reference": "BT-19",
        "summary": "GEP SMART line item accounting validation error: Cost Center or WBS code rejected by ERP pre-check.",
        "fix_hint": "Provide a valid, active cost center or accounting distribution element configured in buyer's ERP master data.",
        "sample_bad_xml": "<Accounting costCenter=\"INVALID_CC\"/>",
        "sample_fixed_xml": "<Accounting costCenter=\"CC_CORP_1010\"/>",
    },

    # ── Kosovo: ATK Fiskalizimi ────────────────────────────────────────
    {
        "standard_slug": "fiskal-ks", "code": "KS-FISK-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Fatura/Biznesi/NFB", "bt_reference": "BT-31",
        "summary": "Numri Fiskal i Biznesit (NFB) i lëshuesit të faturës nuk është i vlefshëm sipas Administratës Tatimore të Kosovës (ATK).",
        "fix_hint": "Vendosni Numrin Fiskal të Biznesit (NFB) zyrtar 9-shifror të lëshuar nga ATK në fushën NFB.",
        "sample_bad_xml": "<NFB>60012</NFB>",
        "sample_fixed_xml": "<NFB>600123456</NFB>",
    },
    {
        "standard_slug": "fiskal-ks", "code": "KS-TVSH-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Fatura/TotaliTVSH", "bt_reference": "BT-110",
        "summary": "Llogaritja e Tatimit mbi Vlerën e Shtuar (TVSH) nuk përputhet me shkallën standarde prej 18.00% në Kosovë.",
        "fix_hint": "Rillogaritni TotaliTVSH = round(BazaTatimore * 0.18, 2) sipas Ligjit për TVSH të Kosovës.",
        "sample_bad_xml": "<TotaliTVSH>15.00</TotaliTVSH>",
        "sample_fixed_xml": "<TotaliTVSH>18.00</TotaliTVSH>",
    },

    # ── Moldova: SFS e-Factura ─────────────────────────────────────────
    {
        "standard_slug": "efactura-md", "code": "MD-IDNO-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./eFactura/Furnizor/IDNO", "bt_reference": "BT-31",
        "summary": "Codul fiscal / IDNO al furnizorului nu corespunde registrului oficial al Serviciului Fiscal de Stat (SFS).",
        "fix_hint": "Introduceți codul IDNO format din 13 cifre atribuit persoanei juridice în Registrul de Stat al Moldovei.",
        "sample_bad_xml": "<IDNO>1001234</IDNO>",
        "sample_fixed_xml": "<IDNO>1002600123456</IDNO>",
    },
    {
        "standard_slug": "efactura-md", "code": "MD-TVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./eFactura/Totaluri/TotalTVA", "bt_reference": "BT-110",
        "summary": "Calculul Taxei pe Valoarea Adăugată (TVA) nu corespunde cotei standard de 20.00% din Republica Moldova.",
        "fix_hint": "Recalculați TotalTVA = round(BazaImpozabila * 0.20, 2) conform Codului Fiscal al Republicii Moldova.",
        "sample_bad_xml": "<TotalTVA>18.00</TotalTVA>",
        "sample_fixed_xml": "<TotalTVA>20.00</TotalTVA>",
    },
    {
        "standard_slug": "ivalua-ap", "code": "IVALUA-TAX-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./InvoiceLine/TaxRegistration/TaxCode", "bt_reference": "BT-151",
        "summary": "Ivalua ERP interface error: line tax category code is unmapped in enterprise chart of accounts.",
        "fix_hint": "Provide a valid statutory tax rate code mapped to buyer's Ivalua procurement ledger.",
        "sample_bad_xml": "<TaxCode>UNKNOWN</TaxCode>",
        "sample_fixed_xml": "<TaxCode>VAT_STD_20</TaxCode>",
    },
    # ── Georgia: RS.ge e-Invoice ───────────────────────────────────────
    {
        "standard_slug": "rsge-invoice", "code": "GE-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Waybill/Seller/TIN", "bt_reference": "BT-31",
        "summary": "გადამხდელის საიდენტიფიკაციო ნომერი (TIN) არ არის რეგისტრირებული შემოსავლების სამსახურის (RS.ge) ბაზაში.",
        "fix_hint": "მიუთითეთ საქართველოს შემოსავლების სამსახურის მიერ გაცემული ოფიციალური 9-ნიშნა საიდენტიფიკაციო კოდი.",
        "sample_bad_xml": "<TIN>12345</TIN>",
        "sample_fixed_xml": "<TIN>404123456</TIN>",
    },
    {
        "standard_slug": "rsge-invoice", "code": "GE-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Waybill/Amounts/VATAmount", "bt_reference": "BT-110",
        "summary": "დამატებული ღირებულების გადასახადის (დღგ) გაანგარიშება არ შეესაბამება საქართველოს სტანდარტულ 18.00%-იან განაკვეთს.",
        "fix_hint": "გადაითვალეთ VATAmount = round(TaxableAmount * 0.18, 2) საქართველოს საგადასახადო კოდექსის შესაბამისად.",
        "sample_bad_xml": "<VATAmount>15.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>18.00</VATAmount>",
    },

    # ── Armenia: SRC e-Invoicing (e-Invoicing.am) ──────────────────────
    {
        "standard_slug": "taxservice-am", "code": "AM-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Invoice/Supplier/TIN", "bt_reference": "BT-31",
        "summary": "Հարկ վճարողի հաշվառման համարը (ՀՎՀՀ) անվավեր է Պետական եկամուտների կոմիտեի (ՊԵԿ) գրանցամատյանում:",
        "fix_hint": "Նշեք ՊԵԿ-ի կողմից տրամադրված պաշտոնական 8-նիշ ՀՎՀՀ հարկային համարը:",
        "sample_bad_xml": "<TIN>1234</TIN>",
        "sample_fixed_xml": "<TIN>02512345</TIN>",
    },
    {
        "standard_slug": "taxservice-am", "code": "AM-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Invoice/TotalVAT", "bt_reference": "BT-110",
        "summary": "Ավելացված արժեքի հարկի (ԱԱՀ) հաշվարկը չի համապատասխանում Հայաստանի ստանդարտ 20.00% դրույքաչափին:",
        "fix_hint": "Վերահաշվարկեք TotalVAT = round(TaxableBase * 0.20, 2) ՀՀ Հարկային օրենսգրքի համաձայն:",
        "sample_bad_xml": "<TotalVAT>18.00</TotalVAT>",
        "sample_fixed_xml": "<TotalVAT>20.00</TotalVAT>",
    },

    # ── High-Frequency Daily Rules: Peppol & Germany Deepening ─────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R004", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cbc:CustomizationID", "bt_reference": "BT-24",
        "summary": "Specification identifier must match the official CEN/TS 16931 and Peppol BIS 3.0 URN.",
        "fix_hint": "Set CustomizationID to 'urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0'.",
        "sample_bad_xml": "<cbc:CustomizationID>urn:custom:billing</cbc:CustomizationID>",
        "sample_fixed_xml": "<cbc:CustomizationID>urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0</cbc:CustomizationID>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R007", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cbc:TaxCurrencyCode", "bt_reference": "BT-6",
        "summary": "Tax currency code (BT-6) must be provided when VAT accounting is reported in a second statutory national currency.",
        "fix_hint": "Supply the statutory tax currency code in TaxCurrencyCode matching the local national authority requirement.",
        "sample_bad_xml": "<cac:TaxTotal><cbc:TaxAmount currencyID=\"GBP\">20.00</cbc:TaxAmount></cac:TaxTotal>",
        "sample_fixed_xml": "<cbc:TaxCurrencyCode>GBP</cbc:TaxCurrencyCode><cac:TaxTotal><cbc:TaxAmount currencyID=\"GBP\">20.00</cbc:TaxAmount></cac:TaxTotal>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-03", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:ID", "bt_reference": "BT-84",
        "summary": "German XRechnung rule BR-DE-03: Seller bank account IBAN mandatory when payment means is bank transfer (PaymentMeansCode 30, 42, 58).",
        "fix_hint": "Provide a valid SEPA IBAN under PaymentMeans/PayeeFinancialAccount/ID.",
        "sample_bad_xml": "<cac:PayeeFinancialAccount/>",
        "sample_fixed_xml": "<cac:PayeeFinancialAccount><cbc:ID>DE89370400440532013000</cbc:ID></cac:PayeeFinancialAccount>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-04", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:Name", "bt_reference": "BT-85",
        "summary": "German XRechnung rule BR-DE-04: Seller payment account holder name (BT-85) mandatory when payment means is bank transfer.",
        "fix_hint": "Specify the official registered account holder name in PayeeFinancialAccount/Name.",
        "sample_bad_xml": "<cac:PayeeFinancialAccount><cbc:ID>DE89370400440532013000</cbc:ID></cac:PayeeFinancialAccount>",
        "sample_fixed_xml": "<cac:PayeeFinancialAccount><cbc:ID>DE89370400440532013000</cbc:ID><cbc:Name>Muster GmbH</cbc:Name></cac:PayeeFinancialAccount>",
    },
    # ── High-Frequency Daily Rules: France, Poland, Italy, Mexico ──────
    {
        "standard_slug": "factur-x", "code": "FX-PDP-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./ram:ApplicableHeaderTradeAgreement/ram:BuyerTradeParty/ram:SpecifiedLegalOrganization/ram:ID[@schemeID='0225']", "bt_reference": "BT-49",
        "summary": "Identifiant de la Plateforme de Dématérialisation Partenaire (PDP) ou Portail Public (PPF) manquant pour le routage de la facture.",
        "fix_hint": "Renseignez l'identifiant PDP officiel de l'acheteur dans SpecifiedLegalOrganization avec le schemeID='0225'.",
        "sample_bad_xml": "<ram:BuyerTradeParty/>",
        "sample_fixed_xml": "<ram:BuyerTradeParty><ram:SpecifiedLegalOrganization><ram:ID schemeID=\"0225\">FR-PDP-0001</ram:ID></ram:SpecifiedLegalOrganization></ram:BuyerTradeParty>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-LINE-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ram:IncludedSupplyChainTradeLineItem/ram:SpecifiedLineTradeSettlement/ram:SpecifiedTradeSettlementLineMonetarySummation/ram:LineTotalAmount", "bt_reference": "BT-131",
        "summary": "Montant net de la ligne (LineTotalAmount) non conforme à la formule PrixUnitaire * QuantiteFacturee.",
        "fix_hint": "Recalculez LineTotalAmount = round(PrixUnitaire * Quantite, 2) pour chaque ligne de facture.",
        "sample_bad_xml": "<ram:LineTotalAmount>55.00</ram:LineTotalAmount>",
        "sample_fixed_xml": "<ram:LineTotalAmount>50.00</ram:LineTotalAmount>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-102", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Podmiot2/AdresKoresp", "bt_reference": "BT-49",
        "summary": "Brak adresu korespondencyjnego lub elektronicznego identyfikatora odbiorcy w węźle Podmiot2 faktury KSeF.",
        "fix_hint": "Uzupełnij węzeł AdresKoresp lub podaj identyfikator GLN/Peppol nabywcy.",
        "sample_bad_xml": "<Podmiot2><DaneIdentyfikacyjne><NIP>5250000000</NIP></DaneIdentyfikacyjne></Podmiot2>",
        "sample_fixed_xml": "<Podmiot2><DaneIdentyfikacyjne><NIP>5250000000</NIP></DaneIdentyfikacyjne><AdresKoresp><AdresPol><KodPocztowy>00-001</KodPocztowy><Miejscowosc>Warszawa</Miejscowosc><Ulica>Marszalkowska</Ulica><NrDomu>1</NrDomu></AdresPol></AdresKoresp></Podmiot2>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00424", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FatturaElettronicaBody/DatiBeniServizi/DatiRiepilogo/AliquotaIVA", "bt_reference": "BT-118",
        "summary": "AliquotaIVA non coerente con il codice Natura specificato (Natura presente con aliquota IVA diversa da zero).",
        "fix_hint": "Impostare AliquotaIVA a 0.00 se è presente un codice di esenzione/esclusione Natura (N1, N2, N3, N4, N5, N6, N7).",
        "sample_bad_xml": "<AliquotaIVA>22.00</AliquotaIVA><Natura>N3.1</Natura>",
        "sample_fixed_xml": "<AliquotaIVA>0.00</AliquotaIVA><Natura>N3.1</Natura>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40142", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cfdi:Receptor/@RegimenFiscalReceptor", "bt_reference": "BT-48",
        "summary": "El valor del campo RegimenFiscalReceptor no corresponde al tipo de persona (física o moral) del RFC del receptor.",
        "fix_hint": "Seleccione un régimen fiscal compatible con la persona física o moral según la lista c_RegimenFiscal del SAT.",
        "sample_bad_xml": "<cfdi:Receptor Rfc=\"XAXX010101000\" RegimenFiscalReceptor=\"601\"/>",
        "sample_fixed_xml": "<cfdi:Receptor Rfc=\"XAXX010101000\" RegimenFiscalReceptor=\"616\"/>",
    },
    # ── High-Frequency Daily Rules: India, Saudi, Brazil, HIPAA ────────
    {
        "standard_slug": "gst-india", "code": "IRP-2152", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./DocDtls/DocDate", "bt_reference": "BT-2",
        "summary": "Invoice date (DocDate) cannot be a future date and must fall within the permitted statutory tax period.",
        "fix_hint": "Ensure DocDate is in DD/MM/YYYY format and not greater than current Indian Standard Time (IST) date.",
        "sample_bad_xml": "<DocDate>31/12/2099</DocDate>",
        "sample_fixed_xml": "<DocDate>29/12/2026</DocDate>",
    },
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-HASH-01", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:AdditionalDocumentReference[cbc:ID='PIH']/cbc:EmbeddedDocumentBinaryObject", "bt_reference": "BT-1",
        "summary": "Previous Invoice Hash (PIH) does not match the cryptographic SHA-256 hash of the preceding invoice in the sequential chain.",
        "fix_hint": "Compute the Base64-encoded SHA-256 hash of the canonically serialized XML of the preceding invoice in your EGS chain.",
        "sample_bad_xml": "<cbc:EmbeddedDocumentBinaryObject>invalid_previous_invoice_hash</cbc:EmbeddedDocumentBinaryObject>",
        "sample_fixed_xml": "<cbc:EmbeddedDocumentBinaryObject>NWJkMWI5NzkzNmE5...base64==</cbc:EmbeddedDocumentBinaryObject>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-204", "rule_version": "4.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./infNFe/@Id", "bt_reference": "BT-1",
        "summary": "Rejeição SEFAZ 204: Duplicidade de NF-e (Chave de Acesso, CNPJ emitente, modelo, série e número já autorizados).",
        "fix_hint": "Incremente o número da NF-e (tag nNF) ou consulte o protocolo de autorização existente na base da SEFAZ.",
        "sample_bad_xml": "<nNF>1001</nNF><serie>1</serie>",
        "sample_fixed_xml": "<nNF>1002</nNF><serie>1</serie>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-02", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Loop2010BA/DMG/DMG02", "bt_reference": "BT-48",
        "summary": "HIPAA 837 health claim rejection: patient birth date (DMG02) missing or invalid format (CCYYMMDD required).",
        "fix_hint": "Supply subscriber / patient birth date in DMG02 with format qualifier D8 (CCYYMMDD).",
        "sample_bad_xml": "DMG*D8*1980-01-01~",
        "sample_fixed_xml": "DMG*D8*19800101~",
    },
]


def seed_batch18() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 18 enterprise procurement & national clearance portals...")
        for std in BATCH18_STANDARDS:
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
        print("Upserting Batch 18 error codes...")
        seeded_codes = 0
        for rule in BATCH18_RULES:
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
        print(f"-> {seeded_codes} Batch 18 error codes upserted.")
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

When transmitting an electronic invoice or procurement payload under the **{std_name}** framework, enterprise networks, clearance authorities, and ERP systems validate payload syntax against statutory and procurement business rules.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice generator emits invalid XML/cXML, fails account credential resolution, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

### Step-by-Step Remediation
1. **Locate the Target Element**: Inspect `{r['target_xpath'] or 'the corresponding element'}` in your invoice payload.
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
    seed_batch18()


