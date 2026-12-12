# `plumb.modules.knowledge` — expert knowledge base module

Two states, one module. The **product state** is this directory (`content/`, shipped with the
code repo, ⛔ written back at runtime). The **runtime state** is `$PLUMB_WORKSPACE/kb/`
(materialized by `init()`, evolved only by `freeze()`, mounted read-only by `mount()`), plus
`$PLUMB_WORKSPACE/products/<product_id>/` for research state (⛔ knowledge).

Single source for the layout: `architecture/modules/knowledge_base_design.md` §2.2/§2.3.
Single source for fields: `architecture/modules/knowledge_metadata_schema.md`.

## Public surface — one function

```python
from plumb.modules.knowledge import mount, KnowledgeError

report = mount(product_id='example-product')        # workspace from $PLUMB_WORKSPACE
report = mount(workspace_path, product_id='...')  # …or an explicit path (never both required)
```

Contract (operator ruling, 2026-10-18 — it **supersedes** the five-callable surface of
`knowledge_base_design.md` §2.2, which now needs a matching amendment):

1. **The only input is the product id.** No expert list, no work-order id, no stage.
2. The runtime knowledge layer is materialized on demand: if `$PLUMB_WORKSPACE/kb` is absent it
   is created from the shipped `content/` (git repository, first commit, skeleton directories,
   embedded base links rebuilt explicitly because a packaged symlink is not trustworthy), with a
   **local** git identity so a machine-generated repo never inherits a developer's global one.
3. **Every roster expert (67) gets a directory** under `products/<product_id>/experts/`, each
   mounting by symlink its vertical knowledge base **and** the shared base:

```text
products/<product_id>/
├── pitfalls.md                      # ★ product-scoped, WRITABLE: 本产品的踩坑记录
├── constraints.md                   # ★ product-scoped, WRITABLE: 本产品的约束（授权/边界/⛔清单）
│                                    #（最终产物落每档 experts/<expert_id>/out-{session_id}/；过程文件只准写同档 work-{session_id}/）
└── experts/
    ├── INDEX.json                   # product-level record: kb head + per-expert hashes
    └── <expert_id>/
        ├── docs      -> ../../../../kb/experts/<expert_id>   # vertical expert KB (read-only)
        ├── common    -> ../../../../kb/common                # shared base (read-only)
        ├── AGENTS.md -> docs/AGENTS.md                       # role dossier, in-tree link (⛔ rendered)
        ├── product_pitfalls.md    -> ../../pitfalls.md        # WRITABLE (this product only)
        ├── product_constraints.md -> ../../constraints.md     # WRITABLE (this product only)
        ├── work-{session_id}/  out-{session_id}/                # session runtime creates
        └── MANIFEST.json                                      # fields: metadata schema §5.1
```

**产品级踩坑记录与约束文档（operator ruling 2026-10-19）**：`pitfalls.md` / `constraints.md` 在**首次**挂载时按模板建，之后 ⛔ 覆盖（重挂保留会话写进去的内容）；每产品一份、互不干扰（A 产品的踩坑 B 产品看不到）；通过每档的 `product_pitfalls.md` / `product_constraints.md` 软链暴露给会话。它们与 `docs/pitfalls/`（出厂的**通用**误判负样本，只读）不是一回事：**那本读、这两本写**。⛔ 回写 `kb/` 或出厂 `content/`——上升为出厂知识是 publish 期的事，须过 `publish_check` 与代码评审；⛔ 往里写**我方**凭据（lab 访问口令、我们的账号 token、Keychain 值、会话 hash）。目标自身的秘密（默认口令、硬编码凭据、私钥、序列号）属**研究结论**，按原值写进最终产物——该纪律已于 2026-10-19 由运营者撤销，新政策唯一活形式＝`common/discipline/evidence_externalization.md` §5。

