#!/usr/bin/env python3
"""Batch 37: Ocean Carriers & Container Liner EDI (Maersk, MSC, CMA CGM, Hapag-Lloyd) + Caribbean Mandates (LC, BS, BZ, GD) + Core Deepening."""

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

BATCH37_STANDARDS = [
    {"slug": "maersk-edi", "display_name": "Maersk Global Shipping Line EDI", "country_code": "DK", "syntax_family": "BOTH"},
    {"slug": "msc-edi", "display_name": "MSC Mediterranean Shipping EDI", "country_code": "CH", "syntax_family": "BOTH"},
    {"slug": "cma-cgm-edi", "display_name": "CMA CGM Group Shipping Network", "country_code": "FR", "syntax_family": "BOTH"},
    {"slug": "hapag-lloyd-edi", "display_name": "Hapag-Lloyd Container Shipping EDI", "country_code": "DE", "syntax_family": "BOTH"},
    {"slug": "ird-st-lucia", "display_name": "Saint Lucia IRD e-Tax System", "country_code": "LC", "syntax_family": "BOTH"},
    {"slug": "dird-bahamas", "display_name": "Bahamas DIR Business e-Tax", "country_code": "BS", "syntax_family": "BOTH"},
    {"slug": "bts-belize", "display_name": "Belize Tax Service Department e-Tax", "country_code": "BZ", "syntax_family": "BOTH"},
    {"slug": "gra-grenada", "display_name": "Grenada Inland Revenue e-Tax", "country_code": "GD", "syntax_family": "BOTH"},
]

