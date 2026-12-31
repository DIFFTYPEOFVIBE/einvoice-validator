import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.main import INDEXNOW_KEY, app
from scripts.ping_indexnow import submit_indexnow_batch


def test_indexnow_key_verification_endpoint():
    client = TestClient(app)

    # 1. Direct key file verification /{key}.txt
    res = client.get(f"/{INDEXNOW_KEY}.txt")
    assert res.status_code == 200
    assert "text/plain" in res.headers["content-type"]
    assert res.text.strip() == INDEXNOW_KEY
    assert "max-age=86400" in res.headers.get("cache-control", "")

    # 2. Generic alias /indexnow-key.txt
    res_alias = client.get("/indexnow-key.txt")
    assert res_alias.status_code == 200
    assert res_alias.text.strip() == INDEXNOW_KEY

    # 3. Unknown txt file returns 404
    res_404 = client.get("/nonexistent-key-file.txt")
    assert res_404.status_code == 404

    # 4. Robots.txt remains intact and unshadowed
    res_robots = client.get("/robots.txt")
    assert res_robots.status_code == 200
    assert "User-agent:" in res_robots.text


def test_submit_indexnow_batch_dry_run():
    sample_urls = [
        "https://invoicerepair.com/errors",
        "https://invoicerepair.com/errors/en16931",
        "https://invoicerepair.com/errors/en16931/br-05-fix",
    ]
    res = submit_indexnow_batch(sample_urls, dry_run=True)
    assert res["status"] == 200
    assert "Dry run" in res["message"]