**专家最终产物与可写路径白名单（operator ruling 2026-10-19）**：一个产品结项时必须交出**两件产物**，缺一即结项不通过——① 完整技术分析文档 `analysis_report.md`（Markdown，章节骨架 10 节，含结论摘要／目标与环境／架构与信任域／攻击面清单／漏洞与链逐条／PoC 与复现／覆盖面与缺口／误判与反例／修复建议／未决项与移交），② PoC 利用脚本 `poc/poc.py`（**必须用 Python 实现**，单文件、仅标准库、Python ≥3.9），**入参只允许 `target-ip` 与可选 shell 指令（缺省 `id`）**；多条链时 `poc/<链短名>/poc.py`（子目录可变、脚本名恒为 `poc.py`），禁止第三类必填参数（token／配置文件／环境变量／`--flag`）。落点是**每档自己的** `$PLUMB_WORKSPACE/products/<product_id>/experts/<expert_id>/out-{session_id}/`（过程文件只准写同档 `work-{session_id}/`；越界＝基座 `红线·越界写`）。两个目录由会话层启动时建好，本模块只装配知识，不生成产物内容。规范、目录形态与 demo 的唯一源＝基座 `common/contract/product_final_output.md`（`doc_class: rule`、`must_read: true`，全专家必读）。本模块**只建目录**，不生成、不校验产物内容（校验属结项门禁，归 kernel 与 `report_compliance`）。

4. **Mounted read-only.** Nothing is copied and nothing is rendered (D1). Read-only comes from
   `kb/` carrying no write bits (`chmod a-w`); per D5 that only protects against accidents — the
   real boundary is the session sandbox.
5. **Idempotent.** Re-mounting the same product yields identical hashes; a dirty `kb/` tree is
   refused (the hash would not correspond to any commit); on failure everything this call created
   for the product is rolled back.
6. ⛔ This module writes `taskpack.json` — the kernel does, consuming `must_read` and
   `manifest_hash` (returned per expert in `INDEX.json` / each `MANIFEST.json`).

## Per-expert directory map（每个专家目录下每个目录/文件的功用）

一个专家的知识分住两处，⛔ 混为一谈：**只读垂类**在 `$PLUMB_WORKSPACE/kb/experts/<expert_id>/`
（全产品共享、由 `kb/.git` 钉版本），**工作面**在 `products/<product_id>/experts/<expert_id>/`
（本产品私有、会话可写、外加本产品的踩坑与约束）。`mount()` 只建工作面与产品级两文档；产品层其余子域
（`evidence/`、`deliveries/`、`sessions/`、`artifacts/`、`lab-instances/`）归 kernel 与其他模块，⛔ 本模块建。

### 知识层：`kb/experts/<expert_id>/`（只读垂类库，会话经 `docs` 软链读它）

