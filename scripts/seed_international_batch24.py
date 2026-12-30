#!/usr/bin/env python3
"""Batch 24: Global enterprise ERPs (NetSuite LatAm, Unit4, IFS, Priority) + Caribbean/Guianas statutory mandates (CU, HT, GY, SR) + Core Deepening."""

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

BATCH24_STANDARDS = [
    {"slug": "oracle-netsuite-latam", "display_name": "NetSuite LatAm Electronic Invoicing", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "unit4-erp", "display_name": "Unit4 ERP (Financials & Coda)", "country_code": "NL", "syntax_family": "BOTH"},
    {"slug": "ifs-applications", "display_name": "IFS Cloud ERP Procure-to-Pay", "country_code": "SE", "syntax_family": "BOTH"},
    {"slug": "priority-software", "display_name": "Priority Software ERP (e-Invoicing)", "country_code": "IL", "syntax_family": "BOTH"},
    {"slug": "sat-cuba", "display_name": "Cuba ONAT Facturación Electrónica", "country_code": "CU", "syntax_family": "BOTH"},
    {"slug": "dgi-haiti", "display_name": "Haiti DGI Facturation Électronique (TCA)", "country_code": "HT", "syntax_family": "BOTH"},
    {"slug": "dgii-guyana", "display_name": "Guyana GRA Electronic VAT Invoice", "country_code": "GY", "syntax_family": "BOTH"},
    {"slug": "dgi-suriname", "display_name": "Suriname Belastingdienst BTW e-Factuur", "country_code": "SR", "syntax_family": "BOTH"},
]

