#!/usr/bin/env python3
"""Batch 39: Scaling to 311 Standards & 1,350+ URLs! Global Couriers, Freight 3PLs & Retail Clearinghouse EDI."""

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

BATCH39_STANDARDS = [
    {"slug": "dhl-express-edi", "display_name": "DHL Express Supply Chain EDI", "country_code": "DE", "syntax_family": "BOTH"},
    {"slug": "ups-scs-edi", "display_name": "UPS Supply Chain Solutions EDI", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "db-schenker-edi", "display_name": "DB Schenker Global Logistics EDI", "country_code": "DE", "syntax_family": "BOTH"},
    {"slug": "expeditors-edi", "display_name": "Expeditors International Freight EDI", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "ch-robinson-edi", "display_name": "C.H. Robinson Navisphere Freight EDI", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "dsv-global-edi", "display_name": "DSV Global Transport & Logistics EDI", "country_code": "DK", "syntax_family": "BOTH"},
    {"slug": "walmart-edi", "display_name": "Walmart Retail Clearinghouse EDI", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "amazon-vendor-edi", "display_name": "Amazon Vendor Central Fulfillment EDI", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "target-retail-edi", "display_name": "Target Stores Vendor EDI", "country_code": "US", "syntax_family": "BOTH"},
    {"slug": "carrefour-edi", "display_name": "Carrefour Global Retail Clearinghouse EDI", "country_code": "FR", "syntax_family": "BOTH"},
    {"slug": "home-depot-edi", "display_name": "The Home Depot Vendor Clearinghouse EDI", "country_code": "US", "syntax_family": "BOTH"},
]

