#!/usr/bin/env python3
"""Batch 36: Defense, Aerospace & Government EDI (WAWF/DoD, Airbus, Boeing, NHS Peppol) + African/Oceanic Mandates (CF, GQ, FJ, PG) + Core Deepening."""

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

BATCH36_STANDARDS = [
    {"slug": "wawf-dod", "display_name": "US DoD Wide Area Workflow (WAWF/iRAPT)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "airbus-supply", "display_name": "Airbus AirSupply Procurement Hub", "country_code": "FR", "syntax_family": "BOTH"},
    {"slug": "boeing-portal", "display_name": "Boeing Supplier Network (Exostar EDI)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "peppol-uk-nhs", "display_name": "UK NHS Peppol e-Invoicing", "country_code": "GB", "syntax_family": "BOTH"},
    {"slug": "dgi-central-africa", "display_name": "Central African Republic DGI e-Tax", "country_code": "CF", "syntax_family": "BOTH"},
    {"slug": "dgi-equatorial-guinea", "display_name": "Equatorial Guinea DGI e-Factura", "country_code": "GQ", "syntax_family": "BOTH"},
    {"slug": "frcs-fiji", "display_name": "Fiji Revenue & Customs Service VMS", "country_code": "FJ", "syntax_family": "BOTH"},
    {"slug": "irc-papua", "display_name": "Papua New Guinea IRC e-Tax", "country_code": "PG", "syntax_family": "BOTH"},
]

BATCH36_RULES = [
    # ── US DoD: Wide Area Workflow (WAWF / iRAPT) ──────────────────────
    {
        "standard_slug": "wawf-dod", "code": "WAWF-CAGE-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./WAWFInvoice/ContractorDetails/CAGECode", "bt_reference": "BT-31",
        "summary": "DoD WAWF defense contractor Commercial and Government Entity (CAGE) 5-character code invalid or unmapped in SAM.gov.",
        "fix_hint": "Supply the active 5-character alphanumeric CAGE code registered with the Defense Logistics Agency (DLA).",
        "sample_bad_xml": "<CAGECode>1234</CAGECode>",
        "sample_fixed_xml": "<CAGECode>1A2B3</CAGECode>",
    },
    {
        "standard_slug": "wawf-dod", "code": "WAWF-CLIN-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./WAWFInvoice/LineItem/ContractLineItemNumber", "bt_reference": "BT-126",
        "summary": "DoD WAWF contract line item number (CLIN) format invalid or exceeding authorized line funding allocation.",
        "fix_hint": "Format CLIN as 4 alphanumeric characters (e.g. 0001 or AA01) conforming to DFARS 204.7103.",
        "sample_bad_xml": "<ContractLineItemNumber>LINE-1</ContractLineItemNumber>",
        "sample_fixed_xml": "<ContractLineItemNumber>0001</ContractLineItemNumber>",
    },

    # ── Airbus: AirSupply Procurement Hub ──────────────────────────────
    {
        "standard_slug": "airbus-supply", "code": "AIRBUS-AERO-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./BoostAeroEnvelope/MaterialSpecification/StandardCode", "bt_reference": "BT-158",
        "summary": "Airbus AirSupply BoostAero XML schema validation error: Aerospace material specification code unverified.",
        "fix_hint": "Provide a compliant EN/AS9100 aerospace material code matching Airbus engineering drawings.",
        "sample_bad_xml": "<StandardCode>COMMERCIAL_ALUM</StandardCode>",
        "sample_fixed_xml": "<StandardCode>AS9100_AL7075_T6</StandardCode>",
    },
    # ── Boeing: Supplier Network (Exostar EDI) ──────────────────────────
    {
        "standard_slug": "boeing-portal", "code": "BOEING-EXOSTAR-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./ExostarSecurityHeader/PartnerIdentityToken", "bt_reference": "BT-34",
        "summary": "Boeing Exostar secure trading network handshake failure: SAML partner identity token untrusted or expired.",
        "fix_hint": "Renew the Exostar aerospace federated identity certificate in the Boeing Enterprise Portal.",
        "sample_bad_xml": "{\"status\": \"EXOSTAR_AUTH_FAILED\", \"error\": \"TOKEN_EXPIRED\"}",
        "sample_fixed_xml": "{\"status\": \"AUTHENTICATED\", \"partner_valid\": true}",
    },
    {
        "standard_slug": "boeing-portal", "code": "BOEING-PART-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./BoeingInvoice/PartDetails/EngineeringRevision", "bt_reference": "BT-158",
        "summary": "Boeing engineered part revision level mismatch against active engineering master production release.",
        "fix_hint": "Specify the current engineering revision level (e.g. REV-D) matching the active Boeing design release.",
        "sample_bad_xml": "<EngineeringRevision>REV-B</EngineeringRevision>",
        "sample_fixed_xml": "<EngineeringRevision>REV-D</EngineeringRevision>",
    },

    # ── UK NHS: Peppol e-Invoicing ─────────────────────────────────────
    {
        "standard_slug": "peppol-uk-nhs", "code": "NHS-ODS-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Invoice/BuyerParty/OrganisationDataServiceCode", "bt_reference": "BT-46",
        "summary": "UK National Health Service (NHS) Trust Organisation Data Service (ODS) code invalid or unlisted in NHS digital register.",
        "fix_hint": "Supply the official 3-character to 5-character NHS ODS trust code (e.g. RR8 for Leeds Teaching Hospitals).",
        "sample_bad_xml": "<OrganisationDataServiceCode>99999</OrganisationDataServiceCode>",
        "sample_fixed_xml": "<OrganisationDataServiceCode>RR8</OrganisationDataServiceCode>",
    },
    {
        "standard_slug": "peppol-uk-nhs", "code": "NHS-GLN-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Invoice/Delivery/DeliveryLocation/GlobalLocationNumber", "bt_reference": "BT-60",
        "summary": "NHS hospital delivery point GLN (Global Location Number) unmapped in the UK PEPPOL directory.",
        "fix_hint": "Provide the verified 13-digit GS1 GLN corresponding to the receiving hospital department or trust warehouse.",
        "sample_bad_xml": "<GlobalLocationNumber>12345</GlobalLocationNumber>",
        "sample_fixed_xml": "<GlobalLocationNumber>5012345000012</GlobalLocationNumber>",
    },

    # ── Central African Republic: DGI e-Tax ────────────────────────────
    {
        "standard_slug": "dgi-central-africa", "code": "CF-NIF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FactureNormalisee/Vendeur/NIF", "bt_reference": "BT-31",
        "summary": "Numéro d'Identification Fiscale (NIF) non conforme au registre de la DGI de la République Centrafricaine.",
        "fix_hint": "Fournissez le NIF officiel attribué par la Direction Générale des Impôts de Centrafrique.",
        "sample_bad_xml": "<NIF>1234</NIF>",
        "sample_fixed_xml": "<NIF>10012345</NIF>",
    },
    {
        "standard_slug": "dgi-central-africa", "code": "CF-TVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FactureNormalisee/Totaux/MontantTVA", "bt_reference": "BT-110",
        "summary": "Calcul de la Taxe sur la Valeur Ajoutée (TVA) au taux légal de 19.00% non conforme au montant imposable en Centrafrique.",
        "fix_hint": "Recalculer MontantTVA = round(BaseHorsTaxe * 0.19, 2) selon le Code Général des Impôts de Centrafrique.",
        "sample_bad_xml": "<MontantTVA>15.00</MontantTVA>",
        "sample_fixed_xml": "<MontantTVA>19.00</MontantTVA>",
    },

    # ── Equatorial Guinea: DGI e-Factura ───────────────────────────────
    {
        "standard_slug": "dgi-equatorial-guinea", "code": "GQ-NIF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FacturaFiscal/Emisor/NIF", "bt_reference": "BT-31",
        "summary": "Número de Identificación Fiscal (NIF) no coincide con el registro oficial de la DGI de Guinea Ecuatorial.",
        "fix_hint": "Proporcione el NIF oficial emitido por la Dirección General de Impuestos de Guinea Ecuatorial.",
        "sample_bad_xml": "<NIF>12345</NIF>",
        "sample_fixed_xml": "<NIF>0012345678</NIF>",
    },
    {
        "standard_slug": "dgi-equatorial-guinea", "code": "GQ-IVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FacturaFiscal/Totales/TotalIVA", "bt_reference": "BT-110",
        "summary": "Cálculo del Impuesto sobre el Valor Añadido (IVA) al tipo legal del 15.00% no coincide con la base imponible en Guinea Ecuatorial.",
        "fix_hint": "Recalcular TotalIVA = round(BaseImponible * 0.15, 2) según la ley tributaria de Guinea Ecuatorial.",
        "sample_bad_xml": "<TotalIVA>12.00</TotalIVA>",
        "sample_fixed_xml": "<TotalIVA>15.00</TotalIVA>",
    },
    {
        "standard_slug": "airbus-supply", "code": "AIRBUS-PO-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./BoostAeroEnvelope/InvoiceLine/ScheduleLineQuantity", "bt_reference": "BT-129",
        "summary": "Airbus purchase order schedule line balance mismatch between delivery call-off and invoice amount.",
        "fix_hint": "Align ScheduleLineQuantity with the approved delivery receipt in the Airbus AirSupply portal.",
        "sample_bad_xml": "<ScheduleLineQuantity>150</ScheduleLineQuantity><ReceiptQuantity>100</ReceiptQuantity>",
        "sample_fixed_xml": "<ScheduleLineQuantity>100</ScheduleLineQuantity><ReceiptQuantity>100</ReceiptQuantity>",
    },
    # ── Fiji: FRCS Electronic Fiscal Device (VMS) ──────────────────────
    {
        "standard_slug": "frcs-fiji", "code": "FJ-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FiscalInvoice/Seller/TIN", "bt_reference": "BT-31",
        "summary": "Fiji 9-digit Taxpayer Identification Number (TIN) validation error with Fiji Revenue and Customs Service.",
        "fix_hint": "Supply the verified 9-digit TIN assigned by the Fiji Revenue and Customs Service (FRCS).",
        "sample_bad_xml": "<TIN>12345</TIN>",
        "sample_fixed_xml": "<TIN>100123456</TIN>",
    },
    {
        "standard_slug": "frcs-fiji", "code": "FJ-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FiscalInvoice/Totals/VATAmount", "bt_reference": "BT-110",
        "summary": "Statutory 15.00% standard Fiji Value Added Tax (VAT) computation mismatch against taxable net total.",
        "fix_hint": "Recalculate VATAmount = round(TaxableNetTotal * 0.15, 2) in accordance with the Fiji Value Added Tax Act.",
        "sample_bad_xml": "<VATAmount>12.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>15.00</VATAmount>",
    },

    # ── Papua New Guinea: IRC e-Tax ────────────────────────────────────
    {
        "standard_slug": "irc-papua", "code": "PG-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/Supplier/TIN", "bt_reference": "BT-31",
        "summary": "Papua New Guinea 8-digit Taxpayer Identification Number (TIN) validation error with IRC register.",
        "fix_hint": "Supply the official 8-digit TIN issued by the Internal Revenue Commission (IRC) of Papua New Guinea.",
        "sample_bad_xml": "<TIN>1234</TIN>",
        "sample_fixed_xml": "<TIN>10012345</TIN>",
    },
    {
        "standard_slug": "irc-papua", "code": "PG-GST-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Totals/GSTAmount", "bt_reference": "BT-110",
        "summary": "Statutory 10.00% standard Papua New Guinea Goods and Services Tax (GST) computation mismatch against taxable supplies.",
        "fix_hint": "Recalculate GSTAmount = round(TaxableSupplyAmount * 0.10, 2) according to the PNG Goods and Services Tax Act.",
        "sample_bad_xml": "<GSTAmount>8.00</GSTAmount>",
        "sample_fixed_xml": "<GSTAmount>10.00</GSTAmount>",
    },

    # ── High-Frequency Daily Rules: Peppol Deepening ───────────────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R062", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:InvoiceLine/cac:Price/cbc:BaseQuantity", "bt_reference": "BT-149",
        "summary": "Price base quantity (BT-149) must be strictly greater than zero when specified on invoice line price.",
        "fix_hint": "Set BaseQuantity to a positive decimal number greater than 0 (e.g. 1).",
        "sample_bad_xml": "<cac:Price><cbc:PriceAmount currencyID=\"EUR\">50.00</cbc:PriceAmount><cbc:BaseQuantity>0</cbc:BaseQuantity></cac:Price>",
        "sample_fixed_xml": "<cac:Price><cbc:PriceAmount currencyID=\"EUR\">50.00</cbc:PriceAmount><cbc:BaseQuantity>1</cbc:BaseQuantity></cac:Price>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R063", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:AllowanceCharge/cbc:MultiplierFactorNumeric", "bt_reference": "BT-94",
        "summary": "Allowance or charge percentage (BT-94/BT-101) must be specified when an allowance or charge base amount is declared.",
        "fix_hint": "Provide the percentage in MultiplierFactorNumeric = round((Amount / BaseAmount) * 100, 2).",
        "sample_bad_xml": "<cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator><cbc:Amount currencyID=\"EUR\">10.00</cbc:Amount><cbc:BaseAmount currencyID=\"EUR\">100.00</cbc:BaseAmount></cac:AllowanceCharge>",
        "sample_fixed_xml": "<cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator><cbc:MultiplierFactorNumeric>10</cbc:MultiplierFactorNumeric><cbc:Amount currencyID=\"EUR\">10.00</cbc:Amount><cbc:BaseAmount currencyID=\"EUR\">100.00</cbc:BaseAmount></cac:AllowanceCharge>",
    },
    # ── High-Frequency Daily Rules: Germany, France, Italy, Poland, Mexico
    {
        "standard_slug": "xrechnung", "code": "BR-DE-29", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cbc:EndpointID/@schemeID", "bt_reference": "BT-49",
        "summary": "German XRechnung rule BR-DE-29: Buyer electronic address scheme must be declared using an active Peppol EAS code.",
        "fix_hint": "Specify a valid schemeID (e.g. 0204 for Leitweg-ID, or EM for email address) on EndpointID.",
        "sample_bad_xml": "<cbc:EndpointID>04011000-12345-12</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"0204\">04011000-12345-12</cbc:EndpointID>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-TOTAL-07", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:TaxTotalAmount", "bt_reference": "BT-110",
        "summary": "Montant total de TVA (TaxTotalAmount) non conforme à la somme des montants calculés par taux dans ApplicableTradeTax.",
        "fix_hint": "Recalculez TaxTotalAmount = somme de tous les éléments CalculatedAmount des blocs de taxe.",
        "sample_bad_xml": "<ram:TaxTotalAmount currencyID=\"EUR\">190.00</ram:TaxTotalAmount>",
        "sample_fixed_xml": "<ram:TaxTotalAmount currencyID=\"EUR\">200.00</ram:TaxTotalAmount>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00464", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FatturaElettronicaHeader/CedentePrestatore/DatiAnagrafici/CodiceFiscale", "bt_reference": "BT-32",
        "summary": "CodiceFiscale del cedente/prestatore non formalmente valido (deve essere composto da 11 cifre o 16 caratteri alfanumerici).",
        "fix_hint": "Verificare che il CodiceFiscale del fornitore sia conforme allo standard dell'Agenzia delle Entrate.",
        "sample_bad_xml": "<CodiceFiscale>123456</CodiceFiscale>",
        "sample_fixed_xml": "<CodiceFiscale>12345678901</CodiceFiscale>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-139", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Fa/P_2", "bt_reference": "BT-1",
        "summary": "NumerFaktury P_2 zawiera niedozwolone znaki specjalne, spacje wiodące lub końcowe odrzucone przez bramkę KSeF.",
        "fix_hint": "Usuń spacje wiodące i niedozwolone znaki kontrolne z numeru faktury P_2 (np. 'FA/2026/001').",
        "sample_bad_xml": "<P_2> FA/2026/001 </P_2>",
        "sample_fixed_xml": "<P_2>FA/2026/001</P_2>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40163", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cfdi:Receptor/@RegimenFiscalReceptor", "bt_reference": "BT-49",
        "summary": "El RégimenFiscalReceptor indicado no es compatible con el uso de comprobante UsoCFDI según el catálogo del SAT.",
        "fix_hint": "Alinear RégimenFiscalReceptor con UsoCFDI según la matriz de compatibilidad de los catálogos CFDI 4.0 del SAT.",
        "sample_bad_xml": "<cfdi:Receptor RegimenFiscalReceptor=\"605\" UsoCFDI=\"G01\"/>",
        "sample_fixed_xml": "<cfdi:Receptor RegimenFiscalReceptor=\"601\" UsoCFDI=\"G01\"/>",
    },
    # ── High-Frequency Daily Rules: India, Saudi, Brazil, HIPAA, Vertex 
    {
        "standard_slug": "gst-india", "code": "IRP-2171", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./DocDtls/RevChrg", "bt_reference": "BT-24",
        "summary": "Reverse charge indicator (RevChrg) can only be set to 'Y' when supply category or HSN code allows reverse charge mechanism.",
        "fix_hint": "Set RevChrg to 'N' for standard outward supplies or supply appropriate notify category for RCM.",
        "sample_bad_xml": "<RevChrg>Y</RevChrg>",
        "sample_fixed_xml": "<RevChrg>N</RevChrg>",
    },
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-INV-17", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ext:UBLExtensions//ds:Signature/ds:SignedInfo/ds:SignatureMethod/@Algorithm", "bt_reference": "BT-34",
        "summary": "Cryptographic signature algorithm in SignedInfo must strictly specify 'http://www.w3.org/2001/04/xmldsig-more#ecdsa-sha256'.",
        "fix_hint": "Update the SignatureMethod Algorithm URI to the required ECDSA SHA-256 standard.",
        "sample_bad_xml": "<ds:SignatureMethod Algorithm=\"http://www.w3.org/2000/09/xmldsig#rsa-sha1\"/>",
        "sample_fixed_xml": "<ds:SignatureMethod Algorithm=\"http://www.w3.org/2001/04/xmldsig-more#ecdsa-sha256\"/>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-245", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./emit/CNPJ", "bt_reference": "BT-31",
        "summary": "Rejeição SEFAZ 245: CNPJ do emitente não cadastrado como emissor de NF-e na Secretaria de Fazenda do estado.",
        "fix_hint": "Verificar se a Inscrição Estadual (IE) e o CNPJ do emitente estão ativos e homologados no Cadastro Centralizado de Contribuintes (CCC).",
        "sample_bad_xml": "<CNPJ>00000000000191</CNPJ>",
        "sample_fixed_xml": "<CNPJ>12345678000195</CNPJ>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-21", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Loop2310A/NM1[NM101='DN']/NM109", "bt_reference": "BT-10",
        "summary": "HIPAA 837 claim rejection: Referring physician National Provider Identifier (NPI) missing in Loop 2310A when required by insurance.",
        "fix_hint": "Supply the 10-digit NPI of the referring physician in Loop 2310A NM109 when referral is required.",
        "sample_bad_xml": "NM1*DN*1*DOE*JOHN****XX*~",
        "sample_fixed_xml": "NM1*DN*1*DOE*JOHN****XX*1982736450~",
    },
    {
        "standard_slug": "vertex-tax", "code": "VERTEX-RATE-09", "rule_version": "9.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./VertexEnvelope/QuotationRequest/LineItem/TaxRateOverride", "bt_reference": "BT-152",
        "summary": "Vertex indirect tax engine rejection: Manual tax rate override rejected on statutory locked jurisdiction.",
        "fix_hint": "Remove TaxRateOverride to allow automated calculation from Vertex monthly geo-tax update tables.",
        "sample_bad_xml": "<TaxRateOverride rate=\"0.05\" reason=\"manual_adjustment\"/>",
        "sample_fixed_xml": "<!-- TaxRateOverride removed to use automated statutory tables -->",
    },
]


def seed_batch36() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 36 defense, aerospace & African/Oceanic standards...")
        for std in BATCH36_STANDARDS:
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
        print("Upserting Batch 36 error codes...")
        seeded_codes = 0
        for rule in BATCH36_RULES:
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
        print(f"-> {seeded_codes} Batch 36 error codes upserted.")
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

When transmitting an electronic document, aerospace delivery notice, defense billing voucher, or statutory tax invoice under the **{std_name}** framework, tax agencies, defense clearinghouses, and enterprise ERP networks validate transaction syntax against business rules.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice or document generator emits invalid XML/EDI structure, fails statutory tax agency rules, exceeds contract/CLIN funding ceilings, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
    seed_batch36()