BATCH24_RULES = [
    # ── NetSuite: LatAm Electronic Invoicing SuiteApp ───────────────────
    {
        "standard_slug": "oracle-netsuite-latam", "code": "NETSUITE-LATAM-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./SuiteApp/OutboundCertification/Status", "bt_reference": "BT-34",
        "summary": "NetSuite LatAm SuiteApp error: authorized certification provider (PAC / PSE) connection handshake timeout.",
        "fix_hint": "Check PAC/certifier API credentials under Setup > Accounting > Electronic Invoicing > Configuration.",
        "sample_bad_xml": "{\"status\": \"FAILED\", \"error\": \"PAC_CONNECTION_TIMEOUT\"}",
        "sample_fixed_xml": "{\"status\": \"CERTIFIED\", \"uuid\": \"NETS-LATAM-2026-991\"}",
    },
    {
        "standard_slug": "oracle-netsuite-latam", "code": "NETSUITE-TAX-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./TransactionLine/TaxNexus/TaxAgencyCode", "bt_reference": "BT-151",
        "summary": "NetSuite subsidiary tax nexus mapping invalid for multi-jurisdiction cross-border supply transaction.",
        "fix_hint": "Assign the statutory Tax Agency Code mapped to the subsidiary's active tax registration in NetSuite.",
        "sample_bad_xml": "<TaxAgencyCode>UNMAPPED</TaxAgencyCode>",
        "sample_fixed_xml": "<TaxAgencyCode>DIAN_BOGOTA_01</TaxAgencyCode>",
    },

    # ── Unit4: ERP (Financials & Coda) ─────────────────────────────────
    {
        "standard_slug": "unit4-erp", "code": "UNIT4-MATCH-01", "rule_version": "7.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./DocumentLine/MatchingVarianceAmount", "bt_reference": "BT-131",
        "summary": "Unit4 3-way invoice matching variance exceeds commitment accounting tolerance threshold.",
        "fix_hint": "Align invoice line net total with the approved purchase commitment line in Unit4 Financials.",
        "sample_bad_xml": "<MatchingVarianceAmount>50.00</MatchingVarianceAmount>",
        "sample_fixed_xml": "<MatchingVarianceAmount>0.00</MatchingVarianceAmount>",
    },
    # ── IFS: Cloud ERP Procure-to-Pay ──────────────────────────────────
    {
        "standard_slug": "ifs-applications", "code": "IFS-PO-MATCH-01", "rule_version": "23R2", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./PurchaseOrderLine/PriceVariancePercentage", "bt_reference": "BT-146",
        "summary": "IFS Cloud ERP matching error: purchase order line price matching variance exceeds authorization tolerance.",
        "fix_hint": "Adjust invoice unit price to match approved purchase order price in IFS Posting Proposal.",
        "sample_bad_xml": "<PriceVariancePercentage>8.50</PriceVariancePercentage><Tolerance>2.00</Tolerance>",
        "sample_fixed_xml": "<PriceVariancePercentage>0.00</PriceVariancePercentage><Tolerance>2.00</Tolerance>",
    },
    {
        "standard_slug": "ifs-applications", "code": "IFS-TAX-CODE-02", "rule_version": "23R2", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./InvoiceLine/TaxCode/FeeCode", "bt_reference": "BT-151",
        "summary": "IFS tax determination failure: tax FeeCode validity period expired in Enterprise Common Setup.",
        "fix_hint": "Assign an active statutory tax FeeCode valid for current invoice date in IFS Tax Codes basic data.",
        "sample_bad_xml": "<FeeCode>VAT2020</FeeCode>",
        "sample_fixed_xml": "<FeeCode>VAT_STD_2026</FeeCode>",
    },

    # ── Priority Software: ERP (e-Invoicing) ───────────────────────────
    {
        "standard_slug": "priority-software", "code": "PRIORITY-INV-01", "rule_version": "24.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./InvoiceHeader/SHAAMAllocationNumber", "bt_reference": "BT-1",
        "summary": "Priority Software e-invoicing error: Israeli SHAAM clearance allocation number (Mispar Haktzah) unlinked.",
        "fix_hint": "Retrieve and populate the 9-digit statutory clearance number (Mispar Haktzah) from the ITA SHAAM API.",
        "sample_bad_xml": "<SHAAMAllocationNumber/>",
        "sample_fixed_xml": "<SHAAMAllocationNumber>987654321</SHAAMAllocationNumber>",
    },
    {
        "standard_slug": "priority-software", "code": "PRIORITY-VAT-02", "rule_version": "24.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./InvoiceSummary/VATAmount", "bt_reference": "BT-110",
        "summary": "Priority Software tax balancing failure: VAT amount does not calculate to standard 17.00% Israeli Ma'am rate.",
        "fix_hint": "Recalculate VATAmount = round(TaxableBase * 0.17, 2) in accordance with the Israeli VAT Directorate.",
        "sample_bad_xml": "<TaxableBase>1000.00</TaxableBase><VATAmount>150.00</VATAmount>",
        "sample_fixed_xml": "<TaxableBase>1000.00</TaxableBase><VATAmount>170.00</VATAmount>",
    },

    # ── Cuba: ONAT Facturación Electrónica ─────────────────────────────
    {
        "standard_slug": "sat-cuba", "code": "CU-NIT-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FacturaElectronica/Emisor/NIT", "bt_reference": "BT-31",
        "summary": "Número de Identificación Tributaria (NIT) de 11 dígitos no válido ante la Oficina Nacional de Administración Tributaria (ONAT).",
        "fix_hint": "Proporcionar el NIT oficial de 11 dígitos asignado por la ONAT para personas jurídicas y actores económicos.",
        "sample_bad_xml": "<NIT>12345678</NIT>",
        "sample_fixed_xml": "<NIT>11001234567</NIT>",
    },
    {
        "standard_slug": "sat-cuba", "code": "CU-IMP-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FacturaElectronica/Totales/ImpuestoVentas", "bt_reference": "BT-110",
        "summary": "Impuesto sobre las Ventas cálculo del 10.00% no concuerda con el importe neto sujeto a gravamen tributario.",
        "fix_hint": "Recalcular ImpuestoVentas = round(ImporteGravado * 0.10, 2) según la Ley Tributaria de la República de Cuba.",
        "sample_bad_xml": "<ImpuestoVentas>8.00</ImpuestoVentas>",
        "sample_fixed_xml": "<ImpuestoVentas>10.00</ImpuestoVentas>",
    },

    # ── Haiti: DGI Facturation Électronique (TCA) ──────────────────────
    {
        "standard_slug": "dgi-haiti", "code": "HT-NIF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FactureElectronique/Vendeur/NIF", "bt_reference": "BT-31",
        "summary": "Numéro d'Immatriculation Fiscale (NIF) à 10 chiffres invalide selon l'algorithme de contrôle de la DGI d'Haïti.",
        "fix_hint": "Fournissez le NIF officiel à 10 chiffres (format: 000-000-000-0) délivré par la Direction Générale des Impôts.",
        "sample_bad_xml": "<NIF>12345</NIF>",
        "sample_fixed_xml": "<NIF>001-234-567-8</NIF>",
    },
    {
        "standard_slug": "dgi-haiti", "code": "HT-TCA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FactureElectronique/Totaux/MontantTCA", "bt_reference": "BT-110",
        "summary": "Taxe sur le Chiffre d'Affaires (TCA) au taux standard de 10.00% calcul non conforme à la base imposable.",
        "fix_hint": "Recalculer MontantTCA = round(BaseImposable * 0.10, 2) selon le décret fiscal régissant la TCA en Haïti.",
        "sample_bad_xml": "<MontantTCA>7.00</MontantTCA>",
        "sample_fixed_xml": "<MontantTCA>10.00</MontantTCA>",
    },
    {
        "standard_slug": "unit4-erp", "code": "UNIT4-ELEMENT-02", "rule_version": "7.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./DocumentLine/AccountElements/Element3", "bt_reference": "BT-19",
        "summary": "Unit4 general ledger element error: Element 3 (Cost Center / Project) suspended or invalid in Coda ledger.",
        "fix_hint": "Provide an active account element code configured in the Unit4 Element Master tables.",
        "sample_bad_xml": "<Element3>CLOSED_CC</Element3>",
        "sample_fixed_xml": "<Element3>CC_CORP_100</Element3>",
    },
    # ── Guyana: GRA Electronic VAT Invoice ─────────────────────────────
    {
        "standard_slug": "dgii-guyana", "code": "GY-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/Supplier/TIN", "bt_reference": "BT-31",
        "summary": "9-digit Taxpayer Identification Number (TIN) not verified in Guyana Revenue Authority (GRA) e-Services registry.",
        "fix_hint": "Supply the registered 9-digit TIN assigned to the registered taxable person by the Guyana Revenue Authority.",
        "sample_bad_xml": "<TIN>123456</TIN>",
        "sample_fixed_xml": "<TIN>100123456</TIN>",
    },
    {
        "standard_slug": "dgii-guyana", "code": "GY-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Summary/TotalVAT", "bt_reference": "BT-110",
        "summary": "Guyana Value-Added Tax (VAT) calculation at statutory 14.00% standard rate does not balance with taxable supplies.",
        "fix_hint": "Recalculate TotalVAT = round(TaxableSuppliesTotal * 0.14, 2) in accordance with the Guyana Value-Added Tax Act.",
        "sample_bad_xml": "<TotalVAT>12.00</TotalVAT>",
        "sample_fixed_xml": "<TotalVAT>14.00</TotalVAT>",
    },

    # ── Suriname: Belastingdienst BTW e-Factuur ────────────────────────
    {
        "standard_slug": "dgi-suriname", "code": "SR-FIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Factuur/Leverancier/FIN", "bt_reference": "BT-31",
        "summary": "Fiscaal Identificatie Nummer (FIN) 9 cijfers niet gevonden in het register van de Belastingdienst Suriname.",
        "fix_hint": "Vul het officiële 9-cijferige FIN-nummer in dat is toegekend door de Belastingdienst Suriname.",
        "sample_bad_xml": "<FIN>12345</FIN>",
        "sample_fixed_xml": "<FIN>900123456</FIN>",
    },
    {
        "standard_slug": "dgi-suriname", "code": "SR-BTW-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Factuur/Totalen/BTWBedrag", "bt_reference": "BT-110",
        "summary": "Berekening Belasting Toegevoegde Waarde (BTW) tegen algemeen tarief van 10.00% komt niet overeen met belastbaar bedrag.",
        "fix_hint": "Herbereken BTWBedrag = round(BelastbaarBedrag * 0.10, 2) conform de Wet Belasting over de Toegevoegde Waarde van Suriname.",
        "sample_bad_xml": "<BTWBedrag>8.00</BTWBedrag>",
        "sample_fixed_xml": "<BTWBedrag>10.00</BTWBedrag>",
    },

    # ── High-Frequency Daily Rules: Peppol & Germany Deepening ─────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R022", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal[cac:TaxCategory/cbc:ID='E']/cac:TaxCategory/cbc:TaxExemptionReason", "bt_reference": "BT-120",
        "summary": "Tax exemption reason (BT-120) or exemption code (BT-121) mandatory when VAT category code is 'E' (Exempt).",
        "fix_hint": "Provide a descriptive TaxExemptionReason or statutory TaxExemptionReasonCode whenever tax category 'E' is asserted.",
        "sample_bad_xml": "<cac:TaxCategory><cbc:ID>E</cbc:ID><cbc:Percent>0.00</cbc:Percent></cac:TaxCategory>",
        "sample_fixed_xml": "<cac:TaxCategory><cbc:ID>E</cbc:ID><cbc:Percent>0.00</cbc:Percent><cbc:TaxExemptionReason>Exempt under Article 132 of EU VAT Directive</cbc:TaxExemptionReason></cac:TaxCategory>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R023", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal[cac:TaxCategory/cbc:ID='S']/cac:TaxCategory/cbc:TaxExemptionReason", "bt_reference": "BT-120",
        "summary": "Tax exemption reason must not be provided when VAT category is 'S' (Standard rated supply).",
        "fix_hint": "Remove the TaxExemptionReason element from standard rated VAT category 'S' subtotal blocks.",
        "sample_bad_xml": "<cac:TaxCategory><cbc:ID>S</cbc:ID><cbc:Percent>20.00</cbc:Percent><cbc:TaxExemptionReason>N/A</cbc:TaxExemptionReason></cac:TaxCategory>",
        "sample_fixed_xml": "<cac:TaxCategory><cbc:ID>S</cbc:ID><cbc:Percent>20.00</cbc:Percent></cac:TaxCategory>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-13", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:PaymentTerms/cbc:Note", "bt_reference": "BT-20",
        "summary": "German XRechnung rule BR-DE-13: Payment terms note mandatory when payment means code is 49 (Direct Debit).",
        "fix_hint": "Supply mandatory SEPA direct debit notification text in PaymentTerms/Note.",
        "sample_bad_xml": "<cac:PaymentMeans><cbc:PaymentMeansCode>49</cbc:PaymentMeansCode></cac:PaymentMeans><cac:PaymentTerms/>",
        "sample_fixed_xml": "<cac:PaymentMeans><cbc:PaymentMeansCode>49</cbc:PaymentMeansCode></cac:PaymentMeans><cac:PaymentTerms><cbc:Note>Der Betrag wird per SEPA-Basislastschrift eingezogen.</cbc:Note></cac:PaymentTerms>",
    },
    # ── High-Frequency Daily Rules: France, Italy, Poland, Mexico, India 
    {
        "standard_slug": "factur-x", "code": "FX-TOTAL-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:AllowanceTotalAmount", "bt_reference": "BT-107",
        "summary": "Montant total des remises du document (AllowanceTotalAmount) non conforme à la somme des remises au niveau document.",
        "fix_hint": "Recalculez AllowanceTotalAmount = somme de tous les montants SpecifiedTradeAllowanceCharge où ChargeIndicator=false.",
        "sample_bad_xml": "<ram:AllowanceTotalAmount>10.00</ram:AllowanceTotalAmount>",
        "sample_fixed_xml": "<ram:AllowanceTotalAmount>15.00</ram:AllowanceTotalAmount>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00444", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FatturaElettronicaHeader/CedentePrestatore/DatiAnagrafici/CodiceFiscale", "bt_reference": "BT-32",
        "summary": "CodiceFiscale del cedente/prestatore formalmente errato o non registrato in Anagrafe Tributaria (16 caratteri o 11 cifre).",
        "fix_hint": "Verificare il codice fiscale dell'emittente secondo i criteri di calcolo dell'Agenzia delle Entrate.",
        "sample_bad_xml": "<CodiceFiscale>RSSMRA80A01H501</CodiceFiscale>",
        "sample_fixed_xml": "<CodiceFiscale>RSSMRA80A01H501U</CodiceFiscale>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-116", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Fa/FaWiersz/KursWaluty", "bt_reference": "BT-111",
        "summary": "Brak wymaganego kursu waluty NBP w polu KursWaluty dla faktury wystawionej w walucie obcej.",
        "fix_hint": "Podaj urzędowy średni kurs waluty NBP z ostatniego dnia roboczego poprzedzającego dzień powstania obowiązku podatkowego.",
        "sample_bad_xml": "<FaWiersz><KwotaWiersza>100.00</KwotaWiersza></FaWiersz>",
        "sample_fixed_xml": "<FaWiersz><KwotaWiersza>100.00</KwotaWiersza><KursWaluty>4.3250</KursWaluty></FaWiersz>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40151", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cfdi:Comprobante/@TipoDeComprobante", "bt_reference": "BT-3",
        "summary": "Si se incluye el complemento de Recepción de Pagos, el atributo TipoDeComprobante debe ser obligatoriamente 'P' (Pago).",
        "fix_hint": "Fijar TipoDeComprobante='P' cuando el comprobante fiscal contenga el complemento pagos20:Pagos.",
        "sample_bad_xml": "<cfdi:Comprobante TipoDeComprobante=\"I\"><cfdi:Complemento><pago20:Pagos/></cfdi:Complemento></cfdi:Comprobante>",
        "sample_fixed_xml": "<cfdi:Comprobante TipoDeComprobante=\"P\"><cfdi:Complemento><pago20:Pagos/></cfdi:Complemento></cfdi:Comprobante>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2159", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ValDtls/CgstVal", "bt_reference": "BT-110",
        "summary": "Central GST (CgstVal) and State GST (SgstVal) amount values must be strictly equal for intra-state tax supplies.",
        "fix_hint": "Ensure CgstVal equals SgstVal for all intra-state transactions subject to dual GST calculation.",
        "sample_bad_xml": "<CgstVal>90.00</CgstVal><SgstVal>85.00</SgstVal>",
        "sample_fixed_xml": "<CgstVal>90.00</CgstVal><SgstVal>90.00</SgstVal>",
    },
    # ── High-Frequency Daily Rules: Saudi, Brazil, HIPAA, Sovos ────────
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-QR-05", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:AdditionalDocumentReference[cbc:ID='QR']/cbc:EmbeddedDocumentBinaryObject", "bt_reference": "BT-1",
        "summary": "Cryptographic ECDSA digital signature byte length in TLV tag 5 must be exactly 64 bytes in raw binary form.",
        "fix_hint": "Ensure the raw R and S components of the ECDSA signature are formatted as two 32-byte integers in QR tag 5.",
        "sample_bad_xml": "<cbc:EmbeddedDocumentBinaryObject>[TLV tag 5 with invalid signature length]</cbc:EmbeddedDocumentBinaryObject>",
        "sample_fixed_xml": "<cbc:EmbeddedDocumentBinaryObject>[TLV tag 5 with standard 64-byte signature]</cbc:EmbeddedDocumentBinaryObject>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-217", "rule_version": "4.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./evento/infEvento/chNFe", "bt_reference": "BT-1",
        "summary": "Rejeição SEFAZ 217: NF-e não consta na base de dados da SEFAZ para o evento de cancelamento ou carta de correção.",
        "fix_hint": "Verificar se a chave de acesso da NF-e original foi devidamente autorizada antes de registrar o evento.",
        "sample_bad_xml": "<chNFe>35261200000000000000550010000000011000000000</chNFe>",
        "sample_fixed_xml": "<chNFe>35261200000000000000550010000000011000000001</chNFe>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-09", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Loop2300/REF[REF01='G1']/REF02", "bt_reference": "BT-12",
        "summary": "HIPAA 837 claim error: Prior authorization number missing in Loop 2300 REF segment for specialty surgical procedure.",
        "fix_hint": "Include the payer's prior authorization number in REF02 with qualifier G1.",
        "sample_bad_xml": "REF*G1*~",
        "sample_fixed_xml": "REF*G1*AUTH987654321~",
    },
    {
        "standard_slug": "sovos-compliance", "code": "SOVOS-CLEAR-03", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./ClearanceResponse/RawPayload", "bt_reference": "BT-34",
        "summary": "Sovos clearance gateway response parsing failure: malformed XML payload received from government authority.",
        "fix_hint": "Inspect the raw response in the Sovos Audit Console and verify upstream government portal health.",
        "sample_bad_xml": "{\"status\": \"ERROR\", \"code\": \"MALFORMED_AUTHORITY_RESPONSE\"}",
        "sample_fixed_xml": "{\"status\": \"RESOLVED\", \"clearance_status\": \"SUCCESS\"}",
    },
]


def seed_batch24() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 24 global ERPs & Caribbean/Guianas statutory mandates...")
        for std in BATCH24_STANDARDS:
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
        print("Upserting Batch 24 error codes...")
        seeded_codes = 0
        for rule in BATCH24_RULES:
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
        print(f"-> {seeded_codes} Batch 24 error codes upserted.")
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

When transmitting an electronic document, ERP invoice payload, or customs voucher under the **{std_name}** framework, tax authorities, clearance hubs, and enterprise platforms validate payload syntax against statutory business rules.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice or document generator emits invalid XML/JSON structure, fails accounting element mappings, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
    seed_batch24()


