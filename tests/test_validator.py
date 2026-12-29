"""Unit and integration tests for E-Invoice Validator."""

from datetime import date
from decimal import Decimal
import pytest

try:
    from fastapi.testclient import TestClient
    HAS_TESTCLIENT = True
except (ImportError, RuntimeError):
    HAS_TESTCLIENT = False

from app.main import app, health_check, list_rules, validate_batch
from app.rules import (
    RULES,
    Rule,
    RuleCategory,
    RuleSeverity,
    RuleSpec,
    ValidationIssue,
    quantize_money,
)
from app.validator import (
    Address,
    Finding,
    Invoice,
    InvoiceLine,
    InvoiceMonetaryTotals,
    InvoiceValidator,
    Party,
    PaymentMeans,
    TaxBreakdown,
    ValidationResult,
    parse_ubl_xml,
    validate_and_fix_ubl_xml,
)

SAMPLE_UBL = """<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
    <cbc:ID>INV-12345</cbc:ID>
    <cbc:BuyerReference>PO-999</cbc:BuyerReference>
    <cac:TaxTotal>
        <cbc:TaxAmount>20.00</cbc:TaxAmount>
    </cac:TaxTotal>
    <cac:LegalMonetaryTotal>
        <cbc:TaxExclusiveAmount>100.00</cbc:TaxExclusiveAmount>
        <cbc:TaxInclusiveAmount>120.00</cbc:TaxInclusiveAmount>
    </cac:LegalMonetaryTotal>
</Invoice>"""


@pytest.fixture
def valid_invoice_dict():
    return {
        "invoice_number": "INV-2026-001",
        "issue_date": "2026-12-01",
        "due_date": "2026-12-31",
        "currency": "EUR",
        "type_code": "380",
        "buyer_reference": "BUYER-REF-12345",
        "seller": {
            "name": "Acme Industrial GmbH",
            "tax_id": "DE123456789",
            "company_id": "HRB 12345",
            "address": {
                "street": "Industriestrasse 10",
                "city": "Berlin",
                "postal_code": "10115",
                "country_code": "DE",
            },
        },
        "buyer": {
            "name": "Global Retail Corp",
            "tax_id": "FR987654321",
            "address": {
                "street": "12 Rue de Paris",
                "city": "Paris",
                "postal_code": "75001",
                "country_code": "FR",
            },
        },
        "payment_means": {
            "payment_means_code": "58",
            "iban": "DE89370400440532013000",
            "bic": "DBEEDD99",
        },
        "lines": [
            {
                "id": "1",
                "name": "Cloud Subscription Service",
                "quantity": 2,
                "unit_price": 50.00,
                "discount": 0.00,
                "charge": 0.00,
                "line_extension_amount": 100.00,
                "tax_rate": 19.00,
            },
            {
                "id": "2",
                "name": "Consulting Hourly Rate",
                "quantity": 5,
                "unit_price": 20.00,
                "discount": 0.00,
                "charge": 0.00,
                "line_extension_amount": 100.00,
                "tax_rate": 19.00,
            },
        ],
        "tax_breakdowns": [
            {
                "tax_rate": 19.00,
                "taxable_amount": 200.00,
                "tax_amount": 38.00,
                "tax_category": "S",
            }
        ],
        "totals": {
            "line_extension_amount": 200.00,
            "allowances_total": 0.00,
            "charges_total": 0.00,
            "tax_exclusive_amount": 200.00,
            "tax_total_amount": 38.00,
            "tax_inclusive_amount": 238.00,
            "prepaid_amount": 0.00,
            "rounding_amount": 0.00,
            "payable_amount": 238.00,
        },
    }


@pytest.fixture
def validator():
    return InvoiceValidator()


def test_valid_invoice(validator, valid_invoice_dict):
    result = validator.validate(valid_invoice_dict)
    assert result.is_valid is True
    assert len(result.errors) == 0
    assert result.invoice_number == "INV-2026-001"
    assert result.total_rules_evaluated > 0
    assert result.summary["status"] == "VALID"


def test_missing_invoice_number(validator, valid_invoice_dict):
    valid_invoice_dict["invoice_number"] = ""
    result = validator.validate(valid_invoice_dict)
    assert result.is_valid is False
    assert any(err.rule_id == "BR-01" for err in result.errors)


def test_missing_issue_date(validator, valid_invoice_dict):
    valid_invoice_dict["issue_date"] = None
    result = validator.validate(valid_invoice_dict)
    assert result.is_valid is False
    assert any(err.rule_id == "BR-02" for err in result.errors)


