#!/usr/bin/env python3
"""Batch 33: Global B2B clearinghouses (EDICOM, Generix, Esker Synergy, Fieldglass) + Central/West African mandates (TD, CG, GA, MR) + Core Deepening."""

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

BATCH33_STANDARDS = [
    {"slug": "edicom-edi", "display_name": "EDICOM B2B Cloud & Clearance Hub", "country_code": "ES", "syntax_family": "BOTH"},
    {"slug": "generix-edi", "display_name": "Generix Group Supply Chain Hub", "country_code": "FR", "syntax_family": "BOTH"},
    {"slug": "esker-sy", "display_name": "Esker Synergy Network (EDI/Peppol)", "country_code": "FR", "syntax_family": "BOTH"},
    {"slug": "sap-fieldglass", "display_name": "SAP Fieldglass Contingent Workforce", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "dgi-chad", "display_name": "Chad DGI Facturation Électronique", "country_code": "TD", "syntax_family": "BOTH"},
    {"slug": "dgi-congo-brazza", "display_name": "Congo (Brazzaville) DGI e-Tax", "country_code": "CG", "syntax_family": "BOTH"},
    {"slug": "dgi-gabon", "display_name": "Gabon DGI e-Tax Facture Sécurisée", "country_code": "GA", "syntax_family": "BOTH"},
    {"slug": "dgi-mauritania", "display_name": "Mauritania DGI Facturation Électronique", "country_code": "MR", "syntax_family": "BOTH"},
]

