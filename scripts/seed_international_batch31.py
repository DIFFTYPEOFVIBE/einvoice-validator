#!/usr/bin/env python3
"""Batch 31: Global freight visibility & supply chain (project44, FourKites, Descartes, Kuehne+Nagel) + West African mandates (BJ, TG, SN, ML) + Core Deepening."""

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

BATCH31_STANDARDS = [
    {"slug": "project44-visibility", "display_name": "project44 Movement (Freight AP)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "fourkites-carrier", "display_name": "FourKites Carrier Network AP", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "descartes-macro", "display_name": "Descartes Global Logistics Network", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "kuehne-nagel-edi", "display_name": "Kuehne+Nagel Logistics EDI", "country_code": "CH", "syntax_family": "BOTH"},
    {"slug": "dgi-benin", "display_name": "Benin DGI e-MECeF Facture Normalisée", "country_code": "BJ", "syntax_family": "BOTH"},
    {"slug": "ottr-togo", "display_name": "Togo OTR e-Facturation", "country_code": "TG", "syntax_family": "BOTH"},
    {"slug": "dgid-senegal", "display_name": "Senegal DGID Facture Normalisée", "country_code": "SN", "syntax_family": "BOTH"},
    {"slug": "dgi-mali", "display_name": "Mali DGI Facturation Électronique", "country_code": "ML", "syntax_family": "BOTH"},
]

BATCH31_RULES = [
    # ── project44: Movement (Freight AP) ───────────────────────────────
    {
        "standard_slug": "project44-visibility", "code": "P44-SHIPMENT-MATCH-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FreightInvoice/ShipmentTrackingIdentifier", "bt_reference": "BT-13",
        "summary": "project44 Movement matching error: shipment tracking ID or Master BOL unlinked in carrier network.",
        "fix_hint": "Supply the active project44 shipment tracking identifier or carrier SCAC + Bill of Lading reference.",
        "sample_bad_xml": "<ShipmentTrackingIdentifier>UNLINKED</ShipmentTrackingIdentifier>",
        "sample_fixed_xml": "<ShipmentTrackingIdentifier>P44-SHP-2026-99120</ShipmentTrackingIdentifier>",
    },
    {
        "standard_slug": "project44-visibility", "code": "P44-ACCESSORIAL-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FreightInvoice/AccessorialCharges/FuelSurcharge", "bt_reference": "BT-108",
        "summary": "project44 rate audit exception: carrier fuel or accessorial surcharge rate exceeds shipper contracted rate table.",
        "fix_hint": "Recalculate FuelSurcharge using the active shipper contract index matching lane and dispatch date.",
        "sample_bad_xml": "<FuelSurcharge>350.00</FuelSurcharge><ContractMax>280.00</ContractMax>",
        "sample_fixed_xml": "<FuelSurcharge>280.00</FuelSurcharge><ContractMax>280.00</ContractMax>",
    },

    # ── FourKites: Carrier Network AP ──────────────────────────────────
    {
        "standard_slug": "fourkites-carrier", "code": "FOURKITES-PO-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./FreightBill/PurchaseOrderReference", "bt_reference": "BT-13",
        "summary": "FourKites automated AP matching rejection: purchase order tracking reference unlinked in carrier network.",
        "fix_hint": "Supply the buyer's approved purchase order number under FreightBill/PurchaseOrderReference.",
        "sample_bad_xml": "<PurchaseOrderReference/>",
        "sample_fixed_xml": "<PurchaseOrderReference>PO-FK-2026-8812</PurchaseOrderReference>",
    },
    # ── Descartes: Global Logistics Network ────────────────────────────
    {
        "standard_slug": "descartes-macro", "code": "DESCARTES-CUSTOMS-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./CustomsInvoice/EntrySummaryDeclarationNumber", "bt_reference": "BT-18",
        "summary": "Descartes customs clearance error: Entry Summary Declaration (ENS) reference number missing on customs invoice.",
        "fix_hint": "Supply the statutory 18-digit Movement Reference Number (MRN) or ENS clearance declaration identifier.",
        "sample_bad_xml": "<EntrySummaryDeclarationNumber>12345</EntrySummaryDeclarationNumber>",
        "sample_fixed_xml": "<EntrySummaryDeclarationNumber>26FR00000123456789</EntrySummaryDeclarationNumber>",
    },
    {
        "standard_slug": "descartes-macro", "code": "DESCARTES-TARIFF-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./CustomsInvoice/LineItem/HarmonizedTariffScheduleCode", "bt_reference": "BT-158",
        "summary": "Descartes tariff audit failure: Harmonized Tariff Schedule (HTS) 10-digit code unmapped in customs clearinghouse.",
        "fix_hint": "Provide a valid statutory 10-digit HTS commodity classification code matching the target country customs schedule.",
        "sample_bad_xml": "<HarmonizedTariffScheduleCode>UNKNOWN</HarmonizedTariffScheduleCode>",
        "sample_fixed_xml": "<HarmonizedTariffScheduleCode>8517.62.00.50</HarmonizedTariffScheduleCode>",
    },

    # ── Kuehne+Nagel: Logistics EDI ────────────────────────────────────
    {
        "standard_slug": "kuehne-nagel-edi", "code": "KN-WAYBILL-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FreightBilling/BillOfLadingNumber", "bt_reference": "BT-13",
        "summary": "Kuehne+Nagel freight billing rejection: Ocean Bill of Lading (FBL) or Sea Waybill reference invalid.",
        "fix_hint": "Supply the official 9-character or 12-character Kuehne+Nagel waybill number in BillOfLadingNumber.",
        "sample_bad_xml": "<BillOfLadingNumber>12345</BillOfLadingNumber>",
        "sample_fixed_xml": "<BillOfLadingNumber>KN-SEA-9918234</BillOfLadingNumber>",
    },
    {
        "standard_slug": "kuehne-nagel-edi", "code": "KN-CONTAINER-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FreightBilling/Equipment/ContainerNumber", "bt_reference": "BT-18",
        "summary": "Kuehne+Nagel equipment validation error: ISO 6346 intermodal shipping container number check digit mismatch.",
        "fix_hint": "Supply an official ISO 6346 compliant container number (4 letters + 6 digits + 1 check digit, e.g. MSCU1234567).",
        "sample_bad_xml": "<ContainerNumber>MSCU1234560</ContainerNumber>",
        "sample_fixed_xml": "<ContainerNumber>MSCU1234564</ContainerNumber>",
    },

    # ── Benin: DGI e-MECeF Facture Normalisée ──────────────────────────
    {
        "standard_slug": "dgi-benin", "code": "BJ-NIM-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FactureNormalisee/Machine/NIM", "bt_reference": "BT-31",
        "summary": "Numéro d'Identification de la Machine (NIM) non enregistré auprès de la Direction Générale des Impôts (DGI) du Bénin.",
        "fix_hint": "Renseignez le NIM officiel à 16 caractères attribué à la machine électronique de facturation par la DGI.",
        "sample_bad_xml": "<NIM>123456</NIM>",
        "sample_fixed_xml": "<NIM>BJ00012345678901</NIM>",
    },
    {
        "standard_slug": "dgi-benin", "code": "BJ-TVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FactureNormalisee/Totaux/MontantTVA", "bt_reference": "BT-110",
        "summary": "Taxe sur la Valeur Ajoutée (TVA) calcul du taux standard de 18.00% non conforme au montant hors taxe imposable.",
        "fix_hint": "Recalculer MontantTVA = round(MontantHT * 0.18, 2) selon le Code Général des Impôts de la République du Bénin.",
        "sample_bad_xml": "<MontantTVA>15.00</MontantTVA>",
        "sample_fixed_xml": "<MontantTVA>18.00</MontantTVA>",
    },

    # ── Togo: OTR e-Facturation ────────────────────────────────────────
    {
        "standard_slug": "ottr-togo", "code": "TG-NIF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FactureElectronique/Vendeur/NIF", "bt_reference": "BT-31",
        "summary": "Numéro d'Identification Fiscale (NIF) invalide selon le registre de l'Office Togolais des Recettes (OTR).",
        "fix_hint": "Fournissez le NIF officiel à 9 ou 10 chiffres attribué à l'entreprise par l'Office Togolais des Recettes.",
        "sample_bad_xml": "<NIF>12345</NIF>",
        "sample_fixed_xml": "<NIF>1001234567</NIF>",
    },
    {
        "standard_slug": "ottr-togo", "code": "TG-TVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FactureElectronique/Totaux/TotalTVA", "bt_reference": "BT-110",
        "summary": "Calcul de la Taxe sur la Valeur Ajoutée (TVA) au taux légal de 18.00% non conforme au montant imposable.",
        "fix_hint": "Recalculer TotalTVA = round(BaseImposable * 0.18, 2) conformément au Code Général des Impôts du Togo.",
        "sample_bad_xml": "<TotalTVA>15.00</TotalTVA>",
        "sample_fixed_xml": "<TotalTVA>18.00</TotalTVA>",
    },
    {
        "standard_slug": "fourkites-carrier", "code": "FOURKITES-DETENTION-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FreightBill/DetentionCharges/BillableHours", "bt_reference": "BT-108",
        "summary": "FourKites detention fee calculation variance: billed detention hours exceed GPS verified geofence dwell time.",
        "fix_hint": "Align BillableHours with the automated GPS facility dwell time recorded in the FourKites Carrier Network.",
        "sample_bad_xml": "<BillableHours>6.0</BillableHours><GPSVerifiedHours>3.5</GPSVerifiedHours>",
        "sample_fixed_xml": "<BillableHours>3.5</BillableHours><GPSVerifiedHours>3.5</GPSVerifiedHours>",
    },
    # ── Senegal: DGID Facture Normalisée ───────────────────────────────
    {
        "standard_slug": "dgid-senegal", "code": "SN-NINEA-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FactureNormalisee/Vendeur/NINEA", "bt_reference": "BT-31",
        "summary": "Numéro d'Identification Nationale des Entreprises et Associations (NINEA) format non valide au Sénégal.",
        "fix_hint": "Renseignez le numéro NINEA officiel à 9 ou 10 chiffres (7 chiffres + CODES) délivré par la DGID / ANSD.",
        "sample_bad_xml": "<NINEA>12345</NINEA>",
        "sample_fixed_xml": "<NINEA>0012345672G3</NINEA>",
    },
    {
        "standard_slug": "dgid-senegal", "code": "SN-TVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FactureNormalisee/Totaux/MontantTVA", "bt_reference": "BT-110",
        "summary": "Calcul de la Taxe sur la Valeur Ajoutée (TVA) au taux légal de 18.00% non conforme à la base d'imposition.",
        "fix_hint": "Recalculer MontantTVA = round(MontantHorsTaxe * 0.18, 2) selon le Code Général des Impôts du Sénégal.",
        "sample_bad_xml": "<MontantTVA>15.00</MontantTVA>",
        "sample_fixed_xml": "<MontantTVA>18.00</MontantTVA>",
    },

    # ── Mali: DGI Facturation Électronique ──────────────────────────────
    {
        "standard_slug": "dgi-mali", "code": "ML-NIF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FactureFiscale/Emetteur/NIF", "bt_reference": "BT-31",
        "summary": "Numéro d'Identification Fiscale (NIF) du contribuable non vérifié auprès de la Direction Générale des Impôts du Mali.",
        "fix_hint": "Fournissez le NIF officiel composé de 9 chiffres plus une lettre de contrôle (ex: 080123456A) délivré par la DGI.",
        "sample_bad_xml": "<NIF>12345</NIF>",
        "sample_fixed_xml": "<NIF>080123456M</NIF>",
    },
    {
        "standard_slug": "dgi-mali", "code": "ML-TVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FactureFiscale/Totaux/TVA", "bt_reference": "BT-110",
        "summary": "Taxe sur la Valeur Ajoutée (TVA) calcul standard de 18.00% non conforme au montant imposable.",
        "fix_hint": "Recalculer TVA = round(BaseTaxable * 0.18, 2) conformément aux dispositions fiscales de la République du Mali.",
        "sample_bad_xml": "<TVA>14.00</TVA>",
        "sample_fixed_xml": "<TVA>18.00</TVA>",
    },

    # ── High-Frequency Daily Rules: Peppol & Germany Deepening ─────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R048", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:InvoiceLine/cac:AllowanceCharge[cbc:ChargeIndicator='false']/cbc:BaseAmount", "bt_reference": "BT-137",
        "summary": "Line item allowance base amount (BT-137) must be greater than zero when an allowance base amount is specified.",
        "fix_hint": "Ensure BaseAmount in line-level cac:AllowanceCharge is a positive decimal number greater than 0.00.",
        "sample_bad_xml": "<cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator><cbc:BaseAmount currencyID=\"EUR\">0.00</cbc:BaseAmount></cac:AllowanceCharge>",
        "sample_fixed_xml": "<cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator><cbc:BaseAmount currencyID=\"EUR\">100.00</cbc:BaseAmount></cac:AllowanceCharge>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R049", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:InvoiceLine/cac:AllowanceCharge[cbc:ChargeIndicator='true']/cbc:BaseAmount", "bt_reference": "BT-142",
        "summary": "Line item charge base amount (BT-142) must be greater than zero when a charge base amount is specified.",
        "fix_hint": "Ensure BaseAmount in line-level charge cac:AllowanceCharge is a positive decimal number greater than 0.00.",
        "sample_bad_xml": "<cac:AllowanceCharge><cbc:ChargeIndicator>true</cbc:ChargeIndicator><cbc:BaseAmount currencyID=\"EUR\">0.00</cbc:BaseAmount></cac:AllowanceCharge>",
        "sample_fixed_xml": "<cac:AllowanceCharge><cbc:ChargeIndicator>true</cbc:ChargeIndicator><cbc:BaseAmount currencyID=\"EUR\">50.00</cbc:BaseAmount></cac:AllowanceCharge>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R050", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AllowanceCharge[cbc:ChargeIndicator='true']/cbc:BaseAmount", "bt_reference": "BT-103",
        "summary": "Document-level charge base amount (BT-103) must be greater than zero when a charge base amount is specified.",
        "fix_hint": "Provide a positive decimal number greater than zero under document-level cac:AllowanceCharge/cbc:BaseAmount.",
        "sample_bad_xml": "<cac:AllowanceCharge><cbc:ChargeIndicator>true</cbc:ChargeIndicator><cbc:BaseAmount currencyID=\"EUR\">0.00</cbc:BaseAmount></cac:AllowanceCharge>",
        "sample_fixed_xml": "<cac:AllowanceCharge><cbc:ChargeIndicator>true</cbc:ChargeIndicator><cbc:BaseAmount currencyID=\"EUR\">25.00</cbc:BaseAmount></cac:AllowanceCharge>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-24", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:InvoiceLine/cac:SubInvoiceLine/cac:SubInvoiceLine", "bt_reference": "BT-131",
        "summary": "German XRechnung rule BR-DE-24: Sub-invoice line hierarchy depth must not exceed 2 hierarchical nesting levels.",
        "fix_hint": "Flatten sub-invoice line structure so that nesting does not exceed parent line plus single sub-line level.",
        "sample_bad_xml": "<cac:SubInvoiceLine><cac:SubInvoiceLine><cac:SubInvoiceLine/></cac:SubInvoiceLine></cac:SubInvoiceLine>",
        "sample_fixed_xml": "<cac:SubInvoiceLine><cbc:ID>1</cbc:ID></cac:SubInvoiceLine>",
    },
    # ── High-Frequency Daily Rules: France, Italy, Poland, Mexico, India 
    {
        "standard_slug": "factur-x", "code": "FX-VAT-04", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax/ram:ExemptionReason", "bt_reference": "BT-120",
        "summary": "Mention légale d'exonération obligatoire pour les opérations autoliquidées ou exonérées (ex: 'Autoliquidation').",
        "fix_hint": "Renseignez la mention obligatoire 'Autoliquidation' ou l'article du CGI applicable dans ApplicableTradeTax/ExemptionReason.",
        "sample_bad_xml": "<ram:ApplicableTradeTax><ram:CategoryCode>AE</ram:CategoryCode></ram:ApplicableTradeTax>",
        "sample_fixed_xml": "<ram:ApplicableTradeTax><ram:CategoryCode>AE</ram:CategoryCode><ram:ExemptionReason>Autoliquidation par le preneur - Art. 283-1 du CGI</ram:ExemptionReason></ram:ApplicableTradeTax>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00455", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FatturaElettronicaBody/DatiGenerali/DatiGeneraliDocumento/DatiCassaPrevidenziale/TipoCassa", "bt_reference": "BT-118",
        "summary": "TipoCassa non ammesso o non compatibile con il tipo di prestazione previdenziale nel tracciato SDI.",
        "fix_hint": "Specificare un codice cassa valido (es: TC22 per INPS gestione separata, TC03 per cassa geometri) nel blocco DatiCassaPrevidenziale.",
        "sample_bad_xml": "<TipoCassa>TC00</TipoCassa>",
        "sample_fixed_xml": "<TipoCassa>TC22</TipoCassa>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-132", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Fa/FaKorygowana/NrFaKorygowanej", "bt_reference": "BT-25",
        "summary": "Brak unikalnego numeru identyfikacyjnego KSeF korygowanej faktury pierwotnej w sekcji FaKorygowana.",
        "fix_hint": "Podaj 35-znakowy numer identyfikacyjny KSeF faktury pierwotnej w polu NrFaKorygowanej.",
        "sample_bad_xml": "<FaKorygowana><PrzyczynaKorekty>Korekta stawki VAT</PrzyczynaKorekty></FaKorygowana>",
        "sample_fixed_xml": "<FaKorygowana><NrFaKorygowanej>5250000000-20261229-1234567890AB-12</NrFaKorygowanej><PrzyczynaKorekty>Korekta stawki VAT</PrzyczynaKorekty></FaKorygowana>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40158", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cfdi:Conceptos/cfdi:Concepto/cfdi:Impuestos/cfdi:Traslados/cfdi:Traslado/@TipoFactor", "bt_reference": "BT-118",
        "summary": "Para claves ClaveProdServ de servicios médicos u hospitalarios, el TipoFactor debe ser 'Exento' según la LIVA.",
        "fix_hint": "Establecer TipoFactor='Exento' para conceptos médicos conforme a la Ley del Impuesto al Valor Agregado del SAT.",
        "sample_bad_xml": "<cfdi:Traslado Impuesto=\"002\" TipoFactor=\"Tasa\" TasaOCuota=\"0.160000\"/>",
        "sample_fixed_xml": "<cfdi:Traslado Impuesto=\"002\" TipoFactor=\"Exento\"/>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2166", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./EwbDtls/Distance", "bt_reference": "BT-18",
        "summary": "E-way bill distance (Distance) in kilometers cannot exceed pin-to-pin statutory maximum allowance.",
        "fix_hint": "Provide actual transit distance verified with the GST E-Way Bill National PIN-to-PIN Distance Engine.",
        "sample_bad_xml": "<Distance>9999</Distance>",
        "sample_fixed_xml": "<Distance>1450</Distance>",
    },
    # ── High-Frequency Daily Rules: Saudi, Brazil, HIPAA ───────────────
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-QR-12", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:AdditionalDocumentReference[cbc:ID='QR']/cbc:EmbeddedDocumentBinaryObject", "bt_reference": "BT-1",
        "summary": "Cryptographic ECDSA digital signature encoded in TLV tag 5 failed verification against the taxpayer's public key.",
        "fix_hint": "Sign the canonical SHA-256 invoice hash using the exact private key matching the onboarded production CSID certificate.",
        "sample_bad_xml": "<cbc:EmbeddedDocumentBinaryObject>[QR with signature from mismatched private key]</cbc:EmbeddedDocumentBinaryObject>",
        "sample_fixed_xml": "<cbc:EmbeddedDocumentBinaryObject>[QR with validly verified ECDSA signature]</cbc:EmbeddedDocumentBinaryObject>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-238", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./NFe/infNFe/@versao", "bt_reference": "BT-24",
        "summary": "Rejeição SEFAZ 238: Cabeçalho com versão do arquivo XML não suportada pelo webservice autorizador da SEFAZ.",
        "fix_hint": "Atualizar o atributo versao para '4.00' no elemento raiz infNFe em conformidade com o Manual de Orientação do Contribuinte.",
        "sample_bad_xml": "<infNFe versao=\"3.10\">",
        "sample_fixed_xml": "<infNFe versao=\"4.00\">",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-16", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Loop2400/SV1/SV107", "bt_reference": "BT-158",
        "summary": "HIPAA 837 health claim rejection: Service line diagnosis code pointer missing or unlinked from Loop 2300 HI segment.",
        "fix_hint": "Supply valid diagnosis pointer (1, 2, 3, or 4) referencing the primary diagnosis listed in Loop 2300 HI.",
        "sample_bad_xml": "SV1*HC:99213*100.00*UN*1***~",
        "sample_fixed_xml": "SV1*HC:99213*100.00*UN*1***1~",
    },
]


def seed_batch31() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 31 global freight visibility & West African mandates...")
        for std in BATCH31_STANDARDS:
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
        print("Upserting Batch 31 error codes...")
        seeded_codes = 0
        for rule in BATCH31_RULES:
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
        print(f"-> {seeded_codes} Batch 31 error codes upserted.")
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

When transmitting an electronic document, freight tracking invoice, or statutory tax voucher under the **{std_name}** framework, tax authorities, clearance hubs, and logistics platforms validate payload syntax against statutory business rules.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice or document generator emits invalid XML/JSON structure, fails carrier rate card matching, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
    seed_batch31()


