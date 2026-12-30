#!/usr/bin/env python3
"""Batch 17: Global enterprise compliance hubs (Sovos, Vertex, Avalara, Tradeshift, Basware, Coupa) + BA, MK + Core Deepening."""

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

BATCH17_STANDARDS = [
    {"slug": "sovos-compliance", "display_name": "Sovos Global Compliance Cloud", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "vertex-tax", "display_name": "Vertex O Series Indirect Tax", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "avalara-mandates", "display_name": "Avalara E-Invoicing & Live Reporting", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "tradeshift-network", "display_name": "Tradeshift Global B2B Network", "country_code": "US", "syntax_family": "UBL"},
    {"slug": "basware-network", "display_name": "Basware Global e-Invoicing Network", "country_code": "FI", "syntax_family": "BOTH"},
    {"slug": "coupa-einvoice", "display_name": "Coupa Business Spend Management Invoicing", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "efaktura-ba", "display_name": "Bosnia and Herzegovina e-Faktura (UIO BiH)", "country_code": "BA", "syntax_family": "BOTH"},
    {"slug": "efaktura-mk", "display_name": "North Macedonia e-Faktura (PRO / UJP)", "country_code": "MK", "syntax_family": "BOTH"},
]

BATCH17_RULES = [
    # ── Sovos: Global Compliance Cloud ─────────────────────────────────
    {
        "standard_slug": "sovos-compliance", "code": "SOVOS-TAX-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxDocument/JurisdictionGeocode", "bt_reference": "BT-55",
        "summary": "Sovos indirect tax determination error: authority jurisdiction geocode resolution failure for buyer postal code.",
        "fix_hint": "Provide a complete 9-digit postal ZIP+4 or valid ISO-3166-2 jurisdiction code to enable precise tax district lookup.",
        "sample_bad_xml": "<TaxDocument><PostalCode>90210</PostalCode><JurisdictionGeocode/></TaxDocument>",
        "sample_fixed_xml": "<TaxDocument><PostalCode>90210-1234</PostalCode><JurisdictionGeocode>060370000</JurisdictionGeocode></TaxDocument>",
    },
    {
        "standard_slug": "sovos-compliance", "code": "SOVOS-CLEAR-02", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./ClearancePayload/SignatureCertificate", "bt_reference": "BT-34",
        "summary": "Sovos clearance proxy dispatch rejection: digital signature certificate expired or revoked by statutory trust authority.",
        "fix_hint": "Renew and re-upload your statutory digital signature X.509 certificate in the Sovos Global Compliance Portal.",
        "sample_bad_xml": "{\"status\": \"rejected\", \"reason\": \"certificate_expired\"}",
        "sample_fixed_xml": "{\"status\": \"cleared\", \"certificate_valid\": true, \"clearance_id\": \"SOV-2026-9912\"}",
    },

    # ── Vertex: O Series Indirect Tax ───────────────────────────────────
    {
        "standard_slug": "vertex-tax", "code": "VERTEX-GEO-01", "rule_version": "9.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VertexEnvelope/QuotationRequest/TaxAreaId", "bt_reference": "BT-55",
        "summary": "Vertex O Series engine error: destination TaxAreaId could not be resolved from line item ship-to postal address.",
        "fix_hint": "Verify recipient street, city, state, and postal code or pre-populate the Vertex TaxAreaId numeric identifier.",
        "sample_bad_xml": "<TaxAreaId>0</TaxAreaId>",
        "sample_fixed_xml": "<TaxAreaId>390490000</TaxAreaId>",
    },
    {
        "standard_slug": "vertex-tax", "code": "VERTEX-FLEX-02", "rule_version": "9.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./VertexEnvelope/QuotationRequest/LineItem/FlexibleFields", "bt_reference": "BT-158",
        "summary": "Vertex determination exception: mandatory flexible field mapping missing for cross-border software license transaction.",
        "fix_hint": "Populate FlexibleCodeField1 with the statutory ERP transaction classification code defined in Vertex Tax Central.",
        "sample_bad_xml": "<FlexibleFields/>",
        "sample_fixed_xml": "<FlexibleFields><FlexibleCodeField fieldId=\"1\">SAAS_SUBSCRIPTION</FlexibleCodeField></FlexibleFields>",
    },
    # ── Avalara: E-Invoicing & Live Reporting ──────────────────────────
    {
        "standard_slug": "avalara-mandates", "code": "AVALARA-MAND-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./MandateRequest/DocumentFormat", "bt_reference": "BT-24",
        "summary": "Avalara mandate validation error: payload does not comply with country-specific clearance adapter schema.",
        "fix_hint": "Ensure payload conforms to the specified country mandate version in Avalara E-Invoicing API documentation.",
        "sample_bad_xml": "<DocumentFormat>GENERIC_XML</DocumentFormat>",
        "sample_fixed_xml": "<DocumentFormat>PEPPOL_BIS_BILLING_3_0</DocumentFormat>",
    },
    {
        "standard_slug": "avalara-mandates", "code": "AVALARA-CERT-02", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./MandateRequest/AuthCredential", "bt_reference": "BT-31",
        "summary": "Avalara clearance connector error: taxpayer digital certificate missing or unlinked to client workspace.",
        "fix_hint": "Upload the taxpayer's digital certificate and private key in the Avalara Mandates Company Settings console.",
        "sample_bad_xml": "{\"error\": \"CERTIFICATE_NOT_FOUND\"}",
        "sample_fixed_xml": "{\"status\": \"SUCCESS\", \"mandate_status\": \"ACCEPTED\"}",
    },

    # ── Tradeshift: Global B2B Network ─────────────────────────────────
    {
        "standard_slug": "tradeshift-network", "code": "TRADESHIFT-VAL-01", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cbc:EndpointID", "bt_reference": "BT-49",
        "summary": "Tradeshift invoice dispatch rejection: recipient branch identifier unlinked or inactive on the Tradeshift Network.",
        "fix_hint": "Verify the buyer's Tradeshift Company Account ID and active network connection before transmitting invoice.",
        "sample_bad_xml": "<cbc:EndpointID>INVALID_ID</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"TS:ACCOUNT\">0a1b2c3d-4e5f-6789-abcd-ef0123456789</cbc:EndpointID>",
    },
    {
        "standard_slug": "tradeshift-network", "code": "TRADESHIFT-DISPATCH-02", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cbc:ProfileID", "bt_reference": "BT-23",
        "summary": "Tradeshift validation error: business process profile identifier does not match buyer accepted profiles.",
        "fix_hint": "Set ProfileID to 'urn:fdc:peppol.eu:2017:poacc:billing:01:1.0' or the buyer's custom Tradeshift profile.",
        "sample_bad_xml": "<cbc:ProfileID>urn:tradeshift.com:billing</cbc:ProfileID>",
        "sample_fixed_xml": "<cbc:ProfileID>urn:fdc:peppol.eu:2017:poacc:billing:01:1.0</cbc:ProfileID>",
    },

    # ── Basware: Global e-Invoicing Network ─────────────────────────────
    {
        "standard_slug": "basware-network", "code": "BASWARE-ROUTING-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./RoutingDetails/RecipientAddress", "bt_reference": "BT-49",
        "summary": "Basware Network routing error: recipient electronic address (OVT / Peppol identifier) syntax invalid.",
        "fix_hint": "Supply valid Finnish OVT (0037+BusinessID) or Peppol BIS 3.0 endpoint matching Basware Routing Directory.",
        "sample_bad_xml": "<RecipientAddress>1234567</RecipientAddress>",
        "sample_fixed_xml": "<RecipientAddress scheme=\"OVT\">003712345678</RecipientAddress>",
    },
    {
        "standard_slug": "basware-network", "code": "BASWARE-SCHEMA-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./InvoiceDetails/SupplierOrganizationTaxCode", "bt_reference": "BT-31",
        "summary": "Basware XML schema validation error: mandatory SupplierOrganizationTaxCode missing in invoice header.",
        "fix_hint": "Include the supplier's statutory tax registration number in SupplierOrganizationTaxCode.",
        "sample_bad_xml": "<InvoiceDetails><InvoiceNumber>INV-1001</InvoiceNumber></InvoiceDetails>",
        "sample_fixed_xml": "<InvoiceDetails><InvoiceNumber>INV-1001</InvoiceNumber><SupplierOrganizationTaxCode>FI12345678</SupplierOrganizationTaxCode></InvoiceDetails>",
    },
    # ── Coupa: Business Spend Management Invoicing ─────────────────────
    {
        "standard_slug": "coupa-einvoice", "code": "COUPA-MATCH-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./InvoiceLine/LineAmount", "bt_reference": "BT-131",
        "summary": "Coupa AP 3-way matching error: invoice line amount exceeds purchase order line remaining unbilled balance.",
        "fix_hint": "Adjust line amount to equal or remain within remaining balance on buyer's Coupa PO line item.",
        "sample_bad_xml": "<LineAmount>1200.00</LineAmount><PORemainingBalance>1000.00</PORemainingBalance>",
        "sample_fixed_xml": "<LineAmount>1000.00</LineAmount><PORemainingBalance>1000.00</PORemainingBalance>",
    },
    {
        "standard_slug": "coupa-einvoice", "code": "COUPA-TAXCODE-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./InvoiceLine/TaxCode/Code", "bt_reference": "BT-151",
        "summary": "Coupa ERP integration error: line tax code does not exist in buyer's Coupa Tax Code lookup table.",
        "fix_hint": "Map line tax code to an active tax code configured in buyer's Coupa Spend Management chart of accounts.",
        "sample_bad_xml": "<TaxCode><Code>VAT_UNKNOWN</Code></TaxCode>",
        "sample_fixed_xml": "<TaxCode><Code>VAT_STD_20</Code></TaxCode>",
    },

    # ── Bosnia and Herzegovina: e-Faktura (UIO BiH) ────────────────────
    {
        "standard_slug": "efaktura-ba", "code": "BA-PDV-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Faktura/Izdavalac/JIB", "bt_reference": "BT-31",
        "summary": "Jedinstveni identifikacioni broj (JIB / PDV broj) obveznika neispravan prema evidenciji UIO BiH.",
        "fix_hint": "Navedite validan 13-cifreni JIB ili 12-cifreni PDV registarski broj registrovan kod Uprave za indirektno oporezivanje BiH.",
        "sample_bad_xml": "<JIB>12345</JIB>",
        "sample_fixed_xml": "<JIB>4200000000000</JIB>",
    },
    {
        "standard_slug": "efaktura-ba", "code": "BA-PDV-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Faktura/UkupnoPDV", "bt_reference": "BT-110",
        "summary": "Obračun poreza na dodatnu vrijednost (PDV) ne odgovara jedinstvenoj zakonskoj stopi od 17.00% u BiH.",
        "fix_hint": "Preračunajte UkupnoPDV = round(Osnovica * 0.17, 2) u skladu sa Zakonom o porezu na dodatnu vrijednost BiH.",
        "sample_bad_xml": "<UkupnoPDV>15.00</UkupnoPDV>",
        "sample_fixed_xml": "<UkupnoPDV>17.00</UkupnoPDV>",
    },

    # ── North Macedonia: e-Faktura (PRO / UJP) ─────────────────────────
    {
        "standard_slug": "efaktura-mk", "code": "MK-EDB-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Faktura/Izdavac/EDB", "bt_reference": "BT-31",
        "summary": "Единствен даночен број (ЕДБ) на издавачот не е валиден според регистарот на Управата за јавни приходи (УЈП).",
        "fix_hint": "Внесете официјален 13-цифрен ЕДБ даночен број издаден од УЈП во форматот MK4000000000000.",
        "sample_bad_xml": "<EDB>40123</EDB>",
        "sample_fixed_xml": "<EDB>MK4030000000000</EDB>",
    },
    {
        "standard_slug": "efaktura-mk", "code": "MK-DDV-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Faktura/VkupnoDDV", "bt_reference": "BT-110",
        "summary": "Пресметката на Данокот на додадена вредност (ДДВ) не одговара на општата стапка од 18.00% во Македонија.",
        "fix_hint": "Пресметајте VkupnoDDV = round(DanocnaOsnova * 0.18, 2) согласно Законот за данокот на додадена вредност.",
        "sample_bad_xml": "<VkupnoDDV>16.00</VkupnoDDV>",
        "sample_fixed_xml": "<VkupnoDDV>18.00</VkupnoDDV>",
    },
    # ── High-Frequency Daily Rules: Peppol, Germany, France, Italy ──────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R003", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cbc:EndpointID/@schemeID", "bt_reference": "BT-49",
        "summary": "Buyer electronic address scheme identifier must exist in the statutory Peppol EAS code list.",
        "fix_hint": "Supply a valid 4-digit EAS code (e.g., 0088 for GLN, 0192 for Norwegian OrgNo, 0208 for Belgian KBO).",
        "sample_bad_xml": "<cbc:EndpointID schemeID=\"CUSTOM\">12345</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"0208\">0123456789</cbc:EndpointID>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R044", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:InvoiceLine/cac:AllowanceCharge/cbc:AllowanceChargeReasonCode", "bt_reference": "BT-140",
        "summary": "Line item allowance or charge reason code must be specified when an allowance or charge is applied.",
        "fix_hint": "Provide a valid UNTDID 5189 or 7161 reason code (e.g. 95 for discount, FC for freight charge).",
        "sample_bad_xml": "<cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator><cbc:Amount currencyID=\"EUR\">5.00</cbc:Amount></cac:AllowanceCharge>",
        "sample_fixed_xml": "<cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator><cbc:AllowanceChargeReasonCode>95</cbc:AllowanceChargeReasonCode><cbc:Amount currencyID=\"EUR\">5.00</cbc:Amount></cac:AllowanceCharge>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-02", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:Contact/cbc:Telephone", "bt_reference": "BT-42",
        "summary": "German XRechnung rule BR-DE-02: Seller contact telephone number (BT-42) or email (BT-43) mandatory.",
        "fix_hint": "Specify at least one contact channel (telephone or email address) in AccountingSupplierParty/Party/Contact.",
        "sample_bad_xml": "<cac:Contact><cbc:Name>Buchhaltung</cbc:Name></cac:Contact>",
        "sample_fixed_xml": "<cac:Contact><cbc:Name>Buchhaltung</cbc:Name><cbc:Telephone>+49 30 12345678</cbc:Telephone><cbc:ElectronicMail>invoice@example.de</cbc:ElectronicMail></cac:Contact>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-TVA-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ram:ApplicableHeaderTradeAgreement/ram:SellerTradeParty/ram:SpecifiedTaxRegistration/ram:ID[@schemeID='VA']", "bt_reference": "BT-31",
        "summary": "Numéro de TVA intracommunautaire du vendeur obligatoire dès lors qu'un montant de TVA est facturé.",
        "fix_hint": "Renseignez le numéro de TVA intracommunautaire (ex: FR12345678901) dans SpecifiedTaxRegistration.",
        "sample_bad_xml": "<ram:SpecifiedTaxRegistration><ram:ID schemeID=\"VA\"/></ram:SpecifiedTaxRegistration>",
        "sample_fixed_xml": "<ram:SpecifiedTaxRegistration><ram:ID schemeID=\"VA\">FR12345678901</ram:ID></ram:SpecifiedTaxRegistration>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00404", "rule_version": "1.2.2", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./FatturaElettronicaBody/Allegati/Attachment", "bt_reference": "BT-125",
        "summary": "Fattura allegata supera la dimensione massima consentita di 5MB per il tracciato Sistema di Interscambio (SDI).",
        "fix_hint": "Comprimere o ridurre la risoluzione del file allegato per rimanere sotto la soglia massima di 5 Megabyte.",
        "sample_bad_xml": "<Attachment>[base64 payload > 5MB]</Attachment>",
        "sample_fixed_xml": "<Attachment>[compressed base64 payload < 5MB]</Attachment>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00423", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FatturaElettronicaBody/DatiBeniServizi/DatiRiepilogo/PrezzoTotale", "bt_reference": "BT-131",
        "summary": "PrezzoTotale della riga non coincide con PrezzoUnitario moltiplicato per Quantita nel tracciato SDI.",
        "fix_hint": "Ricalcolare PrezzoTotale = round(PrezzoUnitario * Quantita, 2) per ciascuna linea dettaglio fattura.",
        "sample_bad_xml": "<PrezzoUnitario>10.00</PrezzoUnitario><Quantita>3</Quantita><PrezzoTotale>35.00</PrezzoTotale>",
        "sample_fixed_xml": "<PrezzoUnitario>10.00</PrezzoUnitario><Quantita>3</Quantita><PrezzoTotale>30.00</PrezzoTotale>",
    },
    # ── High-Frequency Daily Rules: Poland, Mexico, India, Saudi, Brazil 
    {
        "standard_slug": "ksef", "code": "KSEF-100", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Podmiot1/DaneIdentyfikacyjne/NIP", "bt_reference": "BT-31",
        "summary": "Brak poprawnego 10-cyfrowego numeru identyfikacyjnego NIP sprzedawcy w strukturze KSeF FA(2).",
        "fix_hint": "Podaj 10-cyfrowy NIP sprzedawcy bez kresek i spacji zgodny z sumą kontrolną rejestru podatników.",
        "sample_bad_xml": "<NIP>12345678</NIP>",
        "sample_fixed_xml": "<NIP>5252445700</NIP>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-216", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Fa/FaWiersz/P_12", "bt_reference": "BT-152",
        "summary": "Błędna stawka podatku od towarów i usług dla pozycji faktury w strukturze FA(2).",
        "fix_hint": "Określ prawidłową stawkę VAT w polu P_12 (dopuszczalne: 23, 8, 5, 0, zw, np, oo).",
        "sample_bad_xml": "<P_12>21</P_12>",
        "sample_fixed_xml": "<P_12>23</P_12>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40141", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cfdi:Receptor/@Rfc", "bt_reference": "BT-48",
        "summary": "El RFC del receptor no se encuentra en la lista de RFC inscritos no cancelados en el SAT (LRFC).",
        "fix_hint": "Verifique el RFC con la Cédula de Identificación Fiscal (CIF) oficial emitida por el SAT.",
        "sample_bad_xml": "<cfdi:Receptor Rfc=\"XAXX010101000\"/>",
        "sample_fixed_xml": "<cfdi:Receptor Rfc=\"MEC850101340\"/>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2150", "rule_version": "1.03", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./SellerDtls/Gstin", "bt_reference": "BT-31",
        "summary": "Supplier GSTIN is not active or has been cancelled in the GST Common Portal (CP) database.",
        "fix_hint": "Verify the supplier's active registration status on the GST portal before generating IRN.",
        "sample_bad_xml": "<Gstin>27ABCDE1234F1Z5</Gstin>",
        "sample_fixed_xml": "<Gstin>27AAPFU0939F1ZV</Gstin>",
    },
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-QR-02", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:AdditionalDocumentReference[cbc:ID='QR']/cbc:EmbeddedDocumentBinaryObject", "bt_reference": "BT-1",
        "summary": "ZATCA cryptographic QR code tag 3 (timestamp) does not match the invoice IssueDate and IssueTime.",
        "fix_hint": "Re-encode the TLV QR code payload ensuring Tag 3 matches IssueDate and IssueTime in UTC/KSA timezone.",
        "sample_bad_xml": "<cbc:EmbeddedDocumentBinaryObject>[out-of-sync QR timestamp]</cbc:EmbeddedDocumentBinaryObject>",
        "sample_fixed_xml": "<cbc:EmbeddedDocumentBinaryObject>[synchronized TLV QR payload]</cbc:EmbeddedDocumentBinaryObject>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-103", "rule_version": "4.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./protNFe/infProt/cStat", "bt_reference": "BT-1",
        "summary": "Rejeição SEFAZ: Lote recebido com sucesso mas rejeitado durante o processamento assíncrono.",
        "fix_hint": "Consulte o código de rejeição específico retornado na tag cStat e xMotivo da SEFAZ para corrigir o XML.",
        "sample_bad_xml": "<cStat>103</cStat><xMotivo>Lote recebido com sucesso</xMotivo>",
        "sample_fixed_xml": "<cStat>100</cStat><xMotivo>Autorizado o uso da NF-e</xMotivo>",
    },
]


def seed_batch17() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 17 global compliance clouds & enterprise networks...")
        for std in BATCH17_STANDARDS:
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
        print("Upserting Batch 17 error codes...")
        seeded_codes = 0
        for rule in BATCH17_RULES:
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
        print(f"-> {seeded_codes} Batch 17 error codes upserted.")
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

When transmitting an electronic invoice under the **{std_name}** framework, tax authorities, clearance portals, and enterprise networks validate invoice syntax against statutory and accounting specifications.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice generator emits invalid XML, EDI, or ERP spend management payload structure, fails recipient directory routing, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

### Step-by-Step Remediation
1. **Locate the Target Element**: Inspect `{r['target_xpath'] or 'the corresponding element'}` in your invoice payload.
2. **Apply the Fix**: {r['fix_hint']}
3. **Pre-Flight Validation**: Test your repaired payload with the live in-memory checker above before transmitting to the tax clearance endpoint.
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
    seed_batch17()


