#!/usr/bin/env python3
"""Batch 19: Crossing 600 URLs — Supply chain & AP platforms (TradeCloud, Quadient, Medius, Corcentric) + AZ, KZ, UZ, KG + Core Deepening."""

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

BATCH19_STANDARDS = [
    {"slug": "tradecloud-b2b", "display_name": "TradeCloud B2B Supply Chain Platform", "country_code": "NL", "syntax_family": "BOTH"},
    {"slug": "quadient-tax", "display_name": "Quadient Neotax E-Invoicing", "country_code": "FR", "syntax_family": "BOTH"},
    {"slug": "medius-ap", "display_name": "Medius AP Automation", "country_code": "SE", "syntax_family": "BOTH"},
    {"slug": "corcentric-net", "display_name": "Corcentric B2B Network", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "e-taxes-az", "display_name": "Azerbaijan DVX Electronic Tax Invoice", "country_code": "AZ", "syntax_family": "BOTH"},
    {"slug": "esf-kz", "display_name": "Kazakhstan IS ESF Electronic Invoices", "country_code": "KZ", "syntax_family": "BOTH"},
    {"slug": "soliq-uz", "display_name": "Uzbekistan Soliq Electronic Factura", "country_code": "UZ", "syntax_family": "BOTH"},
    {"slug": "sti-kg", "display_name": "Kyrgyzstan STI Electronic Tax Invoice", "country_code": "KG", "syntax_family": "BOTH"},
]

