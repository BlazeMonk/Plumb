---
title: "Hardening Bypass Methodology"
doc_class: "methodology"
owner: "bypass_tester"
must_read: true
source: {kind: "manual", ref: "operator 2026-10-23", at: "2026-10-23"}
annex: ["investigation_protocol__case_law.md"]
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:bypass_tester"}
  not_applies:
    - {kind: "expert_class", match: "eq:B"}
  neighbor_boundary: "validated_vulnerability_registry=已验漏洞 | surface_mapper=攻击面与控制标注 | cred_config_hunter=硬编码材料 | auth_auditor=具体绕过方案与三组对照 | dynamic_prober=通用动态行为 | kernel=派单与终态 | 禁止本档=无目标加固对应的通用绕过"
  prerequisites:
    - "target source/config and authorized local lab env are readable (optional upstream artifacts consumed when present)"
  stop_conditions:
    - "target lab completely unreachable or out of authorized scope -> blocked"
    - "optional upstream artifacts absent or individual controls not yet testable -> record row state=open and gaps in section 7 / open_items, stage completed dossiers and core outputs with top-level Delivery.status=complete"
evidence_required:
  - "control_id"
  - "enforcement_point"
  - "baseline_ref"
  - "bypass_ref"
  - "verification_state"
validity: {as_of: "2026-10-23", review_by: "2027-01-23"}
---

## 概述

对每条加固控制建立可复测 dossier。核心不是“写成 bypassed”，而是同时交代码证据、公网线索、脚本和实测对比。

## 正文

`[K]` = kernel/wrapper has the right to dispatch, gate, and terminal state.
`[本]` = bypass_tester reads three input streams, inventories controls, and outputs dossier files.

### 1. 输入

按顺序读：

1. `validated_vulnerability_registry`
2. `surface_mapper`
3. `cred_config_hunter`
4. `auth_auditor`
5. lab environment refs
6. allow-listed public sources

Input semantics:

- `validated_vulnerability_registry`: direct bypass targets and known code locations
- `surface_mapper`: surrounding filter chain, entry paths, and residual controls
- `cred_config_hunter`: pre-auth or authorization material that may weaken a control
- `auth_auditor`: `hardening_controls.csv`, `bypass_plan_index.csv`, `public_sources.csv` and `bypass_plans/<plan_id>/{plan.json,bypass_plan.md,public_evidence.md,verify.py,requests/*}`; target-specific plans, three-way cases and expected server-side signals
- public sources: prior bypass patterns
- lab env: target and instance for tests

### 2. 输出目录

```text
out-{session_id}/
├── hardening_bypasses.csv
├── hardening_bypass_report.md
└── bypass_dossier/<control_id>/
    ├── control.md
    ├── bypass.md
    ├── public_research.md
    ├── code_analysis.md
    ├── verification.json
    └── scripts/
        ├── 00_recon.py
        ├── 01_baseline.py
        ├── 02_bypass.py
        └── 03_verify.py
```

`hardening_bypasses.csv` fixed columns:

```csv
control_id,control_class,source_ref,evidence_point,bypass_class,
public_refs,code_refs,script_ref,baseline_ref,bypass_ref,
verification_state,residual_controls,notes
```

### 3. 三态

- `bypassed`
- `not_bypassed`
- `control_absent`

A test that cannot yet be run is `open`, not a third success state.

### 4. Report sections

`hardening_bypass_report.md` fixed 7 sections:

1. input coverage
2. control denominator
3. public research index
4. code-level findings
5. bypass matrix
6. verification results and scripts
7. gaps and handoffs

### 5. Script workflow

1. `00_recon.py`: inventory enforcement points
2. `01_baseline.py`: run a normal blocked case
3. `02_bypass.py`: run the candidate bypass
4. `03_verify.py`: compare baseline and bypass
