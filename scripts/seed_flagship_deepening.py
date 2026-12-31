#!/usr/bin/env python3
"""Phase 2 Flagship Deepening: High-Intent Schematron & Business Rules for EN 16931, Peppol BIS 3.0, and XRechnung."""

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

FLAGSHIP_RULES = [
    # ── EN 16931: Core Invoice Rules (Part 1) ────────────────────────────────
    {
        "standard_slug": "en16931", "code": "BR-05", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cbc:InvoiceTypeCode", "bt_reference": "BT-3",
        "summary": "Invoice type code missing or invalid according to UN/CEFACT code list 1001 (e.g., 380 for Commercial Invoice, 381 for Credit Note).",
        "fix_hint": "Specify a recognized UN/CEFACT 1001 invoice type code such as 380 (Commercial invoice) or 381 (Credit note) in cbc:InvoiceTypeCode.",
        "sample_bad_xml": "<cbc:InvoiceTypeCode>INV-99</cbc:InvoiceTypeCode>",
        "sample_fixed_xml": "<cbc:InvoiceTypeCode>380</cbc:InvoiceTypeCode>",
    },
    {
        "standard_slug": "en16931", "code": "BR-10", "rule_version": "2024", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cac:PartyName/cbc:Name", "bt_reference": "BT-44",
        "summary": "Buyer party legal or trade name is missing or blank in AccountingCustomerParty.",
        "fix_hint": "Provide the official legal entity name or registered trade name of the buyer under cac:AccountingCustomerParty/cac:Party/cac:PartyName/cbc:Name.",
        "sample_bad_xml": "<cac:Party><cac:PartyName><cbc:Name></cbc:Name></cac:PartyName></cac:Party>",
        "sample_fixed_xml": "<cac:Party><cac:PartyName><cbc:Name>Acme Industrial Solutions GmbH</cbc:Name></cac:PartyName></cac:Party>",
    },
    {
        "standard_slug": "en16931", "code": "BR-11", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cac:Country/cbc:IdentificationCode", "bt_reference": "BT-40",
        "summary": "Seller postal address country code is missing or not a certified ISO 3166-1 alpha-2 two-letter code.",
        "fix_hint": "Ensure the seller country code is populated with a valid two-letter ISO 3166-1 alpha-2 code (e.g., DE, FR, NL, IT).",
        "sample_bad_xml": "<cac:Country><cbc:IdentificationCode>GERMANY</cbc:IdentificationCode></cac:Country>",
        "sample_fixed_xml": "<cac:Country><cbc:IdentificationCode>DE</cbc:IdentificationCode></cac:Country>",
    },
    {
        "standard_slug": "en16931", "code": "BR-12", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cac:Country/cbc:IdentificationCode", "bt_reference": "BT-55",
        "summary": "Buyer postal address country code is missing or not a certified ISO 3166-1 alpha-2 two-letter code.",
        "fix_hint": "Ensure the buyer country code is populated with a valid two-letter ISO 3166-1 alpha-2 code (e.g., FR, BE, ES, IT).",
        "sample_bad_xml": "<cac:Country><cbc:IdentificationCode>FRANCE</cbc:IdentificationCode></cac:Country>",
        "sample_fixed_xml": "<cac:Country><cbc:IdentificationCode>FR</cbc:IdentificationCode></cac:Country>",
    },
    {
        "standard_slug": "en16931", "code": "BR-13", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:LegalMonetaryTotal/cbc:TaxExclusiveAmount", "bt_reference": "BT-109",
        "summary": "Invoice total amount without VAT (cbc:TaxExclusiveAmount) is missing or uncalculated.",
        "fix_hint": "Populate TaxExclusiveAmount equal to sum of invoice line net amounts minus document allowances plus document charges.",
        "sample_bad_xml": "<cac:LegalMonetaryTotal><cbc:LineExtensionAmount currencyID=\"EUR\">1000.00</cbc:LineExtensionAmount></cac:LegalMonetaryTotal>",
        "sample_fixed_xml": "<cac:LegalMonetaryTotal><cbc:LineExtensionAmount currencyID=\"EUR\">1000.00</cbc:LineExtensionAmount><cbc:TaxExclusiveAmount currencyID=\"EUR\">1000.00</cbc:TaxExclusiveAmount></cac:LegalMonetaryTotal>",
    },
    {
        "standard_slug": "en16931", "code": "BR-14", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:LegalMonetaryTotal/cbc:TaxInclusiveAmount", "bt_reference": "BT-112",
        "summary": "Invoice total amount with VAT (cbc:TaxInclusiveAmount) is missing in monetary totals.",
        "fix_hint": "Calculate TaxInclusiveAmount = TaxExclusiveAmount + total TaxAmount.",
        "sample_bad_xml": "<cac:LegalMonetaryTotal><cbc:TaxExclusiveAmount currencyID=\"EUR\">1000.00</cbc:TaxExclusiveAmount></cac:LegalMonetaryTotal>",
        "sample_fixed_xml": "<cac:LegalMonetaryTotal><cbc:TaxExclusiveAmount currencyID=\"EUR\">1000.00</cbc:TaxExclusiveAmount><cbc:TaxInclusiveAmount currencyID=\"EUR\">1190.00</cbc:TaxInclusiveAmount></cac:LegalMonetaryTotal>",
    },
    {
        "standard_slug": "en16931", "code": "BR-15", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:LegalMonetaryTotal/cbc:PayableAmount", "bt_reference": "BT-115",
        "summary": "Amount due for payment (cbc:PayableAmount) is missing in LegalMonetaryTotal.",
        "fix_hint": "Populate PayableAmount = TaxInclusiveAmount - PrepaidAmount + RoundingAmount.",
        "sample_bad_xml": "<cac:LegalMonetaryTotal><cbc:TaxInclusiveAmount currencyID=\"EUR\">1190.00</cbc:TaxInclusiveAmount></cac:LegalMonetaryTotal>",
        "sample_fixed_xml": "<cac:LegalMonetaryTotal><cbc:TaxInclusiveAmount currencyID=\"EUR\">1190.00</cbc:TaxInclusiveAmount><cbc:PayableAmount currencyID=\"EUR\">1190.00</cbc:PayableAmount></cac:LegalMonetaryTotal>",
    },
    {
        "standard_slug": "en16931", "code": "BR-16", "rule_version": "2024", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./cac:InvoiceLine/cac:Item/cbc:Name", "bt_reference": "BT-153",
        "summary": "Each invoice line must declare an Item Name (cac:Item/cbc:Name).",
        "fix_hint": "Add a descriptive item name for each billed product, part, or service line in cac:Item/cbc:Name.",
        "sample_bad_xml": "<cac:InvoiceLine><cac:Item><cbc:Description>Cloud Hosting</cbc:Description></cac:Item></cac:InvoiceLine>",
        "sample_fixed_xml": "<cac:InvoiceLine><cac:Item><cbc:Name>Managed Cloud Compute Tier 2</cbc:Name><cbc:Description>Cloud Hosting</cbc:Description></cac:Item></cac:InvoiceLine>",
    },
    {
        "standard_slug": "en16931", "code": "BR-21", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:InvoiceLine/cac:Price/cbc:PriceAmount", "bt_reference": "BT-146",
        "summary": "Item net price (cac:Price/cbc:PriceAmount) is missing or unpopulated on invoice line.",
        "fix_hint": "Specify the item net unit price in cbc:PriceAmount before line-level discounts.",
        "sample_bad_xml": "<cac:InvoiceLine><cbc:InvoicedQuantity unitCode=\"C62\">5</cbc:InvoicedQuantity></cac:InvoiceLine>",
        "sample_fixed_xml": "<cac:InvoiceLine><cbc:InvoicedQuantity unitCode=\"C62\">5</cbc:InvoicedQuantity><cac:Price><cbc:PriceAmount currencyID=\"EUR\">120.00</cbc:PriceAmount></cac:Price></cac:InvoiceLine>",
    },
    {
        "standard_slug": "en16931", "code": "BR-22", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:InvoiceLine/cbc:InvoicedQuantity", "bt_reference": "BT-129",
        "summary": "Invoiced quantity (cbc:InvoicedQuantity) is missing on invoice line.",
        "fix_hint": "Provide a non-zero invoiced quantity corresponding to the items or hours delivered.",
        "sample_bad_xml": "<cac:InvoiceLine><cbc:LineExtensionAmount currencyID=\"EUR\">600.00</cbc:LineExtensionAmount></cac:InvoiceLine>",
        "sample_fixed_xml": "<cac:InvoiceLine><cbc:InvoicedQuantity unitCode=\"C62\">5</cbc:InvoicedQuantity><cbc:LineExtensionAmount currencyID=\"EUR\">600.00</cbc:LineExtensionAmount></cac:InvoiceLine>",
    },
    {
        "standard_slug": "en16931", "code": "BR-23", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:InvoiceLine/cbc:InvoicedQuantity/@unitCode", "bt_reference": "BT-130",
        "summary": "Invoiced quantity unit of measure code (unitCode attribute) is missing or not in UN/ECE Recommendation 20.",
        "fix_hint": "Add a recognized UN/ECE Rec 20 unit code attribute (e.g., C62 for unit/piece, HUR for hour, KGM for kilogram, DAY for day).",
        "sample_bad_xml": "<cbc:InvoicedQuantity>10</cbc:InvoicedQuantity>",
        "sample_fixed_xml": "<cbc:InvoicedQuantity unitCode=\"C62\">10</cbc:InvoicedQuantity>",
    },

    {
        "standard_slug": "en16931", "code": "BR-24", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:InvoiceLine/cbc:LineExtensionAmount", "bt_reference": "BT-131",
        "summary": "Invoice line net amount (cbc:LineExtensionAmount) is missing.",
        "fix_hint": "Calculate and populate LineExtensionAmount = (InvoicedQuantity * (PriceAmount / BaseQuantity)) - LineAllowances + LineCharges.",
        "sample_bad_xml": "<cac:InvoiceLine><cac:Price><cbc:PriceAmount currencyID=\"EUR\">50.00</cbc:PriceAmount></cac:Price></cac:InvoiceLine>",
        "sample_fixed_xml": "<cac:InvoiceLine><cbc:LineExtensionAmount currencyID=\"EUR\">250.00</cbc:LineExtensionAmount><cac:Price><cbc:PriceAmount currencyID=\"EUR\">50.00</cbc:PriceAmount></cac:Price></cac:InvoiceLine>",
    },
    {
        "standard_slug": "en16931", "code": "BR-26", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cbc:ID", "bt_reference": "BT-151",
        "summary": "Invoice line VAT category code is missing or not a valid UN/ECE 5305 tax category identifier.",
        "fix_hint": "Assign an official tax category code: S (Standard), Z (Zero-rated), E (Exempt), AE (Reverse charge), K (Intra-EU supply), or G (Export).",
        "sample_bad_xml": "<cac:Item><cac:ClassifiedTaxCategory></cac:ClassifiedTaxCategory></cac:Item>",
        "sample_fixed_xml": "<cac:Item><cac:ClassifiedTaxCategory><cbc:ID>S</cbc:ID><cbc:Percent>19.00</cbc:Percent><cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme></cac:ClassifiedTaxCategory></cac:Item>",
    },
    {
        "standard_slug": "en16931", "code": "BR-CO-04", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxableAmount", "bt_reference": "BT-116",
        "summary": "Each VAT breakdown subtotal must contain a TaxableAmount (BT-116).",
        "fix_hint": "Sum the net amounts and net allowances/charges for this VAT category into cbc:TaxableAmount.",
        "sample_bad_xml": "<cac:TaxSubtotal><cbc:TaxAmount currencyID=\"EUR\">190.00</cbc:TaxAmount></cac:TaxSubtotal>",
        "sample_fixed_xml": "<cac:TaxSubtotal><cbc:TaxableAmount currencyID=\"EUR\">1000.00</cbc:TaxableAmount><cbc:TaxAmount currencyID=\"EUR\">190.00</cbc:TaxAmount></cac:TaxSubtotal>",
    },
    {
        "standard_slug": "en16931", "code": "BR-CO-05", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", "bt_reference": "BT-117",
        "summary": "VAT breakdown tax amount (BT-117) does not match TaxableAmount multiplied by VAT rate.",
        "fix_hint": "Compute TaxAmount = round(TaxableAmount * (VATRate / 100), 2) for the corresponding VAT subtotal.",
        "sample_bad_xml": "<cac:TaxSubtotal><cbc:TaxableAmount currencyID=\"EUR\">1000.00</cbc:TaxableAmount><cbc:TaxAmount currencyID=\"EUR\">0.00</cbc:TaxAmount></cac:TaxSubtotal>",
        "sample_fixed_xml": "<cac:TaxSubtotal><cbc:TaxableAmount currencyID=\"EUR\">1000.00</cbc:TaxableAmount><cbc:TaxAmount currencyID=\"EUR\">190.00</cbc:TaxAmount></cac:TaxSubtotal>",
    },
    {
        "standard_slug": "en16931", "code": "BR-CO-08", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:LegalMonetaryTotal/cbc:TaxExclusiveAmount", "bt_reference": "BT-109",
        "summary": "Invoice total amount without VAT does not match sum of line amounts minus allowances plus charges.",
        "fix_hint": "Reconcile TaxExclusiveAmount = sum(LineExtensionAmounts) - sum(DocumentAllowances) + sum(DocumentCharges).",
        "sample_bad_xml": "<cbc:TaxExclusiveAmount currencyID=\"EUR\">1050.00</cbc:TaxExclusiveAmount>",
        "sample_fixed_xml": "<cbc:TaxExclusiveAmount currencyID=\"EUR\">1000.00</cbc:TaxExclusiveAmount>",
    },
    {
        "standard_slug": "en16931", "code": "BR-CO-11", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:LegalMonetaryTotal/cbc:LineExtensionAmount", "bt_reference": "BT-106",
        "summary": "LegalMonetaryTotal LineExtensionAmount does not equal the arithmetic sum of invoice line net amounts.",
        "fix_hint": "Sum all individual cac:InvoiceLine/cbc:LineExtensionAmount values and populate into LegalMonetaryTotal/LineExtensionAmount.",
        "sample_bad_xml": "<cbc:LineExtensionAmount currencyID=\"EUR\">950.00</cbc:LineExtensionAmount>",
        "sample_fixed_xml": "<cbc:LineExtensionAmount currencyID=\"EUR\">1000.00</cbc:LineExtensionAmount>",
    },

    {
        "standard_slug": "en16931", "code": "BR-CO-12", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:LegalMonetaryTotal/cbc:ChargeTotalAmount", "bt_reference": "BT-108",
        "summary": "Document-level charge total (ChargeTotalAmount) does not equal the sum of header charge amounts.",
        "fix_hint": "Sum all header cac:AllowanceCharge[cbc:ChargeIndicator='true']/cbc:Amount and populate into LegalMonetaryTotal/ChargeTotalAmount.",
        "sample_bad_xml": "<cbc:ChargeTotalAmount currencyID=\"EUR\">60.00</cbc:ChargeTotalAmount>",
        "sample_fixed_xml": "<cbc:ChargeTotalAmount currencyID=\"EUR\">25.00</cbc:ChargeTotalAmount>",
    },
    {
        "standard_slug": "en16931", "code": "BR-CO-14", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./cac:LegalMonetaryTotal/cbc:AllowanceTotalAmount", "bt_reference": "BT-107",
        "summary": "Document-level allowance total (AllowanceTotalAmount) does not equal the sum of header allowance amounts.",
        "fix_hint": "Sum all header cac:AllowanceCharge[cbc:ChargeIndicator='false']/cbc:Amount and populate into LegalMonetaryTotal/AllowanceTotalAmount.",
        "sample_bad_xml": "<cbc:AllowanceTotalAmount currencyID=\"EUR\">100.00</cbc:AllowanceTotalAmount>",
        "sample_fixed_xml": "<cbc:AllowanceTotalAmount currencyID=\"EUR\">50.00</cbc:AllowanceTotalAmount>",
    },
    {
        "standard_slug": "en16931", "code": "BR-CO-17", "rule_version": "2024", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:Percent", "bt_reference": "BT-119",
        "summary": "VAT category rate (cbc:Percent) is mandatory for standard-rated (S) VAT breakdowns.",
        "fix_hint": "Populate the official statutory VAT percentage rate under cac:TaxCategory/cbc:Percent (e.g., 19.00, 20.00, 21.00).",
        "sample_bad_xml": "<cac:TaxCategory><cbc:ID>S</cbc:ID></cac:TaxCategory>",
        "sample_fixed_xml": "<cac:TaxCategory><cbc:ID>S</cbc:ID><cbc:Percent>19.00</cbc:Percent></cac:TaxCategory>",
    },

    # ── Peppol BIS 3.0: High-Intent Schematron Rules ─────────────────────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R006", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cbc:EndpointID", "bt_reference": "BT-49",
        "summary": "Buyer electronic address identifier (EndpointID, BT-49) is required for Peppol BIS 3.0 network delivery.",
        "fix_hint": "Provide the buyer Peppol EndpointID with approved ISO 6523 scheme (e.g. schemeID=\"0088\" for GLN or \"9948\" for German VAT ID).",
        "sample_bad_xml": "<cac:AccountingCustomerParty><cac:Party><cac:PartyName><cbc:Name>Buyer BV</cbc:Name></cac:PartyName></cac:Party></cac:AccountingCustomerParty>",
        "sample_fixed_xml": "<cac:AccountingCustomerParty><cac:Party><cbc:EndpointID schemeID=\"0106\">NL123456789B01</cbc:EndpointID><cac:PartyName><cbc:Name>Buyer BV</cbc:Name></cac:PartyName></cac:Party></cac:AccountingCustomerParty>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R014", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:ID", "bt_reference": "BT-84",
        "summary": "Payee financial account identifier (IBAN) is mandatory when PaymentMeansCode is credit transfer (30 or 58).",
        "fix_hint": "Provide the payee bank account IBAN without whitespace under cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:ID.",
        "sample_bad_xml": "<cac:PaymentMeans><cbc:PaymentMeansCode>30</cbc:PaymentMeansCode></cac:PaymentMeans>",
        "sample_fixed_xml": "<cac:PaymentMeans><cbc:PaymentMeansCode>30</cbc:PaymentMeansCode><cac:PayeeFinancialAccount><cbc:ID>DE89370400440532013000</cbc:ID></cac:PayeeFinancialAccount></cac:PaymentMeans>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R080", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:PaymentMeans", "bt_reference": "BT-81",
        "summary": "Only one payment means instruction is permitted when SEPA Direct Debit (code 49) is specified.",
        "fix_hint": "Ensure only a single PaymentMeans block exists containing direct debit mandate details.",
        "sample_bad_xml": "<cac:PaymentMeans><cbc:PaymentMeansCode>49</cbc:PaymentMeansCode></cac:PaymentMeans><cac:PaymentMeans><cbc:PaymentMeansCode>30</cbc:PaymentMeansCode></cac:PaymentMeans>",
        "sample_fixed_xml": "<cac:PaymentMeans><cbc:PaymentMeansCode>49</cbc:PaymentMeansCode><cac:PaymentMandate><cbc:ID>MANDATE-2026-01</cbc:ID></cac:PaymentMandate></cac:PaymentMeans>",
    },

    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R110", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:InvoiceLine/cac:Delivery/cac:DeliveryPeriod", "bt_reference": "BT-134",
        "summary": "Invoice line delivery period start date must be on or before the line delivery period end date.",
        "fix_hint": "Ensure cac:DeliveryPeriod/cbc:StartDate precedes or equals cbc:EndDate.",
        "sample_bad_xml": "<cac:DeliveryPeriod><cbc:StartDate>2026-12-15</cbc:StartDate><cbc:EndDate>2026-12-01</cbc:EndDate></cac:DeliveryPeriod>",
        "sample_fixed_xml": "<cac:DeliveryPeriod><cbc:StartDate>2026-12-01</cbc:StartDate><cbc:EndDate>2026-12-15</cbc:EndDate></cac:DeliveryPeriod>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-COMMON-R049", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cbc:EndpointID/@schemeID", "bt_reference": "BT-49-1",
        "summary": "EndpointID schemeID attribute must conform to the Peppol Policy for use of Identifiers (ISO 6523 ICD).",
        "fix_hint": "Use a valid 4-digit ICD code such as 0088 (GLN), 0192 (Norway), 9948 (Germany VAT), or 0208 (Belgium Enterprise Number).",
        "sample_bad_xml": "<cbc:EndpointID schemeID=\"VAT\">DE123456789</cbc:EndpointID>",
        "sample_fixed_xml": "<cbc:EndpointID schemeID=\"9948\">DE123456789</cbc:EndpointID>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-COMMON-R050", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:PartyLegalEntity/cbc:CompanyID/@schemeID", "bt_reference": "BT-30-1",
        "summary": "Party legal entity identifier schemeID must belong to an approved ISO 6523 ICD code list entry.",
        "fix_hint": "Specify an authorized schemeID attribute on cbc:CompanyID adhering to the CEF EAS/ICD standard code list.",
        "sample_bad_xml": "<cbc:CompanyID schemeID=\"TAX\">12345678</cbc:CompanyID>",
        "sample_fixed_xml": "<cbc:CompanyID schemeID=\"0190\">12345678</cbc:CompanyID>",
    },

    # ── XRechnung 3.0: Public Sector Procurement Rules ───────────────────────
    {
        "standard_slug": "xrechnung", "code": "BR-DE-12", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:Contact/cbc:ElectronicMail", "bt_reference": "BT-43",
        "summary": "Seller contact email address (cbc:ElectronicMail) or telephone (cbc:Telephone) is mandatory in XRechnung.",
        "fix_hint": "Provide a seller operational point of contact including a valid email address under cac:Contact/cbc:ElectronicMail.",
        "sample_bad_xml": "<cac:Contact><cbc:Name>Buchhaltung</cbc:Name></cac:Contact>",
        "sample_fixed_xml": "<cac:Contact><cbc:Name>Buchhaltung</cbc:Name><cbc:ElectronicMail>rechnung@lieferant.de</cbc:ElectronicMail><cbc:Telephone>+49 30 123456</cbc:Telephone></cac:Contact>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-14", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cbc:BuyerReference", "bt_reference": "BT-10",
        "summary": "XRechnung Leitweg-ID format invalid: must contain valid German state prefix, routing unit, and checksum.",
        "fix_hint": "Ensure BuyerReference Leitweg-ID matches the official German federal format: StatePrefix-SubUnit-CheckDigit (e.g. 04011000-12345-67).",
        "sample_bad_xml": "<cbc:BuyerReference>PO-123456</cbc:BuyerReference>",
        "sample_fixed_xml": "<cbc:BuyerReference>04011000-12345-67</cbc:BuyerReference>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-32", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:PaymentTerms/cbc:Note", "bt_reference": "BT-20",
        "summary": "Payment terms textual description or due date missing when delayed settlement terms apply.",
        "fix_hint": "Add cac:PaymentTerms/cbc:Note describing payment conditions or explicitly populate cbc:DueDate.",
        "sample_bad_xml": "<cac:PaymentTerms></cac:PaymentTerms>",
        "sample_fixed_xml": "<cac:PaymentTerms><cbc:Note>Zahlbar innerhalb von 30 Tagen netto ab Rechnungsdatum ohne Abzug.</cbc:Note></cac:PaymentTerms>",
    },
    {
        "standard_slug": "xrechnung", "code": "XR-03", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cbc:CustomizationID", "bt_reference": "BT-24",
        "summary": "XRechnung CustomizationID urn string missing the compliant KoSIT XRechnung 3.0 specification URI.",
        "fix_hint": "Set cbc:CustomizationID to urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0.",
        "sample_bad_xml": "<cbc:CustomizationID>urn:cen.eu:en16931:2017</cbc:CustomizationID>",
        "sample_fixed_xml": "<cbc:CustomizationID>urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0</cbc:CustomizationID>",
    },

]