BATCH19_RULES = [
    # ── TradeCloud: B2B Supply Chain Platform ─────────────────────────
    {
        "standard_slug": "tradecloud-b2b", "code": "TRADECLOUD-PO-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./OrderReference/PurchaseOrderNumber", "bt_reference": "BT-13",
        "summary": "TradeCloud dispatch rejection: purchase order reference number missing or unconfirmed in TradeCloud platform.",
        "fix_hint": "Specify the confirmed TradeCloud purchase order identifier under OrderReference/PurchaseOrderNumber.",
        "sample_bad_xml": "<OrderReference/>",
        "sample_fixed_xml": "<OrderReference><PurchaseOrderNumber>PO-2026-TC-991</PurchaseOrderNumber></OrderReference>",
    },
    {
        "standard_slug": "tradecloud-b2b", "code": "TRADECLOUD-DISPATCH-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./DespatchLine/ShippedQuantity", "bt_reference": "BT-129",
        "summary": "TradeCloud line matching error: shipped quantity in despatch advice does not balance with order line schedule.",
        "fix_hint": "Align ShippedQuantity with the remaining balance of the buyer's approved order line in TradeCloud.",
        "sample_bad_xml": "<ShippedQuantity>150</ShippedQuantity><OrderBalance>100</OrderBalance>",
        "sample_fixed_xml": "<ShippedQuantity>100</ShippedQuantity><OrderBalance>100</OrderBalance>",
    },

    # ── Quadient: Neotax E-Invoicing ──────────────────────────────────
    {
        "standard_slug": "quadient-tax", "code": "QUADIENT-ROUTE-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./RoutingProfile/DeliveryChannel", "bt_reference": "BT-49",
        "summary": "Quadient multi-channel routing failure: recipient transmission canal unconfigured or inactive in Neotax hub.",
        "fix_hint": "Specify a valid DeliveryChannel (PEPPOL, CHORUS_PRO, EMAIL, PORTAL) configured in the recipient directory.",
        "sample_bad_xml": "<DeliveryChannel>UNKNOWN</DeliveryChannel>",
        "sample_fixed_xml": "<DeliveryChannel>PEPPOL</DeliveryChannel>",
    },
    # ── Medius: AP Automation ──────────────────────────────────────────
    {
        "standard_slug": "medius-ap", "code": "MEDIUS-MATCH-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./InvoiceLine/InvoicedQuantity", "bt_reference": "BT-129",
        "summary": "Medius AI matching failure: invoice line quantity variance exceeds enterprise tolerance settings.",
        "fix_hint": "Correct line InvoicedQuantity to match goods receipt quantity in the buyer's Medius AP ledger.",
        "sample_bad_xml": "<InvoicedQuantity>15</InvoicedQuantity><ReceiptQuantity>10</ReceiptQuantity>",
        "sample_fixed_xml": "<InvoicedQuantity>10</InvoicedQuantity><ReceiptQuantity>10</ReceiptQuantity>",
    },
    {
        "standard_slug": "medius-ap", "code": "MEDIUS-CODING-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./InvoiceLine/AccountCoding/GeneralLedgerAccount", "bt_reference": "BT-19",
        "summary": "Medius automated coding failure: general ledger account code missing or inactive for non-PO invoice line.",
        "fix_hint": "Supply an active General Ledger chart of accounts dimension under AccountCoding/GeneralLedgerAccount.",
        "sample_bad_xml": "<AccountCoding/>",
        "sample_fixed_xml": "<AccountCoding><GeneralLedgerAccount>601000</GeneralLedgerAccount><CostCenter>CC_ENG</CostCenter></AccountCoding>",
    },

    # ── Corcentric: B2B Network ────────────────────────────────────────
    {
        "standard_slug": "corcentric-net", "code": "CORCENTRIC-VEND-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VendorIdentification/NetworkAccountID", "bt_reference": "BT-34",
        "summary": "Corcentric invoice dispatch error: vendor network ID unmapped to buyer fleet accounting account.",
        "fix_hint": "Verify and provide the registered Corcentric Vendor Network Identifier in NetworkAccountID.",
        "sample_bad_xml": "<NetworkAccountID>UNKNOWN_VENDOR</NetworkAccountID>",
        "sample_fixed_xml": "<NetworkAccountID>COR-FLT-88291</NetworkAccountID>",
    },
    {
        "standard_slug": "corcentric-net", "code": "CORCENTRIC-CURR-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./InvoiceSummary/ExchangeRate", "bt_reference": "BT-111",
        "summary": "Corcentric multi-currency error: exchange rate missing for foreign currency settlement transaction.",
        "fix_hint": "Specify the statutory currency exchange rate applicable on the invoice issuance date.",
        "sample_bad_xml": "<InvoiceSummary><Currency>CAD</Currency></InvoiceSummary>",
        "sample_fixed_xml": "<InvoiceSummary><Currency>CAD</Currency><ExchangeRate>1.3550</ExchangeRate></InvoiceSummary>",
    },

    # ── Azerbaijan: DVX Electronic Tax Invoice ─────────────────────────
    {
        "standard_slug": "e-taxes-az", "code": "AZ-VOEN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ElektronQaime/Satici/VOEN", "bt_reference": "BT-31",
        "summary": "Satıcının VÖEN (Vergi Ödəyicisinin Eyniləşdirmə Nömrəsi) 10 rəqəmli formatı Dövlət Vergi Xidmətinin (DVX) reyestrinə uyğun deyil.",
        "fix_hint": "Dövlət Vergi Xidməti tərəfindən verilmiş rəsmi 10 rəqəmli VÖEN nömrəsini daxil edin.",
        "sample_bad_xml": "<VOEN>9900123</VOEN>",
        "sample_fixed_xml": "<VOEN>9900123451</VOEN>",
    },
    {
        "standard_slug": "e-taxes-az", "code": "AZ-EDV-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ElektronQaime/Yekun/EDVMeblegi", "bt_reference": "BT-110",
        "summary": "Əlavə Dəyər Vergisinin (ƏDV) hesablanması Azərbaycan Respublikasının 18.00%-li standart dərəcəsinə uyğun deyil.",
        "fix_hint": "EDVMeblegi = round(VergiyeCelbEdilenMebleg * 0.18, 2) düsturuna əsasən yenidən hesablayın.",
        "sample_bad_xml": "<EDVMeblegi>15.00</EDVMeblegi>",
        "sample_fixed_xml": "<EDVMeblegi>18.00</EDVMeblegi>",
    },

    # ── Kazakhstan: IS ESF Electronic Invoices ─────────────────────────
    {
        "standard_slug": "esf-kz", "code": "KZ-IIN-BIN-01", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./invoice/sellers/seller/tin", "bt_reference": "BT-31",
        "summary": "Бизнес-идентификационный номер (БИН) или ИИН поставщика не прошел валидацию в ИС ЭСФ Республики Казахстан.",
        "fix_hint": "Укажите корректный 12-значный БИН юридического лица или ИИН индивидуального предпринимателя РК.",
        "sample_bad_xml": "<tin>12345678</tin>",
        "sample_fixed_xml": "<tin>010240012345</tin>",
    },
    {
        "standard_slug": "esf-kz", "code": "KZ-NDS-05", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./invoice/summary/ndsAmount", "bt_reference": "BT-110",
        "summary": "Сумма налога на добавленную стоимость (НДС) не соответствует общеустановленной ставке 12.00% в РК.",
        "fix_hint": "Пересчитайте ndsAmount = round(turnoverAmount * 0.12, 2) в соответствии с Налоговым кодексом РК.",
        "sample_bad_xml": "<ndsAmount>10.00</ndsAmount>",
        "sample_fixed_xml": "<ndsAmount>12.00</ndsAmount>",
    },
    {
        "standard_slug": "quadient-tax", "code": "QUADIENT-SCHEMA-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./InvoiceHeader/ProfileAssertion", "bt_reference": "BT-24",
        "summary": "Quadient Neotax schema validation failure: payload does not assert a valid national clearance profile schema.",
        "fix_hint": "Ensure payload asserts the approved statutory profile (e.g. FACTURX_EXTENDED or PEPPOL_BIS_3).",
        "sample_bad_xml": "<ProfileAssertion>GENERIC_XML</ProfileAssertion>",
        "sample_fixed_xml": "<ProfileAssertion>FACTURX_EN16931</ProfileAssertion>",
    },
    # ── Uzbekistan: Soliq Electronic Factura ───────────────────────────
    {
        "standard_slug": "soliq-uz", "code": "UZ-INN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Factura/Sotuvchi/INN", "bt_reference": "BT-31",
        "summary": "Soliq to'lovchining identifikatsiya raqami (STIR / INN) 9 xonali formatda Soliq qo'mitasi bazasida topilmadi.",
        "fix_hint": "O'zbekiston Respublikasi Davlat soliq qo'mitasi tomonidan berilgan rasmiy 9 xonali STIR raqamini kiriting.",
        "sample_bad_xml": "<INN>12345</INN>",
        "sample_fixed_xml": "<INN>301234567</INN>",
    },
    {
        "standard_slug": "soliq-uz", "code": "UZ-NDS-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Factura/Jami/QQSMezon", "bt_reference": "BT-110",
        "summary": "Qo'shilgan qiymat solig'i (QQS / NDS) hisob-kitobi O'zbekistonning amaldagi 12.00% stavkasiga to'g'ri kelmaydi.",
        "fix_hint": "QQSMezon = round(SoliqqaTortiladiganBaza * 0.12, 2) formulasiga muvofiq qayta hisoblang.",
        "sample_bad_xml": "<QQSMezon>15.00</QQSMezon>",
        "sample_fixed_xml": "<QQSMezon>12.00</QQSMezon>",
    },

    # ── Kyrgyzstan: STI Electronic Tax Invoice ─────────────────────────
    {
        "standard_slug": "sti-kg", "code": "KG-INN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Esf/Seller/Inn", "bt_reference": "BT-31",
        "summary": "Салык төлөөчүнүн идентификациялык номери (ИНН) 14 белгиден турушу жана МСК базасында текшерилиши керек.",
        "fix_hint": "Кыргыз Республикасынын Мамлекеттик салык кызматынын реестриндеги расмий 14 орундуу ИННди көрсөтүңүз.",
        "sample_bad_xml": "<Inn>12345678</Inn>",
        "sample_fixed_xml": "<Inn>01234567890123</Inn>",
    },
    {
        "standard_slug": "sti-kg", "code": "KG-NDS-05", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Esf/Summary/NdsSum", "bt_reference": "BT-110",
        "summary": "Кошумча нарк салыгын (КНС / НДС) эсептөө Кыргызстандын стандарттык 12.00% коюмуна туура келбейт.",
        "fix_hint": "NdsSum = round(TaxableBase * 0.12, 2) Салык кодексине ылайык кайра эсептеңиз.",
        "sample_bad_xml": "<NdsSum>10.00</NdsSum>",
        "sample_fixed_xml": "<NdsSum>12.00</NdsSum>",
    },

    # ── High-Frequency Daily Rules: Peppol & Germany Deepening ─────────
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R008", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cbc:IssueDate", "bt_reference": "BT-2",
        "summary": "Invoice issue date (BT-2) must not occur in the future beyond permitted clearance server clock skew.",
        "fix_hint": "Set IssueDate to current UTC date in YYYY-MM-DD format.",
        "sample_bad_xml": "<cbc:IssueDate>2099-12-31</cbc:IssueDate>",
        "sample_fixed_xml": "<cbc:IssueDate>2026-12-29</cbc:IssueDate>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R053", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:InvoiceLine/cbc:LineExtensionAmount", "bt_reference": "BT-131",
        "summary": "Only one LineExtensionAmount element per InvoiceLine is permitted in Peppol BIS 3.0 UBL.",
        "fix_hint": "Remove duplicate LineExtensionAmount nodes from the cac:InvoiceLine structure.",
        "sample_bad_xml": "<cac:InvoiceLine><cbc:LineExtensionAmount currencyID=\"EUR\">50.00</cbc:LineExtensionAmount><cbc:LineExtensionAmount currencyID=\"EUR\">50.00</cbc:LineExtensionAmount></cac:InvoiceLine>",
        "sample_fixed_xml": "<cac:InvoiceLine><cbc:LineExtensionAmount currencyID=\"EUR\">50.00</cbc:LineExtensionAmount></cac:InvoiceLine>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-05", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "bt_reference": "BT-31",
        "summary": "German XRechnung rule BR-DE-05: Seller tax registration must contain valid German Steuernummer or USt-IdNr.",
        "fix_hint": "Supply valid German tax number (e.g. 12/345/67890 or DE123456789) under PartyTaxScheme/CompanyID.",
        "sample_bad_xml": "<cac:PartyTaxScheme><cbc:CompanyID>1234</cbc:CompanyID></cac:PartyTaxScheme>",
        "sample_fixed_xml": "<cac:PartyTaxScheme><cbc:CompanyID>DE123456789</cbc:CompanyID></cac:PartyTaxScheme>",
    },
    # ── High-Frequency Daily Rules: France, Italy, Poland ──────────────
    {
        "standard_slug": "factur-x", "code": "FX-DATE-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradePaymentTerms/ram:DueDateDateTime/udt:DateTimeString", "bt_reference": "BT-9",
        "summary": "Date d'échéance du paiement (BT-9) obligatoire pour toute facture B2B non payable au comptant.",
        "fix_hint": "Renseignez la date d'échéance légale au format YYYYMMDD dans DueDateDateTime/DateTimeString.",
        "sample_bad_xml": "<ram:SpecifiedTradePaymentTerms/>",
        "sample_fixed_xml": "<ram:SpecifiedTradePaymentTerms><ram:DueDateDateTime><udt:DateTimeString format=\"102\">20270129</udt:DateTimeString></ram:DueDateDateTime></ram:SpecifiedTradePaymentTerms>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00411", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FatturaElettronicaBody/DatiGenerali/DatiGeneraliDocumento/Numero", "bt_reference": "BT-1",
        "summary": "Numero fattura duplicato per lo stesso anno solare e cedente/prestatore nel database SDI.",
        "fix_hint": "Modificare il progressivo numerico della fattura per garantire l'univocità annuale del documento.",
        "sample_bad_xml": "<Numero>1/2026</Numero>",
        "sample_fixed_xml": "<Numero>2/2026</Numero>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00417", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./DatiTrasmissione/IdTrasmittente/IdCodice", "bt_reference": "BT-34",
        "summary": "IdTrasmittente non corrispondente al codice fiscale o partita IVA del soggetto accreditato ai canali SDI.",
        "fix_hint": "Inserire il codice fiscale o la partita IVA del soggetto trasmittente o dell'intermediario SDI autorizzato.",
        "sample_bad_xml": "<IdCodice>00000000000</IdCodice>",
        "sample_fixed_xml": "<IdCodice>12345678901</IdCodice>",
    },
    {
        "standard_slug": "ksef", "code": "KSEF-104", "rule_version": "2.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Fa/DaneFaKorygowanej/NrFaKorygowanej", "bt_reference": "BT-25",
        "summary": "Niepoprawny format numeru identyfikacyjnego faktury korygowanej w węźle DaneFaKorygowanej struktury FA(2).",
        "fix_hint": "Podaj poprawny numer identyfikacyjny KSeF faktury pierwotnej (35 znaków) lub jej numer wewnętrzny.",
        "sample_bad_xml": "<NrFaKorygowanej>INV-01</NrFaKorygowanej>",
        "sample_fixed_xml": "<NrFaKorygowanej>5250000000-20261229-1234567890AB-12</NrFaKorygowanej>",
    },
    # ── High-Frequency Daily Rules: Mexico, India, Saudi, Brazil, HIPAA 
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40145", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cfdi:Conceptos/cfdi:Concepto/@ObjetoImp", "bt_reference": "BT-151",
        "summary": "El valor del atributo ObjetoImp debe corresponder a una clave del catálogo c_ObjetoImp del SAT (01, 02, 03, 04).",
        "fix_hint": "Especifique '02' si la operación es objeto de impuesto con desglose o '01' si no es objeto de impuesto.",
        "sample_bad_xml": "<cfdi:Concepto ObjetoImp=\"00\"/>",
        "sample_fixed_xml": "<cfdi:Concepto ObjetoImp=\"02\"/>",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2153", "rule_version": "1.03", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./ValDtls/TotVal", "bt_reference": "BT-112",
        "summary": "Total invoice value (TotVal) cannot be zero or negative in standard B2B e-invoice transmission.",
        "fix_hint": "Recalculate TotVal = AssVal + CgstVal + SgstVal + IgstVal + CesVal + OthChrg - DiscAmt.",
        "sample_bad_xml": "<TotVal>0.00</TotVal>",
        "sample_fixed_xml": "<TotVal>1180.00</TotVal>",
    },
    {
        "standard_slug": "zatca-fatoora", "code": "ZATCA-EGS-01", "rule_version": "2.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./cac:Signature/cac:DigitalSignature", "bt_reference": "BT-34",
        "summary": "ZATCA cryptographic compliance error: EGS Cryptographic Stamp Identifier (CSID) is revoked or expired.",
        "fix_hint": "Re-onboard the EGS solution unit through the ZATCA Fatoora portal to obtain a new production CSID.",
        "sample_bad_xml": "{\"status\": \"REJECTED\", \"error\": \"CSID_REVOKED\"}",
        "sample_fixed_xml": "{\"status\": \"CLEARED\", \"csid_status\": \"ACTIVE\"}",
    },
    {
        "standard_slug": "nfe-sefaz", "code": "NFE-206", "rule_version": "4.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./infNFe/@Id", "bt_reference": "BT-1",
        "summary": "Rejeição SEFAZ 206: NF-e já está cancelada na base de dados da SEFAZ.",
        "fix_hint": "Não transmita alterações ou reenvios de notas fiscais que já constam com evento de cancelamento homologado.",
        "sample_bad_xml": "<cStat>206</cStat><xMotivo>Rejeicao: NF-e ja esta cancelada na base de dados da SEFAZ</xMotivo>",
        "sample_fixed_xml": "<cStat>101</cStat><xMotivo>Cancelamento de NF-e homologado</xMotivo>",
    },
    {
        "standard_slug": "hipaa-edi", "code": "HIPAA-837-03", "rule_version": "5010", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Loop2010BB/NM1/NM109", "bt_reference": "BT-48",
        "summary": "HIPAA 837 claim rejection: Payer Identification Number missing or invalid in Loop 2010BB NM109.",
        "fix_hint": "Supply the statutory 5-digit electronic payer identifier assigned to the target health plan.",
        "sample_bad_xml": "NM1*PR*2*PAYER*****PI*~",
        "sample_fixed_xml": "NM1*PR*2*PAYER*****PI*99999~",
    },
    {
        "standard_slug": "gst-india", "code": "IRP-2154", "rule_version": "1.03", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./DocDtls/No", "bt_reference": "BT-1",
        "summary": "Duplicate IRN: An Invoice Reference Number has already been successfully generated for this Document Number and Financial Year.",
        "fix_hint": "Retrieve the existing IRN from the IRP portal or cancel the previous document within 24 hours.",
        "sample_bad_xml": "<No>INV/2026/001</No>",
        "sample_fixed_xml": "<No>INV/2026/002</No>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-07", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:PaymentTerms/cbc:Note", "bt_reference": "BT-20",
        "summary": "German XRechnung rule BR-DE-07: Payment terms note text exceeds statutory character length limit.",
        "fix_hint": "Shorten the payment terms description to under 500 characters in PaymentTerms/Note.",
        "sample_bad_xml": "<cac:PaymentTerms><cbc:Note>[Long text > 500 characters]</cbc:Note></cac:PaymentTerms>",
        "sample_fixed_xml": "<cac:PaymentTerms><cbc:Note>Zahlbar innerhalb von 14 Tagen mit 2% Skonto oder 30 Tagen netto.</cbc:Note></cac:PaymentTerms>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R010", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cac:AccountingCustomerParty/cac:Party/cbc:EndpointID", "bt_reference": "BT-49",
        "summary": "Buyer electronic address (BT-49) must be provided in all Peppol BIS 3.0 electronic invoices.",
        "fix_hint": "Supply the buyer's electronic address and statutory scheme identifier under Party/EndpointID.",
        "sample_bad_xml": "<cac:Party><cac:PartyLegalEntity><cbc:RegistrationName>Buyer Ltd</cbc:RegistrationName></cac:PartyLegalEntity></cac:Party>",
        "sample_fixed_xml": "<cac:Party><cbc:EndpointID schemeID=\"0088\">7300010000001</cbc:EndpointID><cac:PartyLegalEntity><cbc:RegistrationName>Buyer Ltd</cbc:RegistrationName></cac:PartyLegalEntity></cac:Party>",
    },
    {
        "standard_slug": "peppol-bis-3", "code": "PEPPOL-EN16931-R002", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cbc:Note", "bt_reference": "BT-22",
        "summary": "No more than one invoice note (cbc:Note) is permitted at the document level in Peppol BIS 3.0.",
        "fix_hint": "Consolidate multiple invoice-level notes into a single cbc:Note element separated by newlines.",
        "sample_bad_xml": "<cbc:Note>Note 1</cbc:Note><cbc:Note>Note 2</cbc:Note>",
        "sample_fixed_xml": "<cbc:Note>Note 1\nNote 2</cbc:Note>",
    },
    {
        "standard_slug": "xrechnung", "code": "BR-DE-06", "rule_version": "3.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./cac:PaymentMeans/cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cbc:ID", "bt_reference": "BT-86",
        "summary": "German XRechnung rule BR-DE-06: Bank BIC/SWIFT code mandatory when payment means is international transfer.",
        "fix_hint": "Supply valid 8 or 11 character BIC code under PayeeFinancialAccount/FinancialInstitutionBranch/ID.",
        "sample_bad_xml": "<cac:PayeeFinancialAccount><cbc:ID>GB29NWBK60161331926819</cbc:ID></cac:PayeeFinancialAccount>",
        "sample_fixed_xml": "<cac:PayeeFinancialAccount><cbc:ID>GB29NWBK60161331926819</cbc:ID><cac:FinancialInstitutionBranch><cbc:ID>NWBKGB2L</cbc:ID></cac:FinancialInstitutionBranch></cac:PayeeFinancialAccount>",
    },
    {
        "standard_slug": "factur-x", "code": "FX-CURR-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./ram:ApplicableHeaderTradeSettlement/ram:InvoiceCurrencyCode", "bt_reference": "BT-5",
        "summary": "Code devise ISO 4217 de facturation obligatoire et doit correspondre aux devises monétaires de ligne.",
        "fix_hint": "Spécifiez le code devise officiel ISO 4217 (ex: EUR, USD, CHF) dans InvoiceCurrencyCode.",
        "sample_bad_xml": "<ram:InvoiceCurrencyCode>EURO</ram:InvoiceCurrencyCode>",
        "sample_fixed_xml": "<ram:InvoiceCurrencyCode>EUR</ram:InvoiceCurrencyCode>",
    },
    {
        "standard_slug": "fatturapa", "code": "SDI-00401", "rule_version": "1.2.2", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./DatiTrasmissione/CodiceDestinatario", "bt_reference": "BT-49",
        "summary": "CodiceDestinatario non valido o non registrato per fatture verso la Pubblica Amministrazione (codice IPA a 6 caratteri).",
        "fix_hint": "Specificare il codice univoco ufficio IPA a 6 caratteri alfanumerici dell'ente pubblico destinatario.",
        "sample_bad_xml": "<CodiceDestinatario>000000</CodiceDestinatario>",
        "sample_fixed_xml": "<CodiceDestinatario>UF6Z4X</CodiceDestinatario>",
    },
    {
        "standard_slug": "cfdi-sat", "code": "CFDI40146", "rule_version": "4.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./cfdi:Conceptos/cfdi:Concepto/@ClaveUnidad", "bt_reference": "BT-130",
        "summary": "La clave ClaveUnidad no existe en el catálogo c_ClaveUnidad publicado por el SAT.",
        "fix_hint": "Seleccione una clave de unidad de medida oficial (ej. H87 para pieza, E48 para unidad de servicio, KGM para kilogramo).",
        "sample_bad_xml": "<cfdi:Concepto ClaveUnidad=\"PZA\"/>",
        "sample_fixed_xml": "<cfdi:Concepto ClaveUnidad=\"H87\"/>",
    },
]


def seed_batch19() -> None:
    print(f"Connecting to database: {DB_URL.split('@')[-1]}...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert/update new standards
        print("Upserting Batch 19 supply chain, AP platforms & national clearance portals...")
        for std in BATCH19_STANDARDS:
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
        print("Upserting Batch 19 error codes...")
        seeded_codes = 0
        for rule in BATCH19_RULES:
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
        print(f"-> {seeded_codes} Batch 19 error codes upserted.")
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

When transmitting an electronic invoice, supply chain despatch, or clearance payload under the **{std_name}** framework, tax authorities, clearance hubs, and AP automation platforms validate payload syntax against statutory business rules.

The clearance rule **`{code}`** targets business term **`{r['bt_reference'] or 'N/A'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the invoice generator emits invalid XML/EDI structure, fails recipient channel routing, or omits mandatory compliance fields at `{r['target_xpath'] or 'document root'}`.

### Step-by-Step Remediation
1. **Locate the Target Element**: Inspect `{r['target_xpath'] or 'the corresponding element'}` in your invoice payload.
2. **Apply the Fix**: {r['fix_hint']}
3. **Pre-Flight Validation**: Test your repaired payload with the live in-memory checker above before transmitting to the clearance or procurement endpoint.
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
    seed_batch19()