def test_due_date_before_issue_date(validator, valid_invoice_dict):
    valid_invoice_dict["issue_date"] = "2026-12-15"
    valid_invoice_dict["due_date"] = "2026-12-01"
    result = validator.validate(valid_invoice_dict)
    assert result.is_valid is False
    assert any(err.rule_id == "BR-03" for err in result.errors)


def test_invalid_currency_code(validator, valid_invoice_dict):
    valid_invoice_dict["currency"] = "EURO"  # 4 letters, invalid ISO code
    result = validator.validate(valid_invoice_dict)
    assert result.is_valid is False
    assert any(err.rule_id == "BR-04" for err in result.errors)


def test_missing_seller_tax_id(validator, valid_invoice_dict):
    valid_invoice_dict["seller"]["tax_id"] = None
    valid_invoice_dict["seller"]["company_id"] = None
    result = validator.validate(valid_invoice_dict)
    assert result.is_valid is False
    assert any(err.rule_id == "BR-06" for err in result.errors)


def test_invalid_country_code(validator, valid_invoice_dict):
    valid_invoice_dict["seller"]["address"]["country_code"] = "GER"
    result = validator.validate(valid_invoice_dict)
    assert result.is_valid is False
    assert any(err.rule_id == "BR-08" for err in result.errors)


def test_vat_prefix_mismatch_warning(validator, valid_invoice_dict):
    # VAT prefix is FR but country is DE
    valid_invoice_dict["seller"]["tax_id"] = "FR123456789"
    result = validator.validate(valid_invoice_dict)
    assert any(w.rule_id == "BR-09" for w in result.warnings)


def test_missing_lines(validator, valid_invoice_dict):
    valid_invoice_dict["lines"] = []
    result = validator.validate(valid_invoice_dict)
    assert result.is_valid is False
    assert any(err.rule_id == "BR-10" for err in result.errors)


def test_zero_line_quantity(validator, valid_invoice_dict):
    valid_invoice_dict["lines"][0]["quantity"] = 0
    result = validator.validate(valid_invoice_dict)
    assert result.is_valid is False
    assert any(err.rule_id == "BR-11" for err in result.errors)


def test_line_math_mismatch(validator, valid_invoice_dict):
    # 2 * 50 = 100, but line_extension_amount declared as 120
    valid_invoice_dict["lines"][0]["line_extension_amount"] = 120.00
    result = validator.validate(valid_invoice_dict)
    assert result.is_valid is False
    assert any(err.rule_id == "BR-12" for err in result.errors)


def test_totals_sum_mismatch(validator, valid_invoice_dict):
    valid_invoice_dict["totals"]["line_extension_amount"] = 300.00
    result = validator.validate(valid_invoice_dict)
    assert result.is_valid is False
    assert any(err.rule_id == "BR-13" for err in result.errors)


def test_tax_breakdown_mismatch(validator, valid_invoice_dict):
    valid_invoice_dict["tax_breakdowns"][0]["tax_amount"] = 50.00
    result = validator.validate(valid_invoice_dict)
    assert result.is_valid is False
    assert any(err.rule_id == "BR-15" for err in result.errors)


def test_payable_amount_mismatch(validator, valid_invoice_dict):
    valid_invoice_dict["totals"]["payable_amount"] = 999.00
    result = validator.validate(valid_invoice_dict)
    assert result.is_valid is False
    assert any(err.rule_id == "BR-17" for err in result.errors)



def test_missing_payment_instructions_warning(validator, valid_invoice_dict):
    valid_invoice_dict["payment_means"] = None
    result = validator.validate(valid_invoice_dict)
    # Valid is still True because this is only a warning!
    assert result.is_valid is True
    assert any(w.rule_id == "BR-18" for w in result.warnings)


def test_credit_note_reference_warning(validator, valid_invoice_dict):
    valid_invoice_dict["type_code"] = "381"
    valid_invoice_dict["billing_reference"] = None
    result = validator.validate(valid_invoice_dict)
    assert any(w.rule_id == "BR-19" for w in result.warnings)


def test_custom_rule_registration(valid_invoice_dict):
    custom_val = InvoiceValidator()

    def custom_eval(inv: Invoice):
        if inv.invoice_number and not inv.invoice_number.startswith("ACME-"):
            return [
                ValidationIssue(
                    rule_id="CUSTOM-01",
                    field="invoice_number",
                    message="Invoice number must start with 'ACME-'",
                    severity=RuleSeverity.ERROR,
                    category=RuleCategory.CORE,
                )
            ]
        return []

    custom_rule = Rule("CUSTOM-01", "ACME Prefix", "Enforce ACME prefix", RuleCategory.CORE, RuleSeverity.ERROR, custom_eval)
    custom_val.register_rule(custom_rule)

    res = custom_val.validate(valid_invoice_dict)
    assert res.is_valid is False
    assert any(err.rule_id == "CUSTOM-01" for err in res.errors)

    custom_val.remove_rule("CUSTOM-01")
    res_after = custom_val.validate(valid_invoice_dict)
    assert res_after.is_valid is True


