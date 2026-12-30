#!/usr/bin/env python3
"""Batch 35: Healthcare & Automotive EDI (GHX, SupplyOn, Jaggaer, Proactis) + African Mandates (MG, TG, BI, DJ) + Core Deepening."""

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

BATCH35_STANDARDS = [
    {"slug": "ghx-healthcare", "display_name": "GHX Healthcare Exchange EDI", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "supplyon-auto", "display_name": "SupplyOn Automotive & Aerospace EDI", "country_code": "DE", "syntax_family": "BOTH"},
    {"slug": "jaggaer-indirect", "display_name": "Jaggaer Enterprise Procurement AP", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "proactis-p2p", "display_name": "Proactis Purchase-to-Pay Network", "country_code": "GB", "syntax_family": "BOTH"},
    {"slug": "dgi-madagascar", "display_name": "Madagascar DGI Facturation Électronique", "country_code": "MG", "syntax_family": "BOTH"},
    {"slug": "dgi-togo", "display_name": "Togo OTR Facture Normalisée", "country_code": "TG", "syntax_family": "BOTH"},
    {"slug": "obr-burundi", "display_name": "Burundi OBR Facturation Électronique", "country_code": "BI", "syntax_family": "BOTH"},
    {"slug": "dgi-djibouti", "display_name": "Djibouti DGI Facturation Électronique", "country_code": "DJ", "syntax_family": "BOTH"},
]