def seed_flagship_deepening():
    print("Connecting to database...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Fetch standard IDs
        cur.execute("SELECT id, slug, display_name FROM standards WHERE slug IN ('en16931', 'peppol-bis-3', 'xrechnung');")
        standards_by_slug = {r["slug"]: r for r in cur.fetchall()}

        for s_slug in ['en16931', 'peppol-bis-3', 'xrechnung']:
            if s_slug not in standards_by_slug:
                print(f"ERROR: Standard '{s_slug}' not found in database!")
                sys.exit(1)

        print(f"Verified standards: {list(standards_by_slug.keys())}")

        # 2. Insert or update rules
        inserted_rules = 0
        for r in FLAGSHIP_RULES:
            st = standards_by_slug[r["standard_slug"]]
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
                    is_active = TRUE,
                    updated_at = now();
                """,
                (
                    st["id"],
                    r["code"],
                    r["rule_version"],
                    r["severity"],
                    r["auto_fixable"],
                    r["fix_strategy"],
                    r["target_xpath"],
                    r["bt_reference"],
                    r["summary"],
                    r["fix_hint"],
                    r["sample_bad_xml"],
                    r["sample_fixed_xml"],
                ),
            )
            inserted_rules += 1

        conn.commit()
        print(f"-> Upserted {inserted_rules} flagship rules.")

        # 3. Publish pSEO pages for all active rules of these flagship standards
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
            WHERE ec.is_active = TRUE
              AND st.slug IN ('en16931', 'peppol-bis-3', 'xrechnung');
            """
        )
        flagship_rules = cur.fetchall()

        published_pages = 0
        for r in flagship_rules:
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