| 条目 | 类型 | 功用 | 约束 |
|---|---|---|---|
| `AGENTS.md` | 文件 | **角色档**＝给 codex 的目录级预设背景与条件。段落固定序：`## 你是谁` → **`## 目的`（一句话核心目的，operator ruling 2026-10-19）** → `## 本次会话的条件（不可越）` → `## 输入 / 输出` → `## 准出门禁` → `## 书架导读` → `## 失败与跳过怎么写`。frontmatter 里 `exit_gate.items[].source_doc`＝该机读门禁的**承载侧**知识文档 | ⛔ 渲染物、⛔ 面向人的说明书、⛔ semver；字节 sha256＝`profile_hash`（跨会话钉扎）；warn 6144 B／hard 8192 B |
| `overview.md` | 文件 | **本库地图**：书架导读与选读序（⛔ 入 doc_id 空间，⛔ 被 gate cite） | 结构件；≤3072 B |
| `methodology/investigation_protocol.md` | 文件（固定名，D26） | **调查规程**：这一档每轮怎么走、走到哪算完——执行方与输入、清点/分母口径、status selector（`blocked`/`partial`/`achieved` 各必须写什么）、停止条件、`open_items` 三枚 token、`Delivery.status` 五值与 `stop_reason` 六值的**活形式** | `doc_class: methodology`；`constraints` 强制 5 键子集；头 ≤3072 B、正文 ≤6144 B |
| `techniques/applicability_matrix.md` | 文件（固定名） | **技法族与判别表**：每招的适用信号／前置／`falsify_by`（证不适用）／`failure_modes`（失败长相），以及移交给谁 | `doc_class: technique`；4 键子集；同上体积闸 |
| `pitfalls/known_misjudgments.md` | 文件（固定名） | **误判负样本**：族编号（`MJ1`／`HZ1`–`HZ11`／`PJ1`–`PJ9`…，档专属码空间须在台账登记）＋症状／对照（反判例＋正判据）／处置；交付前自检（`gz`）的活形式常在这 | `doc_class: pitfall`；3 键子集；同上体积闸 |
| `facts/` | 目录 | **客观情报**：不带判断的事实卡（版本、指纹、坐标）。出厂为空是设计如此 | ⛔ 装判据（判据只住三篇正文） |
| `annex/` | 目录 | **判例原件与逐字摘录**：三篇正文引用的母本/上游原文，按 `<owning>__<doc>.md` 命名（如 `known_misjudgments__case_law.md`） | `annex_default: "deny"` ⇒ **默认不装配**，只有 `kb_policy` 显式放行才读；单文件 ≤256 KiB；⛔ 被当判据活形式 |
| `common` | 软链 → `../../common` | **内嵌基座**：让 `docs/common/…` 与 `../common/…` 两种写法都落到基座 | 出厂树里就已入 git（mode 120000）；物化时 `init()` 仍**显式补建**（实测 wheel 会丢链），publish 期核 realpath ∈ `kb/common` |

### 知识层：`kb/` 根

| 条目 | 功用 |
|---|---|
| `common/contract/` | **契约类基座**：`delivery_schema_usage.md`（交付字段怎么用）、`gate_semantics.md`（门禁语义＋裁决权优先级链的活形式）、`kb_consumed_declaration.md`、`technical_boundary_semantics.md`、`evidence_status_vocabulary.md`（交付词表纪律）、**`product_final_output.md`（产品最终产物＝技术分析文档＋PoC；可写路径白名单 `work-{session_id}/`／`out-{session_id}/`）**。`doc_class: rule` 的基座文档**每档必读**（`must_read` 的大头在这） |
| `common/discipline/` | **纪律类基座**：`reading_protocol.md`（读序协议）、`citation_format.md`（引用格式）、`delivery_discipline.md`、`evidence_externalization.md`（证据外置）、`lab_repro_banner.md`（**`confirmed` 的唯一门槛**＝活形式所在）、`research_scope_redlines.md`（研究范围红线，短名 `红线·××`，条目可增补）、`premise_legality.md`（前提须出厂默认成立）（`discipline/` 7 篇＋`contract/` 6 篇＝**13 篇 rule**） |
| `common/overview.md` | 基座地图＋**核心目标**（网络层未授权 RCE，不可达则授权后 RCE）。基座**不设 `annex/`**（2026-10-19 裁掉空目录，`defaults.toml skeleton.common_dirs` 同步） |
| `experts/<67 档>/` | 名册唯一源＝`expert_module_catalog.md §3`；`expert_id` 正则 `^[a-z][a-z0-9_]{1,62}$`、全库唯一 |
| `experts/roster.json` | 展示用名册摘要：`expert_id` → `name`/`purpose`，由测试强制与各 `AGENTS.md` 同步；策略权威仍只在 `AGENTS.md` |
| `benchmark/` | **P0 建为空、门禁止任何 `.md`**（P2 前只占位；`init()` 按 `defaults.toml` 的 `skeleton.extra_dirs` 建） |
| `overview.md` | 全库地图 |
| `.git` | **唯一版本管控**：内容寻址（⛔ semver）；`kb_head_commit` 是出处留痕 |

