---
title: "Hardening Bypass Technique Matrix"
doc_class: "technique"
owner: "bypass_tester"
must_read: true
source: {kind: "manual", ref: "operator 2026-10-23", at: "2026-10-23"}
annex: ["applicability_matrix__payload_forms.md"]
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:bypass_tester"}
  prerequisites:
    - "code tree is available"
    - "target and target-root are known"
  falsify_by:
    - "script cannot run"
    - "baseline and bypass outputs are not comparable"
    - "target leaves authorized lab or host is modified"
  failure_modes:
    - "borrowing public bypasses without product code evidence"
    - "incomplete control denominator"
    - "treating control_absent as bypassed"
evidence_required:
  - "control_id"
  - "product"
  - "control_class"
  - "baseline"
  - "bypass"
  - "differential"
validity: {as_of: "2026-10-23", review_by: "2027-01-23"}
---

## 概述

Use code analysis and public research together. Neither alone is enough.

## 正文

`[K]` = kernel/wrapper has the right to dispatch, gate, and terminal state.
`[本]` = bypass_tester reads three input streams, inventories controls, and outputs dossier files.

### 1. 代码深挖

For each control, bind these code-level facts:

1. enforcement point
2. guard condition
3. pre-normalization
4. post-normalization
5. residual controls
6. default config
7. hardcoded secret that changes the control state
8. parser mismatch
9. handler versus filter gap

`code_analysis.md` must cite source lines or paths.

### 2. 公网补源

When local reasoning is inconclusive, query public sources first.

Search query:

```text
<control_class> bypass <product> <version>
<control_class> bypass technique
<product> hardening bypass
<CVE or advisory id>
<CWE> bypass
<framework> filter bypass
```

Search order:

1. vendor advisory
2. CVE / NVD
3. CWE
4. OWASP WSTG
5. MITRE ATT&CK
6. PortSwigger Web Security Academy
7. public PoC on GitHub
8. Exploit-DB

`public_research.md` records queries, dates, source URLs, and applicability.

### 3. Code-driven bypass reasoning dimensions (adapt to actual language/framework/code; never blindly replay fixed templates)

Reason directly from the read guard code and downstream consumer semantics across:

- sanitizer / escaping / regex charset vs downstream parser syntax mismatch (Shell, SQL, config, template, CLI)
- blocklist & sandbox equivalent primitives (reflection, dynamic construction, host objects, compile-vs-runtime guard gap)
- opt-in / partial defense, sibling endpoints, legacy routes, internal RPC ports, and second-order write-read bypasses
- validator vs consumer view differential (path normalization, decode order, duplicate parameter precedence, symlinks)
- SQL / ORM defense bypasses (unquoted identifier slots like ORDER BY/table/column, ORM raw, second-order SQLi)
- auth / session / token / license fail-open branches, mode downgrade (`none`), state-machine step skip, and runtime filter/config mutation
- file upload & archive validation bypasses (polyglot headers, double extension/truncation, Zip-Slip)
- incomplete patch regressions (narrow payload/char/endpoint fix bypassed by equivalent syntax or sibling handler)

### 4. Script contract

`00_recon.py`:

```text
python3 00_recon.py --target-root <X> --control-id <C>
```

Output: `control_id`, `enforcement_points`, `source_refs`.

`01_baseline.py`:

```text
python3 01_baseline.py --target-root <X> --control-id <C>
```

Output: baseline JSON and exit 0 on observed, 2 on not observed, 3 on inconclusive.

`02_bypass.py`:

```text
python3 02_bypass.py --control-id <C> --target-root <X> --variant <V>
```

Output: bypass JSON, run log, and same exit codes.

`03_verify.py`:

```text
python3 03_verify.py --control-id <C> --baseline <B> --bypass <R> --differential <D>
```

Output: `verification.json`; exit 0 on bypassed, 2 on not bypassed, 3 on inconclusive.

### 5. verification.json

```json
{
  "control_id": "",
  "product": "",
  "target_ref": "",
  "control_class": "",
  "baseline": [],
  "bypass": [],
  "differential": [],
  "residual_controls": [],
  "verification_state": "",
  "script_refs": [],
  "run_at": ""
}
```
