"""Electronic Invoice Validator and Data Models."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
import json
from typing import Any, Dict, List, Optional, Union
from lxml import etree
import lxml.etree as ET

from pydantic import BaseModel, Field

from app.rules import (
    RULES,
    Rule,
    RuleCategory,
    RuleSeverity,
    ValidationIssue,
    get_default_rules,
    quantize_money,
)

UBL_NS = {
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
}

CII_NS = {
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
    "udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100",
}

XRECHNUNG_3_PROFILES = {
    "urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0",
    "urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0:pp",
}

NAMESPACES = UBL_NS

VALID_UNCEFACT_1001 = {"380", "381", "384", "389"}

COUNTRY_NAME_TO_ISO = {
    "GERMANY": "DE",
    "DEUTSCHLAND": "DE",
    "FRANCE": "FR",
    "ITALY": "IT",
    "ITALIA": "IT",
    "SPAIN": "ES",
    "ESPANA": "ES",
    "NETHERLANDS": "NL",
    "NEDERLAND": "NL",
    "BELGIUM": "BE",
    "BELGIQUE": "BE",
    "AUSTRIA": "AT",
    "OSTERREICH": "AT",
    "ÖSTERREICH": "AT",
    "POLAND": "PL",
    "POLSKA": "PL",
    "UNITED KINGDOM": "GB",
    "GREAT BRITAIN": "GB",
    "UNITED STATES": "US",
    "USA": "US",
    "SWEDEN": "SE",
    "SVERIGE": "SE",
    "NORWAY": "NO",
    "NORGE": "NO",
    "DENMARK": "DK",
    "DANMARK": "DK",
    "FINLAND": "FI",
    "SUOMI": "FI",
    "SWITZERLAND": "CH",
    "SCHWEIZ": "CH",
    "SUISSE": "CH",
}


class Address(BaseModel):
    street: Optional[str] = None
    city: Optional[str] = None
    postal_code: Optional[str] = None
    country_code: Optional[str] = None


class Party(BaseModel):
    name: Optional[str] = None
    tax_id: Optional[str] = None  # e.g., VAT ID or Tax Number
    company_id: Optional[str] = None  # Commercial register / entity ID
    address: Optional[Address] = None
    email: Optional[str] = None
    endpoint_id: Optional[str] = None  # e.g. Peppol Endpoint ID


class TaxBreakdown(BaseModel):
    tax_rate: Decimal = Decimal("0.00")
    taxable_amount: Decimal = Decimal("0.00")
    tax_amount: Decimal = Decimal("0.00")
    tax_category: Optional[str] = "S"  # S = Standard, Z = Zero, E = Exempt, etc.


class InvoiceLine(BaseModel):
    id: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None
    quantity: Decimal = Decimal("1.00")
    unit_code: Optional[str] = "C62"  # UN/ECE Rec 20 unit code (e.g. C62 = one/unit)
    unit_price: Decimal = Decimal("0.00")
    discount: Decimal = Decimal("0.00")
    charge: Decimal = Decimal("0.00")
    line_extension_amount: Decimal = Decimal("0.00")
    tax_rate: Decimal = Decimal("0.00")
    tax_amount: Optional[Decimal] = None


class PaymentMeans(BaseModel):
    payment_means_code: Optional[str] = "30"  # 30 = Credit Transfer, 58 = SEPA, etc.
    payee_financial_account: Optional[str] = None
    iban: Optional[str] = None
    bic: Optional[str] = None
    payment_id: Optional[str] = None


class InvoiceMonetaryTotals(BaseModel):
    line_extension_amount: Decimal = Decimal("0.00")
    tax_exclusive_amount: Decimal = Decimal("0.00")
    tax_total_amount: Decimal = Decimal("0.00")
    tax_inclusive_amount: Decimal = Decimal("0.00")
    prepaid_amount: Decimal = Decimal("0.00")
    allowances_total: Decimal = Decimal("0.00")
    charges_total: Decimal = Decimal("0.00")
    rounding_amount: Decimal = Decimal("0.00")
    payable_amount: Decimal = Decimal("0.00")


class Invoice(BaseModel):
    invoice_number: Optional[str] = None
    issue_date: Optional[date] = None
    due_date: Optional[date] = None
    currency: str = "EUR"
    type_code: str = "380"  # 380: Commercial Invoice, 381: Credit Note
    billing_reference: Optional[str] = None
    buyer_reference: Optional[str] = None
    notes: Optional[str] = None
    seller: Optional[Party] = None
    buyer: Optional[Party] = None
    payment_means: Optional[PaymentMeans] = None
    lines: List[InvoiceLine] = Field(default_factory=list)
    tax_breakdowns: List[TaxBreakdown] = Field(default_factory=list)
    totals: Optional[InvoiceMonetaryTotals] = None


@dataclass
class Finding:
    code: str
    standard: str
    severity: str
    message: str
    fix_hint: str
    auto_fixed: bool = False

    @property
    def rule_id(self) -> str:
        return self.code


@dataclass
class ValidationResult:
    format: str = "UBL"  # "UBL" | "CII"
    valid: bool = True
    findings: list[Finding] = field(default_factory=list)
    fixed_xml: str | None = None
    invoice_number: Optional[str] = None
    total_rules_evaluated: int = 0
    passed_rules: int = 0
    failed_rules: int = 0
    errors: list[Any] = field(default_factory=list)
    warnings: list[Any] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)
    is_valid: bool = True

    def __post_init__(self):
        self.is_valid = self.valid
        if not self.errors and self.findings:
            self.errors = [f for f in self.findings if f.severity == "error"]
        if not self.warnings and self.findings:
            self.warnings = [f for f in self.findings if f.severity in ("warning", "warn")]
        if not self.summary:
            self.summary = {
                "format": self.format,
                "status": "VALID" if self.valid else "INVALID",
                "findings_count": len(self.findings),
                "error_count": len(self.errors),
                "warning_count": len(self.warnings),
            }


def _parse_xml_safe(xml_payload: str) -> etree._Element:
    if "<!DOCTYPE" in xml_payload or "<!ENTITY" in xml_payload:
        raise ValueError("Forbidden XML structure: DOCTYPE and ENTITY declarations are not permitted.")
    parser = etree.XMLParser(resolve_entities=False, no_network=True, recover=False)
    root = etree.fromstring(xml_payload.encode("utf-8"), parser=parser)
    if root.getroottree().docinfo.doctype:
        raise ValueError("Forbidden XML structure: DOCTYPE declarations are not permitted.")
    return root


def _decimal_or_none(text: str | None) -> Decimal | None:
    if not text:
        return None
    try:
        return Decimal(text.strip())
    except InvalidOperation:
        return None


def _get_decimal(root: etree._Element, xpath: str) -> Decimal | None:
    nodes = root.xpath(xpath, namespaces=UBL_NS)
    if not nodes or not nodes[0].text:
        return None
    try:
        return Decimal(nodes[0].text.strip())
    except InvalidOperation:
        return None


def validate_and_fix_invoice_xml(
    xml_payload: str,
    profile: str = "auto",  # "auto" | "peppol" | "xrechnung"
    auto_fix: bool = True,
) -> ValidationResult:
    root = _parse_xml_safe(xml_payload)
    local_name = etree.QName(root).localname
    findings: list[Finding] = []
    mutated = False

    if local_name == "CrossIndustryInvoice":
        fmt = "CII"
        doc_id = "".join(root.xpath("./rsm:ExchangedDocument/ram:ID/text()", namespaces=CII_NS)).strip()
        if not doc_id:
            spec = RULES["BR-01"]
            findings.append(Finding(spec.code, "EN16931", "error", spec.summary, spec.fix_hint))

        buyer_ref = "".join(
            root.xpath("./rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeAgreement/ram:BuyerReference/text()", namespaces=CII_NS)
        ).strip()
        guideline_ids = [
            t.strip()
            for t in root.xpath(
                "./rsm:ExchangedDocumentContext/ram:GuidelineSpecifiedDocumentContextParameter/ram:ID/text()",
                namespaces=CII_NS,
            )
            if t and t.strip()
        ]
        is_xr = profile == "xrechnung" or any("xrechnung" in g.lower() for g in guideline_ids)

        if is_xr and not any(g in XRECHNUNG_3_PROFILES for g in guideline_ids):
            findings.append(
                Finding(
                    code="XR-01",
                    standard="XRECHNUNG",
                    severity="error",
                    message="CII Guideline ID does not match an allowed XRechnung 3.0 profile.",
                    fix_hint="Set GuidelineSpecifiedDocumentContextParameter/ram:ID to an XRechnung 3.0 URN.",
                )
            )

        # Factur-X Profile mismatch check (FX-PROFILE-MIN)
        guideline_nodes = root.xpath("./rsm:ExchangedDocumentContext/ram:GuidelineSpecifiedDocumentContextParameter/ram:ID", namespaces=CII_NS)
        if guideline_nodes:
            g_id = guideline_nodes[0].text.strip() if guideline_nodes[0].text else ""
            line_items = root.xpath("./rsm:SupplyChainTradeTransaction/ram:IncludedSupplyChainTradeLineItem", namespaces=CII_NS)
            if ("minimum" in g_id.lower() or "basicwl" in g_id.lower()) and len(line_items) > 0:
                fixed = False
                if auto_fix:
                    guideline_nodes[0].text = "urn:factur-x.eu:1p0:basic"
                    fixed = True
                    mutated = True
                spec_fx = RULES.get("FX-PROFILE-MIN")
                findings.append(
                    Finding(
                        code="FX-PROFILE-MIN",
                        standard="Factur-X",
                        severity="warning" if fixed else "error",
                        message=spec_fx.summary if spec_fx else "Document contains line items while declared profile is MINIMUM or BASIC WL.",
                        fix_hint=spec_fx.fix_hint if spec_fx else "Upgrade declared profile to urn:factur-x.eu:1p0:basic.",
                        auto_fixed=fixed,
                    )
                )

        # CII Seller & Buyer country code format casting (BR-11, BR-12)
        s_cc_nodes = root.xpath(".//ram:SellerTradeParty/ram:PostalTradeAddress/ram:CountryID", namespaces=CII_NS)
        if s_cc_nodes:
            s_cc = s_cc_nodes[0].text.strip() if s_cc_nodes[0].text else ""
            s_cc_upper = s_cc.upper()
            if len(s_cc) > 2 and s_cc_upper in COUNTRY_NAME_TO_ISO:
                fixed = False
                iso_code = COUNTRY_NAME_TO_ISO[s_cc_upper]
                if auto_fix:
                    s_cc_nodes[0].text = iso_code
                    fixed = True
                    mutated = True
                spec_br11 = RULES.get("BR-11")
                findings.append(
                    Finding(
                        code="BR-11",
                        standard="EN16931",
                        severity="warning" if fixed else "error",
                        message=f"Seller country code '{s_cc}' is not ISO 3166-1 alpha-2.",
                        fix_hint=f"Convert to 2-letter ISO code '{iso_code}'.",
                        auto_fixed=fixed,
                    )
                )

        b_cc_nodes = root.xpath(".//ram:BuyerTradeParty/ram:PostalTradeAddress/ram:CountryID", namespaces=CII_NS)
        if b_cc_nodes:
            b_cc = b_cc_nodes[0].text.strip() if b_cc_nodes[0].text else ""
            b_cc_upper = b_cc.upper()
            if len(b_cc) > 2 and b_cc_upper in COUNTRY_NAME_TO_ISO:
                fixed = False
                iso_code = COUNTRY_NAME_TO_ISO[b_cc_upper]
                if auto_fix:
                    b_cc_nodes[0].text = iso_code
                    fixed = True
                    mutated = True
                spec_br12 = RULES.get("BR-12")
                findings.append(
                    Finding(
                        code="BR-12",
                        standard="EN16931",
                        severity="warning" if fixed else "error",
                        message=f"Buyer country code '{b_cc}' is not ISO 3166-1 alpha-2.",
                        fix_hint=f"Convert to 2-letter ISO code '{iso_code}'.",
                        auto_fixed=fixed,
                    )
                )

        if not buyer_ref:
            # Never auto-invent a Leitweg-ID for XRechnung; fail closed.
            code = "XR-11" if is_xr else "PEPPOL-EN16931-R003"
            findings.append(
                Finding(
                    code=code,
                    standard="XRECHNUNG" if is_xr else "PEPPOL-BIS-3",
                    severity="error",
                    message="BuyerReference (BT-10) is missing.",
                    fix_hint="Supply the buyer Leitweg-ID or PO reference in ram:BuyerReference.",
                )
            )

        tax_excl = _decimal_or_none("".join(root.xpath(".//ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:TaxBasisTotalAmount/text()", namespaces=CII_NS)))
        tax_total = _decimal_or_none("".join(root.xpath(".//ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:TaxTotalAmount/text()", namespaces=CII_NS)))
        grand_nodes = root.xpath(".//ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:GrandTotalAmount", namespaces=CII_NS)
        grand_total = _decimal_or_none(grand_nodes[0].text if grand_nodes else None)

        if tax_excl is not None and tax_total is not None and grand_nodes:
            expected = quantize_money(tax_excl + tax_total)
            if grand_total != expected:
                fixed = False
                if auto_fix:
                    grand_nodes[0].text = f"{expected:.2f}"
                    fixed = True
                    mutated = True
                spec = RULES["BR-CO-15"]
                findings.append(
                    Finding(
                        code=spec.code,
                        standard="EN16931",
                        severity="warning" if fixed else "error",
                        message=f"{spec.summary} Expected {expected:.2f}, got {grand_total}.",
                        fix_hint=spec.fix_hint,
                        auto_fixed=fixed,
                    )
                )
    else:
        fmt = "UBL"
        id_nodes = root.xpath("./cbc:ID", namespaces=UBL_NS)
        inv_id = id_nodes[0].text.strip() if id_nodes and id_nodes[0].text else ""
        if not inv_id:
            spec = RULES["BR-01"]
            findings.append(Finding(spec.code, "EN16931", "error", spec.summary, spec.fix_hint))

        type_nodes = root.xpath("./cbc:InvoiceTypeCode", namespaces=UBL_NS)
        if type_nodes:
            type_code = type_nodes[0].text.strip() if type_nodes[0].text else ""
            if type_code not in VALID_UNCEFACT_1001:
                fixed = False
                if auto_fix:
                    type_nodes[0].text = "380"
                    fixed = True
                    mutated = True
                spec_br05 = RULES.get("BR-05")
                findings.append(
                    Finding(
                        code="BR-05",
                        standard="EN16931",
                        severity="warning" if fixed else "error",
                        message=spec_br05.summary if spec_br05 else "Invoice type code is not a recognized UN/CEFACT 1001 code.",
                        fix_hint=spec_br05.fix_hint if spec_br05 else "Specify 380 for Commercial Invoice.",
                        auto_fixed=fixed,
                    )
                )

        custom_nodes = root.xpath("./cbc:CustomizationID", namespaces=UBL_NS)
        custom_id = custom_nodes[0].text.strip() if custom_nodes and custom_nodes[0].text else ""
        is_xr = profile == "xrechnung" or "xrechnung" in custom_id.lower()

        if is_xr and custom_id not in XRECHNUNG_3_PROFILES:
            fixed = False
            if auto_fix and custom_nodes:
                custom_nodes[0].text = "urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0"
                fixed = True
                mutated = True
            findings.append(
                Finding(
                    code="XR-03" if fixed else "XR-01",
                    standard="XRECHNUNG",
                    severity="warning" if fixed else "error",
                    message="CustomizationID does not match an allowed XRechnung 3.0 UBL profile.",
                    fix_hint="Set cbc:CustomizationID to urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0.",
                    auto_fixed=fixed,
                )
            )

        # Seller country code format casting (BR-11)
        seller_country_nodes = root.xpath("./cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cac:Country/cbc:IdentificationCode", namespaces=UBL_NS)
        if seller_country_nodes:
            s_cc = seller_country_nodes[0].text.strip() if seller_country_nodes[0].text else ""
            s_cc_upper = s_cc.upper()
            if len(s_cc) > 2 and s_cc_upper in COUNTRY_NAME_TO_ISO:
                fixed = False
                iso_code = COUNTRY_NAME_TO_ISO[s_cc_upper]
                if auto_fix:
                    seller_country_nodes[0].text = iso_code
                    fixed = True
                    mutated = True
                spec_br11 = RULES.get("BR-11")
                findings.append(
                    Finding(
                        code="BR-11",
                        standard="EN16931",
                        severity="warning" if fixed else "error",
                        message=f"Seller country code '{s_cc}' is not ISO 3166-1 alpha-2.",
                        fix_hint=f"Convert to 2-letter ISO code '{iso_code}'.",
                        auto_fixed=fixed,
                    )
                )

        # Buyer country code format casting (BR-12)
        buyer_country_nodes = root.xpath("./cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cac:Country/cbc:IdentificationCode", namespaces=UBL_NS)
        if buyer_country_nodes:
            b_cc = buyer_country_nodes[0].text.strip() if buyer_country_nodes[0].text else ""
            b_cc_upper = b_cc.upper()
            if len(b_cc) > 2 and b_cc_upper in COUNTRY_NAME_TO_ISO:
                fixed = False
                iso_code = COUNTRY_NAME_TO_ISO[b_cc_upper]
                if auto_fix:
                    buyer_country_nodes[0].text = iso_code
                    fixed = True
                    mutated = True
                spec_br12 = RULES.get("BR-12")
                findings.append(
                    Finding(
                        code="BR-12",
                        standard="EN16931",
                        severity="warning" if fixed else "error",
                        message=f"Buyer country code '{b_cc}' is not ISO 3166-1 alpha-2.",
                        fix_hint=f"Convert to 2-letter ISO code '{iso_code}'.",
                        auto_fixed=fixed,
                    )
                )

        ref_nodes = root.xpath("./cbc:BuyerReference", namespaces=UBL_NS)
        buyer_ref = ref_nodes[0].text.strip() if ref_nodes and ref_nodes[0].text else ""
        if not buyer_ref:
            if is_xr:
                findings.append(
                    Finding(
                        code="XR-11",
                        standard="XRECHNUNG",
                        severity="error",
                        message="Leitweg-ID / BuyerReference (BT-10) is missing for XRechnung.",
                        fix_hint="Provide the buyer's Leitweg-ID in cbc:BuyerReference without guessing defaults.",
                    )
                )
            else:
                spec = RULES["PEPPOL-EN16931-R003"]
                fixed = False
                if auto_fix:
                    elem = etree.SubElement(root, f"{{{UBL_NS['cbc']}}}BuyerReference")
                    elem.text = "PENDING-PO-REF"
                    fixed = True
                    mutated = True
                findings.append(
                    Finding(
                        code=spec.code,
                        standard="PEPPOL-BIS-3",
                        severity="warning" if fixed else "error",
                        message=spec.summary,
                        fix_hint=spec.fix_hint,
                        auto_fixed=fixed,
                    )
                )

        tax_excl = _decimal_or_none("".join(root.xpath("./cac:LegalMonetaryTotal/cbc:TaxExclusiveAmount/text()", namespaces=UBL_NS)))
        tax_amt = _decimal_or_none("".join(root.xpath("./cac:TaxTotal/cbc:TaxAmount/text()", namespaces=UBL_NS)))
        incl_nodes = root.xpath("./cac:LegalMonetaryTotal/cbc:TaxInclusiveAmount", namespaces=UBL_NS)
        tax_incl = _decimal_or_none(incl_nodes[0].text if incl_nodes else None)

        lmt_nodes = root.xpath("./cac:LegalMonetaryTotal", namespaces=UBL_NS)
        if lmt_nodes and not incl_nodes and tax_excl is not None and tax_amt is not None:
            expected = quantize_money(tax_excl + tax_amt)
            fixed = False
            if auto_fix:
                curr_attr = lmt_nodes[0].xpath("./cbc:TaxExclusiveAmount/@currencyID", namespaces=UBL_NS)
                curr_id = curr_attr[0] if curr_attr else "EUR"
                elem = etree.SubElement(lmt_nodes[0], f"{{{UBL_NS['cbc']}}}TaxInclusiveAmount", currencyID=curr_id)
                elem.text = f"{expected:.2f}"
                fixed = True
                mutated = True
                tax_incl = expected
            spec_br14 = RULES.get("BR-14")
            findings.append(
                Finding(
                    code="BR-14",
                    standard="EN16931",
                    severity="warning" if fixed else "error",
                    message=f"TaxInclusiveAmount is missing. Expected {expected:.2f}.",
                    fix_hint=spec_br14.fix_hint if spec_br14 else "Populate TaxInclusiveAmount = TaxExclusiveAmount + TaxAmount.",
                    auto_fixed=fixed,
                )
            )

        if tax_excl is not None and tax_amt is not None and incl_nodes:
            expected = quantize_money(tax_excl + tax_amt)
            if tax_incl != expected:
                fixed = False
                if auto_fix:
                    incl_nodes[0].text = f"{expected:.2f}"
                    fixed = True
                    mutated = True
                    tax_incl = expected
                spec = RULES["BR-CO-15"]
                findings.append(
                    Finding(
                        code=spec.code,
                        standard="EN16931",
                        severity="warning" if fixed else "error",
                        message=f"{spec.summary} Expected {expected:.2f}, got {tax_incl}.",
                        fix_hint=spec.fix_hint,
                        auto_fixed=fixed,
                    )
                )

        payable_nodes = root.xpath("./cac:LegalMonetaryTotal/cbc:PayableAmount", namespaces=UBL_NS)
        if payable_nodes and tax_incl is not None:
            pay_amt = _decimal_or_none(payable_nodes[0].text)
            if pay_amt is not None and pay_amt != tax_incl:
                fixed = False
                if auto_fix:
                    payable_nodes[0].text = f"{tax_incl:.2f}"
                    fixed = True
                    mutated = True
                spec_br15 = RULES.get("BR-15")
                findings.append(
                    Finding(
                        code="BR-15",
                        standard="EN16931",
                        severity="warning" if fixed else "error",
                        message=f"PayableAmount ({pay_amt}) does not match TaxInclusiveAmount ({tax_incl}).",
                        fix_hint=spec_br15.fix_hint if spec_br15 else "Populate PayableAmount = TaxInclusiveAmount.",
                        auto_fixed=fixed,
                    )
                )

    blocking_errors = [f for f in findings if f.severity == "error"]
    fixed_xml = (
        etree.tostring(root, xml_declaration=True, encoding="UTF-8").decode("utf-8")
        if mutated
        else None
    )
    return ValidationResult(format=fmt, valid=len(blocking_errors) == 0, findings=findings, fixed_xml=fixed_xml)


def validate_and_fix_ubl_xml(xml_payload: str, auto_fix: bool = True) -> ValidationResult:
    """Convenience alias for UBL XML validation and auto-fixing."""
    return validate_and_fix_invoice_xml(xml_payload, profile="auto", auto_fix=auto_fix)


def parse_ubl_xml(xml_content: Union[str, bytes]) -> Invoice:
    """Parses a standard UBL 2.1 XML e-invoice into an Invoice model."""
    raw_bytes = xml_content.encode("utf-8") if isinstance(xml_content, str) else xml_content
    root = ET.fromstring(raw_bytes)

    def find_text(element: Optional[ET.Element], tag_name: str) -> Optional[str]:
        if element is None:
            return None
        target = tag_name.lower()
        for child in element.iter():
            tag = child.tag.split("}")[-1].lower()
            if tag == target and child.text and child.text.strip():
                return child.text.strip()
        return None

    invoice_number = find_text(root, "ID")
    issue_date = find_text(root, "IssueDate")
    due_date = find_text(root, "DueDate")
    currency = find_text(root, "DocumentCurrencyCode") or "EUR"
    type_code = find_text(root, "InvoiceTypeCode") or "380"
    billing_ref = find_text(root, "BillingReference")
    buyer_ref = find_text(root, "BuyerReference")

    seller_name, seller_vat, seller_country = None, None, None
    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        if tag == "AccountingSupplierParty":
            seller_name = find_text(elem, "RegistrationName") or find_text(elem, "Name")
            seller_vat = find_text(elem, "CompanyID")
            seller_country = find_text(elem, "IdentificationCode")
            break

    buyer_name, buyer_vat, buyer_country = None, None, None
    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        if tag == "AccountingCustomerParty":
            buyer_name = find_text(elem, "RegistrationName") or find_text(elem, "Name")
            buyer_vat = find_text(elem, "CompanyID")
            buyer_country = find_text(elem, "IdentificationCode")
            break

    line_ext, tax_excl, tax_incl, payable, tax_tot = Decimal("0.00"), Decimal("0.00"), Decimal("0.00"), Decimal("0.00"), Decimal("0.00")
    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        if tag == "LegalMonetaryTotal":
            if val := find_text(elem, "LineExtensionAmount"):
                line_ext = Decimal(val)
            if val := find_text(elem, "TaxExclusiveAmount"):
                tax_excl = Decimal(val)
            if val := find_text(elem, "TaxInclusiveAmount"):
                tax_incl = Decimal(val)
            if val := find_text(elem, "PayableAmount"):
                payable = Decimal(val)
        elif tag == "TaxTotal":
            if val := find_text(elem, "TaxAmount"):
                tax_tot = Decimal(val)

    lines: List[InvoiceLine] = []
    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        if tag == "InvoiceLine":
            lid = find_text(elem, "ID")
            desc = find_text(elem, "Name") or find_text(elem, "Description") or "Line Item"
            qty_str = find_text(elem, "InvoicedQuantity") or "1.0"
            price_str = find_text(elem, "PriceAmount") or "0.0"
            ext_str = find_text(elem, "LineExtensionAmount") or str(Decimal(qty_str) * Decimal(price_str))

            lines.append(
                InvoiceLine(
                    id=lid,
                    name=desc,
                    description=desc,
                    quantity=Decimal(qty_str),
                    unit_price=Decimal(price_str),
                    line_extension_amount=Decimal(ext_str),
                )
            )

    return Invoice(
        invoice_number=invoice_number,
        issue_date=date.fromisoformat(issue_date) if issue_date else None,
        due_date=date.fromisoformat(due_date) if due_date else None,
        currency=currency,
        type_code=type_code,
        billing_reference=billing_ref,
        buyer_reference=buyer_ref,
        seller=Party(
            name=seller_name,
            tax_id=seller_vat,
            address=Address(country_code=seller_country) if seller_country else None,
        ),
        buyer=Party(
            name=buyer_name,
            tax_id=buyer_vat,
            address=Address(country_code=buyer_country) if buyer_country else None,
        ),
        lines=lines,
        totals=InvoiceMonetaryTotals(
            line_extension_amount=line_ext,
            tax_exclusive_amount=tax_excl,
            tax_total_amount=tax_tot,
            tax_inclusive_amount=tax_incl,
            payable_amount=payable,
        ),
    )



class InvoiceValidator:
    """Core validator engine executing validation rules on invoices."""

    def __init__(self, rules: Optional[List[Rule]] = None):
        self._rules: Dict[str, Rule] = {}
        initial_rules = rules if rules is not None else get_default_rules()
        for rule in initial_rules:
            self.register_rule(rule)

    def register_rule(self, rule: Rule) -> None:
        """Register or override a validation rule."""
        self._rules[rule.id] = rule

    def remove_rule(self, rule_id: str) -> Optional[Rule]:
        """Remove a rule by ID."""
        return self._rules.pop(rule_id, None)

    def get_rules(self) -> List[Rule]:
        """Return all active validation rules."""
        return list(self._rules.values())

    def validate(self, invoice_input: Union[Invoice, dict, str, bytes]) -> ValidationResult:
        """Validates an invoice from an Invoice model, dictionary, JSON string, or XML string."""
        invoice: Invoice

        if isinstance(invoice_input, Invoice):
            invoice = invoice_input
        elif isinstance(invoice_input, dict):
            invoice = Invoice.model_validate(invoice_input)
        elif isinstance(invoice_input, (str, bytes)):
            content = invoice_input.decode("utf-8") if isinstance(invoice_input, bytes) else invoice_input
            trimmed = content.strip()
            if trimmed.startswith("<"):
                invoice = parse_ubl_xml(trimmed)
            else:
                data = json.loads(trimmed)
                invoice = Invoice.model_validate(data)
        else:
            raise ValueError(f"Unsupported invoice input format: {type(invoice_input)}")

        errors: List[ValidationIssue] = []
        warnings: List[ValidationIssue] = []
        passed_count = 0
        failed_count = 0

        for rule in self._rules.values():
            issues = rule.evaluate(invoice)
            if issues:
                failed_count += 1
                for issue in issues:
                    if issue.severity == RuleSeverity.ERROR:
                        errors.append(issue)
                    elif issue.severity in (RuleSeverity.WARNING, RuleSeverity.INFO):
                        warnings.append(issue)
            else:
                passed_count += 1

        is_valid = len(errors) == 0

        findings = [
            Finding(
                code=issue.rule_id,
                standard=issue.standard or "EN16931",
                severity=issue.severity.value if hasattr(issue.severity, "value") else str(issue.severity),
                message=issue.message,
                fix_hint=issue.fix_hint or "",
            )
            for issue in (errors + warnings)
        ]

        return ValidationResult(
            valid=is_valid,
            findings=findings,
            invoice_number=invoice.invoice_number,
            total_rules_evaluated=len(self._rules),
            passed_rules=passed_count,
            failed_rules=failed_count,
            errors=errors,
            warnings=warnings,
            summary={
                "status": "VALID" if is_valid else "INVALID",
                "currency": invoice.currency,
                "type_code": invoice.type_code,
                "lines_count": len(invoice.lines),
                "error_count": len(errors),
                "warning_count": len(warnings),
                "payable_amount": float(invoice.totals.payable_amount) if invoice.totals else None,
            },
        )

    def validate_batch(self, invoices: List[Union[Invoice, dict, str]]) -> List[ValidationResult]:
        """Validates a batch of invoices in sequence."""
        return [self.validate(inv) for inv in invoices]