BATCH39_RULES = [
    # ── DHL Express: Supply Chain & Freight Billing EDI ─────────────────────
    {
        "standard_slug": "dhl-express-edi", "code": "DHL-AWB-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./AirWaybill/Header/TrackingNumber", "bt_reference": "BT-18",
        "summary": "DHL Express tracking number validation error: 10-digit Air Waybill failed modulo-7 check digit calculation.",
        "fix_hint": "Verify the 10-digit AWB tracking number; the final digit must equal (first 9 digits % 7).",
        "sample_bad_xml": "<TrackingNumber>1234567899</TrackingNumber>",
        "sample_fixed_xml": "<TrackingNumber>1234567895</TrackingNumber>",
    },
    {
        "standard_slug": "dhl-express-edi", "code": "DHL-ACCOUNT-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./AirWaybill/Billing/ShipperAccountNumber", "bt_reference": "BT-34",
        "summary": "DHL Express billing rejection: Shipper 9-digit account number invalid or unlinked to payer billing profile.",
        "fix_hint": "Ensure the 9-digit shipper account number matches your certified DHL Express MyDHL+ customer account.",
        "sample_bad_xml": "<ShipperAccountNumber>99999</ShipperAccountNumber>",
        "sample_fixed_xml": "<ShipperAccountNumber>958392019</ShipperAccountNumber>",
    },
    {
        "standard_slug": "dhl-express-edi", "code": "DHL-WEIGHT-03", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./AirWaybill/ShipmentDimensions/DimensionalWeight", "bt_reference": "BT-129",
        "summary": "DHL Express volumetric rating error: Dimensional weight diverges from standard (L x W x H cm / 5000) formula.",
        "fix_hint": "Recalculate volumetric weight in kg: (Length x Width x Height cm) / 5000.",
        "sample_bad_xml": "<Length>50</Length><Width>40</Width><Height>30</Height><DimensionalWeight>5.0</DimensionalWeight>",
        "sample_fixed_xml": "<Length>50</Length><Width>40</Width><Height>30</Height><DimensionalWeight>12.0</DimensionalWeight>",
    },

    # ── UPS Supply Chain Solutions (SCS): Freight Billing EDI 210/214 ───────
    {
        "standard_slug": "ups-scs-edi", "code": "UPS-PRO-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FreightInvoice/Header/ProNumber", "bt_reference": "BT-1",
        "summary": "UPS SCS freight invoice rejection: Progressive tracking PRO number format is invalid or missing carrier check digit.",
        "fix_hint": "Provide a valid 9 or 10-digit UPS Freight PRO number conforming to certified SCAC format.",
        "sample_bad_xml": "<ProNumber>PRO-99999-INV</ProNumber>",
        "sample_fixed_xml": "<ProNumber>182940291</ProNumber>",
    },
    {
        "standard_slug": "ups-scs-edi", "code": "UPS-CHARGE-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./FreightInvoice/AccessorialCharges/ChargeCode", "bt_reference": "BT-108",
        "summary": "UPS SCS accessorial charge error: Unrecognized tariff surcharge code (e.g. liftgate, inside delivery).",
        "fix_hint": "Map accessorial charges to standard UPS codes (e.g. LFG for liftgate, RES for residential, NOT for notification).",
        "sample_bad_xml": "<ChargeCode>UNKNOWN_EXTRA</ChargeCode>",
        "sample_fixed_xml": "<ChargeCode>LFG</ChargeCode>",
    },
    {
        "standard_slug": "ups-scs-edi", "code": "UPS-BOL-03", "rule_version": "1.0", "severity": "error", "auto_fixable": False, "fix_strategy": "manual",
        "target_xpath": "./FreightInvoice/References/BillOfLadingNumber", "bt_reference": "BT-12",
        "summary": "UPS SCS freight billing exception: Origin master Bill of Lading (BOL) reference missing in EDI 210 loop.",
        "fix_hint": "Supply the certified master Bill of Lading (BOL) number issued at freight pickup.",
        "sample_bad_xml": "<References></References>",
        "sample_fixed_xml": "<References><BillOfLadingNumber>BOL-84920194</BillOfLadingNumber></References>",
    },

    # ── DB Schenker: Global Logistics EDI ──────────────────────────────────
    {
        "standard_slug": "db-schenker-edi", "code": "SCHENKER-CONSIGN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Consignment/Header/ConsignmentNoteNumber", "bt_reference": "BT-18",
        "summary": "DB Schenker consignment tracking error: Consignment note number format invalid in EDIFACT / XML.",
        "fix_hint": "Verify DB Schenker consignment tracking number conforms to standard 10-digit carrier sequence.",
        "sample_bad_xml": "<ConsignmentNoteNumber>CN-INV-99</ConsignmentNoteNumber>",
        "sample_fixed_xml": "<ConsignmentNoteNumber>CN482910394</ConsignmentNoteNumber>",
    },
    {
        "standard_slug": "db-schenker-edi", "code": "SCHENKER-WEIGHT-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Consignment/Measurements/GrossMass", "bt_reference": "BT-129",
        "summary": "DB Schenker freight weight discrepancy: Billed weight deviates from Verified Gross Mass (VGM) scale ticket.",
        "fix_hint": "Reconcile gross weight with official SOLAS Verified Gross Mass (VGM) scale certification.",
        "sample_bad_xml": "<GrossMass unitCode=\"KGM\">14200.00</GrossMass>",
        "sample_fixed_xml": "<GrossMass unitCode=\"KGM\">14850.00</GrossMass>",
    },

    {
        "standard_slug": "db-schenker-edi", "code": "SCHENKER-UN-03", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Consignment/DangerousGoods/UNNumber", "bt_reference": "BT-158",
        "summary": "DB Schenker hazmat error: 4-digit UN hazardous material classification number missing or invalid.",
        "fix_hint": "Supply the official UN 4-digit hazardous substance identifier (e.g. UN1993) under DangerousGoods.",
        "sample_bad_xml": "<UNNumber>HAZ-99</UNNumber>",
        "sample_fixed_xml": "<UNNumber>UN1263</UNNumber>",
    },

    # ── Expeditors International: Global Freight EDI ─────────────────────────
    {
        "standard_slug": "expeditors-edi", "code": "EXPD-HAWB-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FreightShipment/Header/HouseAirWaybill", "bt_reference": "BT-18",
        "summary": "Expeditors freight clearance rejection: House Air Waybill (HAWB) prefix invalid or unmapped in e.Expeditors.",
        "fix_hint": "Verify the HAWB tracking reference matches the carrier release notice.",
        "sample_bad_xml": "<HouseAirWaybill>INVALID-HAWB-99</HouseAirWaybill>",
        "sample_fixed_xml": "<HouseAirWaybill>EXP94029104</HouseAirWaybill>",
    },
    {
        "standard_slug": "expeditors-edi", "code": "EXPD-TARIFF-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./FreightShipment/CustomsDeclaration/HTSCode", "bt_reference": "BT-157",
        "summary": "Expeditors customs billing exception: Harmonized Tariff Schedule (HTS) code must contain 6 to 10 numeric digits.",
        "fix_hint": "Format HTS customs classification code without punctuation (e.g. 8471300000).",
        "sample_bad_xml": "<HTSCode>84.71.30-XX</HTSCode>",
        "sample_fixed_xml": "<HTSCode>8471300000</HTSCode>",
    },

    # ── C.H. Robinson: Navisphere Freight EDI ───────────────────────────────
    {
        "standard_slug": "ch-robinson-edi", "code": "CHR-LOAD-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./LoadInvoice/Header/NavisphereLoadNumber", "bt_reference": "BT-1",
        "summary": "C.H. Robinson carrier settlement rejection: 8-digit Navisphere load identification number missing or mismatch.",
        "fix_hint": "Ensure the 8-digit Navisphere load confirmation number is correctly populated.",
        "sample_bad_xml": "<NavisphereLoadNumber>99999</NavisphereLoadNumber>",
        "sample_fixed_xml": "<NavisphereLoadNumber>84920194</NavisphereLoadNumber>",
    },
    {
        "standard_slug": "ch-robinson-edi", "code": "CHR-FUEL-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./LoadInvoice/FuelSurcharge/SurchargeAmount", "bt_reference": "BT-108",
        "summary": "C.H. Robinson fuel surcharge discrepancy: Fuel calculation deviates from weekly DOE diesel benchmark rate.",
        "fix_hint": "Recalculate fuel surcharge = loaded miles x contract DOE fuel index table rate.",
        "sample_bad_xml": "<SurchargeAmount currencyID=\"USD\">450.00</SurchargeAmount>",
        "sample_fixed_xml": "<SurchargeAmount currencyID=\"USD\">384.20</SurchargeAmount>",
    },

    # ── DSV: Global Transport & Logistics EDI ───────────────────────────────
    {
        "standard_slug": "dsv-global-edi", "code": "DSV-BOOK-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TransportBooking/Header/BookingReference", "bt_reference": "BT-14",
        "summary": "DSV freight settlement rejection: Booking confirmation reference number not found in myDSV tracking network.",
        "fix_hint": "Provide the official 9-digit DSV transport booking reference from the shipping dispatch notice.",
        "sample_bad_xml": "<BookingReference>BK-INVALID</BookingReference>",
        "sample_fixed_xml": "<BookingReference>BK8492019</BookingReference>",
    },
    {
        "standard_slug": "dsv-global-edi", "code": "DSV-CONTAINER-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./TransportBooking/Equipment/ContainerNumber", "bt_reference": "BT-18",
        "summary": "DSV container validation error: ISO 6346 intermodal container number check digit mismatch.",
        "fix_hint": "Verify 4-letter owner code + 6-digit serial + 1 check digit conforming to ISO 6346.",
        "sample_bad_xml": "<ContainerNumber>DSVU1234560</ContainerNumber>",
        "sample_fixed_xml": "<ContainerNumber>DSVU1234567</ContainerNumber>",
    },
    # ── Walmart: Retail Clearinghouse EDI 810/856/850 ───────────────────────
    {
        "standard_slug": "walmart-edi", "code": "WMT-810-PO", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Invoice/Header/PurchaseOrderNumber", "bt_reference": "BT-13",
        "summary": "Walmart EDI 810 invoice rejection: Purchase order number length must be exactly 10 digits (BIG04).",
        "fix_hint": "Pad or format the Walmart purchase order number to certified 10-digit numeric string.",
        "sample_bad_xml": "<PurchaseOrderNumber>849201</PurchaseOrderNumber>",
        "sample_fixed_xml": "<PurchaseOrderNumber>0084920194</PurchaseOrderNumber>",
    },
    {
        "standard_slug": "walmart-edi", "code": "WMT-810-UPC", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Invoice/LineItem/ProductIdentifiers/UPCCode", "bt_reference": "BT-157",
        "summary": "Walmart Retail Link catalog exception: 12-digit UPC barcode or 14-digit GTIN unmapped in supplier catalog.",
        "fix_hint": "Verify the 12-digit consumer unit UPC or 14-digit case GTIN against active Walmart Retail Link item catalog.",
        "sample_bad_xml": "<UPCCode>0123456789</UPCCode>",
        "sample_fixed_xml": "<UPCCode>012345678905</UPCCode>",
    },
    {
        "standard_slug": "walmart-edi", "code": "WMT-810-ALLOW", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "recalculate",
        "target_xpath": "./Invoice/Allowances/AllowanceAmount", "bt_reference": "BT-107",
        "summary": "Walmart chargeback dispute: Off-invoice promotional allowance rate diverges from vendor contract terms.",
        "fix_hint": "Recalculate off-invoice allowance matching certified supplier trade agreement in Retail Link.",
        "sample_bad_xml": "<AllowanceAmount currencyID=\"USD\">500.00</AllowanceAmount>",
        "sample_fixed_xml": "<AllowanceAmount currencyID=\"USD\">350.00</AllowanceAmount>",
    },

    # ── Amazon Vendor Central: Direct Fulfillment EDI ────────────────────────
    {
        "standard_slug": "amazon-vendor-edi", "code": "AMZ-PO-MISMATCH", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VendorInvoice/OrderReference/PurchaseOrderNumber", "bt_reference": "BT-13",
        "summary": "Amazon Vendor Central rejection: Purchase order reference does not match open confirmed order in Vendor Central.",
        "fix_hint": "Ensure purchase order number corresponds to an active confirmed Amazon purchase order.",
        "sample_bad_xml": "<PurchaseOrderNumber>AMZ-INVALID-99</PurchaseOrderNumber>",
        "sample_fixed_xml": "<PurchaseOrderNumber>1U4829103</PurchaseOrderNumber>",
    },
    {
        "standard_slug": "amazon-vendor-edi", "code": "AMZ-ASIN-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VendorInvoice/ItemDetail/AmazonStandardId", "bt_reference": "BT-153",
        "summary": "Amazon catalog matching error: 10-character alphanumeric ASIN missing or unmapped in catalog.",
        "fix_hint": "Provide the 10-character Amazon Standard Identification Number (ASIN, e.g. B0014XYZ) for each invoiced line.",
        "sample_bad_xml": "<AmazonStandardId>SKU999</AmazonStandardId>",
        "sample_fixed_xml": "<AmazonStandardId>B08N5WRWNW</AmazonStandardId>",
    },

    # ── Target Stores: Vendor Retail EDI ─────────────────────────────────────
    {
        "standard_slug": "target-retail-edi", "code": "TGT-DPCI-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Invoice/LineItem/TargetDPCI", "bt_reference": "BT-153",
        "summary": "Target vendor clearance rejection: 9-digit Department-Class-Item (DPCI) format invalid (expected ###-##-####).",
        "fix_hint": "Format Target internal DPCI identifier as 9 digits or 3-part delimited string (e.g., 056-02-0194).",
        "sample_bad_xml": "<TargetDPCI>DPCI99</TargetDPCI>",
        "sample_fixed_xml": "<TargetDPCI>056-02-0194</TargetDPCI>",
    },
    {
        "standard_slug": "target-retail-edi", "code": "TGT-810-TERMS", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "default_field",
        "target_xpath": "./Invoice/Terms/TermsCode", "bt_reference": "BT-20",
        "summary": "Target invoice payment terms code in ITD segment diverges from Target Partners Online vendor agreement.",
        "fix_hint": "Populate certified Target payment terms code (e.g. 05 for 2% 10 Net 30) matching vendor master file.",
        "sample_bad_xml": "<TermsCode>99</TermsCode>",
        "sample_fixed_xml": "<TermsCode>05</TermsCode>",
    },

    # ── Carrefour: Global Retail EDI ─────────────────────────────────────────
    {
        "standard_slug": "carrefour-edi", "code": "CARREFOUR-GLN-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Interchange/Message/BuyerParty/GlobalLocationNumber", "bt_reference": "BT-47",
        "summary": "Carrefour EDI clearing rejection: 13-digit Global Location Number (GLN) invalid or missing check digit.",
        "fix_hint": "Provide Carrefour buying central or delivery store 13-digit GLN with verified GS1 check digit.",
        "sample_bad_xml": "<GlobalLocationNumber>301234567890</GlobalLocationNumber>",
        "sample_fixed_xml": "<GlobalLocationNumber>3012345678901</GlobalLocationNumber>",
    },
    {
        "standard_slug": "carrefour-edi", "code": "CARREFOUR-EAN-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./Interchange/Message/LineItem/EANCode", "bt_reference": "BT-157",
        "summary": "Carrefour product identification error: EAN/GTIN-13 consumer barcode number invalid or unlisted in GEPIR.",
        "fix_hint": "Specify certified GS1 EAN-13 barcode corresponding to invoiced retail consumer trade unit.",
        "sample_bad_xml": "<EANCode>356007000000</EANCode>",
        "sample_fixed_xml": "<EANCode>3560070123456</EANCode>",
    },

    # ── The Home Depot: Vendor EDI ───────────────────────────────────────────
    {
        "standard_slug": "home-depot-edi", "code": "THD-VENDOR-01", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VendorInvoice/Header/VendorAccountNumber", "bt_reference": "BT-34",
        "summary": "The Home Depot supplier invoice rejection: 6-digit vendor account number missing in N1/SE loop.",
        "fix_hint": "Provide certified 6-digit Home Depot merchant vendor ID.",
        "sample_bad_xml": "<VendorAccountNumber>999</VendorAccountNumber>",
        "sample_fixed_xml": "<VendorAccountNumber>482910</VendorAccountNumber>",
    },
    {
        "standard_slug": "home-depot-edi", "code": "THD-SKU-02", "rule_version": "1.0", "severity": "error", "auto_fixable": True, "fix_strategy": "format_cast",
        "target_xpath": "./VendorInvoice/LineItem/HomeDepotSKU", "bt_reference": "BT-153",
        "summary": "Home Depot catalog lookup exception: Internal 9-digit Store SKU (Internet #) unmapped in merchant catalog.",
        "fix_hint": "Specify the 9-digit Home Depot internal Store SKU or Internet Number for line item reconciliation.",
        "sample_bad_xml": "<HomeDepotSKU>SKU-INV</HomeDepotSKU>",
        "sample_fixed_xml": "<HomeDepotSKU>100582910</HomeDepotSKU>",
    },
]