def test_xml_ubl_parsing_and_validation(validator):
    ubl_xml = """<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
    <cbc:ID>INV-9999</cbc:ID>
    <cbc:IssueDate>2026-11-20</cbc:IssueDate>
    <cbc:DueDate>2026-12-20</cbc:DueDate>
    <cbc:InvoiceTypeCode>380</cbc:InvoiceTypeCode>
    <cbc:DocumentCurrencyCode>EUR</cbc:DocumentCurrencyCode>
    <cbc:BuyerReference>PO-2026-999</cbc:BuyerReference>
    <cac:AccountingSupplierParty>
        <cac:Party>
            <cac:PartyName><cbc:Name>Supplier Ltd</cbc:Name></cac:PartyName>
            <cac:PostalAddress><cac:Country><cbc:IdentificationCode>DE</cbc:IdentificationCode></cac:Country></cac:PostalAddress>
            <cac:PartyLegalEntity><cbc:CompanyID>DE999999999</cbc:CompanyID></cac:PartyLegalEntity>
        </cac:Party>
    </cac:AccountingSupplierParty>
    <cac:AccountingCustomerParty>
        <cac:Party>
            <cac:PartyName><cbc:Name>Buyer Corp</cbc:Name></cac:PartyName>
            <cac:PostalAddress><cac:Country><cbc:IdentificationCode>FR</cbc:IdentificationCode></cac:Country></cac:PostalAddress>
        </cac:Party>
    </cac:AccountingCustomerParty>
    <cac:LegalMonetaryTotal>
        <cbc:LineExtensionAmount>150.00</cbc:LineExtensionAmount>
        <cbc:TaxExclusiveAmount>150.00</cbc:TaxExclusiveAmount>
        <cbc:TaxInclusiveAmount>150.00</cbc:TaxInclusiveAmount>
        <cbc:PayableAmount>150.00</cbc:PayableAmount>
    </cac:LegalMonetaryTotal>
    <cac:InvoiceLine>
        <cbc:ID>1</cbc:ID>
        <cbc:InvoicedQuantity>1</cbc:InvoicedQuantity>
        <cbc:LineExtensionAmount>150.00</cbc:LineExtensionAmount>
        <cac:Item><cbc:Name>Consulting Services</cbc:Name></cac:Item>
        <cac:Price><cbc:PriceAmount>150.00</cbc:PriceAmount></cac:Price>
    </cac:InvoiceLine>
</Invoice>"""
    result = validator.validate(ubl_xml)
    assert result.invoice_number == "INV-9999"
    assert result.is_valid is True


def test_api_endpoints(valid_invoice_dict):
    if not HAS_TESTCLIENT:
        health = health_check()
        assert health["status"] == "healthy"
        rules_res = list_rules()
        assert rules_res["total"] > 0
        batch_res = validate_batch([valid_invoice_dict])
        assert len(batch_res) == 1
        assert batch_res[0].is_valid is True
        return

    client = TestClient(app)

    # Health check
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "healthy"

    # Rules endpoint
    res = client.get("/rules")
    assert res.status_code == 200
    assert res.json()["total"] > 0

    # Validate JSON endpoint
    res = client.post("/validate", json=valid_invoice_dict)
    assert res.status_code == 200
    data = res.json()
    assert data["is_valid"] is True

    # Validate Batch endpoint
    res = client.post("/validate/batch", json=[valid_invoice_dict, valid_invoice_dict])
    assert res.status_code == 200
    assert len(res.json()) == 2

    # Validate XML via endpoint
    xml_data = """<Invoice><ID>INV-100</ID><IssueDate>2026-10-10</IssueDate><DocumentCurrencyCode>USD</DocumentCurrencyCode>
    <BuyerReference>PO-2026-999</BuyerReference>
    <AccountingSupplierParty><Party><PartyName><Name>S</Name></PartyName><PartyLegalEntity><CompanyID>1</CompanyID></PartyLegalEntity></Party></AccountingSupplierParty>
    <AccountingCustomerParty><Party><PartyName><Name>B</Name></PartyName></Party></AccountingCustomerParty>
    <LegalMonetaryTotal><LineExtensionAmount>10.00</LineExtensionAmount><TaxExclusiveAmount>10.00</TaxExclusiveAmount><TaxInclusiveAmount>10.00</TaxInclusiveAmount><PayableAmount>10.00</PayableAmount></LegalMonetaryTotal>
    <InvoiceLine><ID>1</ID><InvoicedQuantity>1</InvoicedQuantity><LineExtensionAmount>10.00</LineExtensionAmount><Item><Name>Item</Name></Item><Price><PriceAmount>10.00</PriceAmount></Price></InvoiceLine></Invoice>"""
    res = client.post("/validate", content=xml_data, headers={"Content-Type": "application/xml"})
    assert res.status_code == 200
    assert res.json()["invoice_number"] == "INV-100"

    # Test /v1/validate endpoint
    v1_payload = {
        "xml": SAMPLE_UBL,
        "auto_fix": True,
    }
    v1_res = client.post("/v1/validate", json=v1_payload)
    assert v1_res.status_code == 200
    data = v1_res.json()
    assert data["valid"] is True
    assert data["retained"] is False
    assert "findings" in data

    # Test /v1/validate with malformed XML
    bad_res = client.post("/v1/validate", json={"xml": "invalid not xml", "auto_fix": True})
    assert bad_res.status_code == 400
    assert "Malformed XML" in bad_res.json()["detail"]

    # Test rendered HTML pSEO page
    page_res = client.get("/errors/en16931/br-co-15-fix")
    assert page_res.status_code == 200
    assert "text/html" in page_res.headers["content-type"]
    assert "BR-CO-15" in page_res.text
    assert "TaxInclusiveAmount" in page_res.text



