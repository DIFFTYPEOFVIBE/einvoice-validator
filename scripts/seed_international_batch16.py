#!/usr/bin/env python3
"""Batch 16: Crossing 500 URLs — Enterprise tax engines (ONESOURCE, Fonoa, Tungsten, Pagero, HIPAA, Freight) + AL, ME + Core Deepening."""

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

BATCH16_STANDARDS = [
    {"slug": "onesource-tax", "display_name": "Thomson Reuters ONESOURCE Indirect Tax", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "fonoa-api", "display_name": "Fonoa Digital Tax Automation", "country_code": "GB", "syntax_family": "BOTH"},
    {"slug": "tungsten-edi", "display_name": "Tungsten Network AP Portal", "country_code": "GB", "syntax_family": "BOTH"},
    {"slug": "hipaa-edi", "display_name": "ANSI ASC X12 837 (Health Care Claims)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "freight-edi", "display_name": "Global Freight & Customs EDI (310/304)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "pagero-network", "display_name": "Pagero Open Network (E-Invoicing Hub)", "country_code": "SE", "syntax_family": "UBL"},
    {"slug": "fiskalizimi-al", "display_name": "Albania DPT Fiskalizimi (e-Fatura)", "country_code": "AL", "syntax_family": "BOTH"},
    {"slug": "fiskal-me", "display_name": "Montenegro Fiskalizacija (SEF)", "country_code": "ME", "syntax_family": "BOTH"},
]

