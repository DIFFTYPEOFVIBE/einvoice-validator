import pytest
from app.validator import validate_and_fix_ubl_xml, validate_and_fix_invoice_xml


def test_auto_repair_br_05_invoice_type_code():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
    <cbc:ID>INV-2026-005</cbc:ID>
    <cbc:InvoiceTypeCode>INV-99</cbc:InvoiceTypeCode>
    <cbc:BuyerReference>PO-12345</cbc:BuyerReference>
    <cac:TaxTotal>
        <cbc:TaxAmount currencyID="EUR">19.00</cbc:TaxAmount>
    </cac:TaxTotal>
    <cac:LegalMonetaryTotal>
        <cbc:TaxExclusiveAmount currencyID="EUR">100.00</cbc:TaxExclusiveAmount>
        <cbc:TaxInclusiveAmount currencyID="EUR">119.00</cbc:TaxInclusiveAmount>
    </cac:LegalMonetaryTotal>
</Invoice>"""

    # Without auto-fix: returns blocking error
    res_no_fix = validate_and_fix_ubl_xml(xml, auto_fix=False)
    assert res_no_fix.valid is False
    assert any(f.code == "BR-05" and f.severity == "error" for f in res_no_fix.findings)

    # With auto-fix: repaired to UN/CEFACT 380, downgraded to warning
    res_fix = validate_and_fix_ubl_xml(xml, auto_fix=True)
    assert res_fix.valid is True
    assert any(f.code == "BR-05" and f.auto_fixed is True for f in res_fix.findings)
    assert "<cbc:InvoiceTypeCode>380</cbc:InvoiceTypeCode>" in res_fix.fixed_xml


def test_auto_repair_country_codes_br_11_and_br_12():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
    <cbc:ID>INV-2026-006</cbc:ID>
    <cbc:BuyerReference>PO-12345</cbc:BuyerReference>
    <cac:AccountingSupplierParty>
        <cac:Party>
            <cac:PostalAddress>
                <cac:Country>
                    <cbc:IdentificationCode>GERMANY</cbc:IdentificationCode>
                </cac:Country>
            </cac:PostalAddress>
        </cac:Party>
    </cac:AccountingSupplierParty>
    <cac:AccountingCustomerParty>
        <cac:Party>
            <cac:PostalAddress>
                <cac:Country>
                    <cbc:IdentificationCode>FRANCE</cbc:IdentificationCode>
                </cac:Country>
            </cac:PostalAddress>
        </cac:Party>
    </cac:AccountingCustomerParty>
    <cac:TaxTotal>
        <cbc:TaxAmount currencyID="EUR">19.00</cbc:TaxAmount>
    </cac:TaxTotal>
    <cac:LegalMonetaryTotal>
        <cbc:TaxExclusiveAmount currencyID="EUR">100.00</cbc:TaxExclusiveAmount>
        <cbc:TaxInclusiveAmount currencyID="EUR">119.00</cbc:TaxInclusiveAmount>
    </cac:LegalMonetaryTotal>
</Invoice>"""

    res = validate_and_fix_ubl_xml(xml, auto_fix=True)
    assert res.valid is True
    assert any(f.code == "BR-11" and f.auto_fixed is True for f in res.findings)
    assert any(f.code == "BR-12" and f.auto_fixed is True for f in res.findings)
    assert "<cbc:IdentificationCode>DE</cbc:IdentificationCode>" in res.fixed_xml
    assert "<cbc:IdentificationCode>FR</cbc:IdentificationCode>" in res.fixed_xml


def test_auto_repair_missing_tax_inclusive_and_payable_br_14_and_br_15():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
    <cbc:ID>INV-2026-007</cbc:ID>
    <cbc:BuyerReference>PO-12345</cbc:BuyerReference>
    <cac:TaxTotal>
        <cbc:TaxAmount currencyID="EUR">20.00</cbc:TaxAmount>
    </cac:TaxTotal>
    <cac:LegalMonetaryTotal>
        <cbc:TaxExclusiveAmount currencyID="EUR">100.00</cbc:TaxExclusiveAmount>
        <cbc:PayableAmount currencyID="EUR">999.00</cbc:PayableAmount>
    </cac:LegalMonetaryTotal>
</Invoice>"""

    res = validate_and_fix_ubl_xml(xml, auto_fix=True)
    assert res.valid is True
    assert any(f.code == "BR-14" and f.auto_fixed is True for f in res.findings)
    assert any(f.code == "BR-15" and f.auto_fixed is True for f in res.findings)
    assert "<cbc:TaxInclusiveAmount currencyID=\"EUR\">120.00</cbc:TaxInclusiveAmount>" in res.fixed_xml
    assert "<cbc:PayableAmount currencyID=\"EUR\">120.00</cbc:PayableAmount>" in res.fixed_xml


def test_auto_repair_xrechnung_customization_id():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
    <cbc:CustomizationID>urn:cen.eu:en16931:2017#xrechnung_legacy</cbc:CustomizationID>
    <cbc:ID>XR-2026-01</cbc:ID>
    <cbc:BuyerReference>04011000-12345-67</cbc:BuyerReference>
    <cac:TaxTotal>
        <cbc:TaxAmount currencyID="EUR">19.00</cbc:TaxAmount>
    </cac:TaxTotal>
    <cac:LegalMonetaryTotal>
        <cbc:TaxExclusiveAmount currencyID="EUR">100.00</cbc:TaxExclusiveAmount>
        <cbc:TaxInclusiveAmount currencyID="EUR">119.00</cbc:TaxInclusiveAmount>
    </cac:LegalMonetaryTotal>
</Invoice>"""

    res = validate_and_fix_invoice_xml(xml, profile="xrechnung", auto_fix=True)
    assert res.valid is True
    assert any(f.code == "XR-03" and f.auto_fixed is True for f in res.findings)
    assert "urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0" in res.fixed_xml