def test_quantize_money():
    val = Decimal("123.4567")
    quantized = quantize_money(val)
    assert quantized == Decimal("123.46")
    assert quantize_money(Decimal("100")) == Decimal("100.00")


def test_rule_specs_and_rules_dict():
    assert "BR-01" in RULES
    assert "BR-CO-15" in RULES
    assert "PEPPOL-EN16931-R003" in RULES

    spec_br01 = RULES["BR-01"]
    assert spec_br01.code == "BR-01"
    assert spec_br01.standard == "EN16931"
    assert spec_br01.severity == "error"
    assert spec_br01.fix_hint == "Populate a non-empty unique invoice identifier in cbc:ID."

    spec_co15 = RULES["BR-CO-15"]
    assert spec_co15.code == "BR-CO-15"
    assert spec_co15.standard == "EN16931"
    assert spec_co15.severity == "error"
    assert "2-decimal rounding" in spec_co15.fix_hint

    spec_peppol = RULES["PEPPOL-EN16931-R003"]
    assert spec_peppol.code == "PEPPOL-EN16931-R003"
    assert spec_peppol.standard == "PEPPOL-BIS-3"
    assert spec_peppol.severity == "error"


def test_br_co_15_calculation_mismatch(validator, valid_invoice_dict):
    # TaxInclusive should be 200 + 38 = 238, set to 240
    valid_invoice_dict["totals"]["tax_inclusive_amount"] = 240.00
    valid_invoice_dict["totals"]["payable_amount"] = 240.00
    result = validator.validate(valid_invoice_dict)
    assert result.is_valid is False
    co15_errors = [err for err in result.errors if err.rule_id == "BR-CO-15"]
    assert len(co15_errors) == 1
    assert co15_errors[0].standard == "EN16931"
    assert co15_errors[0].fix_hint == "Recalculate TaxInclusiveAmount = TaxExclusiveAmount + TaxAmount (2-decimal rounding)."


def test_peppol_r003_missing_buyer_reference(validator, valid_invoice_dict):
    valid_invoice_dict["buyer_reference"] = None
    result = validator.validate(valid_invoice_dict)
    assert result.is_valid is False
    peppol_errors = [err for err in result.errors if err.rule_id == "PEPPOL-EN16931-R003"]
    assert len(peppol_errors) == 1
    assert peppol_errors[0].standard == "PEPPOL-BIS-3"
    assert peppol_errors[0].fix_hint == "Add cbc:BuyerReference or reference your order ID."


def test_validate_and_fix_ubl_xml_valid():
    res = validate_and_fix_ubl_xml(SAMPLE_UBL, auto_fix=True)
    assert res.valid is True
    assert len(res.findings) == 0
    assert res.fixed_xml is None


