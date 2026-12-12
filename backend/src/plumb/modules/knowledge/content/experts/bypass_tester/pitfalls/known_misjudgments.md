---
title: "Hardening Bypass Pitfalls"
doc_class: "pitfall"
owner: "bypass_tester"
must_read: true
source: {kind: "manual", ref: "operator 2026-10-23", at: "2026-10-23"}
constraints:
  applies_to:
    - {kind: "expert_id", match: "eq:bypass_tester"}
  misjudge_signals:
    - "only one side of the test is observed"
    - "public technique is copied without code matching"
    - "hardcoded secret is ignored"
    - "control absent is reported as bypassed"
    - "script output is not reproducible"
    - "target is outside lab"
  contrast_ref:
    - "experts/bypass_tester/methodology/investigation_protocol"
    - "experts/bypass_tester/techniques/applicability_matrix"
---

## 概述

The most common failure is a plausible public bypass that does not match the target code.

## 正文

`[K]` = kernel/wrapper has the right to dispatch, gate, and terminal state.
`[本]` = bypass_tester reads three input streams, inventories controls, and outputs dossier files.

| failure | signal | fix |
|---|---|---|
| one-sided test | only bypass run exists | add baseline proving the defense blocks normal input |
| template-first guessing | generic payloads thrown without reading guard code | read exact enforcement code and reason from language/framework/parser semantics |
| no code match | bypass idea has no source-line anchor | trace exact guard code or mark row open |
| script drift | output paths and exit codes vary | fix script contract |
| misread control absent | no enforcement point | use control_absent (never bypassed) |
| out of scope | target or network outside authorized local lab | stop |
| hardcoded secret ignored | available secret changes control | run variant and note relation |
| insufficient residual controls | only one guard is tested | enumerate all controls in chain |