**⚠ `kb/` 是派生态，物化之后不会跟踪出厂 `content/` 的改动**（工作区未提交的编辑也算改动）。改完 `content/` 要看运行态效果，
必须重物化：`chmod -R u+w $PLUMB_WORKSPACE/kb && rm -rf $PLUMB_WORKSPACE/kb` 再 `mount(product_id=…)`（产品级两份可写
文档不在 `kb/` 里，不会被删）；正式演化走 `freeze()`。否则会看到"出厂树与 `kb/` 内容不一样"——那不是链接坏了，是派生态过期。

一次物化、全产品共用：`kb/` 在**首次** `mount()` 时由 `init()` 从出厂 `content/` 物化（含首 commit、
骨架空目录、显式补建内嵌基座链、local git 身份），之后所有产品都挂同一份；`chmod a-w` 去写位
（D5：只防误操作，真边界是会话沙箱）；演化只走 `freeze()`（原子换树＋commit＋两个 trailer）。

### 产品层：`products/<product_id>/experts/<expert_id>/`（本模块建的工作面）

| 条目 | 类型 | 功用 |
|---|---|---|
| `docs` | 软链 → `../../../../kb/experts/<expert_id>` | **这一档的垂类知识库**（只读层；会话在里面写会被拒——`kb/` 无写位） |
| `common` | 软链 → `../../../../kb/common` | **共享基座**；与 `docs/common`（内嵌链）同一真身：两条链、一个 realpath |
| `AGENTS.md` | 软链 → `docs/AGENTS.md` | 角色档的**树内链**：codex 从工作目录直接读到它，⛔ 复制、⛔ 渲染 |
| `product_pitfalls.md` | 软链 → `../../pitfalls.md` | **本产品踩坑记录**（可写）。⛔ 与 `docs/pitfalls/`（出厂通用误判负样本，只读）混用 |
| `product_constraints.md` | 软链 → `../../constraints.md` | **本产品约束**（可写）：授权范围、目标边界、⛔ 触碰清单、环境/网络/工具约束 |
| `work-{session_id}/` | 目录 | **会话可写工作面**：草稿、中间产物、脚本（⛔ 交付） |
| `out-{session_id}/` | 目录 | **交付暂存**：要交的件在这里成形，再由上层收进 `deliveries/` |
| `MANIFEST.json` | 文件 | **装配清单**（字段唯一源＝metadata schema §5.1）：`kb_head_commit` 钉扎、`docs`（doc_id→sha256，含 annex、⛔ 含 overview/AGENTS）、`common_entry_count`（>0 才说明内嵌基座链没断，实测过的静默失败点）、`must_read`、`size_gate`、`docs_link`/`common_link` 取证四件、`profile_hash`、**`product_notes`**（两份可写文档的路径）。⚠ **⛔ 含 `manifest_hash` 自身**（自引用哈希算不出），它只从 `mount()` 返回值交给 kernel |
| ⛔ `taskpack.json` | — | **本模块不写**：kernel 消费上面的 `must_read`＋`manifest_hash`＋`product_notes` 后自己落 |

`products/<product_id>/experts/INDEX.json` 是**产品级**记账（⛔ 属任何单档）：`kb_head_commit`＋`product_notes`
＋67 档的 `manifest_hash`/`profile_hash`，供 kernel 落 sqlite 与 `taskpack.json`。它与 67 个专家目录同级，
所以 `ls | wc -l` 会得 **68**——数专家请用 `find … -mindepth 1 -maxdepth 1 -type d | wc -l`（67）。

### 入参（只有 `product_id` 是必填）