BATCH37_RULES = [
    # ── Maersk: Global Shipping Line EDI ───────────────────────────────
    {
        "standard_slug": "maersk-edi", "code": "MAERSK-BKG-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./BillOfLading/DangerousGoods/IMDGClass", "bt_reference": "BT-158",
        "summary": "Maersk maritime bill of lading rejection: Dangerous goods commodity line missing mandatory IMO IMDG hazard classification.",
        "fix_hint": "Supply the official IMO IMDG hazard class (e.g. Class 3 for flammable liquids) in DangerousGoods/IMDGClass.",
        "sample_bad_xml": "<DangerousGoods unNumber=\"UN1203\" imdgClass=\"\"/>",
        "sample_fixed_xml": "<DangerousGoods unNumber=\"UN1203\" imdgClass=\"3\"/>",
    },
    {
        "standard_slug": "maersk-edi", "code": "MAERSK-VVD-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./BillOfLading/VesselVoyage/VoyageDirectionCode", "bt_reference": "BT-18",
        "summary": "Maersk booking schedule error: Vessel Voyage Direction (VVD) voyage transit code expired or not recognized in terminal system.",
        "fix_hint": "Provide the active 6-character to 8-character VVD code (e.g. 2601E) corresponding to the scheduled port call.",
        "sample_bad_xml": "<VoyageDirectionCode>OLD_CALL</VoyageDirectionCode>",
        "sample_fixed_xml": "<VoyageDirectionCode>2601E</VoyageDirectionCode>",
    },

    # ── MSC: Mediterranean Shipping Company EDI ────────────────────────
    {
        "standard_slug": "msc-edi", "code": "MSC-SEAL-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ContainerDispatch/SealNumber", "bt_reference": "BT-18",
        "summary": "MSC container shipment rejection: Container security bolt seal number missing or invalid ISO/PAS 17712 format.",
        "fix_hint": "Include the high-security mechanical bolt seal number conforming to ISO/PAS 17712 in ContainerDispatch/SealNumber.",
        "sample_bad_xml": "<SealNumber>NONE</SealNumber>",
        "sample_fixed_xml": "<SealNumber>MSC-HSS-992140</SealNumber>",
    },
    # ── CMA CGM: Group Shipping Network ────────────────────────────────
    {
        "standard_slug": "cma-cgm-edi", "code": "CMACGM-INTER-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./IntermodalHaulage/CombinedTransportLeg/RailStationCode", "bt_reference": "BT-60",
        "summary": "CMA CGM multimodal haulage error: Combined rail/road inland terminal sequence station code missing or unverified.",
        "fix_hint": "Supply the registered UIC/rail freight depot code matching the inland rail ramp transit hub.",
        "sample_bad_xml": "<RailStationCode/>",
        "sample_fixed_xml": "<RailStationCode>FRLEH-RAMP-01</RailStationCode>",
    },
    {
        "standard_slug": "cma-cgm-edi", "code": "CMACGM-SURCH-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FreightInvoice/Surcharges/LowSulfurBunkerCharge", "bt_reference": "BT-115",
        "summary": "CMA CGM fuel surcharge calculation mismatch against statutory IMO 2020 low sulfur environmental tariff matrix.",
        "fix_hint": "Recalculate LowSulfurBunkerCharge based on trade lane fuel consumption index and current monthly bunker rate card.",
        "sample_bad_xml": "<LowSulfurBunkerCharge>150.00</LowSulfurBunkerCharge>",
        "sample_fixed_xml": "<LowSulfurBunkerCharge>185.00</LowSulfurBunkerCharge>",
    },

    # ── Hapag-Lloyd: Container Shipping EDI ────────────────────────────
    {
        "standard_slug": "hapag-lloyd-edi", "code": "HAPAG-POD-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./CargoInvoice/DischargePort/UNLocode", "bt_reference": "BT-18",
        "summary": "Hapag-Lloyd cargo routing rejection: Port of Discharge (POD) UN/LOCODE invalid or not in approved port tariff catalog.",
        "fix_hint": "Provide a valid 5-character UN/LOCODE discharge port code (e.g. DEHAM for Hamburg) recognized by Hapag-Lloyd.",
        "sample_bad_xml": "<UNLocode>DEHAMBURG</UNLocode>",
        "sample_fixed_xml": "<UNLocode>DEHAM</UNLocode>",
    },
    {
        "standard_slug": "hapag-lloyd-edi", "code": "HAPAG-TEU-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./CargoInvoice/ContainerWeight/VerifiedGrossMass", "bt_reference": "BT-129",
        "summary": "Hapag-Lloyd safety threshold violation: Container payload weight exceeds Verified Gross Mass (VGM) maximum legal ceiling.",
        "fix_hint": "Ensure VerifiedGrossMass does not exceed the ISO container maximum gross weight rating (e.g. 30,480 kg for 40ft TEU).",
        "sample_bad_xml": "<VerifiedGrossMass unit=\"KGM\">35000</VerifiedGrossMass><MaxWeightRating>30480</MaxWeightRating>",
        "sample_fixed_xml": "<VerifiedGrossMass unit=\"KGM\">28500</VerifiedGrossMass><MaxWeightRating>30480</MaxWeightRating>",
    },

    # ── Saint Lucia: IRD e-Tax System ──────────────────────────────────
    {
        "standard_slug": "ird-st-lucia", "code": "LC-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/Supplier/TIN", "bt_reference": "BT-31",
        "summary": "Saint Lucia 8-digit Taxpayer Identification Number (TIN) format validation failure with Inland Revenue Department.",
        "fix_hint": "Supply the official 8-digit TIN assigned by the Saint Lucia Inland Revenue Department (IRD).",
        "sample_bad_xml": "<TIN>1234</TIN>",
        "sample_fixed_xml": "<TIN>10012345</TIN>",
    },
    {
        "standard_slug": "ird-st-lucia", "code": "LC-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Totals/VATAmount", "bt_reference": "BT-110",
        "summary": "Statutory 12.50% standard Saint Lucia Value Added Tax (VAT) computation mismatch against taxable supplies.",
        "fix_hint": "Recalculate VATAmount = round(TaxableSupplyAmount * 0.125, 2) in accordance with the Saint Lucia VAT Act.",
        "sample_bad_xml": "<VATAmount>10.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>12.50</VATAmount>",
    },

    # ── Bahamas: DIR Business e-Tax ────────────────────────────────────
    {
        "standard_slug": "dird-bahamas", "code": "BS-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/BusinessDetails/TIN", "bt_reference": "BT-31",
        "summary": "Bahamas Department of Inland Revenue (DIR) 9-digit Taxpayer Identification Number format verification error.",
        "fix_hint": "Supply the registered 9-digit TIN or Business Licence Number issued by the Bahamas Department of Inland Revenue.",
        "sample_bad_xml": "<TIN>12345</TIN>",
        "sample_fixed_xml": "<TIN>100123456</TIN>",
    },
    {
        "standard_slug": "dird-bahamas", "code": "BS-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Totals/VATAmount", "bt_reference": "BT-110",
        "summary": "Statutory 10.00% standard Bahamas Value Added Tax (VAT) computation mismatch against taxable net total.",
        "fix_hint": "Recalculate VATAmount = round(TaxableSupplies * 0.10, 2) according to the Bahamas Value Added Tax Act.",
        "sample_bad_xml": "<VATAmount>8.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>10.00</VATAmount>",
    },
    {
        "standard_slug": "msc-edi", "code": "MSC-TARIFF-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./FreightInvoice/TerminalHandlingCharge/TerminalCode", "bt_reference": "BT-151",
        "summary": "MSC demurrage and terminal billing error: Destination Terminal Handling Charge (THC) port code unmapped in tariff table.",
        "fix_hint": "Specify the 5-letter UN/LOCODE terminal identifier (e.g. NLRTM for Rotterdam) matching the ocean bill of lading.",
        "sample_bad_xml": "<TerminalCode>UNKNOWN_PIER</TerminalCode>",
        "sample_fixed_xml": "<TerminalCode>NLRTM</TerminalCode>",
    },
    # ── Belize: Tax Service Department e-Tax ───────────────────────────
    {
        "standard_slug": "bts-belize", "code": "BZ-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/VendorDetails/TIN", "bt_reference": "BT-31",
        "summary": "Belize Tax Service Department (BTS) 6-digit to 8-digit Taxpayer Identification Number validation failure.",
        "fix_hint": "Supply the registered TIN assigned to the vendor by the Belize Tax Services Department.",
        "sample_bad_xml": "<TIN>123</TIN>",
        "sample_fixed_xml": "<TIN>1001234</TIN>",
    },
    {
        "standard_slug": "bts-belize", "code": "BZ-GST-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Totals/GSTAmount", "bt_reference": "BT-110",
        "summary": "Statutory 12.50% standard Belize General Sales Tax (GST) computation mismatch against taxable supply total.",
        "fix_hint": "Recalculate GSTAmount = round(TaxableSupplyAmount * 0.125, 2) in accordance with the Belize General Sales Tax Act.",
        "sample_bad_xml": "<GSTAmount>10.00</GSTAmount>",
        "sample_fixed_xml": "<GSTAmount>12.50</GSTAmount>",
    },

    # ── Grenada: Inland Revenue e-Tax ──────────────────────────────────
    {
        "standard_slug": "gra-grenada", "code": "GD-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/Supplier/TIN", "bt_reference": "BT-31",
        "summary": "Grenada Inland Revenue Division 7-digit Taxpayer Identification Number format verification failure.",
        "fix_hint": "Supply the official 7-digit TIN registered with the Grenada Inland Revenue Division (IRD).",
        "sample_bad_xml": "<TIN>1234</TIN>",
        "sample_fixed_xml": "<TIN>1001234</TIN>",
    },
    {
        "standard_slug": "gra-grenada", "code": "GD-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Totals/VATAmount", "bt_reference": "BT-110",
        "summary": "Statutory 15.00% standard Grenada Value Added Tax (VAT) computation mismatch against taxable net total.",
        "fix_hint": "Recalculate VATAmount = round(TaxableNetTotal * 0.15, 2) according to the Grenada Value Added Tax Act.",
        "sample_bad_xml": "<VATAmount>12.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>15.00</VATAmount>",
    },

    # ── High-Frequency Daily Rules: Peppol Deepening ───────────────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R064", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cbc:EndpointID/@schemeID", "bt_reference": "BT-49",
        "summary": "Buyer electronic address scheme (BT-49) must be specified using a valid ISO 6523 Peppol EAS code when EndpointID is present.",
        "fix_hint": "Provide a compliant schemeID attribute (e.g. 0088 for GLN, 0190 for Dutch OIN, 0208 for Belgian Enterprise Number).",
        "sample_bad_xml": "<cbc:EndpointID>0123456789</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"0208\">0123456789</cbc:EndpointID>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R065", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AllowanceCharge/cbc:AllowanceChargeReasonCode", "bt_reference": "BT-98",
        "summary": "Document level allowance or charge reason code must strictly conform to UNCL 5189 or UNCL 7161 code lists.",
        "fix_hint": "Specify a valid code (e.g. 95 for discount, or FC for freight charge) from the statutory UN/CEFACT codelist.",
        "sample_bad_xml": "<cbc:AllowanceChargeReasonCode>PROMO_CUSTOM</cbc:AllowanceChargeReasonCode>",
        "sample_fixed_xml": "<cbc:AllowanceChargeReasonCode>95</cbc:AllowanceChargeReasonCode>",
    },
    # ── High-Frequency Daily Rules: Germany, France, Italy, Poland, Mexico
    {
        "standard_slug": "xrechnung", "code": "BR-DE-30", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:Contact/cbc:ElectronicMail", "bt_reference": "BT-43",
        "summary": "German XRechnung rule BR-DE-30: Seller operational contact email address mandatory under AccountingSupplierParty/Contact.",
        "fix_hint": "Supply the seller contact email address (BT-43) in Contact/ElectronicMail.",
        "sample_bad_xml": "<cac:Contact><cbc:Name>Buchhaltung</cbc:Name></cac:Contact>",
        "sample_fixed_xml": "<cac:Contact><cbc:Name>Buchhaltung</cbc:Name><cbc:ElectronicMail>invoicing@supplier.de</cbc:ElectronicMail></cac:Contact>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-PAYMENT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradeSettlementPaymentMeans/ram:PayeePartyCreditorFinancialAccount/ram:IBANID", "bt_reference": "BT-84",
        "summary": "Numéro de compte bancaire IBAN (IBANID) non conforme à l'algorithme de contrôle modulo 97 ISO 13616.",
        "fix_hint": "Vérifiez la clé de contrôle à 2 chiffres de l'IBAN du bénéficiaire pour assurer sa conformité bancaire SEPA.",
        "sample_bad_xml": "<ram:IBANID>FR7630006000011234567890199</ram:IBANID>",
        "sample_fixed_xml": "<ram:IBANID>FR7630006000011234567890189</ram:IBANID>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00465", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FatturaElettronicaHeader/DatiTrasmissione/ProgressivoInvio", "bt_reference": "BT-1",
        "summary": "ProgressivoInvio contiene caratteri non consentiti o lunghezza superiore a 10 caratteri alfanumerici.",
        "fix_hint": "Impostare ProgressivoInvio con una stringa alfanumerica univoca di lunghezza compresa tra 1 e 10 caratteri.",
        "sample_bad_xml": "<ProgressivoInvio>PROG-2026-INV-99214</ProgressivoInvio>",
        "sample_fixed_xml": "<ProgressivoInvio>P2600199</ProgressivoInvio>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-140", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Podmiot2/DaneIdentyfikacyjne/NIP", "bt_reference": "BT-48",
        "summary": "Prefiks kraju w numerze NIP kontrahenta (np. 'PL') nie może być podawany w polu NIP dla podmiotów krajowych.",
        "fix_hint": "Usuń prefiks kraju 'PL' z 10-cyfrowego numeru NIP nabywcy krajowego w schemacie FA(2).",
        "sample_bad_xml": "<NIP>PL5260250995</NIP>",
        "sample_fixed_xml": "<NIP>5260250995</NIP>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40164", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cfdi:Conceptos/cfdi:Concepto/@Descuento", "bt_reference": "BT-147",
        "summary": "El valor del atributo Descuento no puede ser mayor que el valor del importe del concepto según las reglas del SAT.",
        "fix_hint": "Asegurar que Descuento <= Importe para cada uno de los conceptos de la factura.",
        "sample_bad_xml": "<cfdi:Concepto Importe=\"100.00\" Descuento=\"150.00\"/>",
        "sample_fixed_xml": "<cfdi:Concepto Importe=\"100.00\" Descuento=\"20.00\"/>",
    },
    # ── High-Frequency Daily Rules: India, Saudi, Brazil, HIPAA, Vertex 
    {
        "standard_slug": "gst-india", "code": "IRP-2172", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./EwbDtls/Distance", "bt_reference": "BT-24",
        "summary": "E-way bill transit distance exceeds maximum allowable statutory limit based on origin and destination postal PIN codes.",
        "fix_hint": "Adjust Distance to match the actual statutory road transit distance (up to 1.1x calculated PIN-to-PIN distance).",
        "sample_bad_xml": "<Distance>5000</Distance>",
        "sample_fixed_xml": "<Distance>1250</Distance>",
    },
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-QR-16", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AdditionalDocumentReference[cbc:ID='QR']/cbc:EmbeddedDocumentBinaryObject", "bt_reference": "BT-1",
        "summary": "Cryptographic public key in QR TLV tag 7 does not match the ECDSA public key in the CSID onboarding certificate.",
        "fix_hint": "Embed the correct 64-byte uncompressed ECDSA public key matching the ZATCA production CSID certificate.",
        "sample_bad_xml": "<cbc:EmbeddedDocumentBinaryObject>[QR with mismatched tag 7 public key]</cbc:EmbeddedDocumentBinaryObject>",
        "sample_fixed_xml": "<cbc:EmbeddedDocumentBinaryObject>[QR with matching tag 7 ECDSA public key]</cbc:EmbeddedDocumentBinaryObject>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-246", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ide/NFref/refNFe", "bt_reference": "BT-25",
        "summary": "Rejeição SEFAZ 246: Chave de Acesso da NF-e referenciada inválida (dígito verificador incorreto ou tamanho diferente de 44 dígitos).",
        "fix_hint": "Informar a Chave de Acesso válida com exatamente 44 dígitos e dígito verificador módulo 11 correto em refNFe.",
        "sample_bad_xml": "<refNFe>35260100000000000000550010000000011000000000</refNFe>",
        "sample_fixed_xml": "<refNFe>35260100000000000000550010000000011000000004</refNFe>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-22", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Loop2000A/PRV/PRV03", "bt_reference": "BT-158",
        "summary": "HIPAA 837 claim rejection: Billing provider healthcare taxonomy code (PRV03) mandatory when billing cross-specialty services.",
        "fix_hint": "Supply the active 10-character NUCC healthcare provider taxonomy code in Loop 2000A PRV03.",
        "sample_bad_xml": "PRV*BI*PXC*~",
        "sample_fixed_xml": "PRV*BI*PXC*207Q00000X~",
    },
    {
        "standard_slug": "vertex-tax", "code": "VERTEX-CERT-10", "rule_version": "9.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./VertexEnvelope/QuotationRequest/Customer/DirectPayPermitNumber", "bt_reference": "BT-158",
        "summary": "Vertex indirect tax engine rejection: Direct pay permit number missing for self-assessing industrial buyer.",
        "fix_hint": "Supply the state-issued direct pay permit authorization number in Customer/DirectPayPermitNumber.",
        "sample_bad_xml": "<Customer usesDirectPay=\"true\" directPayPermitNumber=\"\"/>",
        "sample_fixed_xml": "<Customer usesDirectPay=\"true\" directPayPermitNumber=\"DPP-TX-99214\"/>",
    },
]


def seed_batch37() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 37 ocean shipping & Caribbean standards...")
        for std in BATCH37_STANDARDS:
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
        print("Upserting Batch 37 error codes...")
        seeded_codes = 0
        for rule in BATCH37_RULES:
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
        print(f"-> {seeded_codes} Batch 37 error codes upserted.")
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

When transmitting an electronic document, ocean container bill of lading, maritime settlement notice, or statutory tax voucher under the **{std_name}** framework, carrier clearinghouses, port systems, and tax authorities validate payload syntax against business rules.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice or document generator emits invalid XML/EDI structure, fails statutory tax agency rules, exceeds container gross mass thresholds, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
    seed_batch37()


