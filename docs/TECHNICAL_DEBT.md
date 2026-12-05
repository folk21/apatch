---
type: Maintenance Guide
title: Architecture Review and Continuous Refactoring
description: Manually initiated architecture maintenance policy and prioritized deferred technical debt backlog.
---
# Architecture Review and Continuous Refactoring

## Maintenance umbrella

**Mode:** Manual / on demand. **Status:** Standing maintenance policy; execution deferred.
**Role:** Advisory, outside the active SDD workstream.

This recurring umbrella task supports feature development without creating a permanent
refactoring workstream. The developer may initiate it at any time, using visual source
inspection and independent human or model reviews as the primary evidence. Static analysis,
including architecture and maintainability scanners, provides additional evidence rather
than automatic work assignments. There is no scheduled execution, new CLI action, or
additional publication or acceptance gate. This document does not authorize implementation.

When drafting a substantial sub-spec, propose an optional post-implementation architecture
and maintainability review near the end of its implementation plan. Fit an approved review
within the existing [SDD task ownership and sequencing rules](specs/AGENTS.md); preserve the
penultimate documentation task and final canonical verification task. Do not add a normative
SDD task, select a workstream, or reopen accepted work without developer direction.

## Review procedure

1. Use the current verified source, owning contracts, and relevant tests. Inspect module
   responsibilities, dependency directions, cycles, cohesion, coupling, duplication,
   compatibility layers, and test fixture ownership.
2. Confirm the underlying issue and its impact before assigning a priority. Distinguish
   runtime dependencies from type-only references, import-safe value contracts, and
   intentional compatibility aliases. Treat size and complexity metrics as investigation
   prompts, not proof of defects.
3. Group related findings by root cause. Record a short prioritized list with stable IDs,
   affected paths, evidence, impact, and a proposed next action. Preserve existing IDs and
   update the backlog as evidence changes; do not create one task per scanner warning.
4. Report whether no refactoring is warranted, backlog updates are useful, or a focused
   refactoring proposal should be considered. Only implement a proposal after explicit
   developer authorization; use small independently verifiable changes and preserve
   documented behavior, interfaces, safety guarantees, and recovery semantics.

## Priority and scope

- **P0:** Critical safety, data loss, or mandatory contract violation.
- **P1:** Confirmed systemic architectural issue with material impact.
- **P2:** Confirmed material maintainability issue with justified remediation.
- **P3:** Local or cosmetic debt; normally defer.

Prioritize confirmed P0–P2 issues. The current maintenance focus excludes a dedicated
function-complexity reduction campaign, blanket lint cleanup, and magic-number cleanup.
Do not split modules solely to satisfy a line-count threshold. Existing security, review,
CI, and publication gates remain independent of this advisory backlog.

## Deferred backlog

These entries are candidates from earlier review discussions, not verified defects in the
current checkout. Priorities are provisional until a fresh review confirms the impact.
All entries are deferred; none is an active SDD task or implementation authorization.

| ID | Candidate priority | Status | Candidate issue and next investigation |
| --- | --- | --- | --- |
| TD-001 | P1 | Deferred | Circular dependencies: classify static edges and verify meaningful dependency cycles before breaking them. Preserve intentional compatibility contracts. |
| TD-002 | P1 | Deferred | Architecture layer boundaries: inspect `apatch_lib/mo_storage/operation_events.py` and its dependency on `mo_workflows`; determine whether the shared value contract actually violates ownership. Coordinate with TD-001. |
| TD-006 | P2 | Deferred | Large workflow modules: examine `apatch_lib/mo_workflows/loose.py`, `planner.py`, `workflow.py`, and `force.py` for distinct responsibilities. Extract cohesive units only when justified; preserve algorithms and mode-specific behavior. |
| TD-007 | P2 | Deferred | Test coupling: inspect `tests/_support.py` and consumers for implicit re-exports and excessive imports. Prefer direct dependency imports while preserving shared fixtures and test behavior. |

The backlog is intentionally selective. Keep lower-value lint findings and scanner details
in their respective reports rather than expanding this document into a raw issue dump.

See [repository guidance](../AGENTS.md), [Architecture](ARCHITECTURE.md), and
[SDD guidance](specs/AGENTS.md) for existing engineering, verification, and ownership rules.
