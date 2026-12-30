#!/usr/bin/env python3
"""Batch 28: Global enterprise spend & FinTech AP (Concur Expense, Coupa Pay, Tipalti Approve, BILL Spend) + Pacific Island mandates (FJ, PG, WS, VU) + Core Deepening."""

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

BATCH28_STANDARDS = [
    {"slug": "sap-concur-expense", "display_name": "SAP Concur Expense (T&E Management)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "coupa-pay", "display_name": "Coupa Pay (Virtual Card & Payments)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "tipalti-procure", "display_name": "Tipalti Approve (Procure-to-Pay)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "bill-spend", "display_name": "BILL Spend & Expense (Divvy)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "fiji-frcs", "display_name": "Fiji FRCS Electronic Fiscal Device (VMS)", "country_code": "FJ", "syntax_family": "BOTH"},
    {"slug": "png-irc", "display_name": "Papua New Guinea IRC e-Tax Portal (GST)", "country_code": "PG", "syntax_family": "BOTH"},
    {"slug": "samoa-mcr", "display_name": "Samoa MCR Electronic Tax System (VAGST)", "country_code": "WS", "syntax_family": "BOTH"},
    {"slug": "vanuatu-vdo", "display_name": "Vanuatu DCIR e-Tax Services (VAT)", "country_code": "VU", "syntax_family": "BOTH"},
]

