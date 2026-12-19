# Product boundary: AAI and Aurelis

## Purpose

AI Assurance Infrastructure (AAI) and Aurelis address adjacent assurance problems, but they are separate repositories and must not be described as one deployed system.

- **AAI is the infrastructure and interoperability line.** Its centre of gravity is the vendor-neutral protocol, benchmark definitions, persistent assurance/control-plane concepts, public evaluation surfaces and integration contracts.
- **Aurelis is the concrete authority-assurance product line.** Its centre of gravity is versioned authority contracts, evidence-backed deterministic assessment, action evaluation, single-use permits and the optional Python runtime wrapper.

## Responsibility split

| Concern | AAI | Aurelis |
|---|---|---|
| Vendor-neutral vocabulary and protocol | Primary | Consumer/implementation may be added later |
| Cross-system benchmark scenarios | Primary | Can be evaluated against them |
| Persistent assurance/control-plane model | Primary | Product-specific asset and evidence model |
| Authority contract authoring and evaluation | Protocol/control-plane capability | Primary executable product |
| Local Python callable guard | Not claimed as universal enforcement | Optional integration wrapper |
| Customer-facing authority assessment workflow | Reference/infrastructure surface | Primary product direction |
| Independent certification | Not provided | Not provided |

## Integration rule

Do not claim interoperability, shared persistence, shared authentication, or runtime integration merely because the concepts overlap. Any future integration must be specified as a versioned contract and demonstrated by a cross-repository conformance test.

A minimal integration proof should:
1. Define the protocol messages and version negotiation.
2. Map Aurelis authority decisions and evidence references into the AAI vocabulary without losing semantics.
3. Define authentication, tenant boundaries, error handling and replay protection.
4. Include positive, negative, expired-authority, missing-evidence and malformed-message fixtures.
5. Run the same conformance fixtures against independent implementations.
6. Publish exactly which capabilities are covered and which remain out of scope.

## Non-goals

- AAI is not automatically the deployment backend for Aurelis.
- Aurelis is not a certification body or universal policy enforcement point.
- A benchmark pass does not prove safety, security or regulatory compliance.
- A local SDK wrapper does not control unwrapped calls or other runtimes.

## Current status

This document records intended product boundaries, not an implemented integration. Until a conformance test passes, treat the repositories as independent systems.
