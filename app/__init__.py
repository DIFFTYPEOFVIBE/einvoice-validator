"""E-Invoice Validator Package."""

from app.rules import (
    RULES,
    Rule,
    RuleCategory,
    RuleSeverity,
    RuleSpec,
    ValidationIssue,
    get_default_rules,
    quantize_money,
)
from app.validator import (
    CII_NS,
    Finding,
    Invoice,
    InvoiceLine,
    InvoiceMonetaryTotals,
    InvoiceValidator,
    NAMESPACES,
    Party,
    PaymentMeans,
    TaxBreakdown,
    UBL_NS,
    ValidationResult,
    XRECHNUNG_3_PROFILES,
    parse_ubl_xml,
    validate_and_fix_invoice_xml,
    validate_and_fix_ubl_xml,
)
from app.db import (
    get_hub_pages,
    get_pseo_page,
    get_related_pseo_pages,
    list_error_codes_for_hub,
    list_published_sitemap_entries,
    list_standard_hub_lastmod,
    list_standards_with_counts,
    record_rule_hit,
)
from app.main import ValidateRequest, app
from app.auth import (
    ApiKeyInfo,
    KeyTier,
    enforce_rate_limit,
    generate_api_key,
    hash_api_key,
    verify_api_key,
)
from app.pepper_keyring import (
    PepperKeyring,
    lookup_active_api_key,
    mint_api_key_record,
    revoke_keys_by_raw_or_customer,
)
from app.billing import (
    BillingPlan,
    ClaimKeyRequest,
    ClaimKeyResponse,
    PLANS,
    check_distributed_rate_limit,
    claim_api_key,
    create_checkout_session,
    handle_stripe_webhook_event,
    provision_api_key,
    record_api_key_usage,
)
from app.billing_checkout import router as billing_checkout_router
from app.billing_claim import router as billing_claim_router
from app.checkout import router as checkout_router
from app.health import router as health_router
from app.portal import router as portal_router
from app.webhooks import router as webhooks_router
from app.logging_middleware import RequestIdLatencyMiddleware, configure_json_logging
from app.robots_middleware import PrivateRouteNoIndexMiddleware
from app.errors import register_exception_handlers

__version__ = "0.3.0"

__all__ = [
    "list_standards_with_counts",
    "list_standard_hub_lastmod",
    "list_error_codes_for_hub",
    "ApiKeyInfo",
    "BillingPlan",
    "get_hub_pages",
    "webhooks_router",
    "PepperKeyring",
    "billing_claim_router",
    "lookup_active_api_key",
    "mint_api_key_record",
    "revoke_keys_by_raw_or_customer",
    "billing_checkout_router",
    "health_router",
    "checkout_router",
    "PrivateRouteNoIndexMiddleware",
    "portal_router",
    "RequestIdLatencyMiddleware",
    "PLANS",
    "configure_json_logging",
    "register_exception_handlers",
    "provision_api_key",
    "record_api_key_usage",
    "create_checkout_session",
    "handle_stripe_webhook_event",
    "check_distributed_rate_limit",
    "verify_api_key",
    "generate_api_key",
    "KeyTier",
    "enforce_rate_limit",
    "validate_and_fix_invoice_xml",
    "UBL_NS",
    "CII_NS",
    "XRECHNUNG_3_PROFILES",
    "hash_api_key",
    "Address",
    "app",
    "ValidateRequest",
    "Invoice",
    "InvoiceLine",
    "InvoiceMonetaryTotals",
    "InvoiceValidator",
    "list_published_sitemap_entries",
    "Party",
    "PaymentMeans",
    "TaxBreakdown",
    "ValidationResult",
    "Finding",
    "NAMESPACES",
    "validate_and_fix_ubl_xml",
    "Rule",
    "get_pseo_page",
    "get_related_pseo_pages",
    "record_rule_hit",
    "RuleCategory",
    "RuleSeverity",
    "RuleSpec",
    "RULES",
    "quantize_money",
    "ValidationIssue",
    "get_default_rules",
    "parse_ubl_xml",
    "__version__",
]
