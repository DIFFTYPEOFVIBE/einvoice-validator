#!/usr/bin/env python3
"""Batch 32: Universal B2B protocols (cXML, Basware, OpenText, SPS Commerce) + Francophone African mandates (BF, GN, NE, CM) + Core Deepening."""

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

BATCH32_STANDARDS = [
    {"slug": "cxml-standards", "display_name": "cXML Standard Protocol (cXML.org)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "basware-invoice", "display_name": "Basware e-Invoice Portal (P2P)", "country_code": "FI", "syntax_family": "BOTH"},
    {"slug": "opentext-edi", "display_name": "OpenText Business Network (Trading Grid)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "sps-commerce", "display_name": "SPS Commerce Retail EDI (810/850)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "dgi-burkina", "display_name": "Burkina Faso DGI Facture Normalisée", "country_code": "BF", "syntax_family": "BOTH"},
    {"slug": "dgi-guinea", "display_name": "Guinea DGI Facture Normalisée (e-Tax)", "country_code": "GN", "syntax_family": "BOTH"},
    {"slug": "dgid-niger", "display_name": "Niger DGI Facture Certifiée (e-SECeF)", "country_code": "NE", "syntax_family": "BOTH"},
    {"slug": "dgi-cameroon", "display_name": "Cameroon DGI Facturation Électronique", "country_code": "CM", "syntax_family": "BOTH"},
]

BATCH32_RULES = [
    # ── cXML: Standard Protocol (cXML.org / PunchOut) ──────────────────
    {
        "standard_slug": "cxml-standards", "code": "CXML-PUNCHOUT-01", "rule_version": "1.2.054", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cXML/Header/Sender/Credential/SharedSecret", "bt_reference": "BT-34",
        "summary": "cXML PunchOutOrderMessage shared secret authentication failure against buyer procurement network.",
        "fix_hint": "Supply the active pre-shared secret token agreed with the buyer's procurement system under Sender/Credential/SharedSecret.",
        "sample_bad_xml": "<SharedSecret>INVALID_SECRET</SharedSecret>",
        "sample_fixed_xml": "<SharedSecret>cXML_Sec_2026_99182</SharedSecret>",
    },
    {
        "standard_slug": "cxml-standards", "code": "CXML-SUPPLIER-PART-02", "rule_version": "1.2.054", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./ItemDetail/ItemID/SupplierPartAuxiliaryID", "bt_reference": "BT-155",
        "summary": "cXML item detail error: SupplierPartAuxiliaryID missing for configurable or lot-tracked catalog product.",
        "fix_hint": "Provide the auxiliary part identifier or configuration tracking string under ItemDetail/ItemID/SupplierPartAuxiliaryID.",
        "sample_bad_xml": "<ItemID><SupplierPartID>PART-001</SupplierPartID></ItemID>",
        "sample_fixed_xml": "<ItemID><SupplierPartID>PART-001</SupplierPartID><SupplierPartAuxiliaryID>CONFIG_BLUE_XL</SupplierPartAuxiliaryID></ItemID>",
    },

    # ── Basware: e-Invoice Portal (P2P) ────────────────────────────────
    {
        "standard_slug": "basware-invoice", "code": "BASWARE-VAT-RATE-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Invoice/TaxDetails/VATRate", "bt_reference": "BT-119",
        "summary": "Basware VAT rate determination error: Finnish standard VAT rate does not reflect statutory 25.50% rate.",
        "fix_hint": "Update the Finnish standard VAT rate to 25.50% in accordance with the Finnish Tax Administration (Verohallinto).",
        "sample_bad_xml": "<VATRate>24.00</VATRate>",
        "sample_fixed_xml": "<VATRate>25.50</VATRate>",
    },
    # ── OpenText: Business Network (Trading Grid) ──────────────────────
    {
        "standard_slug": "opentext-edi", "code": "OPENTEXT-ISA-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ISA/ISA06", "bt_reference": "BT-34",
        "summary": "OpenText Trading Grid interchange rejection: ISA sender or receiver EDI ID unmapped in Trading Grid routing directory.",
        "fix_hint": "Supply the registered 15-character ISA sender interchange identifier padded with trailing spaces (e.g. ZZ/RECEIVERID    ).",
        "sample_bad_xml": "ISA*00*          *00*          *01*SHORTID        ~",
        "sample_fixed_xml": "ISA*00*          *00*          *01*OPENTEXTSENDER ~",
    },
    {
        "standard_slug": "opentext-edi", "code": "OPENTEXT-GS-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./GS/GS06", "bt_reference": "BT-1",
        "summary": "OpenText Trading Grid functional group sequencing error: GS group control number sequence duplicate or out of sequence.",
        "fix_hint": "Increment the functional group control number sequentially in GS06 matching the corresponding GE02 trailer.",
        "sample_bad_xml": "GS*IN*SENDER*RECEIVER*20261229*1200*1001*X*004010~...GE*1*1001~",
        "sample_fixed_xml": "GS*IN*SENDER*RECEIVER*20261229*1200*1002*X*004010~...GE*1*1002~",
    },

    # ── SPS Commerce: Retail EDI (810/850) ─────────────────────────────
    {
        "standard_slug": "sps-commerce", "code": "SPS-RETAIL-UPC-01", "rule_version": "4010", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./IT1/IT106", "bt_reference": "BT-157",
        "summary": "SPS Commerce retail catalog rejection: 12-digit UPC or 14-digit GTIN product barcode unmapped in retail trading hub.",
        "fix_hint": "Provide a valid 12-digit UPC with UP qualifier or 14-digit GTIN with EN/UK qualifier in IT106/IT107.",
        "sample_bad_xml": "IT1*1*10*EA*25.00**UP*12345~",
        "sample_fixed_xml": "IT1*1*10*EA*25.00**UP*012345678905~",
    },
    {
        "standard_slug": "sps-commerce", "code": "SPS-ALLOWANCE-02", "rule_version": "4010", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./SAC/SAC04", "bt_reference": "BT-98",
        "summary": "SPS Commerce retail allowance/charge error: SAC04 agency allowance code mismatch for promotional merchandising discount.",
        "fix_hint": "Specify valid statutory SAC04 retail discount code (e.g. A260 for advertising allowance, F800 for promotional discount).",
        "sample_bad_xml": "SAC*A*DISC***1000*******01~",
        "sample_fixed_xml": "SAC*A*A260***1000*******01*CO-OP ADVERTISING~",
    },

    # ── Burkina Faso: DGI Facture Normalisée (e-Sintax) ────────────────
    {
        "standard_slug": "dgi-burkina", "code": "BF-IFU-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FactureNormalisee/Vendeur/IFU", "bt_reference": "BT-31",
        "summary": "Identifiant Fiscal Unique (IFU) à 8 ou 9 chiffres non conforme au registre de la Direction Générale des Impôts du Burkina Faso.",
        "fix_hint": "Fournissez l'IFU officiel attribué par la DGI (ex: 00012345A) conforme à la clé de contrôle alphanumérique.",
        "sample_bad_xml": "<IFU>12345</IFU>",
        "sample_fixed_xml": "<IFU>00012345X</IFU>",
    },
    {
        "standard_slug": "dgi-burkina", "code": "BF-TVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FactureNormalisee/Totaux/MontantTVA", "bt_reference": "BT-110",
        "summary": "Calcul de la Taxe sur la Valeur Ajoutée (TVA) au taux standard de 18.00% non conforme au montant imposable au Burkina Faso.",
        "fix_hint": "Recalculer MontantTVA = round(MontantHT * 0.18, 2) selon le Code Général des Impôts du Burkina Faso.",
        "sample_bad_xml": "<MontantTVA>15.00</MontantTVA>",
        "sample_fixed_xml": "<MontantTVA>18.00</MontantTVA>",
    },

    # ── Guinea: DGI Facture Normalisée (e-Tax) ─────────────────────────
    {
        "standard_slug": "dgi-guinea", "code": "GN-NIF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FactureFiscale/Fournisseur/NIF", "bt_reference": "BT-31",
        "summary": "Numéro d'Immatriculation Fiscale (NIF) à 10 chiffres invalide selon le portail e-Tax de la DGI de Guinée.",
        "fix_hint": "Fournissez le NIF officiel composé de 10 chiffres (ex: 1001234567) enregistré auprès de la DGI de la République de Guinée.",
        "sample_bad_xml": "<NIF>12345</NIF>",
        "sample_fixed_xml": "<NIF>1001234567</NIF>",
    },
    {
        "standard_slug": "dgi-guinea", "code": "GN-TVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FactureFiscale/Totaux/TotalTVA", "bt_reference": "BT-110",
        "summary": "Calcul de la Taxe sur la Valeur Ajoutée (TVA) au taux légal de 18.00% non conforme au montant hors taxe en Guinée.",
        "fix_hint": "Recalculer TotalTVA = round(BaseTaxable * 0.18, 2) conformément au Code Général des Impôts de la République de Guinée.",
        "sample_bad_xml": "<TotalTVA>14.00</TotalTVA>",
        "sample_fixed_xml": "<TotalTVA>18.00</TotalTVA>",
    },
    {
        "standard_slug": "basware-invoice", "code": "BASWARE-PO-MATCH-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./InvoiceLine/LineMatching/QuantityDifference", "bt_reference": "BT-129",
        "summary": "Basware 3-way matching failure: line item invoiced quantity exceeds purchase order and goods receipt tolerance.",
        "fix_hint": "Align invoiced quantity with approved goods receipt balance in the Basware Match automated cockpit.",
        "sample_bad_xml": "<QuantityDifference>12.0</QuantityDifference><Tolerance>0.0</Tolerance>",
        "sample_fixed_xml": "<QuantityDifference>0.0</QuantityDifference><Tolerance>0.0</Tolerance>",
    },
    # ── Niger: DGI Facture Certifiée (e-SECeF) ─────────────────────────
    {
        "standard_slug": "dgid-niger", "code": "NE-NIF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FactureCertifiee/Emetteur/NIF", "bt_reference": "BT-31",
        "summary": "Numéro d'Identification Fiscale (NIF) check failed in Niger e-SECeF clearinghouse registry.",
        "fix_hint": "Provide the registered NIF assigned by the Direction Générale des Impôts du Niger under FactureCertifiee/Emetteur/NIF.",
        "sample_bad_xml": "<NIF>12345</NIF>",
        "sample_fixed_xml": "<NIF>1001234567</NIF>",
    },
    {
        "standard_slug": "dgid-niger", "code": "NE-TVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FactureCertifiee/Totaux/MontantTVA", "bt_reference": "BT-110",
        "summary": "Taxe sur la Valeur Ajoutée (TVA) calcul au taux standard de 19.00% non conforme au montant imposable au Niger.",
        "fix_hint": "Recalculer MontantTVA = round(MontantHT * 0.19, 2) conformément au Code Général des Impôts du Niger.",
        "sample_bad_xml": "<MontantTVA>15.00</MontantTVA>",
        "sample_fixed_xml": "<MontantTVA>19.00</MontantTVA>",
    },

    # ── Cameroon: DGI Facturation Électronique ──────────────────────────
    {
        "standard_slug": "dgi-cameroon", "code": "CM-NIU-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FactureElectronique/Contribuable/NIU", "bt_reference": "BT-31",
        "summary": "Numéro d'Identifiant Unique (NIU) format à 14 caractères non conforme au répertoire DGI du Cameroun.",
        "fix_hint": "Fournissez le NIU officiel composé d'une lettre suivie de 12 chiffres et d'une lettre de contrôle (ex: M010123456789A).",
        "sample_bad_xml": "<NIU>12345678</NIU>",
        "sample_fixed_xml": "<NIU>M012012345678A</NIU>",
    },
    {
        "standard_slug": "dgi-cameroon", "code": "CM-TVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FactureElectronique/Totaux/TotalTVA", "bt_reference": "BT-110",
        "summary": "TVA camerounaise au taux légal global de 19.25% (17.50% principal + 10% CAC centimes additionnels) calcul non conforme.",
        "fix_hint": "Recalculer TotalTVA = round(BaseHorsTaxe * 0.1925, 2) selon le Code Général des Impôts de la République du Cameroun.",
        "sample_bad_xml": "<TotalTVA>17.50</TotalTVA>",
        "sample_fixed_xml": "<TotalTVA>19.25</TotalTVA>",
    },

    # ── High-Frequency Daily Rules: Peppol & Germany Deepening ─────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R054", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:InvoiceLine/cac:Item/cac:CommodityClassification/cbc:ItemClassificationCode/@listID", "bt_reference": "BT-158",
        "summary": "Item classification code list identifier (@listID) must be taken from the statutory UNCL 7143 code list.",
        "fix_hint": "Specify a valid scheme list identifier (e.g. STI for UNSPSC, CPV for Common Procurement Vocabulary) in @listID.",
        "sample_bad_xml": "<cbc:ItemClassificationCode listID=\"CUSTOM\">43230000</cbc:ItemClassificationCode>",
        "sample_fixed_xml": "<cbc:ItemClassificationCode listID=\"STI\">43230000</cbc:ItemClassificationCode>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R055", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cbc:ID", "bt_reference": "BT-151",
        "summary": "Invoice line item tax category code (BT-151) must match a valid tax category defined at document level.",
        "fix_hint": "Ensure the line item tax category ID (e.g. S, Z, E) corresponds to an existing TaxTotal/TaxSubtotal tax category.",
        "sample_bad_xml": "<cac:ClassifiedTaxCategory><cbc:ID>UNMAPPED_TAX</cbc:ID></cac:ClassifiedTaxCategory>",
        "sample_fixed_xml": "<cac:ClassifiedTaxCategory><cbc:ID>S</cbc:ID><cbc:Percent>20.00</cbc:Percent></cac:ClassifiedTaxCategory>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-25", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:PaymentTerms/cac:SettlementDiscount", "bt_reference": "BT-20",
        "summary": "German XRechnung rule BR-DE-25: Early payment cash discount description must declare exact discount terms and days.",
        "fix_hint": "Supply the statutory cash discount terms (e.g. 'Innerhalb von 14 Tagen 2% Skonto') in PaymentTerms/Note.",
        "sample_bad_xml": "<cac:PaymentTerms><cac:SettlementDiscount/></cac:PaymentTerms>",
        "sample_fixed_xml": "<cac:PaymentTerms><cbc:Note>Zahlbar innerhalb von 14 Tagen mit 2% Skonto oder 30 Tagen netto.</cbc:Note></cac:PaymentTerms>",
    },
    # ── High-Frequency Daily Rules: France, Italy, Poland, Mexico, India 
    {
        "standard_slug": "factur-x", "code": "FX-TOTAL-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:TaxTotalAmount", "bt_reference": "BT-110",
        "summary": "Montant total de la TVA (TaxTotalAmount) non conforme à la somme exacte des montants de TVA ventilés par taux.",
        "fix_hint": "Recalculez TaxTotalAmount = somme de tous les montants CalculatedAmount des blocs ApplicableTradeTax.",
        "sample_bad_xml": "<ram:TaxTotalAmount currencyID=\"EUR\">18.00</ram:TaxTotalAmount>",
        "sample_fixed_xml": "<ram:TaxTotalAmount currencyID=\"EUR\">20.00</ram:TaxTotalAmount>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00460", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./FatturaElettronicaBody/DatiPagamento/DettaglioPagamento/ModalitaPagamento", "bt_reference": "BT-81",
        "summary": "ModalitaPagamento non valida secondo la tabella ufficiale del tracciato SDI (ammessi codici da MP01 a MP23).",
        "fix_hint": "Specificare una modalità di pagamento valida (es: MP05 per bonifico bancario, MP08 per carta di pagamento, MP12 per RIBA).",
        "sample_bad_xml": "<ModalitaPagamento>MP00</ModalitaPagamento>",
        "sample_fixed_xml": "<ModalitaPagamento>MP05</ModalitaPagamento>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-134", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Platnosc/RachunekBankowy/RachunekVat", "bt_reference": "BT-84",
        "summary": "Brak wskazanego wydzielonego rachunku VAT dla transakcji objętej obligatoryjnym mechanizmem podzielonej płatności (MPP).",
        "fix_hint": "Podaj numer rachunku rozliczeniowego umożliwiającego realizację płatności w formule split payment (MPP).",
        "sample_bad_xml": "<Platnosc><RachunekBankowy/></Platnosc>",
        "sample_fixed_xml": "<Platnosc><RachunekBankowy><NrRB>PL12345678901234567890123456</NrRB><RachunekVat>1</RachunekVat></RachunekBankowy></Platnosc>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40159", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cfdi:Complemento/cce11:ComercioExterior/@FraccionArancelaria", "bt_reference": "BT-158",
        "summary": "En facturas de exportación definitiva con clave 02, la Fracción Arancelaria debe coincidir con la TIGIE del SAT.",
        "fix_hint": "Especificar la fracción arancelaria de 8 dígitos de la mercancía según la Tarifa de la Ley de los Impuestos Generales de Importación.",
        "sample_bad_xml": "<cce11:Mercancia FraccionArancelaria=\"1234\"/>",
        "sample_fixed_xml": "<cce11:Mercancia FraccionArancelaria=\"84713001\"/>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2167", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./EwbDtls/VehNo", "bt_reference": "BT-18",
        "summary": "Vehicle registration number (VehNo) format invalid for road transport consignment in e-Way bill payload.",
        "fix_hint": "Supply valid Indian vehicle registration number format (e.g. MH01AB1234) without spaces or special symbols in VehNo.",
        "sample_bad_xml": "<VehNo>MH-01-AB-1234</VehNo>",
        "sample_fixed_xml": "<VehNo>MH01AB1234</VehNo>",
    },
    # ── High-Frequency Daily Rules: Saudi, Brazil, HIPAA, Vertex ────────
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-QR-13", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:AdditionalDocumentReference[cbc:ID='QR']/cbc:EmbeddedDocumentBinaryObject", "bt_reference": "BT-1",
        "summary": "Cryptographic QR code invoice issue timestamp in Tag 3 cannot occur prior to the declared invoice IssueDate/IssueTime.",
        "fix_hint": "Ensure Tag 3 timestamp is strictly equal to the invoice XML header IssueDate and IssueTime.",
        "sample_bad_xml": "<cbc:EmbeddedDocumentBinaryObject>[QR Tag 3 timestamp earlier than IssueDate]</cbc:EmbeddedDocumentBinaryObject>",
        "sample_fixed_xml": "<cbc:EmbeddedDocumentBinaryObject>[QR Tag 3 timestamp exactly synchronized with IssueDate]</cbc:EmbeddedDocumentBinaryObject>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-240", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./infNFe/@Id", "bt_reference": "BT-1",
        "summary": "Rejeição SEFAZ 240: Chave de Acesso da NF-e com código da UF divergente da UF informada no cabeçalho.",
        "fix_hint": "Certificar que os 2 primeiros dígitos da chave de acesso correspondem ao código IBGE da UF emissora (cUF).",
        "sample_bad_xml": "<cUF>35</cUF><infNFe Id=\"NFe31261200000000000000550010000000011000000001\"/>",
        "sample_fixed_xml": "<cUF>35</cUF><infNFe Id=\"NFe35261200000000000000550010000000011000000001\"/>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-17", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Loop2310C/N4/N401", "bt_reference": "BT-52",
        "summary": "HIPAA 837 health claim rejection: Service facility location geographic location city and state code missing in Loop 2310C N4.",
        "fix_hint": "Supply city name in N401, 2-letter state postal abbreviation in N402, and 5-digit ZIP in N403.",
        "sample_bad_xml": "N4*~",
        "sample_fixed_xml": "N4*BOSTON*MA*02115~",
    },
    {
        "standard_slug": "vertex-tax", "code": "VERTEX-FLEX-05", "rule_version": "9.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VertexEnvelope/QuotationRequest/LineItem/FlexibleFields/FlexibleDateField", "bt_reference": "BT-2",
        "summary": "Vertex indirect tax calculation exception: flexible date parameter value falls outside valid corporate fiscal accounting bounds.",
        "fix_hint": "Supply a valid fiscal date in YYYY-MM-DD format within the current tax year configuration in Vertex Central.",
        "sample_bad_xml": "<FlexibleDateField fieldId=\"1\">1900-01-01</FlexibleDateField>",
        "sample_fixed_xml": "<FlexibleDateField fieldId=\"1\">2026-12-29</FlexibleDateField>",
    },
]


def seed_batch32() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 32 universal B2B protocols & Francophone African mandates...")
        for std in BATCH32_STANDARDS:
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
        print("Upserting Batch 32 error codes...")
        seeded_codes = 0
        for rule in BATCH32_RULES:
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
        print(f"-> {seeded_codes} Batch 32 error codes upserted.")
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
This error occurs when the invoice or document generator emits invalid XML/EDI structure, fails catalog part identification, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
    seed_batch32()


