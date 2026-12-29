import io
import json
import logging
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.logging_middleware import (
    JsonLogFormatter,
    PrivateRouteNoIndexMiddleware,
    RequestIdLatencyMiddleware,
    X_ROBOTS_TAG_VALUE,
    _safe_key_prefix,
    _safe_request_id,
    configure_json_logging,
)
from pydantic import BaseModel


class XmlPayload(BaseModel):
    xml: str



def test_safe_request_id():
    assert _safe_request_id("req_1234567890") == "req_1234567890"
    assert _safe_request_id("custom-id.123_abc") == "custom-id.123_abc"
    # Invalid characters or empty string should generate a new UUID
    invalid = _safe_request_id("bad;header\nwith_injection")
    assert invalid != "bad;header\nwith_injection"
    assert len(invalid) == 36  # UUID length


def test_safe_key_prefix():
    assert _safe_key_prefix(None) is None
    assert _safe_key_prefix("") is None
    assert _safe_key_prefix("short") == "invalid"
    assert _safe_key_prefix("einv_live_abcdef1234567890") == "einv_live_ab..."


def test_request_id_and_latency_headers_and_logging():
    log_capture = io.StringIO()
    handler = logging.StreamHandler(log_capture)
    handler.setFormatter(JsonLogFormatter())

    test_logger = logging.getLogger("test.access")
    test_logger.setLevel(logging.INFO)
    test_logger.addHandler(handler)

    app = FastAPI()
    app.add_middleware(RequestIdLatencyMiddleware, logger=test_logger)

    @app.get("/ping")
    def ping():
        return {"pong": True}

    client = TestClient(app)

    # 1. Custom valid X-Request-ID
    res = client.get("/ping", headers={"X-Request-ID": "custom-trace-1", "X-API-Key": "einv_live_supersecrettoken123"})
    assert res.status_code == 200
    assert res.headers["X-Request-ID"] == "custom-trace-1"

    logs = log_capture.getvalue().strip().splitlines()
    assert len(logs) == 1
    log_record = json.loads(logs[0])
    assert log_record["msg"] == "request_completed"
    assert log_record["request_id"] == "custom-trace-1"
    assert log_record["path"] == "/ping"
    assert log_record["status_code"] == 200
    assert "latency_ms" in log_record
    assert log_record["key_prefix"] == "einv_live_su..."
    # Ensure raw secret is NOT logged
    assert "supersecrettoken" not in logs[0]

    # 2. Automatically generated X-Request-ID
    res2 = client.get("/ping")
    assert res2.status_code == 200
    assert "X-Request-ID" in res2.headers
    assert len(res2.headers["X-Request-ID"]) == 36


def test_configure_json_logging():
    logger = configure_json_logging("DEBUG")
    assert logger.name == "einvoice.access"
    assert logger.level == logging.DEBUG
    assert len(logger.handlers) >= 1



def test_logs_json_with_request_id_and_never_logs_xml(caplog) -> None:
    app = FastAPI()
    app.add_middleware(RequestIdLatencyMiddleware)

    @app.post("/v1/validate")
    def validate(payload: XmlPayload) -> dict:
        return {"ok": True}

    formatter = JsonLogFormatter()
    caplog.set_level(logging.INFO, logger="einvoice.access")

    secret_xml = "<Invoice><cbc:ID>SECRET-BUYER-TIN-999</cbc:ID></Invoice>"
    client = TestClient(app)
    res = client.post(
        "/v1/validate",
        json={"xml": secret_xml},
        headers={"X-Request-ID": "req-test-123", "X-API-Key": "einv_live_supersecret_value"},
    )

    assert res.status_code == 200
    assert res.headers["X-Request-ID"] == "req-test-123"

    records = [r for r in caplog.records if r.name == "einvoice.access"]
    assert len(records) == 1

    rendered = formatter.format(records[0])
    parsed = json.loads(rendered)
    assert parsed["request_id"] == "req-test-123"
    assert parsed["path"] == "/v1/validate"
    assert parsed["status_code"] == 200
    assert isinstance(parsed["latency_ms"], float)
    assert parsed["key_prefix"] == "einv_live_su..."
    assert "SECRET-BUYER-TIN-999" not in rendered
    assert "supersecret_value" not in rendered




def test_private_route_no_index_middleware():
    app = FastAPI()
    app.add_middleware(PrivateRouteNoIndexMiddleware)

    @app.get("/v1/private-endpoint")
    def private_v1():
        return {"data": 1}

    @app.get("/webhooks/stripe")
    def webhooks_stripe():
        return {"data": 2}

    @app.get("/billing/checkout")
    def billing_checkout():
        return {"data": 3}

    @app.get("/errors")
    def public_errors():
        return {"data": 4}

    client = TestClient(app)

    # 1. /v1/ gets X-Robots-Tag
    r1 = client.get("/v1/private-endpoint")
    assert r1.status_code == 200
    assert r1.headers.get("X-Robots-Tag") == X_ROBOTS_TAG_VALUE

    # 2. /webhooks/ gets X-Robots-Tag
    r2 = client.get("/webhooks/stripe")
    assert r2.status_code == 200
    assert r2.headers.get("X-Robots-Tag") == X_ROBOTS_TAG_VALUE

    # 3. /billing/ gets X-Robots-Tag
    r3 = client.get("/billing/checkout")
    assert r3.status_code == 200
    assert r3.headers.get("X-Robots-Tag") == X_ROBOTS_TAG_VALUE

    # 4. Public path (/errors) does NOT get X-Robots-Tag
    r4 = client.get("/errors")
    assert r4.status_code == 200
    assert "X-Robots-Tag" not in r4.headers


def test_robots_middleware_alias():
    from app.robots_middleware import (
        NOINDEX_PATH_PREFIXES,
        X_ROBOTS_TAG_VALUE,
        PrivateRouteNoIndexMiddleware as RobotsMW,
    )
    assert RobotsMW is not None
    assert "/v1/" in NOINDEX_PATH_PREFIXES
    assert X_ROBOTS_TAG_VALUE == "noindex, nofollow"