BATCH33_RULES = [
    # ── EDICOM: B2B Cloud & Clearance Hub ──────────────────────────────
    {
        "standard_slug": "edicom-edi", "code": "EDICOM-COM-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./CommunicationChannel/SecurityCertificate", "bt_reference": "BT-34",
        "summary": "EDICOM clearinghouse transmission failure: AS2/AS4 communication X.509 client certificate expired or untrusted.",
        "fix_hint": "Renew and register the active AS2 encryption and signing certificate in the EDICOM B2B Cloud portal.",
        "sample_bad_xml": "{\"status\": \"REJECTED\", \"error\": \"CERTIFICATE_EXPIRED\"}",
        "sample_fixed_xml": "{\"status\": \"DELIVERED\", \"certificate_valid\": true}",
    },
    {
        "standard_slug": "edicom-edi", "code": "EDICOM-MAP-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./DocumentMapping/TargetSyntaxFamily", "bt_reference": "BT-24",
        "summary": "EDICOM mapping transformation error: target syntax specification family incompatible with clearance country connector.",
        "fix_hint": "Set TargetSyntaxFamily to the statutory national standard (e.g. FACTURAPAE_V122 or PEPPOL_BIS_3).",
        "sample_bad_xml": "<TargetSyntaxFamily>GENERIC_XML</TargetSyntaxFamily>",
        "sample_fixed_xml": "<TargetSyntaxFamily>PEPPOL_BIS_3_0</TargetSyntaxFamily>",
    },

    # ── Generix Group: Supply Chain Hub ────────────────────────────────
    {
        "standard_slug": "generix-edi", "code": "GENERIX-INVOIC-01", "rule_version": "D96A", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./UNH/BGM", "bt_reference": "BT-1",
        "summary": "Generix EDIFACT translation error: mandatory BGM (Beginning of Message) segment missing or code 380 unasserted.",
        "fix_hint": "Include the mandatory BGM segment with document type code 380 (e.g. BGM+380+INV2026001+9').",
        "sample_bad_xml": "UNH+1+INVOIC:D:96A:UN:EAN008'DTM+137:20261229:102'...",
        "sample_fixed_xml": "UNH+1+INVOIC:D:96A:UN:EAN008'BGM+380+INV2026001+9'DTM+137:20261229:102'...",
    },
    # ── Esker: Synergy Network (EDI / Peppol) ──────────────────────────
    {
        "standard_slug": "esker-sy", "code": "ESKER-SY-AUTH-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./SynergyEnvelope/DigitalSignature/SignatureValue", "bt_reference": "BT-34",
        "summary": "Esker Synergy validation rejection: XAdES/CAdES digital signature cryptographic verification failed on incoming XML.",
        "fix_hint": "Re-sign the invoice XML using a valid trust authority certificate conforming to the French/EU eIDAS standard.",
        "sample_bad_xml": "<SignatureValue>corrupted_signature_payload</SignatureValue>",
        "sample_fixed_xml": "<SignatureValue>MCwCFH61v...valid_xades_signature==</SignatureValue>",
    },
    {
        "standard_slug": "esker-sy", "code": "ESKER-SY-LINE-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./SynergyLine/TaxHandling/ERPAccountCode", "bt_reference": "BT-151",
        "summary": "Esker Synergy ERP routing error: line item tax rate category unmapped to buyer target accounting ledger.",
        "fix_hint": "Map the line item tax category to an active tax ledger account configured in the Esker ERP connector.",
        "sample_bad_xml": "<ERPAccountCode>UNKNOWN</ERPAccountCode>",
        "sample_fixed_xml": "<ERPAccountCode>445660_TVA_DED</ERPAccountCode>",
    },

    # ── SAP Fieldglass: Contingent Workforce Invoicing ─────────────────
    {
        "standard_slug": "sap-fieldglass", "code": "FIELDGLASS-SOW-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./StatementOfWork/MilestoneBillingAmount", "bt_reference": "BT-115",
        "summary": "SAP Fieldglass milestone billing rejection: SOW invoice amount exceeds authorized milestone contract ceiling.",
        "fix_hint": "Adjust MilestoneBillingAmount to not exceed the approved milestone allocation in SAP Fieldglass.",
        "sample_bad_xml": "<MilestoneBillingAmount>65000.00</MilestoneBillingAmount><MilestoneCap>50000.00</MilestoneCap>",
        "sample_fixed_xml": "<MilestoneBillingAmount>50000.00</MilestoneBillingAmount><MilestoneCap>50000.00</MilestoneCap>",
    },
    {
        "standard_slug": "sap-fieldglass", "code": "FIELDGLASS-TIME-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TimeSheetInvoice/BilledHours", "bt_reference": "BT-129",
        "summary": "SAP Fieldglass timesheet reconciliation error: invoice line hours do not balance with approved worker timecard.",
        "fix_hint": "Align BilledHours with the approved hours recorded on the contractor's approved weekly timecard.",
        "sample_bad_xml": "<BilledHours>45.0</BilledHours><ApprovedHours>40.0</ApprovedHours>",
        "sample_fixed_xml": "<BilledHours>40.0</BilledHours><ApprovedHours>40.0</ApprovedHours>",
    },

    # ── Chad: DGI Facturation Électronique (TVA) ───────────────────────
    {
        "standard_slug": "dgi-chad", "code": "TD-NIF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FactureFiscale/Emetteur/NIF", "bt_reference": "BT-31",
        "summary": "Numéro d'Identification Fiscale (NIF) à 9 chiffres non conforme au registre fiscal de la DGI du Tchad.",
        "fix_hint": "Fournissez le NIF officiel composé de 9 chiffres attribué par la Direction Générale des Impôts du Tchad.",
        "sample_bad_xml": "<NIF>12345</NIF>",
        "sample_fixed_xml": "<NIF>100123456</NIF>",
    },
    {
        "standard_slug": "dgi-chad", "code": "TD-TVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FactureFiscale/Totaux/MontantTVA", "bt_reference": "BT-110",
        "summary": "Taxe sur la Valeur Ajoutée (TVA) calcul du taux standard de 18.00% non conforme au montant imposable au Tchad.",
        "fix_hint": "Recalculer MontantTVA = round(BaseImposable * 0.18, 2) selon le Code Général des Impôts de la République du Tchad.",
        "sample_bad_xml": "<MontantTVA>15.00</MontantTVA>",
        "sample_fixed_xml": "<MontantTVA>18.00</MontantTVA>",
    },

    # ── Republic of the Congo: DGI e-Tax ───────────────────────────────
    {
        "standard_slug": "dgi-congo-brazza", "code": "CG-NIU-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FactureNormalisee/Vendeur/NIU", "bt_reference": "BT-31",
        "summary": "Numéro d'Identification Unique (NIU) format non valide selon le répertoire fiscal de la DGI du Congo (Brazzaville).",
        "fix_hint": "Renseignez le NIU officiel à 13 caractères (ex: M010123456789) délivré par la Direction Générale des Impôts.",
        "sample_bad_xml": "<NIU>123456</NIU>",
        "sample_fixed_xml": "<NIU>M020123456789</NIU>",
    },
    {
        "standard_slug": "dgi-congo-brazza", "code": "CG-TVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FactureNormalisee/Totaux/TotalTVA", "bt_reference": "BT-110",
        "summary": "Calcul de la TVA au taux standard de 18.00% non conforme à la base d'imposition en République du Congo.",
        "fix_hint": "Recalculer TotalTVA = round(MontantHorsTaxe * 0.18, 2) selon le Code Général des Impôts du Congo.",
        "sample_bad_xml": "<TotalTVA>14.00</TotalTVA>",
        "sample_fixed_xml": "<TotalTVA>18.00</TotalTVA>",
    },
    {
        "standard_slug": "generix-edi", "code": "GENERIX-ROUTING-02", "rule_version": "D96A", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./NAD[NAD01='MR']/NAD02", "bt_reference": "BT-49",
        "summary": "Generix routing failure: message recipient electronic mailbox address (EAN / GLN 13-digit identifier) inactive.",
        "fix_hint": "Supply the active 13-digit EAN/GLN routing address registered in the Generix Trade Directory.",
        "sample_bad_xml": "NAD+MR+12345::9'",
        "sample_fixed_xml": "NAD+MR+5412345000013::9'",
    },
    # ── Gabon: DGI e-Tax (Facture Sécurisée) ───────────────────────────
    {
        "standard_slug": "dgi-gabon", "code": "GA-NIF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FactureSecurisee/Contribuable/NIF", "bt_reference": "BT-31",
        "summary": "Numéro d'Identification Fiscale (NIF) non conforme au registre de la Direction Générale des Impôts du Gabon.",
        "fix_hint": "Fournissez le NIF officiel délivré par la DGI du Gabon (format: 7 chiffres suivis d'une lettre de contrôle).",
        "sample_bad_xml": "<NIF>12345</NIF>",
        "sample_fixed_xml": "<NIF>0123456A</NIF>",
    },
    {
        "standard_slug": "dgi-gabon", "code": "GA-TVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FactureSecurisee/Totaux/MontantTVA", "bt_reference": "BT-110",
        "summary": "Calcul de la Taxe sur la Valeur Ajoutée (TVA) au taux légal de 18.00% non conforme au montant imposable au Gabon.",
        "fix_hint": "Recalculer MontantTVA = round(BaseHorsTaxe * 0.18, 2) selon le Code Général des Impôts du Gabon.",
        "sample_bad_xml": "<MontantTVA>15.00</MontantTVA>",
        "sample_fixed_xml": "<MontantTVA>18.00</MontantTVA>",
    },

    # ── Mauritania: DGI Facturation Électronique ───────────────────────
    {
        "standard_slug": "dgi-mauritania", "code": "MR-NIF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FactureElectronique/Vendeur/NIF", "bt_reference": "BT-31",
        "summary": "Numéro d'Identification Fiscale (NIF) à 8 chiffres non conforme au registre fiscal de la DGI de Mauritanie.",
        "fix_hint": "Fournissez le NIF officiel à 8 chiffres attribué par la Direction Générale des Impôts de Mauritanie.",
        "sample_bad_xml": "<NIF>1234</NIF>",
        "sample_fixed_xml": "<NIF>10012345</NIF>",
    },
    {
        "standard_slug": "dgi-mauritania", "code": "MR-TVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FactureElectronique/Totaux/TotalTVA", "bt_reference": "BT-110",
        "summary": "Taxe sur la Valeur Ajoutée (TVA) calcul au taux standard de 16.00% non conforme au montant imposable en Mauritanie.",
        "fix_hint": "Recalculer TotalTVA = round(BaseHorsTaxe * 0.16, 2) selon le Code Général des Impôts de Mauritanie.",
        "sample_bad_xml": "<TotalTVA>12.00</TotalTVA>",
        "sample_fixed_xml": "<TotalTVA>16.00</TotalTVA>",
    },

    # ── High-Frequency Daily Rules: Peppol & Germany Deepening ─────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R056", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:InvoiceLine/cac:AllowanceCharge/cac:TaxCategory/cbc:ID", "bt_reference": "BT-141",
        "summary": "Line item allowance or charge tax category (BT-141) must match the tax category of the parent invoice line.",
        "fix_hint": "Set the tax category code in the line-level AllowanceCharge to match cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cbc:ID.",
        "sample_bad_xml": "<cac:InvoiceLine><cac:AllowanceCharge><cac:TaxCategory><cbc:ID>Z</cbc:ID></cac:TaxCategory></cac:AllowanceCharge><cac:Item><cac:ClassifiedTaxCategory><cbc:ID>S</cbc:ID></cac:ClassifiedTaxCategory></cac:Item></cac:InvoiceLine>",
        "sample_fixed_xml": "<cac:InvoiceLine><cac:AllowanceCharge><cac:TaxCategory><cbc:ID>S</cbc:ID></cac:TaxCategory></cac:AllowanceCharge><cac:Item><cac:ClassifiedTaxCategory><cbc:ID>S</cbc:ID></cac:ClassifiedTaxCategory></cac:Item></cac:InvoiceLine>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R057", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:InvoiceLine/cbc:InvoicedQuantity/@unitCode", "bt_reference": "BT-130",
        "summary": "Line item quantity unit code (BT-130) must be specified when line item price (BT-146) is specified.",
        "fix_hint": "Ensure unitCode attribute is present and valid according to UNECE Recommendation 20/21.",
        "sample_bad_xml": "<cbc:InvoicedQuantity>10</cbc:InvoicedQuantity>",
        "sample_fixed_xml": "<cbc:InvoicedQuantity unitCode=\"C62\">10</cbc:InvoicedQuantity>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-26", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:TaxRepresentativeParty/cac:PartyName/cbc:Name", "bt_reference": "BT-62",
        "summary": "German XRechnung rule BR-DE-26: Seller tax representative organization name mandatory when tax representative is asserted.",
        "fix_hint": "Supply the official legal registration name of the tax representative under TaxRepresentativeParty/PartyName/Name.",
        "sample_bad_xml": "<cac:TaxRepresentativeParty/>",
        "sample_fixed_xml": "<cac:TaxRepresentativeParty><cac:PartyName><cbc:Name>Steuerberater Schmidt & Partner mbB</cbc:Name></cac:PartyName></cac:TaxRepresentativeParty>",
    },
    # ── High-Frequency Daily Rules: France, Italy, Poland, Mexico, India 
    {
        "standard_slug": "factur-x", "code": "FX-TOTAL-06", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:TaxBasisTotalAmount", "bt_reference": "BT-109",
        "summary": "Montant total de base hors taxe (TaxBasisTotalAmount) non conforme à la somme des bases taxables ventilées par taux.",
        "fix_hint": "Recalculez TaxBasisTotalAmount = somme de tous les montants BasisAmount des blocs ApplicableTradeTax.",
        "sample_bad_xml": "<ram:TaxBasisTotalAmount currencyID=\"EUR\">950.00</ram:TaxBasisTotalAmount>",
        "sample_fixed_xml": "<ram:TaxBasisTotalAmount currencyID=\"EUR\">1000.00</ram:TaxBasisTotalAmount>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00461", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FatturaElettronicaBody/DatiPagamento/DettaglioPagamento/ImportoPagamento", "bt_reference": "BT-115",
        "summary": "ImportoPagamento nel DettaglioPagamento non può essere negativo in una fattura ordinaria TD01.",
        "fix_hint": "Impostare ImportoPagamento come importo positivo pari alla rata di pagamento dovuta.",
        "sample_bad_xml": "<ImportoPagamento>-500.00</ImportoPagamento>",
        "sample_fixed_xml": "<ImportoPagamento>500.00</ImportoPagamento>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-136", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Fa/P_1", "bt_reference": "BT-2",
        "summary": "Data wystawienia faktury P_1 nie może być wcześniejsza niż data wytworzenia dokumentu DataWytworzeniaFa.",
        "fix_hint": "Ustaw datę wystawienia faktury P_1 tak, aby była równa lub późniejsza niż data wygenerowania XML (P_1 >= DataWytworzeniaFa).",
        "sample_bad_xml": "<DataWytworzeniaFa>2026-12-29T12:00:00Z</DataWytworzeniaFa><P_1>2026-12-20</P_1>",
        "sample_fixed_xml": "<DataWytworzeniaFa>2026-12-29T12:00:00Z</DataWytworzeniaFa><P_1>2026-12-29</P_1>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40160", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cfdi:Complemento/hidrocarburos:GastosHidrocarburos", "bt_reference": "BT-24",
        "summary": "Para claves ClaveProdServ de extracción o distribución de hidrocarburos, el complemento GastosHidrocarburos es obligatorio.",
        "fix_hint": "Incorporar el complemento oficial GastosHidrocarburos vigente del SAT cuando se facture en el sector energético.",
        "sample_bad_xml": "<cfdi:Concepto ClaveProdServ=\"15101506\"/>",
        "sample_fixed_xml": "<cfdi:Concepto ClaveProdServ=\"15101506\"/><cfdi:Complemento><hidrocarburos:GastosHidrocarburos NumeroContrato=\"CONT-2026-PEMEX\"/></cfdi:Complemento>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2168", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./BuyerDtls/TrdNm", "bt_reference": "BT-45",
        "summary": "Recipient trade name (TrdNm) contains prohibited special characters or control codes rejected by the IRP validation engine.",
        "fix_hint": "Sanitize TrdNm removing symbols like <, >, &, \", and backslashes in buyer details.",
        "sample_bad_xml": "<TrdNm>ACME & SONS <CORP></TrdNm>",
        "sample_fixed_xml": "<TrdNm>ACME AND SONS CORP</TrdNm>",
    },
    # ── High-Frequency Daily Rules: Saudi, Brazil, HIPAA, Vertex ────────
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-QR-14", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AdditionalDocumentReference[cbc:ID='QR']/cbc:EmbeddedDocumentBinaryObject", "bt_reference": "BT-1",
        "summary": "Cryptographic ECDSA digital signature in QR code TLV tag 5 must be generated using SHA-256 with secp256k1 curve.",
        "fix_hint": "Ensure the signature hash algorithm conforms strictly to SHA-256 with ECDSA over the secp256k1 elliptic curve.",
        "sample_bad_xml": "<cbc:EmbeddedDocumentBinaryObject>[QR with RSA/SHA-1 signature]</cbc:EmbeddedDocumentBinaryObject>",
        "sample_fixed_xml": "<cbc:EmbeddedDocumentBinaryObject>[QR with compliant ECDSA/secp256k1 signature]</cbc:EmbeddedDocumentBinaryObject>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-242", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./pag/detPag/tPag", "bt_reference": "BT-81",
        "summary": "Rejeição SEFAZ 242: Meio de pagamento tPag informado não suportado pelo schema da versão 4.00 da NF-e.",
        "fix_hint": "Informar código de meio de pagamento oficial (ex: 01 dinheiro, 03 cartão de crédito, 15 boleto bancário, 17 PIX).",
        "sample_bad_xml": "<tPag>00</tPag>",
        "sample_fixed_xml": "<tPag>17</tPag>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-18", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Loop2400/PS1/PS102", "bt_reference": "BT-115",
        "summary": "HIPAA 837 health claim rejection: Purchased service charge amount (PS102) missing when outside lab test is asserted.",
        "fix_hint": "Supply the purchased reference laboratory charge amount in Loop 2400 PS102 when PS101 is 'Y'.",
        "sample_bad_xml": "PS1*Y*~",
        "sample_fixed_xml": "PS1*Y*45.00~",
    },
    {
        "standard_slug": "vertex-tax", "code": "VERTEX-FLEX-06", "rule_version": "9.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VertexEnvelope/QuotationRequest/LineItem/FlexibleFields/FlexibleCodeField", "bt_reference": "BT-158",
        "summary": "Vertex indirect tax engine error: flexible string parameter exceeds statutory maximum length of 60 characters.",
        "fix_hint": "Truncate the flex code string value in FlexibleCodeField to not exceed 60 characters.",
        "sample_bad_xml": "<FlexibleCodeField fieldId=\"1\">[String exceeding 60 characters length limit]</FlexibleCodeField>",
        "sample_fixed_xml": "<FlexibleCodeField fieldId=\"1\">SaaS_Enterprise_License_Cloud_2026</FlexibleCodeField>",
    },
]


def seed_batch33() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 33 global B2B clearinghouses & African mandates...")
        for std in BATCH33_STANDARDS:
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
        print("Upserting Batch 33 error codes...")
        seeded_codes = 0
        for rule in BATCH33_RULES:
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
        print(f"-> {seeded_codes} Batch 33 error codes upserted.")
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

When transmitting an electronic document, B2B procurement message, or statutory tax voucher under the **{std_name}** framework, tax authorities, clearance hubs, and enterprise trading platforms validate payload syntax against statutory business rules.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice or document generator emits invalid XML/EDI structure, fails SOW milestone caps or tax agency rules, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
    seed_batch33()


