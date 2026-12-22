# Source-rights Evidence Gate

## Purpose and boundary

The source-rights gate evaluates a signed statement from an issuer that the deployment operator has explicitly trusted. It answers a narrow question: does this statement cover this exact resource, declared purpose, and requested action right now?

It does not grant a licence, determine ownership, interpret legal terms, prove downstream use, fetch content, bypass source access controls, or execute an agent/tool action. A caller must perform the check before the proposed action and must proceed only when the response decision is exactly ALLOW. REVIEW and DENY are non-executable outcomes.

The initial trust store is deployment-level configuration. It is not a tenant-managed key registry. Key onboarding, rotation, revocation, external resolver adapters, and per-tenant trust policies remain separate work.

## Endpoint

POST /v1/control/source-rights/check

The endpoint requires the existing control:write scope. The existing production paid-workspace gate also applies. Every evaluation is appended to the authenticated organisation's hash-chained audit log and outbox. The audit event stores the decision and evidence fingerprint, not the full signed statement.

Request fields:

- action: one of fetch, ingest, index, retrieve, search, embed, train, fine_tune
- resource: exact absolute URI being considered
- purpose: exact purpose string being considered
- evidence: signed evidence object, or null when none is available

Example request (without evidence):

    {
      "action": "fetch",
      "resource": "https://publisher.example/articles/quantum-control",
      "purpose": "RAG retrieval",
      "evidence": null
    }

A missing statement returns REVIEW with reason_code evidence_missing. An invalid request shape returns HTTP 422. An invalid trust-store configuration returns HTTP 503.

## Signed evidence format

The JSON object must contain exactly these fields:

- issuer
- key_id
- resource
- purpose
- decision: allow, review, deny, or unknown
- actions: non-empty array of action names
- issued_at
- expires_at
- evidence_reference
- signature

The issuer signs every field except signature using Ed25519. The signing bytes are UTF-8 JSON with keys sorted lexicographically, compact separators (comma and colon), Unicode preserved, and non-finite numbers rejected. This is the canonical JSON contract implemented by canonical_evidence_payload.

The signature field is standard Base64 of the 64-byte Ed25519 signature. The configured public key is standard Base64 of the raw 32-byte Ed25519 public key.

## Trust configuration

Set AAI_SOURCE_RIGHTS_KEYS_JSON to a JSON object keyed by issuer, then key ID:

    {
      "publisher.example": {
        "ed25519-2026-01": "BASE64_RAW_32_BYTE_PUBLIC_KEY"
      }
    }

The public key must be provisioned through a trusted deployment configuration channel. Do not trust a key merely because it accompanies an evidence statement. An unset keyring trusts no issuers and therefore cannot produce ALLOW. Invalid JSON, invalid Base64, or a public key with the wrong length prevents the service from evaluating requests and returns a configuration error.

## Decision rules

ALLOW is returned only when all of the following hold:

1. The issuer and key ID resolve to a configured Ed25519 public key.
2. The signature verifies over the canonical evidence payload.
3. The signed resource and purpose match the request exactly.
4. The requested action appears in the signed actions array.
5. The statement is not issued more than 60 seconds in the future.
6. The statement is no older than 24 hours and has not expired.
7. The signed validity window is no longer than seven days.
8. The issuer's signed decision is allow.

A valid signed deny returns DENY. Missing, malformed, untrusted, stale, expired, unknown, mismatched, or otherwise incomplete evidence returns REVIEW. None of those outcomes authorizes execution.

## Operational limitations

The v1 keyring is shared deployment configuration, not tenant-specific policy. The gate records each result, but it cannot stop an external executor that ignores the response. Integrators must call the endpoint synchronously before fetch/ingest/index/retrieval/training and fail closed unless execution_allowed is true. This reference implementation does not contact the optional external resolver proposed in issue #1.

This is an engineering control input, not a legal conclusion, source licence, compliance certification, or proof of actual downstream behaviour.