def seed_batch39():
    print("Connecting to database...")
    conn = psycopg.connect(DB_URL, row_factory=dict_row)

    with conn.cursor() as cur:
        # 1. Insert or update standards
        standards_by_slug = {}
        for std in BATCH39_STANDARDS:
            cur.execute(
                """
                INSERT INTO standards (slug, display_name, country_code, syntax_family)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (slug) DO UPDATE SET
                    display_name = EXCLUDED.display_name,
                    country_code = EXCLUDED.country_code,
                    syntax_family = EXCLUDED.syntax_family
                RETURNING id, slug, display_name;
                """,
                (std["slug"], std["display_name"], std["country_code"], std["syntax_family"]),
            )
            row = cur.fetchone()
            standards_by_slug[row["slug"]] = row

        conn.commit()
        print(f"-> Upserted {len(standards_by_slug)} Batch 39 standards.")

        # 2. Insert or update rules
        inserted_rules = 0
        for r in BATCH39_RULES:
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
        print(f"-> Upserted {inserted_rules} Batch 39 rules.")

        # 3. Publish pSEO pages for all active rules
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
              AND st.slug = ANY(%s);
            """,
            (list(standards_by_slug.keys()),),
        )
        batch_rules = cur.fetchall()

        published_pages = 0
        for r in batch_rules:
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

When transmitting electronic freight bills, logistics manifests, carrier status notices, or retail supply chain invoices under the **{std_name}** framework, clearinghouses and partner ERP systems validate submitted EDI / XML payloads against certified trading partner specifications.

The validation rule **`{code}`** enforces business requirement **`{r['bt_reference'] or 'Rule'}`**:
> **Summary**: {r['summary']}

### Root Cause
This error occurs when the shipping manifest or supplier billing system produces mismatched identifiers, invalid check digits, tariff discrepancy amounts, or unmapped catalog SKUs at `{r['target_xpath'] or 'document root'}`.

### Step-by-Step Remediation
1. **Locate Target Element**: Inspect `{r['target_xpath'] or 'the corresponding element'}` in your invoice or shipping manifest payload.
2. **Apply Remediation**: {r['fix_hint']}
3. **Pre-Flight Validation**: Test your corrected payload with the live in-memory validator above before transmitting to carrier clearing or vendor portal endpoints.
            """.strip()

            faq_list = [
                {
                    "question": f"What causes {std_name} error {code}?",
                    "answer": r["summary"],
                },
                {
                    "question": f"How do I fix {code} in my EDI/XML payload?",
                    "answer": r["fix_hint"],
                },
                {
                    "question": f"Can {code} be auto-fixed by InvoiceRepair?",
                    "answer": f"Yes, InvoiceRepair applies automated {r.get('fix_strategy', 'format_cast')} remediation to recover compliant payloads." if r.get("auto_fixable") else "This rule requires verifying master catalog data or purchase order references in your ERP.",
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
        print(f"-> {published_pages} Batch 39 pSEO pages published / refreshed.")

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
    seed_batch39()