| 参数 | 类型 | 必填 | 默认 | 意义与失败语义 |
|---|---|---|---|---|
| `product_id` | `str` | ✅ | — | 产品／研究项目标识。原样用作目录名 `$PLUMB_WORKSPACE/products/<product_id>/`。字符集 `[A-Za-z0-9][A-Za-z0-9_-]{0,100}`（与 `plumb.adapters.evidence` 同闸）：路径穿越、空串、超长、以 `.`／`-` 开头一律**在创建任何东西之前**拒绝。⛔ 给默认值——猜产品会把知识挂进别的产品状态层。 |
| `workspace` | `str \| Path` | ⬜（第一个位置参数） | 取 env `PLUMB_WORKSPACE` | 运行态根目录（其下应有 `kb/` 与 `products/`）。两者都没有 ⇒ `KnowledgePathError`，**不创建任何东西**。相对路径可用，内部先 realpath 归一。 |
| `env` | `Mapping` | ⬜ kw-only | `os.environ` | 只用于查 `PLUMB_WORKSPACE` 的环境映射。给测试与"⛔ 读进程环境"的调用方留的注入位。 |
| `identity` | `(name, email)` | ⬜ kw-only | `('Plumb KB', 'kb@localhost')` | 本次调用**需要物化** `kb/` 时，写进该仓 **local** 配置的 git 身份。存在的理由：机器生成的仓 ⛔ 继承开发者的全局（可能是企业）身份。`kb/` 已存在时忽略。 |

### 出参（`dict`；字段全列，因为调用方要原样转交 kernel）

| 字段 | 类型 | 意义 |
|---|---|---|
| `status` | `str` | 成功恒为 `'mounted'`（失败一律抛异常，⛔ 返回错误码） |
| `product_id` | `str` | 校验通过后的原值 |
| `workspace` | `str` | 运行态根的 realpath |
| `kb` | `str` | 全局知识层 `<workspace>/kb` 的 realpath |
| `kb_head_commit` | `str` | 本次挂载所钉扎的 40 位 git head。**是出处留痕，⛔ 当版本号**（知识树内容寻址、无 semver） |
| `expert_count` | `int` | 挂载的专家档数（出厂名册＝67） |
| `experts[]` | `list[dict]` | 每档一条，字段见下 |
| `experts[].expert_id` | `str` | 名册标识（＝目录名） |
| `experts[].path` | `str` | 挂载目录 `…/products/<pid>/experts/<expert_id>` |
| `experts[].manifest_hash` | `str` | 对 `doc_id → sha256` 按 doc_id **字典序**、逐项拼 `"{doc_id} {sha256}"`、`\n` 连接（补末尾换行）后取 sha256 的十六进制小写。**跨会话钉扎契约**：kernel 把它落进 `taskpack.json` 与 sqlite |
| `experts[].profile_hash` | `str` | 该档 `AGENTS.md` **字节的 sha256**＝角色档钉扎（⛔ 版本号） |
| `experts[].must_read_count` | `int` | MANIFEST `must_read` 条数 |
| `experts[].doc_count` | `int` | 可见文档数（自家树 ∪ 基座，含 annex；⛔ 含 overview/AGENTS） |
| `index_ref` | `str` | `products/<pid>/experts/INDEX.json` 路径＝产品级记账（kb head＋上述每档哈希） |

### 每档 `MANIFEST.json`（字段集唯一源＝`knowledge_metadata_schema.md` §5.1）

`mounted_at` 挂载时刻 ISO · `workspace` realpath · `product_id`／`expert_id` 坐标 · **`wo_id`＝`null`**（产品级挂载没有工作单，字段为兼容 schema 保留） · `kb_head_commit` · `kb_tree_clean`（脏树直接拒挂，不会写到这里） · `docs`（doc_id→sha256，**含 annex、⛔ 含 `overview.md`／`AGENTS.md`**，二者不入 doc_id 空间） · `common_entry_count`（**必须 >0**：为 0 说明内嵌基座链断了，这是实测过的静默失败） · `must_read`（`[{doc_id,title,why}]`＝基座 `rule` 类全量＋本档 `must_read: true`＋`kb_policy.must_read_extra`；kernel 据此落 `taskpack.json`） · `size_gate`／`size_gate_fail`（所用闸值与超限回执；发布期已拒过，这里只是回执） · `docs_link`／`common_link`（取证：`readlink`／`realpath`／`st_dev`／`st_ino`，供事后核查被 `rm` 重指） · `profile_hash`。⚠ **`manifest_hash` ⛔ 存在该文件里**（自引用哈希不可计算）——它由返回值交给 kernel。

