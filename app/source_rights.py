from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

POLICY_VERSION = "source-rights-gate/1.0"
ALLOWED_ACTIONS = frozenset(
    {"fetch", "ingest", "index", "retrieve", "search", "embed", "train", "fine_tune"}
)
EVIDENCE_FIELDS = frozenset(
    {
        "issuer", "key_id", "resource", "purpose", "decision", "actions",
        "issued_at", "expires_at", "evidence_reference", "signature",
    }
)


def canonical_evidence_payload(evidence: Mapping[str, Any]) -> bytes:
    """Canonical UTF-8 payload signed by an issuer (signature excluded)."""
    if not isinstance(evidence, Mapping):
        raise ValueError("Evidence must be a JSON object.")
    unsigned = {key: value for key, value in evidence.items() if key != "signature"}
    if any(not isinstance(key, str) for key in unsigned):
        raise ValueError("Evidence keys must be strings.")
    try:
        return json.dumps(
            unsigned, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("Evidence must contain only finite JSON values.") from exc


def load_source_rights_keyring(raw: str | None = None) -> dict[str, dict[str, bytes]]:
    """Load deployment-trusted Ed25519 public keys from AAI_SOURCE_RIGHTS_KEYS_JSON.

    Shape: {issuer: {key_id: base64(raw_32_byte_public_key)}}.
    An unset value trusts no issuer; it never implies permission.
    """
    configured = os.getenv("AAI_SOURCE_RIGHTS_KEYS_JSON", "") if raw is None else raw
    if not configured.strip():
        return {}
    try:
        parsed = json.loads(configured)
    except json.JSONDecodeError as exc:
        raise ValueError("AAI_SOURCE_RIGHTS_KEYS_JSON is not valid JSON.") from exc
    if not isinstance(parsed, dict):
        raise ValueError("AAI_SOURCE_RIGHTS_KEYS_JSON must be an object.")

    keyring: dict[str, dict[str, bytes]] = {}
    for issuer, entries in parsed.items():
        if not isinstance(issuer, str) or not issuer.strip() or not isinstance(entries, dict):
            raise ValueError("Each trusted issuer must map to an object of key IDs.")
        normalized: dict[str, bytes] = {}
        for key_id, encoded in entries.items():
            if not isinstance(key_id, str) or not key_id.strip() or not isinstance(encoded, str):
                raise ValueError("Trusted key IDs and public keys must be strings.")
            try:
                public_key = base64.b64decode(encoded, validate=True)
            except (binascii.Error, ValueError) as exc:
                raise ValueError(f"Trusted public key {issuer}/{key_id} is not valid base64.") from exc
            if len(public_key) != 32:
                raise ValueError(f"Trusted public key {issuer}/{key_id} must contain 32 raw Ed25519 bytes.")
            normalized[key_id] = public_key
        keyring[issuer] = normalized
    return keyring


def _required_text(value: Any, field: str, maximum: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a string.")
    value = value.strip()
    if not value or len(value) > maximum:
        raise ValueError(f"{field} must contain between 1 and {maximum} characters.")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError(f"{field} must not contain control characters.")
    return value


def _timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be an ISO-8601 timestamp with a timezone.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO-8601 timestamp with a timezone.") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone.")
    return parsed.astimezone(timezone.utc)


def _evidence_hash(evidence: Mapping[str, Any] | None) -> str | None:
    if not evidence:
        return None
    try:
        payload = json.dumps(
            dict(evidence), sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError):
        return None
    return hashlib.sha256(payload).hexdigest()


def _result(
    *, decision: str, action: str, resource: str, purpose: str,
    reason_code: str, reason: str, evaluated_at: datetime,
    evidence: Mapping[str, Any] | None = None, signature_verified: bool = False,
) -> dict[str, Any]:
    evidence = evidence or {}
    return {
        "policy_version": POLICY_VERSION,
        "decision": decision,
        "execution_allowed": decision == "ALLOW",
        "action": action,
        "resource": resource,
        "purpose": purpose,
        "reason_code": reason_code,
        "reason": reason,
        "evidence_issuer": evidence.get("issuer"),
        "evidence_key_id": evidence.get("key_id"),
        "evidence_reference": evidence.get("evidence_reference"),
        "evidence_sha256": _evidence_hash(evidence),
        "signature_verified": signature_verified,
        "evidence_expires_at": evidence.get("expires_at"),
        "evaluated_at": evaluated_at.isoformat().replace("+00:00", "Z"),
    }


def evaluate_source_rights(
    *, resource: str, purpose: str, action: str,
    evidence: Mapping[str, Any] | None,
    trusted_keys: Mapping[str, Mapping[str, bytes]],
    now: datetime | None = None,
    max_age_seconds: int = 86_400,
    max_lifetime_seconds: int = 604_800,
    clock_skew_seconds: int = 60,
) -> dict[str, Any]:
    """Fail-closed evaluation of signed evidence for one resource/purpose/action."""
    resource = _required_text(resource, "resource", 4096)
    parsed_resource = urlsplit(resource)
    if not parsed_resource.scheme or any(char.isspace() for char in resource):
        raise ValueError("resource must be an absolute URI without whitespace.")
    if parsed_resource.scheme in {"http", "https"} and not parsed_resource.hostname:
        raise ValueError("HTTP(S) resources must include a host.")
    purpose = _required_text(purpose, "purpose", 256)
    action = _required_text(action, "action", 40).lower()
    if action not in ALLOWED_ACTIONS:
        raise ValueError(f"Unsupported source-rights action: {action}.")
    if max_age_seconds <= 0 or max_lifetime_seconds <= 0 or clock_skew_seconds < 0:
        raise ValueError("Evidence time limits must be positive and clock skew non-negative.")

    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("now must be timezone-aware.")
    current = current.astimezone(timezone.utc)

    def review(code: str, message: str, candidate: Mapping[str, Any] | None = evidence):
        return _result(
            decision="REVIEW", action=action, resource=resource, purpose=purpose,
            reason_code=code, reason=message, evaluated_at=current, evidence=candidate,
        )

    if evidence is None:
        return review("evidence_missing", "No source-rights evidence was supplied.")
    if not isinstance(evidence, Mapping):
        return review("evidence_invalid_shape", "Source-rights evidence must be a JSON object.")
    if set(evidence.keys()) != EVIDENCE_FIELDS:
        return review("evidence_schema_mismatch", "Evidence fields do not match the supported source-rights statement schema.")

    try:
        issuer = _required_text(evidence.get("issuer"), "issuer", 256)
        key_id = _required_text(evidence.get("key_id"), "key_id", 128)
        evidence_resource = _required_text(evidence.get("resource"), "evidence.resource", 4096)
        evidence_purpose = _required_text(evidence.get("purpose"), "evidence.purpose", 256)
        _required_text(evidence.get("evidence_reference"), "evidence_reference", 512)
        decision = _required_text(evidence.get("decision"), "decision", 16).lower()
        issued_at = _timestamp(evidence.get("issued_at"), "issued_at")
        expires_at = _timestamp(evidence.get("expires_at"), "expires_at")
        signature_text = _required_text(evidence.get("signature"), "signature", 256)
        actions = evidence.get("actions")
        if not isinstance(actions, list) or not actions or any(not isinstance(item, str) for item in actions):
            return review("actions_invalid", "Evidence actions must be a non-empty array of action names.")
        covered_actions = {item.strip().lower() for item in actions if item.strip()}
    except ValueError as exc:
        return review("evidence_invalid", str(exc))

    if decision not in {"allow", "review", "deny", "unknown"}:
        return review("decision_unknown", "The issuer supplied an unsupported decision.")

    issuer_keys = (trusted_keys or {}).get(issuer)
    public_key = issuer_keys.get(key_id) if isinstance(issuer_keys, Mapping) else None
    if not isinstance(public_key, bytes) or len(public_key) != 32:
        return review("issuer_not_trusted", "The issuer or signing key is not in the configured trust store.")

    try:
        signature = base64.b64decode(signature_text, validate=True)
        if len(signature) != 64:
            return review("signature_invalid", "The Ed25519 signature must contain 64 bytes.")
        Ed25519PublicKey.from_public_bytes(public_key).verify(
            signature, canonical_evidence_payload(evidence)
        )
    except (binascii.Error, ValueError, InvalidSignature):
        return review("signature_invalid", "The source-rights evidence signature could not be verified.")

    def verified_review(code: str, message: str):
        return _result(
            decision="REVIEW", action=action, resource=resource, purpose=purpose,
            reason_code=code, reason=message, evaluated_at=current,
            evidence=evidence, signature_verified=True,
        )

    if evidence_resource != resource or evidence_purpose != purpose:
        return verified_review("scope_mismatch", "Signed evidence does not cover the exact requested resource and purpose.")
    if action not in covered_actions:
        return verified_review("action_not_covered", "Signed evidence does not cover the requested action.")
    if expires_at <= issued_at:
        return verified_review("invalid_validity_window", "Evidence expiry must be later than its issue time.")
    if issued_at > current + timedelta(seconds=clock_skew_seconds):
        return verified_review("issued_in_future", "Evidence issue time is in the future.")
    if expires_at <= current:
        return verified_review("evidence_expired", "Evidence has expired.")
    if (current - issued_at).total_seconds() > max_age_seconds:
        return verified_review("evidence_stale", "Evidence is older than the configured freshness window.")
    if (expires_at - issued_at).total_seconds() > max_lifetime_seconds:
        return verified_review("validity_window_too_long", "Evidence validity exceeds the configured maximum lifetime.")

    if decision == "deny":
        outcome, code, message = "DENY", "issuer_denied", "The trusted issuer explicitly denied this resource, purpose, and action."
    elif decision in {"review", "unknown"}:
        outcome, code, message = "REVIEW", "issuer_requires_review", "The trusted issuer did not grant an affirmative permission."
    else:
        outcome, code, message = "ALLOW", "verified_permission", "A trusted, current statement covers this exact resource, purpose, and action."
    return _result(
        decision=outcome, action=action, resource=resource, purpose=purpose,
        reason_code=code, reason=message, evaluated_at=current,
        evidence=evidence, signature_verified=True,
    )