BATCH16_RULES = [
    # ── Thomson Reuters: ONESOURCE Indirect Tax ────────────────────────
    {
        "standard_slug": "onesource-tax", "code": "ONESOURCE-DET-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./TaxDocument/CompanyRole", "bt_reference": "BT-31",
        "summary": "ONESOURCE tax determination error: company role (BUYER/SELLER) or establishment code unmapped in tax engine.",
        "fix_hint": "Maintain the establishment mapping under ONESOURCE System Administration > Companies and assign valid CompanyRole.",
        "sample_bad_xml": "<TaxDocument><CompanyRole>UNKNOWN</CompanyRole></TaxDocument>",
        "sample_fixed_xml": "<TaxDocument><CompanyRole>SELLER</CompanyRole><EstablishmentCode>HQ_US_01</EstablishmentCode></TaxDocument>",
    },
    {
        "standard_slug": "onesource-tax", "code": "ONESOURCE-LINE-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxDocument/LineItems/LineItem/CommodityCode", "bt_reference": "BT-158",
        "summary": "ONESOURCE line item determination failure: commodity classification code missing in global taxability matrix.",
        "fix_hint": "Supply the statutory commodity classification code (e.g. UNSPSC or HSN) mapped in the ONESOURCE Tax Determination Matrix.",
        "sample_bad_xml": "<LineItem><CommodityCode/></LineItem>",
        "sample_fixed_xml": "<LineItem><CommodityCode>43230000</CommodityCode></LineItem>",
    },

    # ── Fonoa: Digital Tax Automation API ──────────────────────────────
    {
        "standard_slug": "fonoa-api", "code": "FONOA-VIES-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./buyer/tax_id", "bt_reference": "BT-48",
        "summary": "Fonoa real-time tax validation timeout: European VIES database unresponsive and fallback domestic rate unconfigured.",
        "fix_hint": "Verify the buyer tax ID format manually or enable Fonoa asynchronous cached verification for cross-border EU supplies.",
        "sample_bad_xml": "{\"status\": \"error\", \"error_code\": \"vies_unavailable\"}",
        "sample_fixed_xml": "{\"status\": \"valid\", \"country\": \"DE\", \"tax_id\": \"DE123456789\", \"format_valid\": true}",
    },
    # ── Tungsten Network: Global AP Portal ─────────────────────────────
    {
        "standard_slug": "tungsten-edi", "code": "TUNGSTEN-INV-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Invoice/SupplierNetworkID", "bt_reference": "BT-34",
        "summary": "Tungsten Network invoice dispatch rejection: supplier network credential (AAA ID) is invalid or unmapped to buyer account.",
        "fix_hint": "Specify the registered Tungsten Supplier Network AAA identifier under SupplierNetworkID to enable automated AP routing.",
        "sample_bad_xml": "<SupplierNetworkID>UNMAPPED_SUPPLIER</SupplierNetworkID>",
        "sample_fixed_xml": "<SupplierNetworkID>AAA123456789</SupplierNetworkID>",
    },
    {
        "standard_slug": "tungsten-edi", "code": "TUNGSTEN-PO-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Invoice/InvoiceLine/PurchaseOrderLineNumber", "bt_reference": "BT-132",
        "summary": "Tungsten Network matching error: invoice line price or quantity exceeds purchase order tolerance thresholds.",
        "fix_hint": "Align line item unit price and quantity with the buyer's approved purchase order line in the Tungsten Portal.",
        "sample_bad_xml": "<LineAmount>150.00</LineAmount><POLineTolerance>100.00</POLineTolerance>",
        "sample_fixed_xml": "<LineAmount>100.00</LineAmount><POLineTolerance>100.00</POLineTolerance>",
    },

    # ── HIPAA: ANSI ASC X12 837 (Health Care Claims) ───────────────────
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-01", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Loop2010AA/NM1/NM109", "bt_reference": "BT-31",
        "summary": "HIPAA 837 claim rejection: 10-digit National Provider Identifier (NPI) missing or failed Luhn check in Loop 2010AA.",
        "fix_hint": "Supply the statutory 10-digit NPI assigned by NPPES to the billing health care provider in NM109.",
        "sample_bad_xml": "NM1*85*2*HOSPITAL*****XX*12345678~",
        "sample_fixed_xml": "NM1*85*2*HOSPITAL*****XX*1234567893~",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-05", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Loop2300/CLM/CLM02", "bt_reference": "BT-115",
        "summary": "HIPAA 837 claim amount balancing error: CLM02 total claim charge amount does not equal sum of SV1/SV2 line charges.",
        "fix_hint": "Recalculate CLM02 = sum of all service line charge amounts (SV102 professional or SV203 institutional).",
        "sample_bad_xml": "CLM*CLAIM-001*500.00***11:B:1*Y*A*Y*Y~",
        "sample_fixed_xml": "CLM*CLAIM-001*450.00***11:B:1*Y*A*Y*Y~",
    },

    # ── Global Freight & Customs: EDI 310 / 304 ─────────────────────────
    {
        "standard_slug": "freight-edi", "code": "FREIGHT-B4-01", "rule_version": "4010", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./B4/B404", "bt_reference": "BT-1",
        "summary": "Freight invoice rejection: Bill of Lading (B/L) reference number missing or malformed in B4 segment element 04.",
        "fix_hint": "Supply the carrier Bill of Lading identifier in B404 (e.g. B4***20261229*BL-98765432~).",
        "sample_bad_xml": "B4***20261229*~",
        "sample_fixed_xml": "B4***20261229*BL-98765432~",
    },
    {
        "standard_slug": "freight-edi", "code": "FREIGHT-CUSTOMS-02", "rule_version": "4010", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./R4/R402", "bt_reference": "BT-158",
        "summary": "Customs clearance EDI error: Automated Commercial Environment (ACE) entry number or port of unlading code unlinked.",
        "fix_hint": "Include the 11-digit CBP Customs Entry Number and 4-digit port of unlading code in the freight EDI header.",
        "sample_bad_xml": "R4*D*UN*UNKNOWN~",
        "sample_fixed_xml": "R4*D*UN*USNYC*NEW YORK*US~",
    },

    # ── Pagero: Open Network (E-Invoicing Hub) ──────────────────────────
    {
        "standard_slug": "pagero-network", "code": "PAGERO-UBL-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cbc:CustomizationID", "bt_reference": "BT-24",
        "summary": "Pagero Open Network validation error: invoice payload does not assert a valid Peppol BIS 3.0 specification identifier.",
        "fix_hint": "Set CustomizationID to 'urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0' in the invoice header.",
        "sample_bad_xml": "<cbc:CustomizationID>urn:pagero.com:invoice</cbc:CustomizationID>",
        "sample_fixed_xml": "<cbc:CustomizationID>urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0</cbc:CustomizationID>",
    },
    {
        "standard_slug": "pagero-network", "code": "PAGERO-ROUTE-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cbc:EndpointID", "bt_reference": "BT-49",
        "summary": "Pagero routing failure: recipient company routing ID unresolvable in Pagero Directory and Peppol SMP.",
        "fix_hint": "Confirm recipient's electronic address and Peppol scheme ID in Pagero Network Directory before dispatching.",
        "sample_bad_xml": "<cbc:EndpointID>INVALID_COMPANY</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"0007\">5560123456</cbc:EndpointID>",
    },
    {
        "standard_slug": "fonoa-api", "code": "FONOA-FORMAT-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./buyer/tax_id/value", "bt_reference": "BT-48",
        "summary": "Fonoa tax ID validation rejection: buyer tax number failed statutory national regex check digit verification.",
        "fix_hint": "Provide a clean tax identifier matching the statutory national regex format without spaces, periods, or special characters.",
        "sample_bad_xml": "{\"tax_id\": {\"country\": \"FR\", \"value\": \"12345\"}}",
        "sample_fixed_xml": "{\"tax_id\": {\"country\": \"FR\", \"value\": \"FR12345678901\"}}",
    },
    # ── Albania: DPT Fiskalizimi (e-Fatura) ────────────────────────────
    {
        "standard_slug": "fiskalizimi-al", "code": "AL-FISK-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Header/NSLF", "bt_reference": "BT-1",
        "summary": "Numri Serial i Faturës (NSLF / NIVF) SHA-256 hash calculation does not match canonical fiscal invoice string.",
        "fix_hint": "Recalculate the NSLF verification code by computing the SHA-256 hash signed with the Albanian software certificate.",
        "sample_bad_xml": "<NSLF>invalid_nslf_code</NSLF>",
        "sample_fixed_xml": "<NSLF>a1b2c3d4e5f67890123456789abcdef0123456789abcdef0123456789abcdef0</NSLF>",
    },
    {
        "standard_slug": "fiskalizimi-al", "code": "AL-FISK-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Summary/TotalTVSH", "bt_reference": "BT-110",
        "summary": "Albanian Tatimi mbi Vlerën e Shtuar (TVSH) rate calculation does not match standard 20.00% rate.",
        "fix_hint": "Recalculate TotalTVSH = round(TotalPaTVSH * 0.20, 2) according to the Albanian Fiscalization Law.",
        "sample_bad_xml": "<TotalTVSH>18.00</TotalTVSH>",
        "sample_fixed_xml": "<TotalTVSH>20.00</TotalTVSH>",
    },

    # ── Montenegro: Fiskalizacija (SEF) ────────────────────────────────
    {
        "standard_slug": "fiskal-me", "code": "ME-FISK-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Racun/IKOF", "bt_reference": "BT-1",
        "summary": "Identifikacioni Kod Obveznika Fiskalizacije (IKOF / JIKR) cryptographic MD5/SHA-256 generation mismatch.",
        "fix_hint": "Recalculate IKOF code concatenating OIB + Vrijeme + BrojRacuna + KodPoslProstora + KodNaplUredjaja + Iznos.",
        "sample_bad_xml": "<IKOF>invalid_ikof_code</IKOF>",
        "sample_fixed_xml": "<IKOF>9876543210123456789abcdef0123456</IKOF>",
    },
    {
        "standard_slug": "fiskal-me", "code": "ME-FISK-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Racun/PDVIznos", "bt_reference": "BT-110",
        "summary": "Montenegrin standard Porez na dodatu vrijednost (PDV) calculation does not match standard 21.00% rate.",
        "fix_hint": "Recalculate PDVIznos = round(Osnovica * 0.21, 2) according to the Montenegrin Fiscalization Act.",
        "sample_bad_xml": "<PDVIznos>19.00</PDVIznos>",
        "sample_fixed_xml": "<PDVIznos>21.00</PDVIznos>",
    },

    # ── High-Frequency Daily Rules: Peppol & Germany Deepening ─────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R051", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:InvoiceLine/cbc:LineExtensionAmount/@currencyID", "bt_reference": "BT-5",
        "summary": "All currency attributes in an invoice (BT-5) must match the document currency code in DocumentCurrencyCode.",
        "fix_hint": "Ensure line item currencyID attributes match the document-level currencyID in DocumentCurrencyCode.",
        "sample_bad_xml": "<cbc:LineExtensionAmount currencyID=\"USD\">100.00</cbc:LineExtensionAmount>",
        "sample_fixed_xml": "<cbc:LineExtensionAmount currencyID=\"EUR\">100.00</cbc:LineExtensionAmount>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R020", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AllowanceCharge/cac:TaxCategory/cbc:ID", "bt_reference": "BT-95",
        "summary": "VAT category code (BT-95) mandatory for each document-level allowance or charge.",
        "fix_hint": "Specify the statutory tax category (e.g. S for standard rate, Z for zero rate) under AllowanceCharge/TaxCategory/ID.",
        "sample_bad_xml": "<cac:AllowanceCharge><cbc:Amount currencyID=\"EUR\">10.00</cbc:Amount></cac:AllowanceCharge>",
        "sample_fixed_xml": "<cac:AllowanceCharge><cbc:Amount currencyID=\"EUR\">10.00</cbc:Amount><cac:TaxCategory><cbc:ID>S</cbc:ID><cbc:Percent>20.00</cbc:Percent></cac:TaxCategory></cac:AllowanceCharge>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-01", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:PaymentTerms/cbc:Note", "bt_reference": "BT-20",
        "summary": "German XRechnung rule BR-DE-01: Payment terms description (BT-20) mandatory when payment means is bank transfer (PaymentMeansCode 30 or 58).",
        "fix_hint": "Supply statutory payment terms (e.g. 'Zahlbar innerhalb 14 Tagen ohne Abzug') in PaymentTerms/Note.",
        "sample_bad_xml": "<cac:PaymentTerms/>",
        "sample_fixed_xml": "<cac:PaymentTerms><cbc:Note>Zahlbar innerhalb von 30 Tagen netto</cbc:Note></cac:PaymentTerms>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-18", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:InvoiceLine/cac:SubInvoiceLine/cbc:ID", "bt_reference": "BT-131",
        "summary": "German XRechnung sub-invoice line identifier sequence must be strictly continuous.",
        "fix_hint": "Renumber sub-invoice lines starting from 1 with sequential increments matching parent line structure.",
        "sample_bad_xml": "<cac:SubInvoiceLine><cbc:ID>10</cbc:ID></cac:SubInvoiceLine>",
        "sample_fixed_xml": "<cac:SubInvoiceLine><cbc:ID>1</cbc:ID></cac:SubInvoiceLine>",
    },
    # ── High-Frequency Daily Rules: France, Poland, Italy, Mexico, India 
    {
        "standard_slug": "factur-x", "code": "FX-SIREN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ram:ApplicableHeaderTradeAgreement/ram:SellerTradeParty/ram:SpecifiedLegalOrganization/ram:ID[@schemeID='0002']", "bt_reference": "BT-30",
        "summary": "Numéro SIREN à 9 chiffres de l'émetteur invalide ou non conforme à l'algorithme de Luhn de l'INSEE.",
        "fix_hint": "Fournissez le numéro SIREN officiel à 9 chiffres attribué par l'INSEE dans l'annuaire des entreprises.",
        "sample_bad_xml": "<ram:ID schemeID=\"0002\">12345678</ram:ID>",
        "sample_fixed_xml": "<ram:ID schemeID=\"0002\">732829320</ram:ID>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-CHORUS-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./ram:ApplicableHeaderTradeAgreement/ram:BuyerOrderReferencedDocument/ram:IssuerAssignedID", "bt_reference": "BT-13",
        "summary": "Numéro d'engagement juridique Chorus Pro obligatoire pour les marchés publics de l'État.",
        "fix_hint": "Renseignez le numéro d'engagement juridique fourni par le pouvoir adjudicateur public dans BuyerOrderReferencedDocument.",
        "sample_bad_xml": "<ram:BuyerOrderReferencedDocument/>",
        "sample_fixed_xml": "<ram:BuyerOrderReferencedDocument><ram:IssuerAssignedID>EJ-2026-987654</ram:IssuerAssignedID></ram:BuyerOrderReferencedDocument>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-110", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Fa/P_1", "bt_reference": "BT-2",
        "summary": "Brak obowiązkowej daty wystawienia faktury (P_1) w strukturze logicznej KSeF FA(2).",
        "fix_hint": "Podaj datę wystawienia faktury w formacie YYYY-MM-DD w polu P_1 nagłówka faktury KSeF.",
        "sample_bad_xml": "<Fa><P_2>INV/01</P_2></Fa>",
        "sample_fixed_xml": "<Fa><P_1>2026-12-29</P_1><P_2>INV/01</P_2></Fa>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-212", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Naglowek/KodWaluty", "bt_reference": "BT-5",
        "summary": "Nieprawidłowy 3-znakowy kod waluty ISO 4217 w węźle Naglowek faktury KSeF.",
        "fix_hint": "Użyj oficjalnego 3-literowego kodu waluty ISO 4217 (np. PLN, EUR, USD) w polu KodWaluty.",
        "sample_bad_xml": "<KodWaluty>ZLOTY</KodWaluty>",
        "sample_fixed_xml": "<KodWaluty>PLN</KodWaluty>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00200", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./DatiTrasmissione/NomeFile", "bt_reference": "BT-1",
        "summary": "Nome file non univoco: file XML già trasmesso al Sistema di Interscambio (SDI) per questo codice paese e identificativo.",
        "fix_hint": "Incrementare il progressivo univoco del nome file della fattura elettronica (es: IT12345678901_00002.xml).",
        "sample_bad_xml": "<NomeFile>IT12345678901_00001.xml</NomeFile>",
        "sample_fixed_xml": "<NomeFile>IT12345678901_00002.xml</NomeFile>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00445", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./FatturaElettronicaBody/DatiGenerali/DatiGeneraliDocumento/DatiRitenuta/CausalePagamento", "bt_reference": "BT-118",
        "summary": "CausalePagamento non ammessa nel tracciato SDI per fatture soggette a ritenuta d'acconto.",
        "fix_hint": "Specificare una causale di pagamento valida secondo le istruzioni del modello 770 (es: A per prestazioni di lavoro autonomo).",
        "sample_bad_xml": "<CausalePagamento>XX</CausalePagamento>",
        "sample_fixed_xml": "<CausalePagamento>A</CausalePagamento>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40144", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cfdi:Conceptos/cfdi:Concepto/@ClaveProdServ", "bt_reference": "BT-158",
        "summary": "La clave ClaveProdServ no existe en el catálogo c_ClaveProdServ del SAT o no está vigente en la fecha de emisión.",
        "fix_hint": "Seleccione una clave de producto o servicio de 8 dígitos válida y vigente del catálogo oficial c_ClaveProdServ del SAT.",
        "sample_bad_xml": "<cfdi:Concepto ClaveProdServ=\"00000000\"/>",
        "sample_fixed_xml": "<cfdi:Concepto ClaveProdServ=\"81111508\"/>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2151", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./BuyerDtls/Pos", "bt_reference": "BT-48",
        "summary": "Recipient GSTIN state code prefix does not match the 2-digit Place of Supply (POS) state code in IRP payload.",
        "fix_hint": "Ensure the first 2 digits of buyer GSTIN match the 2-digit Pos state code for registered domestic B2B supplies.",
        "sample_bad_xml": "<Gstin>27AAPFU0939F1ZV</Gstin><Pos>29</Pos>",
        "sample_fixed_xml": "<Gstin>27AAPFU0939F1ZV</Gstin><Pos>27</Pos>",
    },
]


def seed_batch16() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 16 enterprise tax engines & clearance portals...")
        for std in BATCH16_STANDARDS:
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
        print("Upserting Batch 16 enterprise tax & deepening error codes...")
        seeded_codes = 0
        for rule in BATCH16_RULES:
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
        print(f"-> {seeded_codes} Batch 16 error codes upserted.")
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

When transmitting an electronic invoice under the **{std_name}** framework, tax authorities, clearance portals, and buyer ERPs validate invoice syntax against statutory specifications.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice generator emits invalid XML, EDI, or enterprise tax payload structure, fails tax authority directory checks, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
    seed_batch16()


