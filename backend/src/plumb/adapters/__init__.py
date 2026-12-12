"""Adapters — the tool axis (docs/04 §8 必答).

This package holds *tool* bindings, kept deliberately separate from the 59 methodology experts
(``plumb.modules.knowledge``) and from the control plane (kernel). The old code fused "which tool"
with "which methodology" into five worker identities (docs/04 §8); here the two axes are orthogonal:

- **methodology axis** = the 59 experts (what approach to take) — lives in the knowledge plane;
- **tool axis** = parser / decompiler bindings (what program does the parsing) — lives here.

``tools.ToolShelf`` is the registry an artifact dispatch consults to get the binding for an
``artifact_type``. The Python-source binding is in-process stdlib and always available; the JAR/ELF
decompiler bindings are external (FernFlower / LLVM / IDA) and absent here, so they report BLOCKED.
"""