BATCH28_RULES = [
    # ── SAP Concur: Expense (T&E Management) ───────────────────────────
    {
        "standard_slug": "sap-concur-expense", "code": "CONCUR-EXP-POL-01", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ExpenseReport/ExpenseEntry/ApprovedAmount", "bt_reference": "BT-115",
        "summary": "SAP Concur Expense policy exception: individual line item claim amount exceeds statutory per diem limit.",
        "fix_hint": "Adjust claim ApprovedAmount to remain within the statutory GSA / HMRC per diem allowance rate.",
        "sample_bad_xml": "<ClaimedAmount>250.00</ClaimedAmount><PerDiemLimit>200.00</PerDiemLimit>",
        "sample_fixed_xml": "<ApprovedAmount>200.00</ApprovedAmount><PerDiemLimit>200.00</PerDiemLimit>",
    },
    {
        "standard_slug": "sap-concur-expense", "code": "CONCUR-TAX-REV-02", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./ExpenseEntry/TaxItem/TaxRateType", "bt_reference": "BT-151",
        "summary": "SAP Concur VAT reclaim failure: reclaimable tax rate category unmapped for international hospitality expense.",
        "fix_hint": "Supply the statutory VAT reclaim tax code (e.g. VAT_RECLAIMABLE_STD) mapped in Concur Tax Administration.",
        "sample_bad_xml": "<TaxRateType>UNKNOWN</TaxRateType>",
        "sample_fixed_xml": "<TaxRateType>VAT_RECLAIMABLE_STD</TaxRateType>",
    },

    # ── Coupa: Pay (Virtual Card & Payments) ───────────────────────────
    {
        "standard_slug": "coupa-pay", "code": "COUPA-PAY-BAL-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./VirtualCardTransaction/AuthorizedAmount", "bt_reference": "BT-115",
        "summary": "Coupa Pay disbursement error: virtual card pre-authorization balance does not match invoice settlement amount.",
        "fix_hint": "Recalculate AuthorizedAmount to match the net payable balance on the cleared invoice record.",
        "sample_bad_xml": "<AuthorizedAmount>1050.00</AuthorizedAmount><InvoicePayableAmount>1000.00</InvoicePayableAmount>",
        "sample_fixed_xml": "<AuthorizedAmount>1000.00</AuthorizedAmount><InvoicePayableAmount>1000.00</InvoicePayableAmount>",
    },
    # ── Tipalti: Approve (Procure-to-Pay) ──────────────────────────────
    {
        "standard_slug": "tipalti-procure", "code": "TIPALTI-APP-REQ-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./Requisition/ApprovalStatus", "bt_reference": "BT-24",
        "summary": "Tipalti Approve workflow rejection: purchase requisition approval chain incomplete or rejected by authorized delegate.",
        "fix_hint": "Obtain required departmental executive sign-off in the Tipalti Approve workflow before submitting invoice.",
        "sample_bad_xml": "{\"status\": \"REJECTED\", \"reason\": \"UNAPPROVED_DELEGATE\"}",
        "sample_fixed_xml": "{\"status\": \"APPROVED\", \"signoff_complete\": true}",
    },
    {
        "standard_slug": "tipalti-procure", "code": "TIPALTI-BUDGET-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./RequisitionLine/BudgetVariance", "bt_reference": "BT-19",
        "summary": "Tipalti Approve budget control violation: invoice line charge exceeds departmental cost center budget ceiling.",
        "fix_hint": "Adjust line amount or request a departmental budget override from the cost center financial controller.",
        "sample_bad_xml": "<LineCharge>15000.00</LineCharge><BudgetRemaining>10000.00</BudgetRemaining>",
        "sample_fixed_xml": "<LineCharge>10000.00</LineCharge><BudgetRemaining>10000.00</BudgetRemaining>",
    },

    # ── BILL: Spend & Expense (Divvy) ──────────────────────────────────
    {
        "standard_slug": "bill-spend", "code": "BILL-SPEND-BUDGET-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./SpendTransaction/BudgetAvailability", "bt_reference": "BT-19",
        "summary": "BILL Spend & Expense transaction declined: corporate card charge exceeds assigned Divvy budget funds.",
        "fix_hint": "Reallocate sufficient monthly budget funds in the BILL Spend administrator dashboard before re-authorizing.",
        "sample_bad_xml": "<TransactionAmount>850.00</TransactionAmount><AvailableBudget>500.00</AvailableBudget>",
        "sample_fixed_xml": "<TransactionAmount>500.00</TransactionAmount><AvailableBudget>500.00</AvailableBudget>",
    },
    {
        "standard_slug": "bill-spend", "code": "BILL-SYNC-TOKEN-02", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./AccountingSync/OAuthTokenStatus", "bt_reference": "BT-34",
        "summary": "BILL ERP integration failure: OAuth authorization token for accounting software synchronization expired.",
        "fix_hint": "Re-authenticate the accounting software connector (QuickBooks, NetSuite, Sage) in the BILL Settings portal.",
        "sample_bad_xml": "{\"sync_status\": \"FAILED\", \"error\": \"TOKEN_EXPIRED\"}",
        "sample_fixed_xml": "{\"sync_status\": \"SYNCED\", \"token_valid\": true}",
    },

    # ── Fiji: FRCS Electronic Fiscal Device (VMS) ──────────────────────
    {
        "standard_slug": "fiji-frcs", "code": "FJ-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VMSInvoice/Taxpayer/TIN", "bt_reference": "BT-31",
        "summary": "9-digit Taxpayer Identification Number format validation failure in Fiji Revenue and Customs Service (FRCS) register.",
        "fix_hint": "Supply the official 9-digit TIN assigned to the registered business by the Fiji Revenue and Customs Service.",
        "sample_bad_xml": "<TIN>123456</TIN>",
        "sample_fixed_xml": "<TIN>100123456</TIN>",
    },
    {
        "standard_slug": "fiji-frcs", "code": "FJ-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./VMSInvoice/Totals/VATAmount", "bt_reference": "BT-110",
        "summary": "Fiji Value Added Tax (VAT) calculation at standard 15.00% rate does not match taxable billing amount.",
        "fix_hint": "Recalculate VATAmount = round(TaxableSupplies * 0.15, 2) according to the Fiji Value Added Tax Act.",
        "sample_bad_xml": "<VATAmount>12.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>15.00</VATAmount>",
    },

    # ── Papua New Guinea: IRC e-Tax Portal (GST) ───────────────────────
    {
        "standard_slug": "png-irc", "code": "PG-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./GSTInvoice/Supplier/TIN", "bt_reference": "BT-31",
        "summary": "8-digit Taxpayer Identification Number verification check failed in Papua New Guinea IRC e-Tax database.",
        "fix_hint": "Provide the registered 8-digit TIN issued by the Internal Revenue Commission (IRC) of Papua New Guinea.",
        "sample_bad_xml": "<TIN>1234</TIN>",
        "sample_fixed_xml": "<TIN>10012345</TIN>",
    },
    {
        "standard_slug": "png-irc", "code": "PG-GST-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./GSTInvoice/Totals/GSTAmount", "bt_reference": "BT-110",
        "summary": "Papua New Guinea Goods and Services Tax (GST) calculation at statutory 10.00% rate does not reconcile with taxable supply.",
        "fix_hint": "Recalculate GSTAmount = round(TaxableValue * 0.10, 2) in accordance with the Goods and Services Tax Act of PNG.",
        "sample_bad_xml": "<GSTAmount>8.00</GSTAmount>",
        "sample_fixed_xml": "<GSTAmount>10.00</GSTAmount>",
    },
    {
        "standard_slug": "coupa-pay", "code": "COUPA-PAY-CURR-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./VirtualCardTransaction/ExchangeRateVariance", "bt_reference": "BT-111",
        "summary": "Coupa Pay cross-border payment exception: settlement currency exchange rate variance exceeds threshold.",
        "fix_hint": "Refresh the Treasury spot exchange rate in Coupa Payments before initiating international wire disbursement.",
        "sample_bad_xml": "<ExchangeRateVariance>0.08</ExchangeRateVariance><MaxVariance>0.02</MaxVariance>",
        "sample_fixed_xml": "<ExchangeRateVariance>0.01</ExchangeRateVariance><MaxVariance>0.02</MaxVariance>",
    },
    # ── Samoa: MCR Electronic Tax System (VAGST) ───────────────────────
    {
        "standard_slug": "samoa-mcr", "code": "WS-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/Seller/TIN", "bt_reference": "BT-31",
        "summary": "7-digit Tax Identification Number verification failure with Samoa Ministry of Customs and Revenue (MCR).",
        "fix_hint": "Supply the registered 7-digit TIN issued by the Samoa Ministry of Customs and Revenue.",
        "sample_bad_xml": "<TIN>1234</TIN>",
        "sample_fixed_xml": "<TIN>1001234</TIN>",
    },
    {
        "standard_slug": "samoa-mcr", "code": "WS-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Totals/VAGSTAmount", "bt_reference": "BT-110",
        "summary": "Samoa Value Added Goods and Services Tax (VAGST) calculation at statutory 15.00% rate does not match taxable billing amount.",
        "fix_hint": "Recalculate VAGSTAmount = round(TaxableSupplies * 0.15, 2) according to the Value Added Goods and Services Tax Act of Samoa.",
        "sample_bad_xml": "<VAGSTAmount>12.00</VAGSTAmount>",
        "sample_fixed_xml": "<VAGSTAmount>15.00</VAGSTAmount>",
    },

    # ── Vanuatu: DCIR e-Tax Services (VAT) ─────────────────────────────
    {
        "standard_slug": "vanuatu-vdo", "code": "VU-CTN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxInvoice/Taxpayer/CTN", "bt_reference": "BT-31",
        "summary": "Customs and Tax Number (CTN) 8-digit format verification error in Vanuatu DCIR e-Tax registry.",
        "fix_hint": "Provide the official 8-digit CTN issued by the Vanuatu Department of Customs and Inland Revenue.",
        "sample_bad_xml": "<CTN>1234</CTN>",
        "sample_fixed_xml": "<CTN>10012345</CTN>",
    },
    {
        "standard_slug": "vanuatu-vdo", "code": "VU-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./TaxInvoice/Totals/VATAmount", "bt_reference": "BT-110",
        "summary": "Vanuatu Value Added Tax calculation at statutory 15.00% rate does not balance with taxable supplies.",
        "fix_hint": "Recalculate VATAmount = round(TaxableSupplies * 0.15, 2) in accordance with the Value Added Tax Act of Vanuatu.",
        "sample_bad_xml": "<VATAmount>12.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>15.00</VATAmount>",
    },

    # ── High-Frequency Daily Rules: Peppol & Germany Deepening ─────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R031", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:InvoiceLine/cac:Item/cbc:Name", "bt_reference": "BT-153",
        "summary": "Item name (BT-153) must be non-empty and describe the specific goods or service delivered.",
        "fix_hint": "Specify a clear, descriptive item name under cac:InvoiceLine/cac:Item/cbc:Name.",
        "sample_bad_xml": "<cac:Item><cbc:Name/></cac:Item>",
        "sample_fixed_xml": "<cac:Item><cbc:Name>Enterprise Cloud Subscription Service</cbc:Name></cac:Item>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R032", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cbc:ID", "bt_reference": "BT-151",
        "summary": "Each invoice line item must assert an item tax category code (BT-151) matching document-level tax breakdown.",
        "fix_hint": "Provide statutory tax category code (e.g. S, Z, E, AE) under ClassifiedTaxCategory/ID.",
        "sample_bad_xml": "<cac:Item><cac:ClassifiedTaxCategory/></cac:Item>",
        "sample_fixed_xml": "<cac:Item><cac:ClassifiedTaxCategory><cbc:ID>S</cbc:ID><cbc:Percent>20.00</cbc:Percent></cac:ClassifiedTaxCategory></cac:Item>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-17", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:Delivery/cbc:ActualDeliveryDate", "bt_reference": "BT-72",
        "summary": "German XRechnung rule BR-DE-17: Actual delivery date (BT-72) must not occur in the future beyond clock skew.",
        "fix_hint": "Set ActualDeliveryDate to the actual date goods were dispatched or delivered (ActualDeliveryDate <= IssueDate).",
        "sample_bad_xml": "<cac:Delivery><cbc:ActualDeliveryDate>2099-12-31</cbc:ActualDeliveryDate></cac:Delivery>",
        "sample_fixed_xml": "<cac:Delivery><cbc:ActualDeliveryDate>2026-12-29</cbc:ActualDeliveryDate></cac:Delivery>",
    },
    # ── High-Frequency Daily Rules: France, Italy, Poland, Mexico, India 
    {
        "standard_slug": "factur-x", "code": "FX-ITEM-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./ram:IncludedSupplyChainTradeLineItem/ram:SpecifiedTradeProduct/ram:DesignatedProductClassification/ram:ClassCode", "bt_reference": "BT-158",
        "summary": "Code de classification du produit (ClassCode) obligatoire pour les marchés publics et la commande publique.",
        "fix_hint": "Fournissez le code de classification de l'article (ex: code CPV ou nomenclature douanière) dans ClassCode.",
        "sample_bad_xml": "<ram:DesignatedProductClassification/>",
        "sample_fixed_xml": "<ram:DesignatedProductClassification><ram:ClassCode listID=\"CPV\">72200000</ram:ClassCode></ram:DesignatedProductClassification>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00451", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./FatturaElettronicaBody/DatiGenerali/DatiGeneraliDocumento/DatiRitenuta/TipoRitenuta", "bt_reference": "BT-118",
        "summary": "DatiRitenuta presente nella fattura elettronica SDI ma TipoRitenuta non valorizzato o nullo.",
        "fix_hint": "Specificare TipoRitenuta impostato a RT01 (persone fisiche) o RT02 (persone giuridiche) nel blocco DatiRitenuta.",
        "sample_bad_xml": "<DatiRitenuta><ImportoRitenuta>200.00</ImportoRitenuta></DatiRitenuta>",
        "sample_fixed_xml": "<DatiRitenuta><TipoRitenuta>RT01</TipoRitenuta><ImportoRitenuta>200.00</ImportoRitenuta></DatiRitenuta>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-124", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Naglowek/KodWaluty", "bt_reference": "BT-5",
        "summary": "Nieprawidłowy kod waluty w węźle Naglowek dla krajowej procedury samofakturowania w systemie KSeF (wymagany PLN).",
        "fix_hint": "Użyj kodu waluty PLN dla krajowych rozliczeń VAT w procedurze samofakturowania.",
        "sample_bad_xml": "<KodWaluty>XXX</KodWaluty>",
        "sample_fixed_xml": "<KodWaluty>PLN</KodWaluty>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40155", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cfdi:Conceptos/cfdi:Concepto/@ClaveProdServ", "bt_reference": "BT-158",
        "summary": "En comprobantes con complemento de Nómina, el atributo ClaveProdServ debe ser exactamente '84111505' (Servicios de nómina).",
        "fix_hint": "Fijar ClaveProdServ='84111505' para todos los conceptos de comprobantes fiscales de nómina.",
        "sample_bad_xml": "<cfdi:Concepto ClaveProdServ=\"81111508\"/>",
        "sample_fixed_xml": "<cfdi:Concepto ClaveProdServ=\"84111505\"/>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2163", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ItemList/Discount", "bt_reference": "BT-147",
        "summary": "Item-level discount amount (Discount) cannot exceed the gross line value (UnitPrice * Qty) in IRP payload.",
        "fix_hint": "Ensure line item Discount is less than or equal to round(UnitPrice * Qty, 2).",
        "sample_bad_xml": "<UnitPrice>100.00</UnitPrice><Qty>1</Qty><Discount>150.00</Discount>",
        "sample_fixed_xml": "<UnitPrice>100.00</UnitPrice><Qty>1</Qty><Discount>20.00</Discount>",
    },
    # ── High-Frequency Daily Rules: Saudi, Brazil, HIPAA, Sovos ────────
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-QR-09", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AdditionalDocumentReference[cbc:ID='QR']/cbc:EmbeddedDocumentBinaryObject", "bt_reference": "BT-1",
        "summary": "Cryptographic QR code issue timestamp in Tag 3 must explicitly declare UTC offset or local timezone designator (+03:00).",
        "fix_hint": "Format Tag 3 timestamp as ISO 8601 with timezone suffix (e.g. YYYY-MM-DDTHH:MM:SS+03:00 or YYYY-MM-DDTHH:MM:SSZ).",
        "sample_bad_xml": "<cbc:EmbeddedDocumentBinaryObject>[QR Tag 3 timestamp without timezone offset]</cbc:EmbeddedDocumentBinaryObject>",
        "sample_fixed_xml": "<cbc:EmbeddedDocumentBinaryObject>[QR Tag 3 timestamp with +03:00 offset]</cbc:EmbeddedDocumentBinaryObject>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-232", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./infNFe/dest/IE", "bt_reference": "BT-48",
        "summary": "Rejeição SEFAZ 232: Inscrição Estadual (IE) do destinatário não informada para UF que exige a identificação do contribuinte.",
        "fix_hint": "Informar a Inscrição Estadual ou indicar 'ISENTO' quando o destinatário for desobrigado pela legislação estadual.",
        "sample_bad_xml": "<dest><UF>MG</UF></dest>",
        "sample_fixed_xml": "<dest><UF>MG</UF><IE>ISENTO</IE></dest>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-13", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Loop2310D/NM1/NM109", "bt_reference": "BT-31",
        "summary": "HIPAA 837 claim error: Supervising provider NPI missing or invalid in Loop 2310D NM1 segment for mid-level provider billing.",
        "fix_hint": "Supply the supervising physician's statutory 10-digit NPI in Loop 2310D NM109 when supervision applies.",
        "sample_bad_xml": "NM1*DQ*1*PHYSICIAN*****XX*~",
        "sample_fixed_xml": "NM1*DQ*1*PHYSICIAN*****XX*1928374650~",
    },
    {
        "standard_slug": "sovos-compliance", "code": "SOVOS-TAX-04", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TaxDocument/DeliveryAddress/Latitude", "bt_reference": "BT-55",
        "summary": "Sovos indirect tax engine exception: precise latitude/longitude coordinates required for unincorporated tax district.",
        "fix_hint": "Provide valid WGS84 decimal latitude and longitude coordinates for special tax assessment zones.",
        "sample_bad_xml": "<DeliveryAddress><PostalCode>99999</PostalCode></DeliveryAddress>",
        "sample_fixed_xml": "<DeliveryAddress><PostalCode>99999</PostalCode><Latitude>37.7749</Latitude><Longitude>-122.4194</Longitude></DeliveryAddress>",
    },
]


def seed_batch28() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 28 spend & FinTech AP engines & Pacific Island mandates...")
        for std in BATCH28_STANDARDS:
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
        print("Upserting Batch 28 error codes...")
        seeded_codes = 0
        for rule in BATCH28_RULES:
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
        print(f"-> {seeded_codes} Batch 28 error codes upserted.")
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

When transmitting an electronic document, expense report, or statutory tax voucher under the **{std_name}** framework, tax authorities, clearance hubs, and financial platforms validate payload syntax against statutory business rules.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice or document generator emits invalid XML/JSON structure, fails budget authorization thresholds, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
    seed_batch28()


