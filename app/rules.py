"""Business rules for Electronic Invoice Validation (inspired by EN 16931 & Peppol BIS 3.0)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
import re
from typing import TYPE_CHECKING, Any, Callable, List, Optional
from pydantic import BaseModel

if TYPE_CHECKING:
    from app.validator import Invoice


@dataclass(frozen=True)
class RuleSpec:
    code: str
    standard: str
    severity: str  # "error" | "warning"
    summary: str
    fix_hint: str


RULES: dict[str, RuleSpec] = {
    "BR-01": RuleSpec(
        code="BR-01",
        standard="EN16931",
        severity="error",
        summary="Invoice ID (cbc:ID) is missing or blank.",
        fix_hint="Populate a non-empty unique invoice identifier in cbc:ID.",
    ),
    "BR-05": RuleSpec(
        code="BR-05",
        standard="EN16931",
        severity="error",
        summary="Invoice type code (cbc:InvoiceTypeCode) is missing or not a recognized UN/CEFACT 1001 code.",
        fix_hint="Specify a recognized UN/CEFACT 1001 code such as 380 (Commercial invoice) or 381 (Credit note).",
    ),
    "BR-10": RuleSpec(
        code="BR-10",
        standard="EN16931",
        severity="error",
        summary="Buyer party legal name (cbc:Name) is missing or blank.",
        fix_hint="Provide the buyer legal entity name under cac:AccountingCustomerParty/cac:Party/cac:PartyName/cbc:Name.",
    ),
    "BR-11": RuleSpec(
        code="BR-11",
        standard="EN16931",
        severity="error",
        summary="Seller postal address country code is missing or not a certified ISO 3166-1 alpha-2 code.",
        fix_hint="Ensure the seller country code is populated with a certified two-letter ISO 3166-1 alpha-2 code (e.g. DE, FR, NL).",
    ),
    "BR-12": RuleSpec(
        code="BR-12",
        standard="EN16931",
        severity="error",
        summary="Buyer postal address country code is missing or not a certified ISO 3166-1 alpha-2 code.",
        fix_hint="Ensure the buyer country code is populated with a certified two-letter ISO 3166-1 alpha-2 code (e.g. FR, IT, ES).",
    ),
    "BR-13": RuleSpec(
        code="BR-13",
        standard="EN16931",
        severity="error",
        summary="Invoice total amount without VAT (cbc:TaxExclusiveAmount) is missing.",
        fix_hint="Populate TaxExclusiveAmount equal to sum of invoice line net amounts minus document allowances plus document charges.",
    ),
    "BR-14": RuleSpec(
        code="BR-14",
        standard="EN16931",
        severity="error",
        summary="Invoice total amount with VAT (cbc:TaxInclusiveAmount) is missing.",
        fix_hint="Calculate TaxInclusiveAmount = TaxExclusiveAmount + TaxAmount.",
    ),
    "BR-15": RuleSpec(
        code="BR-15",
        standard="EN16931",
        severity="error",
        summary="Amount due for payment (cbc:PayableAmount) is missing.",
        fix_hint="Populate PayableAmount = TaxInclusiveAmount - PrepaidAmount + RoundingAmount.",
    ),
    "BR-16": RuleSpec(
        code="BR-16",
        standard="EN16931",
        severity="error",
        summary="Each invoice line must declare an Item Name (cac:Item/cbc:Name).",
        fix_hint="Add a descriptive item name for each billed product or service in cac:Item/cbc:Name.",
    ),
    "BR-CO-15": RuleSpec(
        code="BR-CO-15",
        standard="EN16931",
        severity="error",
        summary="TaxInclusiveAmount does not equal TaxExclusiveAmount + TaxAmount.",
        fix_hint="Recalculate TaxInclusiveAmount = TaxExclusiveAmount + TaxAmount (2-decimal rounding).",
    ),
    "PEPPOL-EN16931-R003": RuleSpec(
        code="PEPPOL-EN16931-R003",
        standard="PEPPOL-BIS-3",
        severity="error",
        summary="BuyerReference (cbc:BuyerReference) is required for Peppol BIS 3.0.",
        fix_hint="Add cbc:BuyerReference or reference your order ID.",
    ),
    "PEPPOL-EN16931-R006": RuleSpec(
        code="PEPPOL-EN16931-R006",
        standard="PEPPOL-BIS-3",
        severity="error",
        summary="Buyer electronic address identifier (EndpointID, BT-49) is required for Peppol BIS 3.0 network delivery.",
        fix_hint="Provide the buyer Peppol EndpointID with approved ISO 6523 scheme (e.g. schemeID='0088' or '9948').",
    ),
    "PEPPOL-EN16931-R014": RuleSpec(
        code="PEPPOL-EN16931-R014",
        standard="PEPPOL-BIS-3",
        severity="error",
        summary="Payee financial account identifier (IBAN) is mandatory when PaymentMeansCode is credit transfer (30 or 58).",
        fix_hint="Provide the payee bank account IBAN without whitespace under cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:ID.",
    ),
    "BR-DE-12": RuleSpec(
        code="BR-DE-12",
        standard="XRechnung",
        severity="error",
        summary="Seller contact email address (cbc:ElectronicMail) or telephone (cbc:Telephone) is mandatory in XRechnung.",
        fix_hint="Provide seller contact point with a valid email address under cac:Contact/cbc:ElectronicMail.",
    ),
    "BR-DE-14": RuleSpec(
        code="BR-DE-14",
        standard="XRechnung",
        severity="error",
        summary="XRechnung Leitweg-ID format invalid: must contain valid German state prefix and checksum.",
        fix_hint="Ensure BuyerReference Leitweg-ID matches the German federal format: StatePrefix-SubUnit-CheckDigit.",
    ),
    "FX-PROFILE-MIN": RuleSpec(
        code="FX-PROFILE-MIN",
        standard="Factur-X",
        severity="error",
        summary="Factur-X profile mismatch: Document contains line items while declared profile is MINIMUM or BASIC WL.",
        fix_hint="Upgrade declared profile to urn:factur-x.eu:1p0:basic or remove line items.",
    ),
    "FX-SIRET-CHORUS": RuleSpec(
        code="FX-SIRET-CHORUS",
        standard="Factur-X",
        severity="error",
        summary="Chorus Pro public entity validation error: Buyer SIRET must contain 14 digits with valid Luhn checksum.",
        fix_hint="Ensure buyer public administration identifier is populated with a certified 14-digit SIRET number.",
    ),
    "FX-TVA-INTRA": RuleSpec(
        code="FX-TVA-INTRA",
        standard="Factur-X",
        severity="error",
        summary="French intra-community VAT number format invalid: Must follow FR + 2 key digits + 9 SIREN digits.",
        fix_hint="Calculate French VAT key: (12 + 3 * (SIREN % 97)) % 97 and format as FR[key][SIREN].",
    ),
    "KSEF-P-18A": RuleSpec(
        code="KSEF-P-18A",
        standard="KSeF",
        severity="error",
        summary="KSeF mandatory split payment mechanism: Flag P_18A required when gross total exceeds 15,000 PLN with Annex 15 goods.",
        fix_hint="Set <P_18A>1</P_18A> to indicate mandatory Polish Split Payment Mechanism (MPP).",
    ),
    "KSEF-KOR-NR-KSEF": RuleSpec(
        code="KSEF-KOR-NR-KSEF",
        standard="KSeF",
        severity="error",
        summary="KSeF corrective reference error: Original invoice 35-character KSeF platform number format is invalid.",
        fix_hint="Verify 35-character alphanumeric KSeF reference structure: 10-digit NIP + 8-digit date + 6-char hex + 6-char hex + 2-char check digits.",
    ),
    "DHL-AWB-01": RuleSpec(
        code="DHL-AWB-01",
        standard="DHL Express",
        severity="error",
        summary="DHL Express tracking number validation error: 10-digit Air Waybill failed modulo-7 check digit calculation.",
        fix_hint="Verify the 10-digit AWB tracking number; the final digit must equal (first 9 digits % 7).",
    ),
    "UPS-PRO-01": RuleSpec(
        code="UPS-PRO-01",
        standard="UPS SCS",
        severity="error",
        summary="UPS SCS freight invoice rejection: Progressive tracking PRO number format is invalid.",
        fix_hint="Provide a valid 9 or 10-digit UPS Freight PRO number conforming to certified SCAC format.",
    ),
    "WMT-810-PO": RuleSpec(
        code="WMT-810-PO",
        standard="Walmart EDI",
        severity="error",
        summary="Walmart EDI 810 invoice rejection: Purchase order number length must be exactly 10 digits (BIG04).",
        fix_hint="Pad or format the Walmart purchase order number to certified 10-digit numeric string.",
    ),
    "AMZ-PO-MISMATCH": RuleSpec(
        code="AMZ-PO-MISMATCH",
        standard="Amazon Vendor Central",
        severity="error",
        summary="Amazon Vendor Central rejection: Purchase order reference does not match open confirmed order in Vendor Central.",
        fix_hint="Ensure purchase order number corresponds to an active confirmed Amazon purchase order.",
    ),
}


def quantize_money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"))


class RuleSeverity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class RuleCategory(str, Enum):
    CORE = "CORE"
    PARTIES = "PARTIES"
    DATES = "DATES"
    AMOUNTS = "AMOUNTS"
    TAX = "TAX"
    VAT = "VAT"
    LINES = "LINES"
    PAYMENT = "PAYMENT"


class ValidationIssue(BaseModel):
    rule_id: str
    field: Optional[str] = None
    message: str
    severity: RuleSeverity
    category: RuleCategory
    fix_hint: Optional[str] = None
    standard: Optional[str] = None

    model_config = {"frozen": True}



class Rule:
    """Represents a business rule executed against an Invoice."""

    def __init__(
        self,
        rule_id: str,
        name: str,
        description: str,
        category: RuleCategory,
        severity: RuleSeverity,
        validator_func: Callable[[Invoice], List[ValidationIssue]],
        standard: str = "EN16931",
        fix_hint: Optional[str] = None,
    ):
        self.id = rule_id
        self.name = name
        self.description = description
        self.category = category
        self.severity = severity
        self.validator_func = validator_func
        self.standard = standard
        self.fix_hint = fix_hint

    @property
    def spec(self) -> Optional[RuleSpec]:
        return RULES.get(self.id)

    def evaluate(self, invoice: Invoice) -> List[ValidationIssue]:
        try:
            return self.validator_func(invoice)
        except Exception as exc:
            return [
                ValidationIssue(
                    rule_id=self.id,
                    field=None,
                    message=f"Rule execution failed unexpectedly: {exc}",
                    severity=RuleSeverity.ERROR,
                    category=self.category,
                )
            ]


# Common ISO 4217 Currency Codes
COMMON_CURRENCIES = {
    "USD", "EUR", "GBP", "JPY", "CAD", "AUD", "CHF", "CNY", "SEK", "NZD",
    "MXN", "SGD", "HKD", "NOK", "KRW", "TRY", "INR", "BRL", "ZAR", "DKK",
    "PLN", "TWD", "THB", "IDR", "HUF", "CZK", "ILS", "CLP", "PHP", "AED",
    "COP", "SAR", "MYR", "RON", "BGN"
}

COUNTRY_CODE_REGEX = re.compile(r"^[A-Z]{2}$")
CURRENCY_CODE_REGEX = re.compile(r"^[A-Z]{3}$")
TOLERANCE = Decimal("0.02")


def _is_close(val1: Optional[Decimal], val2: Optional[Decimal], tol: Decimal = TOLERANCE) -> bool:
    if val1 is None or val2 is None:
        return False
    return abs(val1 - val2) <= tol


def rule_br_01(invoice: Invoice) -> List[ValidationIssue]:
    """BR-01: An Invoice must have an Invoice Number."""
    if not invoice.invoice_number or not invoice.invoice_number.strip():
        spec = RULES.get("BR-01")
        return [
            ValidationIssue(
                rule_id="BR-01",
                field="invoice_number",
                message=spec.summary if spec else "Invoice ID (cbc:ID) is missing or blank.",
                severity=RuleSeverity.ERROR,
                category=RuleCategory.CORE,
                fix_hint=spec.fix_hint if spec else "Populate a non-empty unique invoice identifier in cbc:ID.",
                standard=spec.standard if spec else "EN16931",
            )
        ]
    return []


def rule_br_02(invoice: Invoice) -> List[ValidationIssue]:
    """BR-02: An Invoice must have an Invoice Issue Date."""
    if not invoice.issue_date:
        return [
            ValidationIssue(
                rule_id="BR-02",
                field="issue_date",
                message="Invoice must contain an issue_date.",
                severity=RuleSeverity.ERROR,
                category=RuleCategory.DATES,
            )
        ]
    return []


def rule_br_03(invoice: Invoice) -> List[ValidationIssue]:
    """BR-03: Due date cannot be earlier than issue date."""
    issues = []
    if invoice.issue_date and invoice.due_date:
        if invoice.due_date < invoice.issue_date:
            issues.append(
                ValidationIssue(
                    rule_id="BR-03",
                    field="due_date",
                    message=(
                        f"Invoice due_date ({invoice.due_date}) cannot be earlier "
                        f"than issue_date ({invoice.issue_date})."
                    ),
                    severity=RuleSeverity.ERROR,
                    category=RuleCategory.DATES,
                )
            )
    return issues


def rule_br_04(invoice: Invoice) -> List[ValidationIssue]:
    """BR-04: Currency code must be a valid 3-letter ISO 4217 code."""
    issues = []
    if not invoice.currency:
        issues.append(
            ValidationIssue(
                rule_id="BR-04",
                field="currency",
                message="Invoice must declare a currency.",
                severity=RuleSeverity.ERROR,
                category=RuleCategory.CORE,
            )
        )
    elif not CURRENCY_CODE_REGEX.match(invoice.currency.upper()):
        issues.append(
            ValidationIssue(
                rule_id="BR-04",
                field="currency",
                message=f"Invalid currency code format '{invoice.currency}'. Must be 3 uppercase letters.",
                severity=RuleSeverity.ERROR,
                category=RuleCategory.CORE,
            )
        )
    elif invoice.currency.upper() not in COMMON_CURRENCIES:
        issues.append(
            ValidationIssue(
                rule_id="BR-04",
                field="currency",
                message=f"Currency '{invoice.currency}' is not in standard ISO 4217 active registry list.",
                severity=RuleSeverity.WARNING,
                category=RuleCategory.CORE,
            )
        )
    return issues


def rule_br_05(invoice: Invoice) -> List[ValidationIssue]:
    """BR-05: Invoice type code must be valid UN/CEFACT 1001 code."""
    valid_type_codes = {"380", "381", "384", "389"}
    if invoice.type_code and str(invoice.type_code) not in valid_type_codes:
        return [
            ValidationIssue(
                rule_id="BR-05",
                field="type_code",
                message=(
                    f"Invoice type_code '{invoice.type_code}' is not a recognized UN/CEFACT 1001 code "
                    f"(expected one of: {sorted(list(valid_type_codes))})."
                ),
                severity=RuleSeverity.WARNING,
                category=RuleCategory.CORE,
            )
        ]
    return []



def rule_br_06(invoice: Invoice) -> List[ValidationIssue]:
    """BR-06: Seller must have name and tax_id or company_id."""
    issues = []
    if not invoice.seller:
        return [
            ValidationIssue(
                rule_id="BR-06",
                field="seller",
                message="Invoice must contain seller details.",
                severity=RuleSeverity.ERROR,
                category=RuleCategory.PARTIES,
            )
        ]

    if not invoice.seller.name or not invoice.seller.name.strip():
        issues.append(
            ValidationIssue(
                rule_id="BR-06",
                field="seller.name",
                message="Seller must have a legal name.",
                severity=RuleSeverity.ERROR,
                category=RuleCategory.PARTIES,
            )
        )

    if not invoice.seller.tax_id and not invoice.seller.company_id:
        issues.append(
            ValidationIssue(
                rule_id="BR-06",
                field="seller.tax_id",
                message="Seller must specify at least one of tax_id, vat_id, or company_id.",
                severity=RuleSeverity.ERROR,
                category=RuleCategory.PARTIES,
            )
        )
    return issues


def rule_br_07(invoice: Invoice) -> List[ValidationIssue]:
    """BR-07: Buyer must have name."""
    if not invoice.buyer or not invoice.buyer.name or not invoice.buyer.name.strip():
        return [
            ValidationIssue(
                rule_id="BR-07",
                field="buyer.name",
                message="Buyer must have a legal name.",
                severity=RuleSeverity.ERROR,
                category=RuleCategory.PARTIES,
            )
        ]
    return []


def rule_br_08(invoice: Invoice) -> List[ValidationIssue]:
    """BR-08: Seller and Buyer country codes must be valid ISO 3166-1 alpha-2."""
    issues = []
    if invoice.seller and invoice.seller.address and invoice.seller.address.country_code:
        cc = invoice.seller.address.country_code.upper()
        if not COUNTRY_CODE_REGEX.match(cc):
            issues.append(
                ValidationIssue(
                    rule_id="BR-08",
                    field="seller.address.country_code",
                    message=f"Seller country code '{cc}' is not a valid 2-letter ISO 3166-1 alpha-2 code.",
                    severity=RuleSeverity.ERROR,
                    category=RuleCategory.PARTIES,
                )
            )

    if invoice.buyer and invoice.buyer.address and invoice.buyer.address.country_code:
        cc = invoice.buyer.address.country_code.upper()
        if not COUNTRY_CODE_REGEX.match(cc):
            issues.append(
                ValidationIssue(
                    rule_id="BR-08",
                    field="buyer.address.country_code",
                    message=f"Buyer country code '{cc}' is not a valid 2-letter ISO 3166-1 alpha-2 code.",
                    severity=RuleSeverity.ERROR,
                    category=RuleCategory.PARTIES,
                )
            )
    return issues



def rule_br_09(invoice: Invoice) -> List[ValidationIssue]:
    """BR-09: Seller VAT ID prefix consistency check."""
    issues = []
    if invoice.seller and invoice.seller.tax_id and invoice.seller.address and invoice.seller.address.country_code:
        vat = invoice.seller.tax_id.strip().upper()
        country = invoice.seller.address.country_code.strip().upper()
        expected_prefix = "EL" if country == "GR" else country
        if len(vat) > 4 and vat[:2].isalpha() and vat[:2] != expected_prefix:
            issues.append(
                ValidationIssue(
                    rule_id="BR-09",
                    field="seller.tax_id",
                    message=(
                        f"Seller VAT ID '{vat}' prefix '{vat[:2]}' differs from seller country code '{country}'."
                    ),
                    severity=RuleSeverity.WARNING,
                    category=RuleCategory.VAT,
                )
            )
    return issues


def rule_br_10(invoice: Invoice) -> List[ValidationIssue]:
    """BR-10: An Invoice must contain at least one invoice line."""
    if not invoice.lines:
        return [
            ValidationIssue(
                rule_id="BR-10",
                field="lines",
                message="Invoice must contain at least one invoice line item.",
                severity=RuleSeverity.ERROR,
                category=RuleCategory.LINES,
            )
        ]
    return []


def rule_br_11(invoice: Invoice) -> List[ValidationIssue]:
    """BR-11: Line item quantity, unit price, and description check."""
    issues = []
    for idx, line in enumerate(invoice.lines):
        line_field = f"lines[{idx}]"
        if not line.name and not line.description:
            issues.append(
                ValidationIssue(
                    rule_id="BR-11",
                    field=f"{line_field}.description",
                    message=f"Line {idx + 1} must have an item name or description.",
                    severity=RuleSeverity.ERROR,
                    category=RuleCategory.LINES,
                )
            )

        if line.quantity == 0:
            issues.append(
                ValidationIssue(
                    rule_id="BR-11",
                    field=f"{line_field}.quantity",
                    message=f"Line {idx + 1} quantity cannot be zero.",
                    severity=RuleSeverity.ERROR,
                    category=RuleCategory.LINES,
                )
            )

        if line.unit_price < 0 and str(invoice.type_code) != "381":
            issues.append(
                ValidationIssue(
                    rule_id="BR-11",
                    field=f"{line_field}.unit_price",
                    message=f"Line {idx + 1} unit price ({line.unit_price}) cannot be negative.",
                    severity=RuleSeverity.ERROR,
                    category=RuleCategory.LINES,
                )
            )
    return issues


def rule_br_12(invoice: Invoice) -> List[ValidationIssue]:
    """BR-12: Line net amount calculation: line_extension_amount == (quantity * unit_price - discount + charge)."""
    issues = []
    for idx, line in enumerate(invoice.lines):
        line_field = f"lines[{idx}]"
        expected = (line.quantity * line.unit_price) - (line.discount or Decimal("0.00")) + (line.charge or Decimal("0.00"))
        expected_rounded = round(expected, 2)
        if not _is_close(line.line_extension_amount, expected_rounded):
            issues.append(
                ValidationIssue(
                    rule_id="BR-12",
                    field=f"{line_field}.line_extension_amount",
                    message=(
                        f"Line {idx + 1} amount mismatch: line_extension_amount ({line.line_extension_amount}) "
                        f"does not match calculated amount ({expected_rounded})."
                    ),
                    severity=RuleSeverity.ERROR,
                    category=RuleCategory.AMOUNTS,
                )
            )
    return issues



def rule_br_13(invoice: Invoice) -> List[ValidationIssue]:
    """BR-13: Sum of line extension amounts must equal totals.line_extension_amount."""
    if not invoice.lines or not invoice.totals:
        return []

    calculated_total = sum((line.line_extension_amount for line in invoice.lines), Decimal("0.00"))
    declared_total = invoice.totals.line_extension_amount

    if not _is_close(calculated_total, declared_total):
        return [
            ValidationIssue(
                rule_id="BR-13",
                field="totals.line_extension_amount",
                message=(
                    f"Total line extension amount ({declared_total}) does not match "
                    f"the sum of individual line amounts ({calculated_total})."
                ),
                severity=RuleSeverity.ERROR,
                category=RuleCategory.AMOUNTS,
            )
        ]
    return []


def rule_br_14(invoice: Invoice) -> List[ValidationIssue]:
    """BR-14: Tax exclusive amount must equal line_extension_amount - allowances + charges."""
    if not invoice.totals:
        return []

    t = invoice.totals
    expected = (
        t.line_extension_amount
        - (t.allowances_total or Decimal("0.00"))
        + (t.charges_total or Decimal("0.00"))
    )
    if not _is_close(t.tax_exclusive_amount, expected):
        return [
            ValidationIssue(
                rule_id="BR-14",
                field="totals.tax_exclusive_amount",
                message=(
                    f"Tax exclusive amount ({t.tax_exclusive_amount}) does not match expected "
                    f"amount ({expected}) calculated from line extensions, allowances, and charges."
                ),
                severity=RuleSeverity.ERROR,
                category=RuleCategory.AMOUNTS,
            )
        ]
    return []


def rule_br_15(invoice: Invoice) -> List[ValidationIssue]:
    """BR-15: Tax breakdown sum check."""
    if not invoice.totals:
        return []

    if invoice.tax_breakdowns:
        breakdown_sum = sum((tb.tax_amount for tb in invoice.tax_breakdowns), Decimal("0.00"))
        if not _is_close(breakdown_sum, invoice.totals.tax_total_amount):
            return [
                ValidationIssue(
                    rule_id="BR-15",
                    field="totals.tax_total_amount",
                    message=(
                        f"Total tax amount ({invoice.totals.tax_total_amount}) does not equal "
                        f"sum of tax breakdown amounts ({breakdown_sum})."
                    ),
                    severity=RuleSeverity.ERROR,
                    category=RuleCategory.TAX,
                )
            ]
    return []


def rule_br_co_15(invoice: Invoice) -> List[ValidationIssue]:
    """BR-CO-15: TaxInclusiveAmount does not equal TaxExclusiveAmount + TaxAmount."""
    if not invoice.totals:
        return []

    t = invoice.totals
    expected = quantize_money(t.tax_exclusive_amount + t.tax_total_amount)
    actual = quantize_money(t.tax_inclusive_amount)
    if not _is_close(actual, expected):
        spec = RULES.get("BR-CO-15")
        return [
            ValidationIssue(
                rule_id="BR-CO-15",
                field="totals.tax_inclusive_amount",
                message=spec.summary if spec else "TaxInclusiveAmount does not equal TaxExclusiveAmount + TaxAmount.",
                severity=RuleSeverity.ERROR,
                category=RuleCategory.AMOUNTS,
                fix_hint=spec.fix_hint if spec else "Recalculate TaxInclusiveAmount = TaxExclusiveAmount + TaxAmount (2-decimal rounding).",
                standard=spec.standard if spec else "EN16931",
            )
        ]
    return []


rule_br_16 = rule_br_co_15


def rule_br_17(invoice: Invoice) -> List[ValidationIssue]:
    """BR-17: Payable amount must equal tax_inclusive_amount - prepaid_amount + rounding_amount."""
    if not invoice.totals:
        return []

    t = invoice.totals
    expected = (
        t.tax_inclusive_amount
        - (t.prepaid_amount or Decimal("0.00"))
        + (t.rounding_amount or Decimal("0.00"))
    )
    if not _is_close(t.payable_amount, expected):
        return [
            ValidationIssue(
                rule_id="BR-17",
                field="totals.payable_amount",
                message=(
                    f"Payable amount ({t.payable_amount}) does not match expected amount ({expected}) "
                    f"(tax_inclusive - prepaid + rounding)."
                ),
                severity=RuleSeverity.ERROR,
                category=RuleCategory.AMOUNTS,
            )
        ]
    return []



def rule_br_18(invoice: Invoice) -> List[ValidationIssue]:
    """BR-18: Payment instructions check when payable amount is positive."""
    if invoice.totals and invoice.totals.payable_amount > Decimal("0.00"):
        if not invoice.payment_means or (
            not invoice.payment_means.iban
            and not invoice.payment_means.payee_financial_account
            and not invoice.payment_means.payment_means_code
        ):
            return [
                ValidationIssue(
                    rule_id="BR-18",
                    field="payment_means",
                    message="Invoice has a positive payable amount but contains no payment instructions or bank details.",
                    severity=RuleSeverity.WARNING,
                    category=RuleCategory.PAYMENT,
                )
            ]
    return []


def rule_br_19(invoice: Invoice) -> List[ValidationIssue]:
    """BR-19: Credit note (type 381) reference check."""
    if str(invoice.type_code) == "381":
        if not invoice.billing_reference:
            return [
                ValidationIssue(
                    rule_id="BR-19",
                    field="billing_reference",
                    message="Credit Note (type_code 381) should reference the original invoice number in billing_reference.",
                    severity=RuleSeverity.WARNING,
                    category=RuleCategory.CORE,
                )
            ]
    return []


def rule_peppol_r003(invoice: Invoice) -> List[ValidationIssue]:
    """PEPPOL-EN16931-R003: BuyerReference (cbc:BuyerReference) is required for Peppol BIS 3.0."""
    if not invoice.buyer_reference or not invoice.buyer_reference.strip():
        spec = RULES.get("PEPPOL-EN16931-R003")
        return [
            ValidationIssue(
                rule_id="PEPPOL-EN16931-R003",
                field="buyer_reference",
                message=spec.summary if spec else "BuyerReference (cbc:BuyerReference) is required for Peppol BIS 3.0.",
                severity=RuleSeverity.ERROR,
                category=RuleCategory.CORE,
                fix_hint=spec.fix_hint if spec else "Add cbc:BuyerReference or reference your order ID.",
                standard=spec.standard if spec else "PEPPOL-BIS-3",
            )
        ]
    return []


def get_default_rules() -> List[Rule]:
    """Returns the standard default business rules."""
    return [
        Rule("BR-01", "Mandatory Invoice Number", "An Invoice must contain an invoice_number", RuleCategory.CORE, RuleSeverity.ERROR, rule_br_01, standard="EN16931", fix_hint="Populate a non-empty unique invoice identifier in cbc:ID."),
        Rule("BR-02", "Mandatory Issue Date", "An Invoice must contain an issue_date", RuleCategory.DATES, RuleSeverity.ERROR, rule_br_02),
        Rule("BR-03", "Due Date Chronology", "Due date cannot precede issue date", RuleCategory.DATES, RuleSeverity.ERROR, rule_br_03),
        Rule("BR-04", "Currency Code", "Currency code must follow ISO 4217 standard", RuleCategory.CORE, RuleSeverity.ERROR, rule_br_04),
        Rule("BR-05", "Invoice Type Code", "Invoice type code must be recognized UN/CEFACT 1001 code", RuleCategory.CORE, RuleSeverity.WARNING, rule_br_05),
        Rule("BR-06", "Seller Identity", "Seller must have name and tax or business registration ID", RuleCategory.PARTIES, RuleSeverity.ERROR, rule_br_06),
        Rule("BR-07", "Buyer Identity", "Buyer must have name", RuleCategory.PARTIES, RuleSeverity.ERROR, rule_br_07),
        Rule("BR-08", "Country Code Format", "Country codes must be 2 uppercase ISO 3166-1 alpha-2 letters", RuleCategory.PARTIES, RuleSeverity.ERROR, rule_br_08),
        Rule("BR-09", "VAT Prefix Consistency", "Seller VAT number should match country code prefix", RuleCategory.VAT, RuleSeverity.WARNING, rule_br_09),
        Rule("BR-10", "At Least One Line", "Invoice must have at least one line item", RuleCategory.LINES, RuleSeverity.ERROR, rule_br_10),
        Rule("BR-11", "Line Item Integrity", "Line item quantity cannot be 0, unit price cannot be negative, name required", RuleCategory.LINES, RuleSeverity.ERROR, rule_br_11),
        Rule("BR-12", "Line Net Calculation", "Line extension amount must match quantity * unit_price - discount + charge", RuleCategory.AMOUNTS, RuleSeverity.ERROR, rule_br_12),
        Rule("BR-13", "Line Extension Sum", "Sum of line net amounts must equal totals.line_extension_amount", RuleCategory.AMOUNTS, RuleSeverity.ERROR, rule_br_13),
        Rule("BR-14", "Tax Exclusive Calculation", "Tax exclusive amount must match line extension - allowances + charges", RuleCategory.AMOUNTS, RuleSeverity.ERROR, rule_br_14),
        Rule("BR-15", "Tax Breakdown Sum", "Sum of tax breakdown amounts must match total tax amount", RuleCategory.TAX, RuleSeverity.ERROR, rule_br_15),
        Rule("BR-CO-15", "Tax Inclusive Calculation", "TaxInclusiveAmount does not equal TaxExclusiveAmount + TaxAmount", RuleCategory.AMOUNTS, RuleSeverity.ERROR, rule_br_co_15, standard="EN16931", fix_hint="Recalculate TaxInclusiveAmount = TaxExclusiveAmount + TaxAmount (2-decimal rounding)."),
        Rule("BR-17", "Payable Amount Calculation", "Payable amount must equal tax inclusive - prepaid + rounding", RuleCategory.AMOUNTS, RuleSeverity.ERROR, rule_br_17),
        Rule("BR-18", "Payment Details Requirement", "Warning when payable amount is positive but payment means are absent", RuleCategory.PAYMENT, RuleSeverity.WARNING, rule_br_18),
        Rule("BR-19", "Credit Note Reference", "Credit notes should specify original billing reference", RuleCategory.CORE, RuleSeverity.WARNING, rule_br_19),
        Rule("PEPPOL-EN16931-R003", "Buyer Reference", "BuyerReference (cbc:BuyerReference) is required for Peppol BIS 3.0", RuleCategory.CORE, RuleSeverity.ERROR, rule_peppol_r003, standard="PEPPOL-BIS-3", fix_hint="Add cbc:BuyerReference or reference your order ID."),
    ]