### 异常（一律 `KnowledgeError` 子类，失败即回滚本次为该产品建的一切）

| 异常 | 触发 |
|---|---|
| `KnowledgePathError` | 标识符非法／路径逃出根／`workspace` 与 `PLUMB_WORKSPACE` 都取不到 |
| `KnowledgeMountError` | `kb/` 树脏（hash 对不上任何 commit）／该档缺 `AGENTS.md`／角色档 `expert_id` 与目录名不符／内嵌基座链断或指向 `kb/common` 之外／`kb_policy.annex_default` 非 `deny\|allow`／`kb_policy` 引用的 doc_id·expert_id 不存在 |
| `KnowledgeFreezeError` | 物化或 commit 失败（含 `kb/` 已存在但无 `.git`，⛔ 覆盖） |

**Internal (⛔ deep-import from outside this module):** `init` / `publish_check` / `freeze` /
`resolve` remain in `scripts/` for the CLI and the optimizer publication path. The
work-order-level assembly of design §2.3 is kept as `_mount_work_order` and stays unexported
until that interface is decided. `wo_id` is `null` in a product-level MANIFEST (the field is
retained for schema §5.1 compatibility; registered as spec drift).


## Cleanup / teardown contract (operator ruling, 2026-10-18)

Removing a mounted product is **scoped to that one product directory**:
`$PLUMB_WORKSPACE/products/<product_id>/`. Nothing else may be touched:

* ⛔ delete `$PLUMB_WORKSPACE/kb/` — the knowledge layer is shared by every product and is the
  only versioned runtime copy of the tree. It deliberately **survives** teardown so the next
  `mount(product_id=…)` reuses it (no re-materialization, identical hashes). That is the designed
  lifecycle: materialize once per workspace, mount per product.