BATCH35_RULES = [
    # ── GHX: Global Healthcare Exchange EDI ────────────────────────────
    {
        "standard_slug": "ghx-healthcare", "code": "GHX-NDC-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./HealthcareInvoice/InvoiceLine/ItemIdentification/NationalDrugCode", "bt_reference": "BT-157",
        "summary": "GHX healthcare validation failure: National Drug Code (NDC) 11-digit FDA format check invalid.",
        "fix_hint": "Supply the valid 11-digit FDA NDC number formatted as 5-4-2 without hyphens (e.g. 00002143380).",
        "sample_bad_xml": "<NationalDrugCode>12345</NationalDrugCode>",
        "sample_fixed_xml": "<NationalDrugCode>00002143380</NationalDrugCode>",
    },
    {
        "standard_slug": "ghx-healthcare", "code": "GHX-HIN-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./HealthcareInvoice/DeliveryLocation/HealthIndustryNumber", "bt_reference": "BT-60",
        "summary": "GHX routing error: Health Industry Number (HIN) delivery facility identifier unmapped in hospital master index.",
        "fix_hint": "Provide an active 9-character HIN facility code assigned by the Health Industry Business Communications Council (HIBCC).",
        "sample_bad_xml": "<HealthIndustryNumber>HIN-UNKN</HealthIndustryNumber>",
        "sample_fixed_xml": "<HealthIndustryNumber>B1234567A</HealthIndustryNumber>",
    },

    # ── SupplyOn: Automotive & Aerospace EDI ───────────────────────────
    {
        "standard_slug": "supplyon-auto", "code": "SUPPLYON-DESADV-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./VDA4906/DeliveryNoteReference/DeliveryNoteNumber", "bt_reference": "BT-16",
        "summary": "SupplyOn automotive clearance rejection: Dispatch advice reference delivery note number missing or unconfirmed.",
        "fix_hint": "Supply the matching delivery note number (Lieferscheinnummer) from the advanced shipping notice (DESADV).",
        "sample_bad_xml": "<DeliveryNoteNumber/>",
        "sample_fixed_xml": "<DeliveryNoteNumber>LS-2026-99214</DeliveryNoteNumber>",
    },
    # ── Jaggaer: Enterprise Procurement AP ─────────────────────────────
    {
        "standard_slug": "jaggaer-indirect", "code": "JAGGAER-CONTRACT-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cXML/Request/InvoiceDetailRequest/InvoiceDetailOrder/InvoiceDetailItem/UnitPrice/Money", "bt_reference": "BT-146",
        "summary": "Jaggaer procurement tolerance rejection: Invoiced unit price exceeds authorized master contract schedule rate.",
        "fix_hint": "Adjust UnitPrice/Money to match the negotiated master contract catalogue unit price in Jaggaer.",
        "sample_bad_xml": "<Money currency=\"USD\">125.00</Money><ContractCap>100.00</ContractCap>",
        "sample_fixed_xml": "<Money currency=\"USD\">100.00</Money><ContractCap>100.00</ContractCap>",
    },
    {
        "standard_slug": "jaggaer-indirect", "code": "JAGGAER-UNSPSC-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cXML/Request/InvoiceDetailRequest/InvoiceDetailOrder/InvoiceDetailItem/Classification[@domain='UNSPSC']", "bt_reference": "BT-158",
        "summary": "Jaggaer taxonomy validation failure: Commodity UNSPSC code obsolete or unmapped to buyer ERP category tree.",
        "fix_hint": "Specify an active 8-digit UNSPSC code (e.g. 43211503 for computer servers) recognized by buyer procurement.",
        "sample_bad_xml": "<Classification domain=\"UNSPSC\">00000000</Classification>",
        "sample_fixed_xml": "<Classification domain=\"UNSPSC\">43211503</Classification>",
    },

    # ── Proactis: Purchase-to-Pay Network ──────────────────────────────
    {
        "standard_slug": "proactis-p2p", "code": "PROACTIS-GRN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ProactisInvoice/Line/InvoicedQuantity", "bt_reference": "BT-129",
        "summary": "Proactis three-way matching error: Invoiced quantity exceeds Goods Received Note (GRN) quantity booked in warehouse.",
        "fix_hint": "Align InvoicedQuantity with the quantity recorded on the buyer's approved Goods Received Note (GRN).",
        "sample_bad_xml": "<InvoicedQuantity>50</InvoicedQuantity><GRNQuantity>40</GRNQuantity>",
        "sample_fixed_xml": "<InvoicedQuantity>40</InvoicedQuantity><GRNQuantity>40</GRNQuantity>",
    },
    {
        "standard_slug": "proactis-p2p", "code": "PROACTIS-APPROVAL-02", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./ProactisInvoice/Header/FinancialDelegateApprovalLimit", "bt_reference": "BT-115",
        "summary": "Proactis workflow exception: Total invoice amount exceeds assigned cost center manager delegation of authority limit.",
        "fix_hint": "Route invoice to executive authority level or split line items according to buyer procurement policy.",
        "sample_bad_xml": "<InvoiceTotal>75000.00</InvoiceTotal><DelegateLimit>50000.00</DelegateLimit>",
        "sample_fixed_xml": "<InvoiceTotal>50000.00</InvoiceTotal><DelegateLimit>50000.00</DelegateLimit>",
    },

    # ── Madagascar: DGI Facturation Électronique ────────────────────────
    {
        "standard_slug": "dgi-madagascar", "code": "MG-NIF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FactureElectronique/Vendeur/NIF", "bt_reference": "BT-31",
        "summary": "Numéro d'Identification Fiscale (NIF) à 10 chiffres non conforme au registre fiscal de la DGI de Madagascar.",
        "fix_hint": "Fournissez le NIF officiel à 10 chiffres attribué par la Direction Générale des Impôts de Madagascar.",
        "sample_bad_xml": "<NIF>123456</NIF>",
        "sample_fixed_xml": "<NIF>2001234567</NIF>",
    },
    {
        "standard_slug": "dgi-madagascar", "code": "MG-TVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FactureElectronique/Totaux/MontantTVA", "bt_reference": "BT-110",
        "summary": "Calcul de la Taxe sur la Valeur Ajoutée (TVA) au taux légal de 20.00% non conforme au montant imposable à Madagascar.",
        "fix_hint": "Recalculer MontantTVA = round(BaseImposable * 0.20, 2) selon le Code Général des Impôts de Madagascar.",
        "sample_bad_xml": "<MontantTVA>18.00</MontantTVA>",
        "sample_fixed_xml": "<MontantTVA>20.00</MontantTVA>",
    },

    # ── Togo: OTR Facture Normalisée ───────────────────────────────────
    {
        "standard_slug": "dgi-togo", "code": "TG-NIF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FactureNormalisee/Emetteur/NIF", "bt_reference": "BT-31",
        "summary": "Numéro d'Identification Fiscale (NIF) non conforme au répertoire fiscal de l'Office Togolais des Recettes (OTR).",
        "fix_hint": "Fournissez le NIF officiel composé de 13 caractères délivré par l'OTR du Togo.",
        "sample_bad_xml": "<NIF>12345</NIF>",
        "sample_fixed_xml": "<NIF>1001234567890</NIF>",
    },
    {
        "standard_slug": "dgi-togo", "code": "TG-TVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FactureNormalisee/Totaux/TotalTVA", "bt_reference": "BT-110",
        "summary": "Calcul de la TVA au taux standard de 18.00% non conforme au montant hors taxes au Togo.",
        "fix_hint": "Recalculer TotalTVA = round(MontantHorsTaxes * 0.18, 2) selon les dispositions du Livre des Procédures Fiscales du Togo.",
        "sample_bad_xml": "<TotalTVA>15.00</TotalTVA>",
        "sample_fixed_xml": "<TotalTVA>18.00</TotalTVA>",
    },
    {
        "standard_slug": "supplyon-auto", "code": "SUPPLYON-KANBAN-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VDA4906/LineItem/KanbanCallOffNumber", "bt_reference": "BT-13",
        "summary": "SupplyOn pull system reconciliation error: Kanban card call-off pull sequence number already fulfilled or closed.",
        "fix_hint": "Verify the open Kanban call-off sequence number with plant logistics before generating billing lines.",
        "sample_bad_xml": "<KanbanCallOffNumber>KB-CLOSED-001</KanbanCallOffNumber>",
        "sample_fixed_xml": "<KanbanCallOffNumber>KB-OPEN-48192</KanbanCallOffNumber>",
    },
    # ── Burundi: OBR Facturation Électronique ──────────────────────────
    {
        "standard_slug": "obr-burundi", "code": "BI-NIF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FactureOBR/Contribuable/NIF", "bt_reference": "BT-31",
        "summary": "Numéro d'Identification Fiscale (NIF) à 10 chiffres non conforme au registre de l'Office Burundais des Recettes (OBR).",
        "fix_hint": "Fournissez le NIF officiel à 10 chiffres attribué par l'Office Burundais des Recettes (OBR).",
        "sample_bad_xml": "<NIF>12345</NIF>",
        "sample_fixed_xml": "<NIF>4000123456</NIF>",
    },
    {
        "standard_slug": "obr-burundi", "code": "BI-TVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FactureOBR/Totaux/MontantTVA", "bt_reference": "BT-110",
        "summary": "Calcul de la Taxe sur la Valeur Ajoutée (TVA) au taux légal de 18.00% non conforme au montant imposable au Burundi.",
        "fix_hint": "Recalculer MontantTVA = round(MontantHorsTaxe * 0.18, 2) selon la législation fiscale du Burundi.",
        "sample_bad_xml": "<MontantTVA>14.00</MontantTVA>",
        "sample_fixed_xml": "<MontantTVA>18.00</MontantTVA>",
    },

    # ── Djibouti: DGI Facturation Électronique ─────────────────────────
    {
        "standard_slug": "dgi-djibouti", "code": "DJ-NIF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FactureFiscale/Fournisseur/NIF", "bt_reference": "BT-31",
        "summary": "Numéro d'Identification Fiscale (NIF) non conforme au registre de la Direction Générale des Impôts de Djibouti.",
        "fix_hint": "Fournissez le NIF officiel délivré par la DGI de la République de Djibouti.",
        "sample_bad_xml": "<NIF>1234</NIF>",
        "sample_fixed_xml": "<NIF>10012345</NIF>",
    },
    {
        "standard_slug": "dgi-djibouti", "code": "DJ-TVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FactureFiscale/Totaux/TotalTVA", "bt_reference": "BT-110",
        "summary": "Calcul de la Taxe sur la Valeur Ajoutée (TVA) au taux standard de 10.00% non conforme au montant imposable à Djibouti.",
        "fix_hint": "Recalculer TotalTVA = round(MontantHorsTaxe * 0.10, 2) selon le Code Général des Impôts de Djibouti.",
        "sample_bad_xml": "<TotalTVA>8.00</TotalTVA>",
        "sample_fixed_xml": "<TotalTVA>10.00</TotalTVA>",
    },
    # ── High-Frequency Daily Rules: Peppol, Germany, France ────────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R060", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:InvoiceLine/cbc:LineExtensionAmount", "bt_reference": "BT-131",
        "summary": "Invoice line net amount (BT-131) must equal (Quantity * Net Price / Base Quantity) - Allowances + Charges.",
        "fix_hint": "Recalculate LineExtensionAmount strictly according to the statutory EN 16931 line arithmetic formula.",
        "sample_bad_xml": "<cac:InvoiceLine><cbc:InvoicedQuantity unitCode=\"C62\">10</cbc:InvoicedQuantity><cbc:LineExtensionAmount currencyID=\"EUR\">95.00</cbc:LineExtensionAmount><cac:Price><cbc:PriceAmount currencyID=\"EUR\">10.00</cbc:PriceAmount></cac:Price></cac:InvoiceLine>",
        "sample_fixed_xml": "<cac:InvoiceLine><cbc:InvoicedQuantity unitCode=\"C62\">10</cbc:InvoicedQuantity><cbc:LineExtensionAmount currencyID=\"EUR\">100.00</cbc:LineExtensionAmount><cac:Price><cbc:PriceAmount currencyID=\"EUR\">10.00</cbc:PriceAmount></cac:Price></cac:InvoiceLine>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R061", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:TaxRepresentativeParty/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-63",
        "summary": "Tax representative VAT identifier (BT-63) cannot be declared without seller tax representative party.",
        "fix_hint": "Ensure the complete TaxRepresentativeParty structure with PartyName and PostalAddress is present when declaring BT-63.",
        "sample_bad_xml": "<cac:TaxRepresentativeParty><cac:PartyTaxScheme><cbc:CompanyID>FR12345678901</cbc:CompanyID></cac:PartyTaxScheme></cac:TaxRepresentativeParty>",
        "sample_fixed_xml": "<cac:TaxRepresentativeParty><cac:PartyName><cbc:Name>Représentant Fiscal SAS</cbc:Name></cac:PartyName><cac:PostalAddress><cac:Country><cbc:IdentificationCode>FR</cbc:IdentificationCode></cac:Country></cac:PostalAddress><cac:PartyTaxScheme><cbc:CompanyID>FR12345678901</cbc:CompanyID><cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme></cac:PartyTaxScheme></cac:TaxRepresentativeParty>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-28", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:PaymentTerms/cbc:Note", "bt_reference": "BT-20",
        "summary": "German XRechnung rule BR-DE-28: Payment terms description must not contain unescaped XML control characters.",
        "fix_hint": "Remove or escape unprintable control characters (ASCII 0-31 except tab, CR, LF) in PaymentTerms/Note.",
        "sample_bad_xml": "<cac:PaymentTerms><cbc:Note>Zahlungsziel: 14 Tage\x07 netto</cbc:Note></cac:PaymentTerms>",
        "sample_fixed_xml": "<cac:PaymentTerms><cbc:Note>Zahlungsziel: 14 Tage netto</cbc:Note></cac:PaymentTerms>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-BUYER-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ram:ApplicableHeaderTradeAgreement/ram:BuyerTradeParty/ram:SpecifiedLegalOrganization/ram:ID", "bt_reference": "BT-47",
        "summary": "Identifiant légal de l'acheteur (SIREN / SIRET) non conforme à l'algorithme de contrôle de clé de Luhn.",
        "fix_hint": "Vérifiez que le numéro SIREN (9 chiffres) ou SIRET (14 chiffres) de l'acheteur satisfait l'algorithme de Luhn.",
        "sample_bad_xml": "<ram:ID schemeID=\"0002\">732829320</ram:ID>",
        "sample_fixed_xml": "<ram:ID schemeID=\"0002\">73282932000074</ram:ID>",
    },
    # ── High-Frequency Daily Rules: Italy, Poland, Mexico, India ───────
    {
        "standard_slug": "fatturapa", "code": "SDI-00463", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FatturaElettronicaBody/DatiBeniServizi/DettaglioLinee/RiferimentoNumeroLinea", "bt_reference": "BT-126",
        "summary": "RiferimentoNumeroLinea in DatiBeniServizi fa riferimento a un NumeroLinea inesistente nel corpo fattura.",
        "fix_hint": "Assicurarsi che RiferimentoNumeroLinea punti a un valido NumeroLinea definito all'interno dello stesso blocco DettaglioLinee.",
        "sample_bad_xml": "<RiferimentoNumeroLinea>99</RiferimentoNumeroLinea>",
        "sample_fixed_xml": "<RiferimentoNumeroLinea>1</RiferimentoNumeroLinea>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-138", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Fa/KodWaluty", "bt_reference": "BT-5",
        "summary": "KodWaluty musi być zgodny ze standardem ISO 4217 (np. PLN, EUR, USD) i składać się z 3 wielkich liter.",
        "fix_hint": "Podaj poprawny 3-literowy kod waluty ISO 4217 w polu KodWaluty.",
        "sample_bad_xml": "<KodWaluty>pln</KodWaluty>",
        "sample_fixed_xml": "<KodWaluty>PLN</KodWaluty>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40162", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cfdi:Concepto/cfdi:Impuestos", "bt_reference": "BT-151",
        "summary": "Atributo ObjetoImp='02' (Sí objeto de impuesto) requiere obligatoriamente el desglose del nodo Impuestos a nivel de concepto.",
        "fix_hint": "Incluir el nodo hijo cfdi:Impuestos con los traslados o retenciones correspondientes cuando ObjetoImp sea '02'.",
        "sample_bad_xml": "<cfdi:Concepto ObjetoImp=\"02\" ClaveProdServ=\"80141600\"/>",
        "sample_fixed_xml": "<cfdi:Concepto ObjetoImp=\"02\" ClaveProdServ=\"80141600\"><cfdi:Impuestos><cfdi:Traslados><cfdi:Traslado Base=\"100.00\" Impuesto=\"002\" TipoFactor=\"Tasa\" TasaOCuota=\"0.160000\" Importe=\"16.00\"/></cfdi:Traslados></cfdi:Impuestos></cfdi:Concepto>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2170", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./DocDtls/IRN", "bt_reference": "BT-1",
        "summary": "Invoice Reference Number (IRN) hash mismatch against supplier GSTIN, document type, number, and financial year.",
        "fix_hint": "Regenerate IRN as SHA-256(SupplierGSTIN + FinYear + DocType + DocNo) before submitting to the IRP portal.",
        "sample_bad_xml": "<IRN>corrupted_or_mismatched_sha256_hash</IRN>",
        "sample_fixed_xml": "<IRN>3b9f4e2...valid_64_char_hex_hash==</IRN>",
    },
    # ── High-Frequency Daily Rules: Saudi, Brazil, HIPAA, Vertex ────────
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-QR-15", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:AdditionalDocumentReference[cbc:ID='QR']/cbc:EmbeddedDocumentBinaryObject", "bt_reference": "BT-1",
        "summary": "Invoice cryptographic hash in TLV tag 4 must exactly match the base64-encoded SHA-256 digest of the canonicalized XML.",
        "fix_hint": "Compute SHA-256 over the canonicalized invoice XML excluding UBL extensions and place in QR code TLV tag 4.",
        "sample_bad_xml": "<cbc:EmbeddedDocumentBinaryObject>[QR with invalid tag 4 hash]</cbc:EmbeddedDocumentBinaryObject>",
        "sample_fixed_xml": "<cbc:EmbeddedDocumentBinaryObject>[QR with matching tag 4 SHA-256 digest]</cbc:EmbeddedDocumentBinaryObject>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-244", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./transp/transporta/CNPJ", "bt_reference": "BT-32",
        "summary": "Rejeição SEFAZ 244: CNPJ do transportador inválido no grupo de informações do modal de transporte.",
        "fix_hint": "Informar o CNPJ de 14 dígitos válido do transportador contratado ou omitir a tag se for frete próprio.",
        "sample_bad_xml": "<CNPJ>00000000000000</CNPJ>",
        "sample_fixed_xml": "<CNPJ>01234567000189</CNPJ>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-20", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Loop2310E/N4/N403", "bt_reference": "BT-53",
        "summary": "HIPAA 837 health claim rejection: Ambulance ground transport requires pick-up and drop-off postal ZIP codes in Loop 2310E.",
        "fix_hint": "Include the 5-digit or 9-digit postal ZIP code in N403 under Loop 2310E (Ambulance Pick-up Location).",
        "sample_bad_xml": "N4*CHICAGO*IL~",
        "sample_fixed_xml": "N4*CHICAGO*IL*60601~",
    },
    {
        "standard_slug": "vertex-tax", "code": "VERTEX-EXEMPT-08", "rule_version": "9.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./VertexEnvelope/QuotationRequest/LineItem/ExemptionCertificate", "bt_reference": "BT-158",
        "summary": "Vertex indirect tax engine rejection: Resale exemption certificate ID missing when line tax rate is claimed as exempt.",
        "fix_hint": "Provide a valid state or statutory resale exemption certificate number in ExemptionCertificate.",
        "sample_bad_xml": "<LineItem isTaxExempt=\"true\"/>",
        "sample_fixed_xml": "<LineItem isTaxExempt=\"true\"><ExemptionCertificate certificateNumber=\"EX-99214-CA\"/></LineItem>",
    },
]


def seed_batch35() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 35 healthcare, automotive & African standards...")
        for std in BATCH35_STANDARDS:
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
        print("Upserting Batch 35 error codes...")
        seeded_codes = 0
        for rule in BATCH35_RULES:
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
        print(f"-> {seeded_codes} Batch 35 error codes upserted.")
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

When transmitting an electronic document, healthcare procurement message, automotive EDI call-off, or statutory tax invoice under the **{std_name}** framework, tax authorities, enterprise clearance hubs, and ERP networks validate transaction syntax against business rules.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice or document generator emits invalid XML/EDI structure, fails statutory tax agency rules, exceeds contract/procurement tolerance ceilings, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
    seed_batch35()


