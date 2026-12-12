"""Expert session assembly: two symlinks plus MANIFEST (⛔ rendering).

D1 end state — mount assembles and never renders. The role dossier enters the session
directory as an in-tree symlink (``AGENTS.md -> docs/AGENTS.md``) and its sha256 is the pin
(``profile_hash``); the deleted ``agents_render.py`` and the retired ``agents_md_hash`` must
not come back.

Layout written under ``$PLUMB_WORKSPACE`` (knowledge_base_design.md §2.3)::

    products/<product_id>/experts/<expert_id>/
    ├── docs -> ../../../../kb/experts/<expert_id>/       # the single cross-domain link
    ├── common -> ../../../../kb/common/                   # the shared base
    ├── AGENTS.md -> docs/AGENTS.md                      # in-tree link, ⛔ rendered copy
    └── MANIFEST.json                                    # field set: metadata schema §5.1

Session-level writable directories ``work-{session_id}/`` and ``out-{session_id}/`` are created by the session runtime, not by ``mount()``.

``taskpack.json`` is written by the kernel, ⛔ by this module; mount only supplies the
``must_read`` list and the ``manifest_hash`` the kernel puts into the pack.
On any failure the whole work-order directory is rolled back and the caller sees an error.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from . import _paths, manifest


PRODUCT_NOTES = ('pitfalls.md', 'constraints.md')

# 运营者裁决 2026-10-19：每个产品自己的**踩坑记录**与**约束文档**，产品级、互不干扰、可写。
# 与 `docs/pitfalls/`（出厂的通用误判负样本，只读）不是一回事：那本读、这两本写。
_PITFALLS_TEMPLATE = """# 产品级踩坑记录 — {pid}

> **作用域：本产品专属**（与只读知识层 `kb/` 分离，跨产品互不干扰）。写：本产品各专家会话；读：本产品后续所有会话。
> ⛔ 把这里的条目直接回写 `kb/` 或出厂 `content/`——上升为出厂知识是 publish 期的事，要过 `publish_check` 与代码评审。
> ⛔ 写**我方**凭据：lab 访问口令、我们自己的账号 token、Keychain 值、会话 hash。目标自身的秘密
> （默认口令、硬编码凭据、私钥、序列号）属**研究结论**，按原值写进最终产物——脱敏预览纪律已于
> 2026-10-19 撤销，新政策唯一活形式见基座 `common/discipline/evidence_externalization.md` §5。

## 条目体例（一条一节，只增不改序）

### <YYYY-MM-DD> <一句话现象>

- 触发条件：
- 现象与证据（`file:line`／命令／退出码／哈希）：
- 根因：
- 对策与归属（谁负责；是否要上升为出厂知识）：
"""

_CONSTRAINTS_TEMPLATE = """# 产品级约束 — {pid}

> **作用域：本产品专属**。出厂知识库只写通用判据；本产品的授权范围、目标边界、⛔ 触碰清单、
> 环境/网络/工具约束写在这里，⛔ 塞进 `kb/`（跨产品共性才走 publish）。

## 1. 授权与范围（谁授权、覆盖哪些资产、到期条件）

## 2. 目标与不可触碰面（⛔ 清单）

## 3. 环境 / 网络 / 工具约束

## 4. 最终产物约束（技术分析文档 + PoC；规范见基座 `common/contract/product_final_output.md`）