def test_validate_and_fix_ubl_xml_auto_fix():
    xml_with_issues = """<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
    <cbc:ID>INV-12345</cbc:ID>
    <cac:TaxTotal>
        <cbc:TaxAmount>19.00</cbc:TaxAmount>
    </cac:TaxTotal>
    <cac:LegalMonetaryTotal>
        <cbc:TaxExclusiveAmount>100.00</cbc:TaxExclusiveAmount>
        <cbc:TaxInclusiveAmount>150.00</cbc:TaxInclusiveAmount>
    </cac:LegalMonetaryTotal>
</Invoice>"""
    res = validate_and_fix_ubl_xml(xml_with_issues, auto_fix=True)
    # Both BuyerReference and TaxInclusiveAmount are fixed, downgrading errors to warnings
    assert res.valid is True
    assert len(res.findings) == 2
    assert all(f.auto_fixed for f in res.findings)
    assert res.fixed_xml is not None
    assert "PENDING-PO-REF" in res.fixed_xml
    assert "119.00" in res.fixed_xml


def test_validate_and_fix_ubl_xml_no_auto_fix():
    xml_with_issues = """<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
    <cbc:ID>INV-12345</cbc:ID>
    <cac:TaxTotal>
        <cbc:TaxAmount>19.00</cbc:TaxAmount>
    </cac:TaxTotal>
    <cac:LegalMonetaryTotal>
        <cbc:TaxExclusiveAmount>100.00</cbc:TaxExclusiveAmount>
        <cbc:TaxInclusiveAmount>150.00</cbc:TaxInclusiveAmount>
    </cac:LegalMonetaryTotal>
</Invoice>"""
    res = validate_and_fix_ubl_xml(xml_with_issues, auto_fix=False)
    assert res.valid is False
    assert len(res.findings) == 2
    assert any(f.code == "PEPPOL-EN16931-R003" and f.severity == "error" for f in res.findings)
    assert any(f.code == "BR-CO-15" and f.severity == "error" for f in res.findings)
    assert res.fixed_xml is None


def test_validate_and_fix_ubl_xml_missing_id():
    xml_missing_id = """<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
    <cbc:ID></cbc:ID>
    <cbc:BuyerReference>PO-1</cbc:BuyerReference>
</Invoice>"""
    res = validate_and_fix_ubl_xml(xml_missing_id, auto_fix=True)
    # BR-01 cannot be auto-fixed, so valid must be False
    assert res.valid is False
    assert any(f.code == "BR-01" and f.severity == "error" for f in res.findings)



SAMPLE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2">
  <cbc:ID>INV-2026-001</cbc:ID>
  <cac:TaxTotal>
    <cbc:TaxAmount currencyID="EUR">19.00</cbc:TaxAmount>
  </cac:TaxTotal>
  <cac:LegalMonetaryTotal>
    <cbc:TaxExclusiveAmount currencyID="EUR">100.00</cbc:TaxExclusiveAmount>
    <cbc:TaxInclusiveAmount currencyID="EUR">125.00</cbc:TaxInclusiveAmount>
  </cac:LegalMonetaryTotal>
</Invoice>
"""


def test_auto_fixes_totals_and_buyer_reference() -> None:
    res = validate_and_fix_ubl_xml(SAMPLE_XML, auto_fix=True)
    assert res.valid is True
    assert res.fixed_xml is not None
    assert "119.00" in res.fixed_xml
    assert "PENDING-PO-REF" in res.fixed_xml
    assert {f.code for f in res.findings} == {"BR-CO-15", "PEPPOL-EN16931-R003"}


def test_fail_closed_missing_invoice_id() -> None:
    bad_xml = SAMPLE_XML.replace("<cbc:ID>INV-2026-001</cbc:ID>", "<cbc:ID></cbc:ID>")
    res = validate_and_fix_ubl_xml(bad_xml, auto_fix=False)
    assert res.valid is False
    assert any(f.code == "BR-01" and f.severity == "error" for f in res.findings)




def test_xxe_entity_expansion_rejected():
    xxe_payload = """<?xml version="1.0" encoding="UTF-8"?>
    <!DOCTYPE foo [
      <!ENTITY xxe SYSTEM "file:///etc/passwd">
    ]>
    <Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
             xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
      <cbc:ID>&xxe;</cbc:ID>
    </Invoice>"""
    from app.validator import validate_and_fix_invoice_xml
    with pytest.raises(Exception):
        validate_and_fix_invoice_xml(xxe_payload, auto_fix=False)


def test_db_helpers_when_no_db():
    from app.db import get_pseo_page, record_rule_hit

    # Verify safe execution without throwing errors
    res = get_pseo_page("en16931", "br-01")
    assert res is None or isinstance(res, dict)

    # Should not raise exception
    record_rule_hit("en16931", "BR-01", False)
    record_rule_hit("peppol-bis-3", "PEPPOL-EN16931-R003", True)

