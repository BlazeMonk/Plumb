---
title: "Restoration Coverage Contract v3"
doc_class: "methodology"
owner: "code_restorer"
must_read: true
source:
  kind: "contract"
  ref: "product-agnostic light tree handoff"
  at: "2026-11-24"
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S4"}
    - {kind: "stage", match: "eq:S10"}
  neighbor_boundary: "extractor=material location | code_restorer=restore and organize source tree | lead/runner=compare accepted inputs with the delivered tree | static audit=consume restored source and explicit gaps"
  stop_conditions:
    - "input artifact unreadable -> blocked"
    - "trusted restoration unavailable -> partial"
    - "known code-bearing carrier not restored or answered -> partial, with explicit open item"
evidence_required:
  - "coverage_contract"
  - "source_root_abs"
---

## Purpose

`restoration-coverage/v3` uses a **tree-first handoff**: the restored source tree itself is the evidence. The expert does not manufacture a giant per-unit success ledger for the lead. This rule is product-, language-, runtime-, and carrier-format-neutral.

The lead or runner can compare the accepted input source with the real files under the delivered `source_root_abs`, but that comparison is downstream and does not add a second mandatory handoff artifact. If the input side or comparison requires more detail, the verifier can compute the needed summary from the hosts; the restoration delivery remains small.

## Required delivery

```text
out-{session_id}/
└── restored_code/<artifact_id>/
    ├── location.json
    └── src/
```

`location.json` is the machine-readable handoff. It must contain:

```json
{
  "coverage_contract": "restoration-coverage/v3",
  "artifact_id": "...",
  "source_root_abs": "/experiment-host/.../restored_code/<artifact_id>/src",
  "carrier_closure": {
    "primary_code_carrier_count": 0,
    "restored_primary_carrier_count": 0,
    "unresolved_primary_carrier_count": 0,
    "unknown_code_carrier_count": 0
  }
}
```

`source_root_abs` must use an experiment-host absolute path. `carrier_closure` is the only required small counting object; it distinguishes the recursive primary denominator, restored primary carriers, unresolved primary carriers, and unknown carriers. Provenance-oriented fields such as input hash, artifact scope, file counts, tools and versions are optional operational context, never the acceptance chain itself.

## Optional process records

`analysis_report.md` and mapping, hash or coverage files are not default required deliverables. If a fixed tool naturally creates a short report or manifest, the expert may keep it, but a missing report must not block a real restored tree from being handed off. Do not paste a file directory, a per-unit success register, a large ZIP/base64 payload, or source code body into the final delivery.

## Completion-grade closure

`restoration-coverage/v3` deliberately avoids per-unit success ledgers, but lightweight counts still must distinguish:

- the recursive primary runtime code-carrier denominator;
- restored primary carriers;
- unresolved primary carriers;
- unknown or ambiguous code carriers.

A restoration is complete only when primary, dependency, and unknown carriers are closed. Closure is judged on **source-unit coverage**, not on a one-to-one raw binary-file count. If a source unit legitimately emits several binary entries, a completed source unit plus a traceable mapping can close all of those binary entries. Conversely, a smaller source-file count is not sufficient evidence by itself unless each binary entry is represented by a source-unit mapping or equivalent trusted restoration evidence. `extractor` archive completeness, route/config inventory size, interface count, or a successful helper/JVM/managed/native sample is not restoration closure. If any primary carrier is unresolved, report `partial`; if the denominator or tool is unavailable, report an explicit gap. Dependency and third-party framework packages are part of the same closure boundary and cannot be skipped merely because their `owner_reason` is external.

## Omission check

The lead/runner may compare omissions using a bounded, product-agnostic test:

- Read the accepted input path in `location.json`.
- Build a deterministic list of code-bearing members or carriers, recursively recognizing formats that require restoration.
- Read the actual output file tree under `source_root_abs`.
- Perform an input/output correspondence check that can return a bounded summary, difference set, or anomalous references.
- Treat a discrepancy, unknown code-bearing carrier, or explicit `unknown_or_failed_code_unit_count > 0` as a concrete restoration failure and ask `code_restorer` for a bounded correction.

A missing verification receipt is not by itself a restoration defect. It means the task cannot yet claim a completion-grade coverage check; the lead dispatches or awaits the host-side verification and then acts on its returned difference set. Counts and spot-checks are auxiliary evidence, not proof of complete restoration. A successful ordinary file is no longer represented by a delivery row. A problematic carrier or unusual unit must still be named as an `open_item`; most problems share the same root cause. The lead consumes fixed host-side verification results and, when needed, dispatches a bounded check; it does not infer remote file reality from its local reasoning alone.

## Optional tool evidence

A fixed tool such as a bulk JVM decompiler may naturally return compact files like a manifest, carrier coverage summary, or source-root pointer. Keep those files if they exist and reference them as optional tool evidence. They are not default mandatory requirements and must not be converted into a second full coverage ledger. Optional evidence cannot replace the real `src/` tree or the required `location.json`.

## Boundary

- Ordinary non-code resources do not have to be reconstructed as source. If they may carry code or are ambiguous, they must be named as gaps, not silently classified as resources.
- Unknown or duplicate code-bearing carriers block a `complete` claim until addressed or explicitly accepted as an audit blind spot by the current work order.
- A decompiler exit status can support a claim only in combination with the actual delivered tree and the input boundary.
