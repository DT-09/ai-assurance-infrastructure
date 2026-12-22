# AI Assurance Infrastructure

**Vendor-neutral assurance infrastructure for autonomous AI systems.**

This repository contains the persistent control-plane foundation, AI Assurance Protocol v1, and the public AI Assurance Benchmark v1.

## Partner evaluation package

The runtime-control engine includes a bounded, deterministic partner evaluation kit:
- [Partner pilot offer](PARTNER_PILOT_OFFER.md) — scope, proposed fee, deliverables, and acceptance criteria
- [Partner pilot runbook](PARTNER_PILOT_RUNBOOK.md) — safe execution and commercial decision gates
- [Synthetic authority evaluation harness](examples/partner_authority_eval.py) — expected-versus-observed policy decisions with evidence hashes

The harness uses the in-memory policy gateway and synthetic scenarios only. It does not call an LLM, connect to customer systems, or execute real-world side effects. It is an evaluation fixture, not a customer assessment or security certification. The proposed US$250 pilot price is unvalidated and should be used only as a commercial test after the buyer agrees to scope.

## Inbound developer surface

AAI is designed to be discovered through useful infrastructure rather than cold sales alone. The public surface includes a free assurance scan, benchmark, protocol, failure observatory and GitHub verification action.

- `/public/assurance/report` — structured assurance report API
- `static/assure.html` — public assurance scan
- `static/observatory.html` — reference AI failure observatory
- `integrations/github/action.yml` — CI/CD passport verification

## Public technical surface

- `/public/playground` — interactive reference benchmark
- `/public/protocol` — machine-readable protocol manifest
- `/public/benchmark` — benchmark catalog
- `/public/benchmark/run` — deterministic benchmark execution
- `/v1/control/*` — authenticated control-plane API

## Source-rights evidence gate

AAI includes a fail-closed, signed source-rights evidence check for content-related agent/tool workflows.

- POST /v1/control/source-rights/check — evaluates one exact resource, purpose, and action.
- Ed25519 issuer signatures are checked against the deployment trust store configured through AAI_SOURCE_RIGHTS_KEYS_JSON.
- Missing, stale, untrusted, mismatched, unknown, or invalid evidence returns REVIEW; a verified signed denial returns DENY.
- Every evaluation is recorded in the authenticated organisation's hash-chained audit log.

The gate does not fetch content, grant licences, determine ownership, or execute/block an external tool by itself. An integrator must call it before the action and proceed only when the decision is ALLOW. See docs/SOURCE_RIGHTS_GATE.md for the evidence contract and operational limits.

## Architecture

`Identity → Authority → Evidence → Policy → Trust → Runtime Control`

The system maintains persistent AI asset identity, versions, dependencies, evidence with SHA-256 provenance, evaluations, policies, decisions, trust states, and audit events.

## Protocol

AI Assurance Protocol v1 defines a vendor-neutral vocabulary for exchanging machine-readable assurance state and control signals. See `protocol/v1/README.md` and `docs/PROTOCOL.md`.

## Benchmark

AI Assurance Benchmark v1 is an experimental, transparent reference suite covering identity, authority, evidence, policy, reliability, failure handling, review escalation, dependency visibility, provenance, and runtime control. See `docs/BENCHMARK.md`.

## Release boundary

AAI is an assurance/control infrastructure product. The protocol and benchmark are interoperability and engineering artifacts; passing the benchmark alone is not a safety, security, compliance, or production certification. Production authorization is determined by the customer's configured policies, controls, evidence, dependencies, evaluations, approvals, and runtime state.

See `docs/CLIENT_DEPLOYMENT.md` for production deployment and customer onboarding. See [`docs/PRODUCT_BOUNDARIES.md`](docs/PRODUCT_BOUNDARIES.md) for the explicit distinction between AAI infrastructure and the separate Aurelis authority-assurance product.

## VA Health Systems Technology Integrator Profile

Release 13.1 adds a VA-oriented integration profile for RFI 36C10G26Q0087. It is designed to function as AAI's AI assurance/governance component within a broader health-systems integration architecture.

Endpoint surfaces:
- `GET /v1/va-hsti/profile`
- `POST /v1/va-hsti/assess`

The assessment engine covers canonical clinical normalization, X12 transaction normalization, deterministic identity/eligibility/attribution, financial reconciliation, AI validation/monitoring/reversibility/policy evidence, security/ATO readiness, and portable transition evidence. Live VA system access still requires authorized customer-specific adapters and credentials.