- 两件产物缺一不可，名称固定：`out-{{session_id}}/analysis_report.md` ＋ `out-{{session_id}}/poc/poc.py`（必须 Python、单文件、仅标准库）；过程文件只准写 `work-{{session_id}}/`
- PoC 入参只允许两类：`target-ip` 与可选的 shell 指令（缺省 `id`）；禁止第三类必填入参（token/配置文件/环境变量/`--flag`）
- 我方凭据（lab 口令、账号 token、Keychain 值、会话 hash）⛔ 入各档 `out-{{session_id}}/` 与本文件
"""


class KnowledgeMountError(_paths.KnowledgeError):
    """Mount refused: dirty kb tree, missing init, broken embedded link, or invalid policy."""


@dataclass(frozen=True)
class ExpertEnv:
    """Return value of ``mount()`` (metadata schema / design §2.2 function table)."""

    cwd: Path
    docs_path: Path
    agents_md_path: Path
    expert_root: Path
    common_realpath: Path
    manifest_ref: Path
    manifest_hash: str
    profile_hash: str


def _git(kb_root: Path, *args: str) -> str:
    result = subprocess.run(['git', '-C', str(kb_root), *args], capture_output=True, text=True)
    if result.returncode != 0:
        raise KnowledgeMountError(f'git {" ".join(args)} failed: {result.stderr.strip()[:200]}')
    return result.stdout.strip()


def _symlink(target: str, link: Path) -> None:
    if link.is_symlink():
        if os.readlink(link) == target:
            return                      # idempotent re-mount of the same link
        raise KnowledgeMountError(f'link already exists with another target: {link}')
    if link.exists():
        raise KnowledgeMountError(f'refusing to replace a real file with a link: {link}')
    os.symlink(target, link)


def _frontmatter_or_none(path: Path) -> dict | None:
    try:
        return manifest.read_frontmatter(path.read_text(encoding='utf-8'))
    except manifest.FrontmatterError:
        return None                     # annex files carry no frontmatter by design


def _must_read(kb_root: Path, docs: dict[str, str], policy: dict) -> list[dict]:
    """common rule 类全量 + 自家 must_read: true + kb_policy.must_read_extra（schema §5.1）。"""
    entries: dict[str, dict] = {}

    def add(doc: str, title: str | None, why: str) -> None:
        entries.setdefault(doc, {'doc_id': doc, 'title': title or Path(doc).name, 'why': why})

    for doc in sorted(docs):
        fields = _frontmatter_or_none(kb_root / f'{doc}.md')
        if fields is None:
            continue
        if fields.get('doc_class') == 'rule':
            add(doc, fields.get('title'), 'common rule base (rule class is must_read by default)')
        elif fields.get('must_read') is True:
            add(doc, fields.get('title'), 'must_read: true')
    for doc in sorted(policy.get('must_read_extra') or []):
        if doc not in docs:
            raise KnowledgeMountError(f'kb_policy.must_read_extra cites an unknown doc_id: {doc}')
        fields = _frontmatter_or_none(kb_root / f'{doc}.md')
        add(doc, (fields or {}).get('title'), 'kb_policy.must_read_extra')
    for doc in sorted(policy.get('reading_order_hint') or []):
        if doc not in docs:
            raise KnowledgeMountError(f'kb_policy.reading_order_hint cites an unknown doc_id: {doc}')
    return [entries[doc] for doc in sorted(entries)]


def _size_gate(kb_root: Path, docs: dict[str, str], agents_md: Path, defaults: dict) -> tuple[dict, list]:
    size, failures = defaults['size'], []
    for doc in sorted(docs):
        path = kb_root / f'{doc}.md'
        if '/annex/' in doc:
            limit = size['annex_hard_bytes']
            actual = path.stat().st_size
            if actual > limit:
                failures.append({'doc_id': doc, 'gate': 'annex_hard_bytes', 'bytes': actual, 'limit': limit})
            continue
        measured = manifest.measure(path)
        for key, field in (('head_hard_bytes', 'head_bytes'), ('body_hard_bytes', 'body_bytes')):
            if measured[field] > size[key]:
                failures.append({'doc_id': doc, 'gate': key, 'bytes': measured[field], 'limit': size[key]})
    actual = agents_md.stat().st_size
    if actual > size['agents_hard_bytes']:
        failures.append({'doc_id': 'AGENTS.md', 'gate': 'agents_hard_bytes', 'bytes': actual,
                         'limit': size['agents_hard_bytes']})
    gate = {'head_hard_bytes': size['head_hard_bytes'], 'body_hard_bytes': size['body_hard_bytes'],
            'annex_hard_bytes': size['annex_hard_bytes'], 'agents_hard_bytes': size['agents_hard_bytes'],
            'measured_docs': len(docs), 'violations': len(failures)}
    return gate, failures


def mount(workspace: str | os.PathLike | None = None, *, product_id: str,
          env: os._Environ | None = None,
          identity: tuple[str, str] | None = None) -> dict:
    """The single public entry point: mount every expert for one product, read-only.

    Contract (operator ruling, 2026-10-18): the input is a **product id only**. The call
    materializes the runtime knowledge layer if it is missing (idempotent ``init``), then
    creates ``products/<product_id>/experts/<expert_id>/`` for **all** roster experts and
    mounts, by symlink, that expert's vertical knowledge base plus the shared base. Nothing is
    copied and nothing is rendered: the mount is read-only because ``kb/`` carries no write
    bits (``chmod a-w``), which protects against accidents — the real boundary is still the
    session sandbox (design D5).

    Per expert directory::

        experts/<expert_id>/
        ├── docs     -> ../../../../kb/experts/<expert_id>   # the vertical expert KB
        ├── common   -> ../../../../kb/common                # the shared base
        ├── AGENTS.md -> docs/AGENTS.md                      # role dossier, in-tree link
        └── MANIFEST.json                                    # fields: metadata schema §5.1

    Session-level writable directories ``work-{session_id}/`` and ``out-{session_id}/`` are created by the session runtime, not by ``mount()``.

    Returns a report dict; ``mount()`` never raises for an expert that is already mounted with
    identical content (idempotent re-mount). On failure everything this call created for the
    product is rolled back.
    """
    from . import freeze                                     # local import: mount owns the cycle

    _paths.validate_product_id(product_id)
    root = Path(os.path.realpath(_paths.workspace(workspace, env=env)))
    kb = root / 'kb'
    if not (kb / '.git').is_dir():
        freeze.init(root, env=env, **( {'identity': identity} if identity else {}))

    defaults = _paths.load_defaults()
    roster = sorted(p.name for p in (kb / 'experts').iterdir() if p.is_dir())
    if not roster:
        raise KnowledgeMountError(f'kb/ has no experts: {kb}')
    products = root / 'products' / product_id
    experts_root = products / 'experts'
    created: list[Path] = []
    mounted, manifests = [], []
    try:
        for directory in (products, experts_root):
            if not directory.exists():
                directory.mkdir(parents=True, exist_ok=True)
                created.append(directory)
            _paths.no_symlinked_storage_dir(directory)
        notes = {}
        for name, template in zip(PRODUCT_NOTES, (_PITFALLS_TEMPLATE, _CONSTRAINTS_TEMPLATE)):
            note = products / name
            if not note.exists():                       # ⛔ 覆盖已有内容（会话写过的踩坑不能丢）
                note.write_text(template.format(pid=product_id), encoding='utf-8')
                created.append(note)
            notes[name[:-3]] = str(note)                # {'pitfalls': …, 'constraints': …}
        head = _git(kb, 'rev-parse', 'HEAD')
        dirty = _git(kb, 'status', '--porcelain')
        if dirty:
            raise KnowledgeMountError('kb/ tree is dirty: refusing to mount (the hash would not '
                                     f'correspond to any commit); first line: {dirty.splitlines()[0]}')
        for expert_id in roster:
            _paths.validate_expert_id(expert_id)
            target = experts_root / expert_id
            existed = target.exists()
            if not existed:
                target.mkdir(parents=True, exist_ok=True)
                created.append(target)
            _paths.no_symlinked_storage_dir(target)
            env_ = _mount_one(root, kb, target, product_id, expert_id, head, defaults, notes)
            mounted.append({'expert_id': expert_id, 'path': str(target),
                            'manifest_hash': env_['manifest_hash'], 'profile_hash': env_['profile_hash'],
                            'must_read_count': env_['must_read_count'], 'doc_count': env_['doc_count']})
            manifests.append(env_['manifest_ref'])
        index = {'product_id': product_id, 'kb_head_commit': head, 'kb': str(kb),
                 'product_notes': notes,
                 'mounted_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                 'expert_count': len(mounted), 'experts': mounted}
        manifest.write_manifest(experts_root / 'INDEX.json', index)
    except BaseException:
        for path in reversed(created):
            if path.exists():
                shutil.rmtree(path, ignore_errors=True)
        raise
    return {'status': 'mounted', 'product_id': product_id, 'workspace': str(root), 'kb': str(kb),
            'kb_head_commit': head, 'product_notes': notes,
            'expert_count': len(mounted),
            'experts': mounted, 'index_ref': str(experts_root / 'INDEX.json')}


def _mount_one(root: Path, kb: Path, target: Path, product_id: str, expert_id: str,
               head: str, defaults: dict, notes: dict | None = None) -> dict:
    """Assemble a single expert directory (links + MANIFEST); shared by mount() and the
    work-order-level assembly below."""
    expert_root = kb / 'experts' / expert_id
    common_realpath = _paths.check_embedded_common(expert_root, kb)
    agents_md = expert_root / 'AGENTS.md'
    if not agents_md.is_file():
        raise KnowledgeMountError(f'role dossier missing: {agents_md}')
    fields = manifest.read_frontmatter(agents_md.read_text(encoding='utf-8'))
    if fields.get('expert_id') != expert_id:
        raise KnowledgeMountError(f'role dossier expert_id {fields.get("expert_id")!r} != {expert_id!r}')
    policy = fields.get('kb_policy') or {}
    if policy.get('annex_default') not in (None, 'deny', 'allow'):
        raise KnowledgeMountError(f'invalid kb_policy.annex_default: {policy.get("annex_default")!r}')

    docs_link = target / 'docs'
    _symlink(_paths.relative_link_target(docs_link, expert_root), docs_link)
    common_link = target / 'common'
    _symlink(_paths.relative_link_target(common_link, kb / 'common'), common_link)
    agents_link = target / 'AGENTS.md'
    _symlink('docs/AGENTS.md', agents_link)
    # 产品级踩坑/约束：本产品的可写文档，以相对软链暴露到每档工作面（⛔ 复制、⛔ 渲染）
    for key in (notes or {}):
        _symlink(f'../../{key}.md', target / f'product_{key}.md')

    docs = {doc: manifest.sha256_file(path) for doc, path in
            ((_paths.doc_id(kb, path), path) for path in manifest.doc_paths(kb, expert_id))}
    common_count = sum(1 for doc in docs if doc.startswith('common/'))
    if common_count <= 0:
        raise KnowledgeMountError('no common/ entries in the visible document set: the embedded '
                                  'base link is broken (measured silent failure)')
    size_gate, size_gate_fail = _size_gate(kb, docs, agents_md, defaults)
    stats = docs_link.stat()
    must_read = _must_read(kb, docs, policy)
    payload = {
        'mounted_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'workspace': str(root),
        'product_id': product_id,
        'expert_id': expert_id,
        # The product-level mount has no work order: the field is kept for schema §5.1
        # compatibility with a null value (registered as spec drift for the operator).
        'wo_id': None,
        'kb_head_commit': head,
        'kb_tree_clean': True,
        'product_notes': notes or {},
        'docs': docs,
        'common_entry_count': common_count,
        'must_read': must_read,
        'size_gate': size_gate,
        'size_gate_fail': size_gate_fail,
        'docs_link': {'readlink': os.readlink(docs_link),
                      'realpath': str(Path(os.path.realpath(docs_link))),
                      'st_dev': stats.st_dev, 'st_ino': stats.st_ino},
        'common_link': {'readlink': os.readlink(common_link),
                        'realpath': str(common_realpath)},
        'profile_hash': manifest.profile_hash(agents_md),
    }
    manifest_ref = target / 'MANIFEST.json'
    manifest.write_manifest(manifest_ref, payload)
    return {'manifest_ref': str(manifest_ref), 'manifest_hash': manifest.manifest_hash(docs),
            'profile_hash': payload['profile_hash'], 'must_read_count': len(must_read),
            'doc_count': len(docs)}


def _mount_work_order(workspace: str | os.PathLike | None = None, *, product_id: str, expert_id: str,
                      work_order_id: str, env: os._Environ | None = None) -> ExpertEnv:
    """Per-work-order assembly (design §2.3). Internal: the public contract is product-level.

    Kept because the kernel will eventually need a work-order directory carrying taskpack.json;
    it is ⛔ exported until that interface is decided.
    ``work_order_id`` is the current session suffix; session output uses ``work-{session_id}`` and
    ``out-{session_id}`` directories under this assembly.
    """
    _paths.validate_product_id(product_id)
    _paths.validate_work_order_id(work_order_id)
    _paths.validate_expert_id(expert_id)
    defaults = _paths.load_defaults()

    ws = Path(os.path.realpath(_paths.workspace(workspace, env=env)))
    kb = ws / 'kb'
    expert_root = kb / 'experts' / expert_id
    if not (kb / '.git').is_dir():
        raise KnowledgeMountError(f'kb/ is not a git repository: run init() first ({kb})')
    if not expert_root.is_dir():
        raise KnowledgeMountError(f'no such expert in kb/: {expert_id}')
    common_realpath = _paths.check_embedded_common(expert_root, kb)

    dirty = _git(kb, 'status', '--porcelain')
    if dirty:
        raise KnowledgeMountError('kb/ tree is dirty: refusing to mount (the hash would not '
                                  f'correspond to any commit); first offending line: {dirty.splitlines()[0]}')
    head = _git(kb, 'rev-parse', 'HEAD')

    agents_md = expert_root / 'AGENTS.md'
    if not agents_md.is_file():
        raise KnowledgeMountError(f'role dossier missing: {agents_md}')
    fields = manifest.read_frontmatter(agents_md.read_text(encoding='utf-8'))
    if fields.get('expert_id') != expert_id:
        raise KnowledgeMountError(f'role dossier expert_id {fields.get("expert_id")!r} != {expert_id!r}')
    policy = fields.get('kb_policy') or {}
    if policy.get('annex_default') not in (None, 'deny', 'allow'):
        raise KnowledgeMountError(f'invalid kb_policy.annex_default: {policy.get("annex_default")!r}')

    cwd_root = ws / 'products' / product_id / 'experts' / expert_id
    cwd = cwd_root / work_order_id
    created = not cwd.exists()
    for directory in (ws / 'products' / product_id, cwd_root, cwd):
        directory.mkdir(parents=True, exist_ok=True)
        _paths.no_symlinked_storage_dir(directory)
    try:
        session_id = work_order_id
        for sub in (f'work-{session_id}', f'out-{session_id}'):
            (cwd / sub).mkdir(exist_ok=True)
            _paths.no_symlinked_storage_dir(cwd / sub)
        docs_link = cwd / 'docs'
        _symlink(_paths.relative_link_target(docs_link, expert_root), docs_link)
        agents_link = cwd / 'AGENTS.md'
        _symlink('docs/AGENTS.md', agents_link)

        docs = {doc: manifest.sha256_file(path) for doc, path in
                ((_paths.doc_id(kb, path), path) for path in manifest.doc_paths(kb, expert_id))}
        common_count = sum(1 for doc in docs if doc.startswith('common/'))
        if common_count <= 0:
            raise KnowledgeMountError('no common/ entries in the visible document set: '
                                      'the embedded base link is broken (measured silent failure)')
        size_gate, size_gate_fail = _size_gate(kb, docs, agents_md, defaults)
        stats = docs_link.stat()
        payload = {
            'mounted_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'workspace': str(ws),
            'product_id': product_id,
            'expert_id': expert_id,
            'wo_id': work_order_id,
            'kb_head_commit': head,
            'kb_tree_clean': True,
            'docs': docs,
            'common_entry_count': common_count,
            'must_read': _must_read(kb, docs, policy),
            'size_gate': size_gate,
            'size_gate_fail': size_gate_fail,
            'docs_link': {'readlink': os.readlink(docs_link),
                          'realpath': str(Path(os.path.realpath(docs_link))),
                          'st_dev': stats.st_dev, 'st_ino': stats.st_ino},
            'profile_hash': manifest.profile_hash(agents_md),
        }
        manifest_ref = cwd / 'MANIFEST.json'
        manifest.write_manifest(manifest_ref, payload)
    except BaseException:
        if created and cwd.exists():
            shutil.rmtree(cwd)            # 失败整目录回滚（design §2.3 表 ③）
        raise
    return ExpertEnv(cwd=cwd, docs_path=docs_link, agents_md_path=agents_link,
                     expert_root=Path(os.path.realpath(expert_root)), common_realpath=common_realpath,
                     manifest_ref=manifest_ref, manifest_hash=manifest.manifest_hash(docs),
                     profile_hash=payload['profile_hash'])