When issuing electronic invoices under the **{std_name}** standard, clearance platforms, PEPPOL access points, and enterprise ERP systems validate the UBL / CII XML payload against statutory Schematron business rules.

The validation rule **`{code}`** enforces business term **`{r['bt_reference'] or 'Rule'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice generator emits invalid XML hierarchy, omits mandatory compliance fields, or produces mathematical rounding mismatches at `{r['target_xpath'] or 'document root'}`.

### Step-by-Step Remediation
1. **Locate Target XPath**: Inspect `{r['target_xpath'] or 'the target element'}` in your invoice XML.
2. **Apply Remediation**: {r['fix_hint']}
3. **Pre-Flight Validation**: Test your corrected XML with the live in-memory validator above before transmitting to production endpoints.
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
                    "question": f"Can {code} be auto-fixed by InvoiceRepair?",
                    "answer": f"Yes, InvoiceRepair applies automated {r.get('fix_strategy', 'format_cast')} remediation to recover compliant XML." if r.get("auto_fixable") else "This rule requires updating source data in your billing system or ERP before submission.",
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
        print(f"-> {published_pages} flagship pSEO pages published / refreshed.")

        # Total counts
        cur.execute("SELECT count(*) FROM standards;")
        total_st = cur.fetchone()["count"]
        cur.execute("SELECT count(*) FROM error_codes WHERE is_active = TRUE;")
        total_ec = cur.fetchone()["count"]
        cur.execute("SELECT count(*) FROM pseo_pages WHERE status = 'published';")
        total_pub = cur.fetchone()["count"]
        print(f"\nSUCCESS:")
        print(f"  Standards: {total_st}")
        print(f"  Active error codes: {total_ec}")
        print(f"  Total published pSEO pages: {total_pub}")

    conn.close()


if __name__ == "__main__":
    seed_flagship_deepening()

