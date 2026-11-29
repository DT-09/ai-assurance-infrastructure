import base64
import json
import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.source_rights import canonical_evidence_payload, evaluate_source_rights, load_source_rights_keyring

RESOURCE = "https://publisher.example/articles/quantum-control"
PURPOSE = "RAG retrieval"
ACTION = "fetch"
ISSUER = "publisher.example"
KEY_ID = "ed25519-2026-01"


@pytest.fixture
def signing_material():
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return private, {ISSUER: {KEY_ID: public}}


def signed_evidence(private, **overrides):
    now = datetime.now(timezone.utc).replace(microsecond=0)
    evidence = {
        "issuer": ISSUER,
        "key_id": KEY_ID,
        "resource": RESOURCE,
        "purpose": PURPOSE,
        "decision": "allow",
        "actions": ["fetch", "search"],
        "issued_at": now.isoformat().replace("+00:00", "Z"),
        "expires_at": (now + timedelta(hours=6)).isoformat().replace("+00:00", "Z"),
        "evidence_reference": "urn:publisher:rights:statement:123",
    }
    evidence.update(overrides)
    signature = private.sign(canonical_evidence_payload(evidence))
    return {**evidence, "signature": base64.b64encode(signature).decode("ascii")}


def evaluate(evidence, keys, **kwargs):
    return evaluate_source_rights(
        resource=RESOURCE, purpose=PURPOSE, action=ACTION,
        evidence=evidence, trusted_keys=keys, **kwargs,
    )


def test_verified_current_evidence_allows_exact_action(signing_material):
    private, keys = signing_material
    result = evaluate(signed_evidence(private), keys)
    assert result["decision"] == "ALLOW"
    assert result["execution_allowed"] is True
    assert result["signature_verified"] is True
    assert result["reason_code"] == "verified_permission"
    assert len(result["evidence_sha256"]) == 64


@pytest.mark.parametrize(("field", "value"), [
    ("resource", "https://publisher.example/articles/another-item"),
    ("purpose", "model training"),
])
def test_signed_but_wrong_scope_requires_review(signing_material, field, value):
    private, keys = signing_material
    result = evaluate(signed_evidence(private, **{field: value}), keys)
    assert result["decision"] == "REVIEW"
    assert result["execution_allowed"] is False
    assert result["signature_verified"] is True
    assert result["reason_code"] == "scope_mismatch"


def test_action_must_be_explicitly_covered(signing_material):
    private, keys = signing_material
    result = evaluate(signed_evidence(private, actions=["search"]), keys)
    assert result["decision"] == "REVIEW"
    assert result["reason_code"] == "action_not_covered"


def test_missing_and_unknown_evidence_never_allow(signing_material):
    private, keys = signing_material
    missing = evaluate(None, keys)
    unknown = evaluate(signed_evidence(private, decision="unknown"), keys)
    assert missing["decision"] == "REVIEW"
    assert missing["reason_code"] == "evidence_missing"
    assert unknown["decision"] == "REVIEW"
    assert unknown["reason_code"] == "issuer_requires_review"


def test_signed_deny_is_a_hard_deny(signing_material):
    private, keys = signing_material
    result = evaluate(signed_evidence(private, decision="deny"), keys)
    assert result["decision"] == "DENY"
    assert result["execution_allowed"] is False
    assert result["signature_verified"] is True


@pytest.mark.parametrize(("offset", "reason_code"), [
    (-timedelta(days=2), "evidence_stale"),
    (timedelta(minutes=5), "issued_in_future"),
])
def test_stale_or_future_evidence_requires_review(signing_material, offset, reason_code):
    private, keys = signing_material
    issued = datetime.now(timezone.utc).replace(microsecond=0) + offset
    expiry = (datetime.now(timezone.utc).replace(microsecond=0) + timedelta(hours=6)
              if offset < timedelta(0) else issued + timedelta(hours=6))
    evidence = signed_evidence(
        private,
        issued_at=issued.isoformat().replace("+00:00", "Z"),
        expires_at=expiry.isoformat().replace("+00:00", "Z"),
    )
    result = evaluate(evidence, keys)
    assert result["decision"] == "REVIEW"
    assert result["reason_code"] == reason_code


def test_expired_evidence_requires_review(signing_material):
    private, keys = signing_material
    now = datetime.now(timezone.utc).replace(microsecond=0)
    evidence = signed_evidence(
        private,
        issued_at=(now - timedelta(hours=2)).isoformat().replace("+00:00", "Z"),
        expires_at=(now - timedelta(minutes=1)).isoformat().replace("+00:00", "Z"),
    )
    result = evaluate(evidence, keys)
    assert result["decision"] == "REVIEW"
    assert result["reason_code"] == "evidence_expired"


def test_tampering_and_untrusted_issuer_require_review(signing_material):
    private, keys = signing_material
    tampered = signed_evidence(private)
    tampered["purpose"] = "model training"
    assert evaluate(tampered, keys)["reason_code"] == "signature_invalid"
    assert evaluate(signed_evidence(private), {})["reason_code"] == "issuer_not_trusted"


def test_non_json_evidence_fails_closed(signing_material):
    _, keys = signing_material
    result = evaluate({"issuer": object()}, keys)
    assert result["decision"] == "REVIEW"
    assert result["reason_code"] == "evidence_schema_mismatch"


def test_trust_store_loader_validates_ed25519_key_size(signing_material):
    private, _ = signing_material
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    encoded = base64.b64encode(public).decode("ascii")
    keyring = load_source_rights_keyring(json.dumps({ISSUER: {KEY_ID: encoded}}))
    assert keyring[ISSUER][KEY_ID] == public
    with pytest.raises(ValueError):
        load_source_rights_keyring(json.dumps({ISSUER: {KEY_ID: "c2hvcnQ="}}))


def test_input_rejects_unsupported_action(signing_material):
    _, keys = signing_material
    with pytest.raises(ValueError):
        evaluate_source_rights(
            resource=RESOURCE, purpose=PURPOSE, action="delete",
            evidence=None, trusted_keys=keys,
        )


def test_control_plane_endpoint_requires_auth_and_records_audit(monkeypatch):
    monkeypatch.delenv("AAI_SOURCE_RIGHTS_KEYS_JSON", raising=False)
    from fastapi.testclient import TestClient
    from app.main import API_KEY, app

    client = TestClient(app)
    payload = {
        "action": "fetch",
        "resource": f"https://publisher.example/{uuid.uuid4()}",
        "purpose": "RAG retrieval",
    }
    unauthenticated = client.post("/v1/control/source-rights/check", json=payload)
    assert unauthenticated.status_code == 401

    response = client.post(
        "/v1/control/source-rights/check",
        headers={"X-API-Key": API_KEY},
        json=payload,
    )
    assert response.status_code == 200
    assert response.json()["decision"] == "REVIEW"
    assert response.json()["execution_allowed"] is False
    assert response.json()["reason_code"] == "evidence_missing"
    assert response.json()["audit_event_hash"]
    assert response.json()["audit_event_ref"]

    audit = client.get(
        "/v1/control/audit/verify",
        headers={"X-API-Key": API_KEY},
    )
    assert audit.status_code == 200
    assert audit.json()["valid"] is True
