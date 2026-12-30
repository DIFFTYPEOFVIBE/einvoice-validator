#!/usr/bin/env python3
"""Batch 26: Global ERP heavyweights (Oracle EBS, SAP ByDesign, Visma, Exact) + African mandates (MU, SZ, BW, NA) + Core Deepening."""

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

BATCH26_STANDARDS = [
    {"slug": "oracle-ebs", "display_name": "Oracle E-Business Suite (R12 Payables)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "sap-bydesign", "display_name": "SAP Business ByDesign Cloud ERP", "country_code": "DE", "syntax_family": "BOTH"},
    {"slug": "visma-net", "display_name": "Visma.net ERP Nordic Cloud Accounting", "country_code": "NO", "syntax_family": "BOTH"},
    {"slug": "exact-globe", "display_name": "Exact Globe / Exact Online Financials", "country_code": "NL", "syntax_family": "BOTH"},
    {"slug": "mra-mauritius", "display_name": "Mauritius MRA Electronic Invoicing", "country_code": "MU", "syntax_family": "BOTH"},
    {"slug": "sra-eswatini", "display_name": "Eswatini ERS e-Tax Portal (VAT)", "country_code": "SZ", "syntax_family": "BOTH"},
    {"slug": "burs-botswana", "display_name": "Botswana BURS e-Services (VAT)", "country_code": "BW", "syntax_family": "BOTH"},
    {"slug": "namra-namibia", "display_name": "Namibia NamRA ITAS e-Tax", "country_code": "NA", "syntax_family": "BOTH"},
]

BATCH26_RULES = [
    # ── Oracle E-Business Suite: R12 Payables ──────────────────────────
    {
        "standard_slug": "oracle-ebs", "code": "EBS-AP-MATCH-01", "rule_version": "12.2", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./AP_INVOICES_INTERFACE/INVOICE_LINES/PRICE_VARIANCE", "bt_reference": "BT-146",
        "summary": "Oracle EBS R12 Payables matching error: invoice unit price variance exceeds PO shipment matching tolerance.",
        "fix_hint": "Align UNIT_PRICE with the approved purchase order shipment line rate in Oracle Purchasing.",
        "sample_bad_xml": "<PRICE_VARIANCE>15.00</PRICE_VARIANCE><TOLERANCE>0.00</TOLERANCE>",
        "sample_fixed_xml": "<PRICE_VARIANCE>0.00</PRICE_VARIANCE><TOLERANCE>0.00</TOLERANCE>",
    },
    {
        "standard_slug": "oracle-ebs", "code": "EBS-AP-HOLDS-02", "rule_version": "12.2", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./AP_INVOICES_INTERFACE/INVOICE_AMOUNT", "bt_reference": "BT-115",
        "summary": "Oracle EBS Payables invoice hold: sum of distribution line amounts does not balance with header INVOICE_AMOUNT.",
        "fix_hint": "Recalculate INVOICE_AMOUNT = sum of all AP_INVOICE_LINES_INTERFACE AMOUNT values.",
        "sample_bad_xml": "<INVOICE_AMOUNT>1200.00</INVOICE_AMOUNT><LINES_SUM>1000.00</LINES_SUM>",
        "sample_fixed_xml": "<INVOICE_AMOUNT>1000.00</INVOICE_AMOUNT><LINES_SUM>1000.00</LINES_SUM>",
    },

    # ── SAP Business ByDesign: Cloud ERP ───────────────────────────────
    {
        "standard_slug": "sap-bydesign", "code": "BYD-INV-01", "rule_version": "2402", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./SupplierInvoice/Supplier/TaxComplianceStatus", "bt_reference": "BT-31",
        "summary": "SAP Business ByDesign supplier invoice rejection: supplier business partner tax status unverified in ByDesign.",
        "fix_hint": "Verify the supplier's active tax jurisdiction assignment under Business Partner Data in SAP ByDesign.",
        "sample_bad_xml": "{\"status\": \"REJECTED\", \"error\": \"TAX_STATUS_UNVERIFIED\"}",
        "sample_fixed_xml": "{\"status\": \"POSTED\", \"compliance_valid\": true}",
    },
    # ── Visma.net: ERP Nordic Cloud Accounting ─────────────────────────
    {
        "standard_slug": "visma-net", "code": "VISMA-MATCH-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./PurchaseInvoice/ApprovalProfile/ApproverID", "bt_reference": "BT-10",
        "summary": "Visma.net ERP electronic invoice workflow error: organization branch approval profile unmapped.",
        "fix_hint": "Assign an active ApproverID or approval node mapped to buyer's Visma.net Approval workflow.",
        "sample_bad_xml": "<ApprovalProfile/>",
        "sample_fixed_xml": "<ApprovalProfile><ApproverID>APPR_FIN_NOR</ApproverID></ApprovalProfile>",
    },
    {
        "standard_slug": "visma-net", "code": "VISMA-MVA-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./PurchaseInvoice/TaxDetails/TaxAmount", "bt_reference": "BT-110",
        "summary": "Visma.net tax calculation mismatch: Norwegian standard Merverdiavgift (MVA) rate does not match 25.00%.",
        "fix_hint": "Recalculate TaxAmount = round(TaxableAmount * 0.25, 2) in accordance with the Norwegian Tax Administration.",
        "sample_bad_xml": "<TaxableAmount>1000.00</TaxableAmount><TaxAmount>200.00</TaxAmount>",
        "sample_fixed_xml": "<TaxableAmount>1000.00</TaxableAmount><TaxAmount>250.00</TaxAmount>",
    },

    # ── Exact: Globe / Online Financials ───────────────────────────────
    {
        "standard_slug": "exact-globe", "code": "EXACT-JOURNAL-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./PurchaseEntry/EntryDate", "bt_reference": "BT-2",
        "summary": "Exact Globe ledger error: purchase journal entry date falls into a locked or inactive financial accounting period.",
        "fix_hint": "Adjust EntryDate to fall within the currently open fiscal period in Exact Globe Period/Date tables.",
        "sample_bad_xml": "<EntryDate>2020-01-01</EntryDate>",
        "sample_fixed_xml": "<EntryDate>2026-12-29</EntryDate>",
    },
    {
        "standard_slug": "exact-globe", "code": "EXACT-VAT-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./PurchaseEntry/Lines/Line/VATAmount", "bt_reference": "BT-110",
        "summary": "Exact Online tax calculation discrepancy: Dutch standard BTW 21.00% rounding variance exceeds cent threshold.",
        "fix_hint": "Recalculate VATAmount = round(LineAmount * 0.21, 2) according to the Dutch Belastingdienst calculation rules.",
        "sample_bad_xml": "<LineAmount>100.00</LineAmount><VATAmount>19.00</VATAmount>",
        "sample_fixed_xml": "<LineAmount>100.00</LineAmount><VATAmount>21.00</VATAmount>",
    },

    # ── Mauritius: MRA Electronic Invoicing ─────────────────────────────
    {
        "standard_slug": "mra-mauritius", "code": "MU-IRN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Invoice/IRN", "bt_reference": "BT-1",
        "summary": "Mauritius Revenue Authority (MRA) Invoice Reference Number (IRN) cryptographic QR verification mismatch.",
        "fix_hint": "Generate compliant IRN hash using the MRA EBS Developer Toolkit signed with registered digital certificate.",
        "sample_bad_xml": "<IRN>invalid_mra_irn_hash</IRN>",
        "sample_fixed_xml": "<IRN>MRA-2026-991284710123456789abcdef</IRN>",
    },
    {
        "standard_slug": "mra-mauritius", "code": "MU-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Invoice/Totals/TotalVAT", "bt_reference": "BT-110",
        "summary": "Mauritian standard Value Added Tax calculation at 15.00% rate does not balance with taxable supplies.",
        "fix_hint": "Recalculate TotalVAT = round(TaxableSupplies * 0.15, 2) in accordance with the Mauritius Value Added Tax Act.",
        "sample_bad_xml": "<TotalVAT>12.00</TotalVAT>",
        "sample_fixed_xml": "<TotalVAT>15.00</TotalVAT>",
    },

    # ── Eswatini: ERS e-Tax Portal (VAT) ───────────────────────────────
    {
        "standard_slug": "sra-eswatini", "code": "SZ-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/Supplier/TIN", "bt_reference": "BT-31",
        "summary": "10-digit Taxpayer Identification Number (TIN) validation error in Eswatini Revenue Service (ERS) register.",
        "fix_hint": "Provide the official 10-digit TIN assigned to the registered vendor by the Eswatini Revenue Service.",
        "sample_bad_xml": "<TIN>123456</TIN>",
        "sample_fixed_xml": "<TIN>1001234567</TIN>",
    },
    {
        "standard_slug": "sra-eswatini", "code": "SZ-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Totals/VATAmount", "bt_reference": "BT-110",
        "summary": "Eswatini Value Added Tax calculation at statutory 15.00% standard rate does not reconcile with taxable consideration.",
        "fix_hint": "Recalculate VATAmount = round(TaxableBase * 0.15, 2) in accordance with the Eswatini Value Added Tax Act.",
        "sample_bad_xml": "<VATAmount>12.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>15.00</VATAmount>",
    },
    {
        "standard_slug": "sap-bydesign", "code": "BYD-ACCOUNT-02", "rule_version": "2402", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./SupplierInvoice/Item/AccountAssignment/CostCenterID", "bt_reference": "BT-19",
        "summary": "SAP Business ByDesign accounting error: mandatory Cost Center or Profit Center unassigned for expense item.",
        "fix_hint": "Assign an active organizational CostCenterID in the AccountAssignment structure for non-stock items.",
        "sample_bad_xml": "<AccountAssignment/>",
        "sample_fixed_xml": "<AccountAssignment><CostCenterID>CC_OPERATIONS_01</CostCenterID></AccountAssignment>",
    },
    # ── Botswana: BURS e-Services (VAT) ────────────────────────────────
    {
        "standard_slug": "burs-botswana", "code": "BW-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/Vendor/TIN", "bt_reference": "BT-31",
        "summary": "9-digit Taxpayer Identification Number (TIN) format check failed in Botswana Unified Revenue Service (BURS) portal.",
        "fix_hint": "Supply the statutory 9-digit alphanumeric TIN assigned to the registered business by the BURS.",
        "sample_bad_xml": "<TIN>12345</TIN>",
        "sample_fixed_xml": "<TIN>C00123456</TIN>",
    },
    {
        "standard_slug": "burs-botswana", "code": "BW-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Summary/TotalVAT", "bt_reference": "BT-110",
        "summary": "Botswana Value Added Tax calculation at statutory 14.00% standard rate does not balance with taxable supplies.",
        "fix_hint": "Recalculate TotalVAT = round(TaxableSupplies * 0.14, 2) according to the Botswana Value Added Tax Act.",
        "sample_bad_xml": "<TotalVAT>12.00</TotalVAT>",
        "sample_fixed_xml": "<TotalVAT>14.00</TotalVAT>",
    },

    # ── Namibia: NamRA ITAS e-Tax ──────────────────────────────────────
    {
        "standard_slug": "namra-namibia", "code": "NA-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/Taxpayer/TIN", "bt_reference": "BT-31",
        "summary": "8-digit NamRA tax identification number format check failed in Integrated Tax Administration System (ITAS) database.",
        "fix_hint": "Provide the registered 8-digit taxpayer identifier issued by the Namibia Revenue Agency (NamRA).",
        "sample_bad_xml": "<TIN>1234</TIN>",
        "sample_fixed_xml": "<TIN>12345678</TIN>",
    },
    {
        "standard_slug": "namra-namibia", "code": "NA-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Totals/VATAmount", "bt_reference": "BT-110",
        "summary": "Namibia Value Added Tax calculation at statutory 15.00% rate does not reconcile with taxable consideration.",
        "fix_hint": "Recalculate VATAmount = round(TaxableSupplies * 0.15, 2) in accordance with the Namibia Value-Added Tax Act.",
        "sample_bad_xml": "<VATAmount>12.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>15.00</VATAmount>",
    },

    # ── High-Frequency Daily Rules: Peppol & Germany Deepening ─────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R026", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:InvoiceLine/cac:Price/cbc:BaseQuantity", "bt_reference": "BT-149",
        "summary": "Line item price base quantity (BT-149) must be greater than zero when specified in cac:Price.",
        "fix_hint": "Ensure BaseQuantity in cac:Price is a positive decimal number (e.g. 1, 10, 100).",
        "sample_bad_xml": "<cac:Price><cbc:PriceAmount currencyID=\"EUR\">10.00</cbc:PriceAmount><cbc:BaseQuantity unitCode=\"C62\">0</cbc:BaseQuantity></cac:Price>",
        "sample_fixed_xml": "<cac:Price><cbc:PriceAmount currencyID=\"EUR\">10.00</cbc:PriceAmount><cbc:BaseQuantity unitCode=\"C62\">1</cbc:BaseQuantity></cac:Price>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R027", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:InvoiceLine/cac:Price/cbc:PriceAmount", "bt_reference": "BT-146",
        "summary": "Item net price (BT-146) must not be negative in a standard commercial invoice line.",
        "fix_hint": "Ensure PriceAmount is zero or positive, and record price concessions as line allowances.",
        "sample_bad_xml": "<cac:Price><cbc:PriceAmount currencyID=\"EUR\">-15.00</cbc:PriceAmount></cac:Price>",
        "sample_fixed_xml": "<cac:Price><cbc:PriceAmount currencyID=\"EUR\">15.00</cbc:PriceAmount></cac:Price>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-15", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cac:Contact/cbc:Telephone", "bt_reference": "BT-56",
        "summary": "German XRechnung rule BR-DE-15: Buyer contact point communication channel (telephone or email) mandatory.",
        "fix_hint": "Supply at least one buyer contact channel (telephone or email address) in AccountingCustomerParty/Party/Contact.",
        "sample_bad_xml": "<cac:AccountingCustomerParty><cac:Party><cac:Contact><cbc:Name>Einkauf</cbc:Name></cac:Contact></cac:Party></cac:AccountingCustomerParty>",
        "sample_fixed_xml": "<cac:AccountingCustomerParty><cac:Party><cac:Contact><cbc:Name>Einkauf</cbc:Name><cbc:ElectronicMail>einkauf@kunde.de</cbc:ElectronicMail></cac:Contact></cac:Party></cac:AccountingCustomerParty>",
    },
    # ── High-Frequency Daily Rules: France, Italy, Poland, Mexico, India 
    {
        "standard_slug": "factur-x", "code": "FX-TOTAL-04", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:TotalPrepaidAmount", "bt_reference": "BT-113",
        "summary": "Montant des acomptes déjà versés (TotalPrepaidAmount) doit être un montant positif ou nul.",
        "fix_hint": "Indiquez une valeur positive ou nulle dans TotalPrepaidAmount sans signe négatif.",
        "sample_bad_xml": "<ram:TotalPrepaidAmount>-100.00</ram:TotalPrepaidAmount>",
        "sample_fixed_xml": "<ram:TotalPrepaidAmount>100.00</ram:TotalPrepaidAmount>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00449", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FatturaElettronicaBody/DatiGenerali/DatiGeneraliDocumento/DatiRitenuta/AliquotaRitenuta", "bt_reference": "BT-118",
        "summary": "AliquotaRitenuta non coerente con la causale di pagamento specificata nel modello 770 (standard 20.00% per causale A).",
        "fix_hint": "Specificare l'aliquota di ritenuta d'acconto corretta (es. 20.00 per prestazioni professionali ordinarie).",
        "sample_bad_xml": "<AliquotaRitenuta>15.00</AliquotaRitenuta><CausalePagamento>A</CausalePagamento>",
        "sample_fixed_xml": "<AliquotaRitenuta>20.00</AliquotaRitenuta><CausalePagamento>A</CausalePagamento>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-120", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Fa/Procedura", "bt_reference": "BT-24",
        "summary": "Brak oznaczenia procedury szczególnej VAT w strukturze KSeF (wymagane 1 dla procedury marży lub samofakturowania).",
        "fix_hint": "Uzupełnij odpowiedni znacznik procedury szczególnej (np. Procedura/P_Samofakturowanie=1) w nagłówku faktury.",
        "sample_bad_xml": "<Fa><P_1>2026-12-29</P_1></Fa>",
        "sample_fixed_xml": "<Fa><P_1>2026-12-29</P_1><Procedura><P_Samofakturowanie>1</P_Samofakturowanie></Procedura></Fa>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40153", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cfdi:Emisor/@RegimenFiscal", "bt_reference": "BT-31",
        "summary": "La clave de régimen fiscal del emisor no coincide con el régimen vigente en la lista de RFC del SAT.",
        "fix_hint": "Seleccione el régimen fiscal vigente registrado en la Constancia de Situación Fiscal (ej. 601 General de Ley Personas Morales).",
        "sample_bad_xml": "<cfdi:Emisor RegimenFiscal=\"600\"/>",
        "sample_fixed_xml": "<cfdi:Emisor RegimenFiscal=\"601\"/>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2161", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ValDtls/CesVal", "bt_reference": "BT-110",
        "summary": "GST Compensation Cess amount (CesVal) exceeds calculated value based on item cess rate and quantity threshold.",
        "fix_hint": "Ensure CesVal aligns with statutory compensation cess ad valorem percentage plus non-ad valorem per-unit cess.",
        "sample_bad_xml": "<CesVal>500.00</CesVal><AssVal>1000.00</AssVal><CesRate>12.00</CesRate>",
        "sample_fixed_xml": "<CesVal>120.00</CesVal><AssVal>1000.00</AssVal><CesRate>12.00</CesRate>",
    },
    # ── High-Frequency Daily Rules: Saudi, Brazil, HIPAA, Vertex ────────
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-QR-07", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:AdditionalDocumentReference[cbc:ID='QR']/cbc:EmbeddedDocumentBinaryObject", "bt_reference": "BT-1",
        "summary": "Cryptographic invoice SHA-256 hash in TLV tag 3 does not match the canonically computed XML digest.",
        "fix_hint": "Recompute the canonical XML digest using SHA-256 excluding UBLLegions and Signature elements.",
        "sample_bad_xml": "<cbc:EmbeddedDocumentBinaryObject>[TLV tag 3 hash mismatch]</cbc:EmbeddedDocumentBinaryObject>",
        "sample_fixed_xml": "<cbc:EmbeddedDocumentBinaryObject>[TLV tag 3 with synchronized SHA-256 digest]</cbc:EmbeddedDocumentBinaryObject>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-225", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./enviNFe", "bt_reference": "BT-1",
        "summary": "Rejeição SEFAZ 225: Falha no Schema XML do lote de NF-e enviado para processamento assíncrono.",
        "fix_hint": "Validar o arquivo de lote enviNFe contra o esquema oficial enviNFe_v4.00.xsd da SEFAZ.",
        "sample_bad_xml": "<enviNFe versao=\"4.00\"><idLote>0</idLote></enviNFe>",
        "sample_fixed_xml": "<enviNFe versao=\"4.00\" xmlns=\"http://www.portalfiscal.inf.br/nfe\"><idLote>1</idLote><indSinc>0</indSinc></enviNFe>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-11", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Loop2010AA/N3/N301", "bt_reference": "BT-50",
        "summary": "HIPAA 837 health claim rejection: Billing provider physical address must not be a P.O. Box in Loop 2010AA.",
        "fix_hint": "Supply the provider's physical street address in N301 (P.O. Box addresses are prohibited for billing providers).",
        "sample_bad_xml": "N3*P.O. BOX 1234~",
        "sample_fixed_xml": "N3*100 MEDICAL CENTER WAY~",
    },
    {
        "standard_slug": "vertex-tax", "code": "VERTEX-FLEX-04", "rule_version": "9.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VertexEnvelope/QuotationRequest/LineItem/Destination/Country", "bt_reference": "BT-55",
        "summary": "Vertex O Series destination country code invalid or not conforming to ISO-3166-1 alpha-2 standard.",
        "fix_hint": "Supply a valid 2-letter uppercase ISO-3166-1 country code (e.g. US, CA, MX, GB, DE) in Destination/Country.",
        "sample_bad_xml": "<Destination><Country>USA</Country></Destination>",
        "sample_fixed_xml": "<Destination><Country>US</Country></Destination>",
    },
]


def seed_batch26() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 26 global ERP heavyweights & African statutory mandates...")
        for std in BATCH26_STANDARDS:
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
        print("Upserting Batch 26 error codes...")
        seeded_codes = 0
        for rule in BATCH26_RULES:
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
        print(f"-> {seeded_codes} Batch 26 error codes upserted.")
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

When transmitting an electronic document, ERP invoice distribution, or statutory tax voucher under the **{std_name}** framework, tax authorities, clearance portals, and financial platforms validate payload syntax against statutory business rules.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice or document generator emits invalid XML/EDI structure, fails PO line matching or tax agency rules, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
    seed_batch26()


