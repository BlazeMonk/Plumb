"""Publish gates — the single source of the gate list (knowledge_base_design.md §2.2).

The design row enumerates the gates; this module implements them. ``publish_check()`` has
**no side effects**: it reads the change bundle plus the whole kb tree and returns failures.

Hard gates (fail ⇒ refuse to publish):
  1. broken links (markdown targets must resolve inside the tree, embedded base link included)
  2. knowledge document size gates (head / body / annex)
  3. role dossier size gate (``AGENTS.md`` warn 6 KiB, hard 8 KiB)
  4. ``constraints`` subset per doc_class
  5. doc_class ↔ directory agreement
  7. ``enforcement`` reference is mandatory for ``rule`` documents
  9. embedded base link realpath ∈ ``kb/common``
 10. ``kb_policy`` legality (key set, value domains, referenced doc_id/expert_id exist)

Recorded gates (never block, always reported — see each docstring for why):
  6. overview tree gate (depth/fanout) — the design gives thresholds but no machine
     definition of the tree ⇒ implemented over the shelf directory tree and reported as a
     warning under the documented interpretation.
  8. gate delta for methodology/technique documents — a missing delta is *recorded* as
     ``Plumb-Gate: none`` in the freeze commit trailer, ⛔ a refusal.
 11. ``regression_replay`` presence (P0: a human declaration) — presence checked in the
     bundle descriptor; the field's content is not validated in P0.
 12. definition reachability — a value domain that appears only in ``annex/`` is reported;
     per the ledger ruling, aggregate-only references in the body are acceptable, so this is
     a warning, not a failure.

⚠ Bundle descriptor format: the design names ``publish_check(bundle)`` but does not specify
the bundle's file layout, so this module reads an optional ``bundle.json`` (keys: ``bundle_id``,
``docs[].path``, ``gate_delta``, ``regression_replay``, ``rationale``) and falls back to "every
``.md`` under the bundle directory" when it is absent. That fallback is an implementation
convention pending an upstream spec (registered as an upstream TODO).
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import _paths, manifest

LINK = re.compile(r'\]\(([^)\s]+)\)')
FENCE = re.compile(r'^```.*?^```', re.M | re.S)
INLINE_CODE = re.compile(r'`[^`\n]*`')


def link_targets(text: str) -> list[str]:
    """Markdown link targets, with code removed first.

    Knowledge documents quote source code constantly, and generic-parameter syntax inside an
    inline code span looks exactly like a link to a naive scanner: `` `…deserialize[T](bytes)` ``
    yields a phantom ``](bytes)`` target (3 false failures measured on the real tree before this
    was fixed). Fenced blocks and inline spans are therefore stripped before matching.
    """
    return LINK.findall(INLINE_CODE.sub('', FENCE.sub('', text)))
CLASS_DIRS = {'methodology': 'methodology', 'technique': 'techniques', 'pitfall': 'pitfalls',
              'fact': 'facts', 'rule': None, 'struct': None}
CONSTRAINT_SUBSETS = {
    'methodology': {'applies_to', 'not_applies', 'prerequisites', 'stop_conditions', 'neighbor_boundary'},
    'technique': {'applies_to', 'prerequisites', 'falsify_by', 'failure_modes'},
    'pitfall': {'applies_to', 'misjudge_signals', 'contrast_ref'},
}
KB_POLICY_KEYS = {'b_class_isolation', 'annex_default', 'must_read_extra', 'reading_order_hint',
                  'cross_link_allow'}
FORBIDDEN_DOC_FIELDS = {'doc_id', 'version', 'tags', 'gates', 'summary'}


@dataclass
class GateReport:
    passed: bool
    failures: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    recorded: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {'passed': self.passed, 'failures': self.failures,
                'warnings': self.warnings, 'recorded': self.recorded}


def _fail(report: GateReport, gate: str, doc: str, detail: str) -> None:
    report.failures.append({'gate': gate, 'doc_id': doc, 'detail': detail})


def _warn(report: GateReport, gate: str, doc: str, detail: str) -> None:
    report.warnings.append({'gate': gate, 'doc_id': doc, 'detail': detail})


def _read_bundle(bundle: Path) -> dict:
    descriptor = Path(bundle) / 'bundle.json'
    if descriptor.is_file():
        return json.loads(descriptor.read_text(encoding='utf-8'))
    return {'docs': [{'path': str(p.relative_to(bundle))} for p in sorted(Path(bundle).rglob('*.md'))]}


def _visible(view: dict[str, Path]) -> set[str]:
    return set(view)


def _check_links(report: GateReport, kb_root: Path, to_scan: dict[str, Path]) -> None:
    """Every markdown link target must exist in the tree the bundle is published into.

    The resolvable set is **every file under kb/**, not the doc_id space: overview.md and
    AGENTS.md are deliberately outside the doc_id space (they are not knowledge documents) yet
    they are legitimate — in fact primary — link targets. Judging links by the doc_id space
    reports every `../overview.md` shelf link as broken (70 false failures measured on the real shipped tree
    before this was fixed).
    """
    known: set[Path] = set()
    for dirpath, dirnames, filenames in os.walk(kb_root, followlinks=True):
        dirnames[:] = [d for d in dirnames if d != '.git']
        for name in filenames:
            known.add(Path(os.path.realpath(Path(dirpath) / name)))
    for path in to_scan.values():
        known.add(Path(os.path.realpath(path)))
    for doc_id, path in to_scan.items():
        for target in link_targets(path.read_text(encoding='utf-8')):
            if target.startswith(('http://', 'https://', '#')):
                continue
            resolved = Path(os.path.realpath(path.parent / target.split('#')[0]))
            if resolved not in known:
                _fail(report, 'broken_link', doc_id, f'link target does not resolve: {target}')


def _check_sizes(report: GateReport, size: dict, docs: dict[str, Path], agents: list[Path]) -> None:
    for doc_id, path in docs.items():
        if '/annex/' in doc_id:
            actual = path.stat().st_size
            if actual > size['annex_hard_bytes']:
                _fail(report, 'annex_hard_bytes', doc_id, f'{actual} > {size["annex_hard_bytes"]}')
            continue
        measured = manifest.measure(path)
        for gate, key in (('head_hard_bytes', 'head_bytes'), ('body_hard_bytes', 'body_bytes')):
            if measured[key] > size[gate]:
                _fail(report, gate, doc_id, f'{measured[key]} > {size[gate]}')
            warn_gate = gate.replace('hard', 'warn')
            if warn_gate in size and measured[key] > size[warn_gate]:
                _warn(report, warn_gate, doc_id, f'{measured[key]} > {size[warn_gate]}')
    for path in agents:
        actual = path.stat().st_size
        if actual > size['agents_hard_bytes']:
            _fail(report, 'agents_hard_bytes', str(path.name), f'{actual} > {size["agents_hard_bytes"]}')
        elif actual > size['agents_warn_bytes']:
            _warn(report, 'agents_warn_bytes', str(path.name), f'{actual} > {size["agents_warn_bytes"]}')


def _check_frontmatter(report: GateReport, docs: dict[str, Path], experts: set[str]) -> dict[str, dict]:
    parsed: dict[str, dict] = {}
    for doc_id, path in docs.items():
        if '/annex/' in doc_id:
            continue                                   # annex carries no frontmatter by design
        try:
            fields = manifest.read_frontmatter(path.read_text(encoding='utf-8'))
        except manifest.FrontmatterError as error:
            _fail(report, 'frontmatter_unparsable', doc_id, str(error))
            continue
        parsed[doc_id] = fields
        for forbidden in sorted(FORBIDDEN_DOC_FIELDS & set(fields)):
            _fail(report, 'forbidden_field', doc_id, f'field must not appear: {forbidden}')
        doc_class = fields.get('doc_class')
        if doc_class not in CLASS_DIRS:
            _fail(report, 'doc_class_domain', doc_id, f'unknown doc_class: {doc_class!r}')
            continue
        expected_dir = CLASS_DIRS[doc_class]
        if expected_dir and f'/{expected_dir}/' not in f'/{doc_id}/':
            _fail(report, 'class_directory', doc_id, f'doc_class {doc_class} must live in {expected_dir}/')
        subset = CONSTRAINT_SUBSETS.get(doc_class)
        constraints = fields.get('constraints') or {}
        if subset is not None:
            missing = sorted(subset - set(constraints))
            if missing:
                _fail(report, 'constraints_subset', doc_id, f'missing constraints: {missing}')
            extra = sorted(set(constraints) - subset - {'evidence_required', 'validity'})
            if extra:
                _warn(report, 'constraints_extra', doc_id, f'keys outside the class subset: {extra}')
        if doc_class == 'rule' and not (constraints.get('enforcement') or fields.get('enforcement')):
            _fail(report, 'enforcement_required', doc_id, 'rule class requires an enforcement reference')
        if fields.get('must_read') is False and doc_class == 'rule':
            _warn(report, 'rule_not_must_read', doc_id, 'rule class defaults to must_read; exemption needs a record')
    return parsed


def _check_kb_policy(report: GateReport, view: dict[str, Path], agents: dict[str, Path]) -> None:
    doc_ids = {doc for doc in view if not doc.endswith(('overview', 'AGENTS'))}
    for expert_id, path in agents.items():
        try:
            fields = manifest.read_frontmatter(path.read_text(encoding='utf-8'))
        except manifest.FrontmatterError as error:
            _fail(report, 'agents_frontmatter', expert_id, str(error))
            continue
        if fields.get('expert_id') != expert_id:
            _fail(report, 'agents_expert_id', expert_id, f'frontmatter says {fields.get("expert_id")!r}')
        policy = fields.get('kb_policy') or {}
        if not isinstance(policy, dict):
            _fail(report, 'kb_policy_type', expert_id, 'kb_policy must be a map')
            continue
        for unknown in sorted(set(policy) - KB_POLICY_KEYS):
            _fail(report, 'kb_policy_unknown_key', expert_id, f'unknown key: {unknown}')
        if policy.get('annex_default') not in (None, 'deny', 'allow'):
            _fail(report, 'kb_policy_annex_default', expert_id, f'{policy.get("annex_default")!r} not in deny|allow')
        for key in ('must_read_extra', 'reading_order_hint'):
            for doc in policy.get(key) or []:
                if doc not in doc_ids:
                    _fail(report, f'kb_policy_{key}', expert_id, f'unknown doc_id: {doc}')
        for expert in policy.get('cross_link_allow') or []:
            if expert not in agents:
                _fail(report, 'kb_policy_cross_link_allow', expert_id, f'unknown expert_id: {expert}')


def _check_embedded_links(report: GateReport, kb_root: Path, experts: list[str]) -> None:
    expected = Path(os.path.realpath(kb_root / 'common'))
    for expert_id in experts:
        link = kb_root / 'experts' / expert_id / 'common'
        if not link.is_symlink():
            _fail(report, 'embedded_common_link', expert_id, 'missing embedded base link (init() must build it)')
            continue
        if Path(os.path.realpath(link)) != expected:
            _fail(report, 'embedded_common_link', expert_id,
                  f'realpath {os.path.realpath(link)} is not kb/common')


def _check_tree(report: GateReport, kb_root: Path, defaults: dict) -> None:
    """Overview tree gate, per shelf.

    Interpretation (documented because the design gives thresholds but no machine definition):
    the gated tree is **one shelf** — ``kb/common`` and each ``kb/experts/<expert_id>`` — not the
    ``experts/`` container, whose 67 children are the roster itself and would fail any fanout ≤20.
    Depth counts directory levels below the shelf root, a document file being the leaf.
    Reported as a warning, never a refusal.
    """
    max_depth, max_fanout = defaults['tree']['max_depth'], defaults['tree']['max_fanout']
    shelves = [kb_root / 'common']
    if (kb_root / 'experts').is_dir():
        shelves += sorted(p for p in (kb_root / 'experts').iterdir() if p.is_dir())
    for shelf in shelves:
        if not shelf.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(shelf):
            here = Path(dirpath)
            documents = [f for f in filenames if f.endswith('.md')]
            depth = len(here.relative_to(shelf).parts) + (1 if documents else 0)
            if depth > max_depth:
                _warn(report, 'tree_depth', str(here.relative_to(kb_root)), f'depth {depth} > {max_depth}')
            fanout = len(dirnames) + len(documents)
            if fanout > max_fanout:
                _warn(report, 'tree_fanout', str(here.relative_to(kb_root)), f'fanout {fanout} > {max_fanout}')


def _check_reachability(report: GateReport, docs: dict[str, Path]) -> None:
    """Definition reachability: value domains that exist only in annex are reported.

    Per the ledger ruling an aggregate-only reference in the body is acceptable, so this is a
    warning: a reviewer (or the operator) decides whether the body must enumerate the domain.
    """
    owners: dict[Path, list[Path]] = {}
    for doc_id, path in docs.items():
        if '/annex/' not in doc_id:
            continue
        owner = doc_id.split('/annex/')[0]
        owners.setdefault(Path(owner), []).append(path)
    for owner, annexes in owners.items():
        body_paths = [path for doc_id, path in docs.items() if doc_id.startswith(str(owner)) and '/annex/' not in doc_id]
        body = '\n'.join(path.read_text(encoding='utf-8') for path in body_paths)
        for annex in annexes:
            for domain in re.findall(r'[`｜][a-z_]{3,}(?:｜[a-z_]{3,}){2,}[`｜]', annex.read_text(encoding='utf-8')):
                values = [v.strip('`') for v in domain.strip('`｜').split('｜')]
                if len(values) >= 3 and not all(value in body for value in values):
                    _warn(report, 'reachability', str(owner), f'value domain only enumerated in annex: {values[:3]}…')


def publish_check(bundle: str | os.PathLike, workspace: str | os.PathLike | None = None,
                  *, kb_root: str | os.PathLike | None = None,
                  env: os._Environ | None = None, defaults: dict | None = None) -> GateReport:
    """Run every publish gate over the bundle plus the whole kb tree. ⛔ No side effects."""
    defaults = defaults or _paths.load_defaults()
    bundle_path = Path(bundle).expanduser()
    if not bundle_path.is_dir():
        raise NotADirectoryError(f'change bundle is not a directory: {bundle_path}')
    kb = Path(kb_root) if kb_root is not None else _paths.kb_root(_paths.workspace(workspace, env=env))
    if not kb.is_dir():
        raise NotADirectoryError(f'kb tree missing: {kb} (run init())')

    view = {doc: path for doc, path in
            ((_paths.doc_id(kb, p), p) for p in manifest.doc_paths(kb)) if doc is not None}
    descriptor = _read_bundle(bundle_path)
    bundle_docs = {}
    for entry in descriptor.get('docs', []):
        source = bundle_path / entry['path']
        if not source.is_file():
            raise FileNotFoundError(f'bundle entry missing: {source}')
        bundle_docs[entry.get('doc_id') or str(source.relative_to(bundle_path))[:-3]] = source
    docs = dict(view)
    docs.update(bundle_docs)

    report = GateReport(passed=True)
    agents = {expert_id: kb / 'experts' / expert_id / 'AGENTS.md'
              for expert_id in sorted(p.name for p in (kb / 'experts').iterdir() if p.is_dir())
              if (kb / 'experts' / expert_id / 'AGENTS.md').is_file()}
    overviews = {f'experts/{e}/overview': kb / 'experts' / e / 'overview.md'
                 for e in agents if (kb / 'experts' / e / 'overview.md').is_file()}
    base_overview = kb / 'common' / 'overview.md'
    if base_overview.is_file():
        overviews['common/overview'] = base_overview
    # Structure parts are outside the doc_id space but their links must still resolve.
    _check_links(report, kb, {**docs, **{f'experts/{e}/AGENTS': p for e, p in agents.items()},
                              **overviews})
    _check_sizes(report, defaults['size'], docs, list(agents.values()))
    _check_frontmatter(report, docs, set(agents))
    _check_kb_policy(report, docs, agents)
    _check_embedded_links(report, kb, sorted(agents))
    _check_tree(report, kb, defaults)
    _check_reachability(report, docs)

    descriptor = descriptor if isinstance(descriptor, dict) else _read_bundle(bundle_path)
    report.recorded['bundle_id'] = descriptor.get('bundle_id')
    report.recorded['bundle_docs'] = sorted(bundle_docs)
    delta = descriptor.get('gate_delta')
    report.recorded['gate_delta'] = delta or 'none'          # recorded in the freeze trailer
    if not delta:
        _warn(report, 'gate_delta_missing', '-', 'no gate delta in the bundle ⇒ trailer records Plumb-Gate: none')
    replay = descriptor.get('regression_replay')
    report.recorded['regression_replay'] = replay
    if not replay:
        _fail(report, 'regression_replay_missing', '-',
              'P0 requires a human regression_replay declaration in the bundle descriptor')
    report.passed = not report.failures
    return report
