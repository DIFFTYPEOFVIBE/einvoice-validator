#!/usr/bin/env python3
"""Batch 30: Crossing 1,000 URLs Milestone — Enterprise spend & sourcing (Concur Travel, Coupa Sourcing, Tipalti Card, BILL AR) + East/Central African mandates (UG, TZ, RW, CD) + Core Deepening."""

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

BATCH30_STANDARDS = [
    {"slug": "concur-travel", "display_name": "SAP Concur Travel (GDS & Booking Engine)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "coupa-sourcing", "display_name": "Coupa Sourcing & Contract Management", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "tipalti-card", "display_name": "Tipalti Card (Commercial Purchasing)", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "bill-ar", "display_name": "BILL Accounts Receivable & Payments", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "ura-uganda", "display_name": "Uganda URA EFRIS Electronic Invoicing", "country_code": "UG", "syntax_family": "BOTH"},
    {"slug": "tra-tanzania", "display_name": "Tanzania TRA VFD / EFDMS e-Tax", "country_code": "TZ", "syntax_family": "BOTH"},
    {"slug": "rra-rwanda", "display_name": "Rwanda RRA Electronic Billing Machine (EBM)", "country_code": "RW", "syntax_family": "BOTH"},
    {"slug": "dgi-drc", "display_name": "DR Congo DGI Facturation Électronique", "country_code": "CD", "syntax_family": "BOTH"},
]

BATCH30_RULES = [
    # ── SAP Concur: Travel (GDS & Booking Engine) ──────────────────────
    {
        "standard_slug": "concur-travel", "code": "CONCUR-GDS-PNR-01", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TravelReservation/PassengerNameRecord", "bt_reference": "BT-13",
        "summary": "SAP Concur Travel GDS booking error: 6-character PNR record locator unlinked or expired in Sabre/Amadeus.",
        "fix_hint": "Supply the active 6-character alphanumeric PNR record locator under PassengerNameRecord.",
        "sample_bad_xml": "<PassengerNameRecord>12345</PassengerNameRecord>",
        "sample_fixed_xml": "<PassengerNameRecord>XYZ89A</PassengerNameRecord>",
    },
    {
        "standard_slug": "concur-travel", "code": "CONCUR-AIR-TAX-02", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./AirTicket/AirportTaxes/PassengerFacilityCharge", "bt_reference": "BT-110",
        "summary": "SAP Concur airline ticket tax calculation error: Passenger Facility Charge (PFC) breakdown unmapped.",
        "fix_hint": "Provide statutory PFC and US domestic transportation tax segments in the airline billing payload.",
        "sample_bad_xml": "<AirportTaxes/>",
        "sample_fixed_xml": "<AirportTaxes><PassengerFacilityCharge>4.50</PassengerFacilityCharge><SegmentTax>12.00</SegmentTax></AirportTaxes>",
    },

    # ── Coupa: Sourcing & Contract Management ──────────────────────────
    {
        "standard_slug": "coupa-sourcing", "code": "COUPA-CONTRACT-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ContractLine/RateCardPricing", "bt_reference": "BT-146",
        "summary": "Coupa Sourcing price compliance error: invoice line price exceeds contracted rate card ceiling tier.",
        "fix_hint": "Align line item unit pricing with the active master contract rate card tier in Coupa Sourcing.",
        "sample_bad_xml": "<LinePrice>250.00</LinePrice><ContractCeiling>200.00</ContractCeiling>",
        "sample_fixed_xml": "<LinePrice>200.00</LinePrice><ContractCeiling>200.00</ContractCeiling>",
    },
    # ── Tipalti: Card (Commercial Purchasing) ──────────────────────────
    {
        "standard_slug": "tipalti-card", "code": "TIPALTI-CARD-MCC-01", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./CardTransaction/MerchantCategoryCode", "bt_reference": "BT-24",
        "summary": "Tipalti Card policy decline: Merchant Category Code (MCC) restricted by commercial purchasing card policy.",
        "fix_hint": "Request a temporary policy exception or use standard AP electronic funds transfer for restricted merchant categories.",
        "sample_bad_xml": "{\"status\": \"DECLINED\", \"reason\": \"RESTRICTED_MCC_7995\"}",
        "sample_fixed_xml": "{\"status\": \"APPROVED\", \"mcc_cleared\": true}",
    },
    {
        "standard_slug": "tipalti-card", "code": "TIPALTI-SETTLE-02", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./CardTransaction/SettlementStatus", "bt_reference": "BT-115",
        "summary": "Tipalti Card settlement error: virtual corporate card multi-currency clearance authorization timeout.",
        "fix_hint": "Verify card issuing bank network availability and re-issue the virtual settlement token in Tipalti.",
        "sample_bad_xml": "<SettlementStatus>NETWORK_TIMEOUT</SettlementStatus>",
        "sample_fixed_xml": "<SettlementStatus>SETTLED</SettlementStatus>",
    },

    # ── BILL: Accounts Receivable & Payments ───────────────────────────
    {
        "standard_slug": "bill-ar", "code": "BILL-AR-INVOICE-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./ARInvoice/PaymentLinkStatus", "bt_reference": "BT-81",
        "summary": "BILL Accounts Receivable portal error: customer automated payment link token expired or account blocked.",
        "fix_hint": "Regenerate a secure payment link token and verify customer credit terms in the BILL AR console.",
        "sample_bad_xml": "<PaymentLinkStatus>EXPIRED</PaymentLinkStatus>",
        "sample_fixed_xml": "<PaymentLinkStatus>ACTIVE</PaymentLinkStatus>",
    },
    {
        "standard_slug": "bill-ar", "code": "BILL-AR-FEE-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ARInvoice/MerchantSurchargeFee", "bt_reference": "BT-108",
        "summary": "BILL AR merchant surcharge fee calculation variance exceeds statutory credit card surcharge ceiling.",
        "fix_hint": "Recalculate MerchantSurchargeFee = round(InvoiceTotal * SurchargeRate, 2) not exceeding statutory limits.",
        "sample_bad_xml": "<MerchantSurchargeFee>45.00</MerchantSurchargeFee><MaxFee>30.00</MaxFee>",
        "sample_fixed_xml": "<MerchantSurchargeFee>30.00</MerchantSurchargeFee><MaxFee>30.00</MaxFee>",
    },

    # ── Uganda: URA EFRIS Electronic Invoicing ─────────────────────────
    {
        "standard_slug": "ura-uganda", "code": "UG-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Invoice/Seller/TIN", "bt_reference": "BT-31",
        "summary": "10-digit Tax Identification Number (TIN) validation error in Uganda Revenue Authority (URA) EFRIS database.",
        "fix_hint": "Supply the official 10-digit TIN assigned to the registered business by the Uganda Revenue Authority.",
        "sample_bad_xml": "<TIN>12345678</TIN>",
        "sample_fixed_xml": "<TIN>1001234567</TIN>",
    },
    {
        "standard_slug": "ura-uganda", "code": "UG-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Invoice/Totals/TotalVAT", "bt_reference": "BT-110",
        "summary": "Uganda Value Added Tax calculation at statutory 18.00% standard rate does not match taxable billing amount.",
        "fix_hint": "Recalculate TotalVAT = round(TaxableValue * 0.18, 2) in accordance with the Value Added Tax Act of Uganda.",
        "sample_bad_xml": "<TotalVAT>15.00</TotalVAT>",
        "sample_fixed_xml": "<TotalVAT>18.00</TotalVAT>",
    },

    # ── Tanzania: TRA VFD / EFDMS e-Tax ────────────────────────────────
    {
        "standard_slug": "tra-tanzania", "code": "TZ-TIN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./EFDReceipt/Seller/TIN", "bt_reference": "BT-31",
        "summary": "9-digit Taxpayer Identification Number verification failure in Tanzania Revenue Authority (TRA) register.",
        "fix_hint": "Provide the registered 9-digit TIN issued by the Tanzania Revenue Authority for fiscal device registration.",
        "sample_bad_xml": "<TIN>123456</TIN>",
        "sample_fixed_xml": "<TIN>100123456</TIN>",
    },
    {
        "standard_slug": "tra-tanzania", "code": "TZ-VAT-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./EFDReceipt/Totals/VATAmount", "bt_reference": "BT-110",
        "summary": "Tanzanian Value Added Tax calculation at statutory 18.00% rate does not reconcile with taxable consideration.",
        "fix_hint": "Recalculate VATAmount = round(TaxableSupplies * 0.18, 2) according to the Value Added Tax Act of Tanzania.",
        "sample_bad_xml": "<VATAmount>15.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>18.00</VATAmount>",
    },
    {
        "standard_slug": "coupa-sourcing", "code": "COUPA-TIER-DISC-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ContractLine/VolumeTierDiscount", "bt_reference": "BT-147",
        "summary": "Coupa Sourcing rebate discrepancy: cumulative purchase volume qualifies for higher contracted discount tier.",
        "fix_hint": "Apply the mandatory volume discount percentage (e.g. 5% rebate tier) agreed in master sourcing contract.",
        "sample_bad_xml": "<VolumeTierDiscount>0.00</VolumeTierDiscount><EligibleRebate>5.00</EligibleRebate>",
        "sample_fixed_xml": "<VolumeTierDiscount>5.00</VolumeTierDiscount><EligibleRebate>5.00</EligibleRebate>",
    },
    # ── Rwanda: RRA Electronic Billing Machine (EBM) ───────────────────
    {
        "standard_slug": "rra-rwanda", "code": "RW-TIN-01", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./EBMInvoice/Taxpayer/TIN", "bt_reference": "BT-31",
        "summary": "9-digit Taxpayer Identification Number verification error in Rwanda Revenue Authority (RRA) EBM database.",
        "fix_hint": "Supply the registered 9-digit TIN assigned by the Rwanda Revenue Authority to the VAT-registered taxpayer.",
        "sample_bad_xml": "<TIN>123456</TIN>",
        "sample_fixed_xml": "<TIN>100123456</TIN>",
    },
    {
        "standard_slug": "rra-rwanda", "code": "RW-VAT-05", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./EBMInvoice/Summary/VATAmount", "bt_reference": "BT-110",
        "summary": "Rwanda Value Added Tax calculation at statutory 18.00% standard rate does not balance with taxable supplies.",
        "fix_hint": "Recalculate VATAmount = round(TaxableValue * 0.18, 2) in accordance with the Rwanda Value Added Tax Law.",
        "sample_bad_xml": "<VATAmount>15.00</VATAmount>",
        "sample_fixed_xml": "<VATAmount>18.00</VATAmount>",
    },

    # ── DR Congo: DGI Facturation Électronique (TVA) ────────────────────
    {
        "standard_slug": "dgi-drc", "code": "CD-NIF-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FactureFiscale/Contribuable/NIF", "bt_reference": "BT-31",
        "summary": "Numéro d'Impôt Fiscale (NIF) validation failure with Direction Générale des Impôts (DGI) of DR Congo.",
        "fix_hint": "Provide the official alphanumeric NIF format issued by the DGI of the Democratic Republic of Congo.",
        "sample_bad_xml": "<NIF>12345</NIF>",
        "sample_fixed_xml": "<NIF>A0101234Z</NIF>",
    },
    {
        "standard_slug": "dgi-drc", "code": "CD-TVA-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./FactureFiscale/Totaux/MontantTVA", "bt_reference": "BT-110",
        "summary": "Taxe sur la Valeur Ajoutée (TVA) calculation at statutory 16.00% rate does not reconcile with taxable consideration.",
        "fix_hint": "Recalculate MontantTVA = round(BaseImposable * 0.16, 2) according to the Tax Code of the DR Congo.",
        "sample_bad_xml": "<MontantTVA>14.00</MontantTVA>",
        "sample_fixed_xml": "<MontantTVA>16.00</MontantTVA>",
    },

    # ── High-Frequency Daily Rules: Peppol & Germany Deepening ─────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R041", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:InvoiceLine/cac:AllowanceCharge[cbc:ChargeIndicator='false']/cbc:MultiplierFactorNumeric", "bt_reference": "BT-138",
        "summary": "Invoice line allowance percentage multiplier (BT-138) must be non-negative and not exceed 100%.",
        "fix_hint": "Set MultiplierFactorNumeric to a positive percentage between 0 and 100 on invoice line allowances.",
        "sample_bad_xml": "<cac:AllowanceCharge><cbc:MultiplierFactorNumeric>-5.0</cbc:MultiplierFactorNumeric></cac:AllowanceCharge>",
        "sample_fixed_xml": "<cac:AllowanceCharge><cbc:MultiplierFactorNumeric>5.0</cbc:MultiplierFactorNumeric></cac:AllowanceCharge>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R042", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:InvoiceLine/cac:AllowanceCharge[cbc:ChargeIndicator='true']/cbc:MultiplierFactorNumeric", "bt_reference": "BT-143",
        "summary": "Invoice line charge percentage multiplier (BT-143) must be non-negative and not exceed 100%.",
        "fix_hint": "Set MultiplierFactorNumeric to a positive percentage between 0 and 100 on invoice line charges.",
        "sample_bad_xml": "<cac:AllowanceCharge><cbc:MultiplierFactorNumeric>-2.0</cbc:MultiplierFactorNumeric></cac:AllowanceCharge>",
        "sample_fixed_xml": "<cac:AllowanceCharge><cbc:MultiplierFactorNumeric>2.0</cbc:MultiplierFactorNumeric></cac:AllowanceCharge>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R043", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AllowanceCharge[cbc:ChargeIndicator='false']/cbc:AllowanceChargeReason", "bt_reference": "BT-97",
        "summary": "Document-level allowance reason (BT-97) or reason code (BT-98) must be specified when an allowance is applied.",
        "fix_hint": "Provide a descriptive text reason in AllowanceChargeReason or statutory UNCL 5189 code in AllowanceChargeReasonCode.",
        "sample_bad_xml": "<cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator><cbc:Amount currencyID=\"EUR\">20.00</cbc:Amount></cac:AllowanceCharge>",
        "sample_fixed_xml": "<cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator><cbc:AllowanceChargeReason>Early settlement discount</cbc:AllowanceChargeReason><cbc:Amount currencyID=\"EUR\">20.00</cbc:Amount></cac:AllowanceCharge>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R046", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AllowanceCharge[cbc:ChargeIndicator='true']/cbc:AllowanceChargeReason", "bt_reference": "BT-104",
        "summary": "Document-level charge reason (BT-104) must be specified when a document-level charge is applied.",
        "fix_hint": "Supply the charge reason description in cac:AllowanceCharge/cbc:AllowanceChargeReason.",
        "sample_bad_xml": "<cac:AllowanceCharge><cbc:ChargeIndicator>true</cbc:ChargeIndicator><cbc:Amount currencyID=\"EUR\">10.00</cbc:Amount></cac:AllowanceCharge>",
        "sample_fixed_xml": "<cac:AllowanceCharge><cbc:ChargeIndicator>true</cbc:ChargeIndicator><cbc:AllowanceChargeReason>Logistics handling surcharge</cbc:AllowanceChargeReason><cbc:Amount currencyID=\"EUR\">10.00</cbc:Amount></cac:AllowanceCharge>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-20", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AdditionalDocumentReference/cbc:DocumentTypeCode", "bt_reference": "BT-18",
        "summary": "German XRechnung rule BR-DE-20: Additional supporting document reference must assert a valid document type code.",
        "fix_hint": "Specify valid document type code (e.g. 130 for invoice data sheet, 916 for related document) under AdditionalDocumentReference.",
        "sample_bad_xml": "<cac:AdditionalDocumentReference><cbc:ID>DOC-01</cbc:ID></cac:AdditionalDocumentReference>",
        "sample_fixed_xml": "<cac:AdditionalDocumentReference><cbc:ID>DOC-01</cbc:ID><cbc:DocumentTypeCode>130</cbc:DocumentTypeCode></cac:AdditionalDocumentReference>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-21", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cbc:BuyerReference", "bt_reference": "BT-10",
        "summary": "German XRechnung rule BR-DE-21: Buyer reference Leitweg-ID mandatory on electronic credit notes (CreditNote / Gutschrift).",
        "fix_hint": "Supply the buyer's statutory Leitweg-ID under cbc:BuyerReference on credit notes transmitted to German public entities.",
        "sample_bad_xml": "<CreditNote xmlns=\"urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2\"/>",
        "sample_fixed_xml": "<CreditNote xmlns=\"urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2\"><cbc:BuyerReference>04011000-12345-06</cbc:BuyerReference></CreditNote>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-22", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:Contact/cbc:ElectronicMail", "bt_reference": "BT-43",
        "summary": "German XRechnung rule BR-DE-22: Seller contact email address must comply with standard RFC 5322 syntax.",
        "fix_hint": "Provide a valid email address conforming to user@domain.tld in Party/Contact/ElectronicMail.",
        "sample_bad_xml": "<cac:Contact><cbc:ElectronicMail>buchhaltung@</cbc:ElectronicMail></cac:Contact>",
        "sample_fixed_xml": "<cac:Contact><cbc:ElectronicMail>buchhaltung@lieferant.de</cbc:ElectronicMail></cac:Contact>",
    },
    # ── High-Frequency Daily Rules: France, Italy, Poland ──────────────
    {
        "standard_slug": "factur-x", "code": "FX-DELIV-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./ram:ApplicableHeaderTradeDelivery/ram:ShipToTradeParty/ram:PostalTradeAddress", "bt_reference": "BT-75",
        "summary": "Adresse du lieu de livraison (PostalTradeAddress) obligatoire lorsque le lieu de livraison diffère de l'acheteur.",
        "fix_hint": "Renseignez le code postal et la ville de livraison dans ShipToTradeParty/PostalTradeAddress.",
        "sample_bad_xml": "<ram:ShipToTradeParty/>",
        "sample_fixed_xml": "<ram:ShipToTradeParty><ram:PostalTradeAddress><ram:PostcodeCode>69001</ram:PostcodeCode><ram:CityName>Lyon</ram:CityName><ram:CountryID>FR</ram:CountryID></ram:PostalTradeAddress></ram:ShipToTradeParty>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-VAT-03", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ram:ApplicableHeaderTradeAgreement/ram:SellerTradeParty/ram:SpecifiedTaxRegistration/ram:ID[@schemeID='VA']", "bt_reference": "BT-31",
        "summary": "Numéro de TVA intracommunautaire du vendeur invalide pour la France (doit débuter par FR suivi de 11 caractères).",
        "fix_hint": "Fournissez le numéro de TVA au format FRXXXXXXXXXXX conforme à la clé de contrôle de l'administration fiscale.",
        "sample_bad_xml": "<ram:ID schemeID=\"VA\">FR12345</ram:ID>",
        "sample_fixed_xml": "<ram:ID schemeID=\"VA\">FR12345678901</ram:ID>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00453", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FatturaElettronicaHeader/DatiTrasmissione/PECDestinatario", "bt_reference": "BT-49",
        "summary": "CodiceDestinatario e PECDestinatario entrambi valorizzati in modo incompatibile nel tracciato SDI.",
        "fix_hint": "Impostare CodiceDestinatario a '0000000' quando si specifica l'indirizzo PECDestinatario per recapito via posta certificata.",
        "sample_bad_xml": "<CodiceDestinatario>SUBM123</CodiceDestinatario><PECDestinatario>cliente@pec.it</PECDestinatario>",
        "sample_fixed_xml": "<CodiceDestinatario>0000000</CodiceDestinatario><PECDestinatario>cliente@pec.it</PECDestinatario>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-128", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Fa/P_16", "bt_reference": "BT-24",
        "summary": "Brak wymaganego znacznika metody kasowej P_16 dla podatnika stosującego kasową metodę rozliczania podatku VAT.",
        "fix_hint": "Ustaw pole P_16 na wartość 1 (metoda kasowa) w sekcji Fa faktury KSeF.",
        "sample_bad_xml": "<Fa><P_1>2026-12-29</P_1></Fa>",
        "sample_fixed_xml": "<Fa><P_1>2026-12-29</P_1><P_16>1</P_16></Fa>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-130", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Podmiot3/Rola", "bt_reference": "BT-34",
        "summary": "Brak określonej roli podmiotu trzeciego (Podmiot3/Rola) dla faktury wystawianej przez faktora lub przedstawiciela podatkowego.",
        "fix_hint": "Określ rolę podmiotu trzeciego w polu Podmiot3/Rola (np. 1 dla faktora, 2 dla płatnika, 3 dla przedstawiciela).",
        "sample_bad_xml": "<Podmiot3><DaneIdentyfikacyjne><NIP>5250000000</NIP></DaneIdentyfikacyjne></Podmiot3>",
        "sample_fixed_xml": "<Podmiot3><Rola>1</Rola><DaneIdentyfikacyjne><NIP>5250000000</NIP></DaneIdentyfikacyjne></Podmiot3>",
    },
    # ── High-Frequency Daily Rules: Mexico, India, Saudi, Brazil, HIPAA, Enterprise ───
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40157", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cfdi:Conceptos/cfdi:Concepto/@ClaveUnidad", "bt_reference": "BT-130",
        "summary": "La clave ClaveUnidad no es consistente con el tipo de bien o servicio amparado en el concepto fiscal.",
        "fix_hint": "Utilizar la clave de unidad de medida aplicable según el catálogo c_ClaveUnidad del SAT (ej. E48 para servicios).",
        "sample_bad_xml": "<cfdi:Concepto ClaveProdServ=\"84111505\" ClaveUnidad=\"KGM\"/>",
        "sample_fixed_xml": "<cfdi:Concepto ClaveProdServ=\"84111505\" ClaveUnidad=\"ACT\"/>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2165", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./BuyerDtls/Pos", "bt_reference": "BT-48",
        "summary": "Place of Supply (Pos) cannot be state code '96' (Other Territory) for domestic B2B registered recipient supply.",
        "fix_hint": "Provide a valid 2-digit Indian State Code (01 to 38) matching the buyer's registered GSTIN state in Pos.",
        "sample_bad_xml": "<Gstin>27AAPFU0939F1ZV</Gstin><Pos>96</Pos>",
        "sample_fixed_xml": "<Gstin>27AAPFU0939F1ZV</Gstin><Pos>27</Pos>",
    },
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-QR-11", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cbc:TaxExemptionReason", "bt_reference": "BT-120",
        "summary": "Invoice line item tax exemption reason text must be populated when zero-rated (Z) or exempt (E) tax category is applied.",
        "fix_hint": "Supply the statutory Arabic or English VAT exemption reason in ClassifiedTaxCategory/TaxExemptionReason.",
        "sample_bad_xml": "<cac:ClassifiedTaxCategory><cbc:ID>Z</cbc:ID><cbc:Percent>0.00</cbc:Percent></cac:ClassifiedTaxCategory>",
        "sample_fixed_xml": "<cac:ClassifiedTaxCategory><cbc:ID>Z</cbc:ID><cbc:Percent>0.00</cbc:Percent><cbc:TaxExemptionReason>Zero-rated qualified medical supplies</cbc:TaxExemptionReason></cac:ClassifiedTaxCategory>",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-236", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./infNFe/@Id", "bt_reference": "BT-1",
        "summary": "Rejeição SEFAZ 236: Chave de Acesso com dígito verificador inválido no atributo Id da NF-e.",
        "fix_hint": "Recalcular o dígito verificador da chave de acesso de 44 dígitos através do algoritmo módulo 11 ponderado de 2 a 9.",
        "sample_bad_xml": "<infNFe Id=\"NFe35261200000000000000550010000000011000000000\"/>",
        "sample_fixed_xml": "<infNFe Id=\"NFe35261200000000000000550010000000011000000008\"/>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-15", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Loop2300/CLM/CLM05-3", "bt_reference": "BT-24",
        "summary": "HIPAA 837 health claim rejection: Claim frequency type code missing or invalid in Loop 2300 CLM05-3.",
        "fix_hint": "Specify claim frequency code (1 for original admission, 7 for replacement, 8 for void) in CLM05-3.",
        "sample_bad_xml": "CLM*CLAIM-01*150.00***11:B:*Y*A*Y*Y~",
        "sample_fixed_xml": "CLM*CLAIM-01*150.00***11:B:1*Y*A*Y*Y~",
    },
    {
        "standard_slug": "vertex-tax", "code": "VERTEX-TAX-05", "rule_version": "9.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./VertexEnvelope/QuotationRequest/LineItem/Taxes/Tax/CalculatedTax", "bt_reference": "BT-110",
        "summary": "Vertex O Series calculation exception: multi-tier tax calculation failed for mixed hardware and SaaS bundle.",
        "fix_hint": "Apply unbundled pricing allocations to hardware tangible property and digital SaaS software line items.",
        "sample_bad_xml": "<CalculatedTax>0.00</CalculatedTax><TaxStructure>BUNDLED</TaxStructure>",
        "sample_fixed_xml": "<CalculatedTax>72.50</CalculatedTax><TaxStructure>UNBUNDLED</TaxStructure>",
    },
    {
        "standard_slug": "avalara-mandates", "code": "AVALARA-MAND-04", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./MandatePayload/DigitalSignature/CanonicalizationMethod", "bt_reference": "BT-34",
        "summary": "Avalara mandate compliance rejection: XML digital signature canonicalization algorithm mismatch.",
        "fix_hint": "Assert canonicalization method 'http://www.w3.org/2001/10/xml-exc-c14n#' in the clearance payload signature.",
        "sample_bad_xml": "<CanonicalizationMethod Algorithm=\"http://www.w3.org/TR/2001/REC-xml-c14n-20010315\"/>",
        "sample_fixed_xml": "<CanonicalizationMethod Algorithm=\"http://www.w3.org/2001/10/xml-exc-c14n#\"/>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R047", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:InvoiceLine/cac:AllowanceCharge[cbc:ChargeIndicator='false']/cbc:AllowanceChargeReasonCode", "bt_reference": "BT-140",
        "summary": "Line item allowance reason code (BT-140) must be taken from the statutory UNCL 5189 code list.",
        "fix_hint": "Supply a valid 2-digit UNCL 5189 reason code (e.g. 95 for discount, 65 for volume rebate) under AllowanceChargeReasonCode.",
        "sample_bad_xml": "<cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator><cbc:AllowanceChargeReasonCode>DISC</cbc:AllowanceChargeReasonCode></cac:AllowanceCharge>",
        "sample_fixed_xml": "<cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator><cbc:AllowanceChargeReasonCode>95</cbc:AllowanceChargeReasonCode></cac:AllowanceCharge>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-23", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:PaymentTerms/cac:SettlementDiscount/cbc:DiscountPercentage", "bt_reference": "BT-20",
        "summary": "German XRechnung cash discount percentage must be non-negative and not exceed statutory maximum.",
        "fix_hint": "Provide cash discount percentage (e.g. 2.00 for 2% Skonto) as a positive decimal number under SettlementDiscount.",
        "sample_bad_xml": "<cac:SettlementDiscount><cbc:DiscountPercentage>-2.00</cbc:DiscountPercentage></cac:SettlementDiscount>",
        "sample_fixed_xml": "<cac:SettlementDiscount><cbc:DiscountPercentage>2.00</cbc:DiscountPercentage></cac:SettlementDiscount>",
    },
]


def seed_batch30() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 30 enterprise spend & East/Central African mandates...")
        for std in BATCH30_STANDARDS:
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
        print("Upserting Batch 30 error codes...")
        seeded_codes = 0
        for rule in BATCH30_RULES:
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
        print(f"-> {seeded_codes} Batch 30 error codes upserted.")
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

When transmitting an electronic document, corporate card settlement, or statutory tax voucher under the **{std_name}** framework, tax authorities, clearance hubs, and financial platforms validate payload syntax against statutory business rules.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice or document generator emits invalid XML/JSON structure, fails contract or tax agency rules, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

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
    seed_batch30()


