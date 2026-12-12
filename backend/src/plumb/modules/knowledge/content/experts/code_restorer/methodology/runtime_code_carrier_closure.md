---
title: "Universal runtime code-carrier closure"
doc_class: "methodology"
owner: "code_restorer"
must_read: false
source:
  kind: "manual"
  ref: "generic restoration discipline for deployed products"
  at: "2026-11-29"
constraints:
  applies_to:
    - {kind: "expert_class", match: "eq:E"}
    - {kind: "stage", match: "eq:S4"}
    - {kind: "stage", match: "eq:S10"}
  neighbor_boundary: "extractor=material/archive extraction | code_restorer=recursive code resolution and source-tree handoff | api_extractor=interface inventory | static audit=consume restored source and explicit gaps"
  stop_conditions:
    - "accepted input unreadable -> blocked"
    - "primary runtime code carrier unresolved -> partial until corrected"
    - "closure denominator unknown -> never claim complete"
evidence_required:
  - "recursive carrier inventory"
  - "primary/restored/unresolved aggregate counts"
  - "real source_root_abs"
---

## Purpose

This contract is universal. It applies to every deployed product and every restoration technology. It does **not** define the denominator by a product name, a single language, or the easiest archive member.
That runtime universe includes the product's own code **and every runtime dependency or framework package it loads**, not only the primary product body.

`code_restorer` must prove that the **product's effective runtime code universe** was traversed and resolved, or explicitly deliver `partial` with its remaining gaps. Interface registries, configuration, metadata, bytecode strings, or a handful of decompiled helper classes can still be useful downstream, but they do not prove source restoration.

## 1. Build the denominator before selecting samples

Inventory the accepted deployment/extraction closure iteratively:

1. Start with live/runtime material and material the runtime actually loads when available.
2. Add the deployed application tree, active bundles/plugins, web applications, classpath/lib directories, generated/hot-deploy material, and startup/runtime scripts.
3. Only after that boundary add installer, staging, diagnostic, or auxiliary helper material.
4. Recursively descend into all archives, packages, bundles, packed containers, bytecode, native images, and metadata that can contain executable code.
5. Record ordinary aggregate counts. Do not create a huge per-success-unit ledger.

A complete outer archive is not a complete source restoration. The meaningful denominator is the set of **code-bearing carriers reachable from the product's effective runtime boundary**, not the count of files copied out.

## 2. Classify every discovered carrier

Use a bounded, machine-checkable classification. A carrier must be one of:

- **primary product/runtime code** — code the deployed product itself supplies, loads, executes, routes through, or uses for runtime behavior.
- **secondary/third-party runtime dependency** — code executed by the product but attributable to a library/framework. Starting 2026-11-29 this classification is descriptive only; it **must still participate in closure** and cannot be silently skipped or left as a binary resource.
- **non-code resource** — configuration, media, documentation, data, or ordinary resource bytes.
- **unknown** — anything still ambiguous.

Unknown, duplicate, packed, nested, or metadata-described code carriers must remain in the unresolved denominator until they are classified or restored. Never hide them as resources merely because they are inconvenient.

## 3. Universal completion rule

A completion-grade source restoration requires all of:

1. The recursive primary-code-carrier denominator is known.
2. Every primary and dependency carrier is either restored to a readable source-equivalent tree, represented by the format's approved decompiler/disassembly contract, or explicitly marked `partial` with a concrete capability gap.
3. The unresolved primary-carrier count and unresolved dependency-carrier count are both zero.
4. The unknown-code-unit or unknown-code-carrier count is zero, or each remaining unknown is explicitly represented as a blind spot rather than counted as success.
5. The handoff points to a real multi-file source tree.

If any primary runtime carrier **or dependency carrier** is unresolved, the delivery must be `partial` or `blocked`. It cannot be upgraded to `complete` because:

- a decompiler exited successfully on another carrier;
- a small/easiest helper carrier was restored;
- many interfaces were found elsewhere;
- the extractor copied the entire archive;
- a route/config registry lists many names;
- or the model can inspect some entries inside the original binary archive.

## 4. Source-unit equivalence

Do not equate binary units one-to-one with source files. A source file can legitimately generate several binary units—for example Java top-level, nested, inner, and anonymous classes may all live in one `.java` unit. This distinction is format-neutral: the same rule applies to managed assemblies, Python code objects, and native symbols.

Closure rules:

1. Restoration closure is judged on **source-unit coverage**, not on raw binary-unit count equality.
2. A carrier may be closed when the source tree contains the corresponding source-unit for every binary entry, even if the source-file count is lower.
3. A raw class-file/source-file count mismatch is not, by itself, evidence of unresolved code.
4. If the mapping from binary entries to source units is unknown, incomplete, or no trusted restoration route can produce it, report `partial` or `blocked`.
5. A secondary restoration route may be used to repair a carrier whose primary decompiler returned only partial output; the repaired result must still be traceable to the same carrier and preserve the source-unit mapping.

## 5. Restoration priority

Choose carriers by evidence of runtime relevance, not by ease:

1. Live/runtime-loaded application code.
2. Active application bundles/plugins/webapps and their direct runtime libraries.
3. Route, authentication, listener, dispatch, and executable business logic carriers.
4. Other product-owned libraries or language packages.
5. Installer/helper/diagnostic code.
6. Reproducible support or platform dependencies.

A representative sample may be used only to validate a tool or recover format information. Sample success never replaces closure over the primary denominator. Once the tool is validated, continue by bounded, restartable batches until the primary denominator is closed.

## 6. Format-neutral carrier examples

These examples are reminders, not an exhaustive schema. The expert must adapt to the observed product:

- JVM-style archives, bundle archives, WAR/EAR/KAR/APK-style packages, and direct class files.
- .NET/managed assemblies and single-file managed bundles, including packed or embedded assemblies.
- Python wheels/eggs, bytecode, packed executables, frozen applications, and runtime-installed packages.
- JavaScript/TypeScript bundles, ASAR/Electron archives, source maps, minified module trees, and dynamically loaded scripts.
- Native ELF/PE/Mach-O images, Go/Rust/C/C++ executables, shared objects, packed binaries, and images containing embedded code.
- Other script, bytecode, plugin, extension, RPC code, or language runtime carriers regardless of packaging or product.

## 7. Lightweight closure handoff

Do not paste a full file list or per-class success ledger. If a complete claim is made, provide compact machine-readable summary information such as:

```json
{
  "carrier_closure": {
    "primary_code_carrier_count": 0,
    "restored_primary_carrier_count": 0,
    "unresolved_primary_carrier_count": 0,
    "unknown_code_carrier_count": 0
  }
}
```

The `carrier_closure` object is part of the compact `location.json` handoff. The exact surrounding schema may follow the current delivery contract, but a complete claim must answer these four questions with nonnegative machine-readable integers. Aggregate counts, representative unresolved paths, and the real `source_root_abs` are enough. If these fields are absent, report a gap rather than inventing completion.

## 8. Handoff semantics

- `location.json` remains the compact source-tree pointer.
- The source tree itself carries the restored files.
- `open_items` summarize unresolved categories and representative paths, not every successful unit.
- When extracted artifacts require restoration, `api_extractor` runs after `code_restorer` completes so interface extraction consumes the restored source tree together with any explicit remaining closure gaps; partial interface extraction never retroactively makes code restoration complete.