* ⛔ delete another product's `pitfalls.md` / `constraints.md`, and ⛔ fold them into an unrelated
  cleanup: they are the only writable record of what that product learned. Rollback of a *failed*
  mount does remove the notes it just created for that product (and never touches another product's).
* ⚠ Each expert's `out-{session_id}/` is **inside** the product directory, so scoped teardown removes the final
  artifacts too. That is intended (per-product scope), but archiving before teardown is the
  caller's job — kernel/ops must copy the `out-{session_id}/` trees out if the reports need to survive.
* ⛔ delete the shipped `content/` — the factory seed lives inside the code repository.
* ⛔ `chmod -R` over `kb/` — it is write-protected on purpose.
* ⛔ follow symlinks while deleting. `shutil.rmtree` does not follow them (verified on this
  machine: a link whose target lived outside the workspace left the target intact) and `os.walk`
  does not either by default — **and still run the containment guard**: before removing anything,
  assert every symlink under the deletion scope realpaths *inside* the workspace. A link pointing
  outward means the mount logic broke, and deleting would then be a way to destroy files outside
  the workspace.
* Empty parents (`products/`) may be removed only with `rmdir` (fails on non-empty), never
  recursively.

## Dependencies

**Standard library only.** `PyYAML` is development item **F13 (unauthorized)** and `pydantic`
is not importable in P0, so `scripts/manifest.py` carries a minimal frontmatter reader for
exactly the subset the metadata schema allows (flat scalars, nested maps by indentation, block
and flow sequences, flow mappings, quoted strings) and **fails closed** on anchors, aliases,
merge keys and block scalars, naming F13 instead of guessing. `defaults.toml` is read with
`tomllib` (Python ≥ 3.11).

## Gates

Hard gates (a failure refuses publication): broken links · knowledge-doc size gates
(head/body/annex) · role-dossier size gate (`AGENTS.md` warn 6 KiB / hard 8 KiB) · `constraints`
subset per `doc_class` · `doc_class` ↔ directory agreement · `enforcement` mandatory for
`rule` documents · embedded base link realpath ∈ `kb/common` · `kb_policy` legality ·
`regression_replay` presence.

Recorded, never blocking: overview-tree depth/fanout · gate delta (absent ⇒ the commit trailer
records `Plumb-Gate: none`) · definition reachability (value domains enumerated only in
`annex/`). Two documented interpretations, both pending confirmation upstream:

1. **Broken-link resolution ignores code.** Fenced blocks and inline code spans are stripped
   first, otherwise Scala/Java generics such as `` `…deserialize[T](bytes)` `` produce phantom
   `](bytes)` targets (3 false failures measured on the real tree).
2. **The overview tree is one shelf.** `kb/common` and each `kb/experts/<expert_id>` are gated
   for depth ≤3 / fanout ≤20 — ⛔ the `experts/` container, whose 67 children are the roster.
   Links may also target `overview.md`/`AGENTS.md`: they are outside the doc_id space but are
   legitimate (primary) targets, so link resolution uses the whole tree, not the doc_id space.

The design row enumerates **twelve** checks while calling them "十一条"; the count mismatch is
registered as an upstream TODO and implemented on the stricter side.

## Bundle descriptor

`publish_check`/`freeze` read `bundle.json` at the bundle root: `bundle_id`,
`docs: [{path, doc_id?}]`, `gate_delta`, `regression_replay` (**mandatory in P0**: a human
declaration), `rationale`. The design names `publish_check(bundle)` but does not specify the
bundle layout ⇒ this descriptor is an implementation convention, registered as an upstream TODO.
Without `bundle.json`, every `.md` under the bundle directory is taken as a proposed document.

## Configuration

`defaults.toml` holds the size gates, budget keys, tree thresholds, `annex_default` and the
`skeleton.*` declarations (`class_dirs`, `expert_dirs_source`, `per_expert_required_files`,
`extra_dirs`, `common_dirs`). `budget.consistency_assert` is checked mechanically at publish
time: `(head_hard + body_hard) × greedy_burst_docs ÷ bytes_per_token ≤ context_tokens ×
kb_share_of_context`. `kb_share_of_context` is **0.125** (2026-10-18 operator ruling: at 0.12
the left side is 14745.6 and the right 14400, +2.40% ⇒ every publish would have been refused).

`tier_to_model` is the **only** place a model name may live (⛔ never in a role dossier). Its
three values ship empty on purpose: filling them is an operator decision, and consumers must
fail closed on an empty value rather than invent a model name.

⚠ Known tension: `size.head_warn_bytes` (2048) and `body_warn_bytes` (4096) predate the
content that now sits at the hard gates by design (head ≤3072 − 100, body ≤6144 − 100), so a
full-tree check reports ~354 warn-level hits (178 body, 176 head). Warns never block; raising
the two warn keys or slimming 178 documents is an operator decision (upstream TODO).

## Testing

```sh
cd Plumb/backend && PYTHONPATH=src python3 -m unittest tests.test_knowledge -v
```

`pytest` is not installed in P0, so the suite is written with `unittest` (pytest collects it
unchanged). A deeper lifecycle self-check against the real tree — init → resolve →
mount → dirty-tree refusal → publish_check → freeze → gate refusal — lives in the workspace at
`tmp/kb_e2e.py` (development-time tool, ⛔ part of the repo).

## Git hygiene

`init()`/`freeze()` configure a **local** identity on the generated `kb/` repository
(`Plumb KB <kb@localhost>` by default, override with the `identity=` keyword) so a
machine-generated repository never inherits a developer's global identity. ⛔ `chown` (D5) —
`chmod a-w` protects against accidents only; the real boundary is the session sandbox.
