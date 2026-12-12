"""Reusable terminal authorization; prompts never supply filesystem or execution grants."""

import json
import shlex
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile

from plumb.contracts import Authorization, Budget
from plumb.contracts.deployment import deployment_contract
from plumb.contracts.scope import read_targets

DEFAULT_BUDGET = Budget.unbounded()
_FIELDS = frozenset({'scope', 'read_roots', 'budget', 'artifacts', 'deployment',
                     'authorize_execution', 'regime', 'max_cycles', 'lab_observation'})
_LOCAL_SCOPE_PREFIX = 'Terminal research within explicitly authorized local paths: '


@dataclass(frozen=True, slots=True)
class TerminalSettings:
    scope: str
    read_roots: tuple[str, ...]
    budget: Budget = field(default_factory=Budget.unbounded)
    artifacts: tuple[dict, ...] = ()
    deployment: dict | None = None
    authorize_execution: bool = False
    regime: str = 'C'
    max_cycles: int = 1
    lab_observation: dict | None = None

    def __post_init__(self):
        authority = Authorization('terminal-profile', self.scope, Budget.unbounded(),
                                  read_roots=self.read_roots, lab_observation=self.lab_observation)
        object.__setattr__(self, 'budget', authority.budget)
        object.__setattr__(self, 'read_roots', authority.read_roots)
        object.__setattr__(self, 'lab_observation', authority.lab_observation)
        object.__setattr__(self, 'artifacts', _artifacts(self.artifacts, authority.read_roots))
        if type(self.authorize_execution) is not bool:
            raise ValueError('Terminal authorize_execution must be a boolean.')
        if self.deployment is not None and not self.artifacts:
            raise ValueError('A terminal deployment requires explicitly selected artifacts.')
        deployment_contract(self.deployment, authorize_execution=self.authorize_execution)
        # Keep the input schema: the normalized deployment adds host-only fields which cannot
        # be submitted to start_research as a fresh operator contract.
        object.__setattr__(self, 'deployment', deepcopy(self.deployment))
        if self.regime not in ('A', 'B', 'C') or type(self.max_cycles) is not int or self.max_cycles < 1:
            raise ValueError('Terminal research supports regime A/B/C and requires a positive integer max_cycles.')

    @classmethod
    def from_dict(cls, body):
        if (not isinstance(body, dict) or set(body) - _FIELDS
                or not {'scope', 'read_roots'} <= set(body)):
            raise ValueError('Terminal settings require scope and read_roots, without unknown fields.')
        # Old profiles may carry budget values. They are compatibility data, not current limits.
        return cls(body['scope'], body['read_roots'], artifacts=body.get('artifacts', ()),
                   deployment=body.get('deployment'), authorize_execution=body.get('authorize_execution', False),
                   regime=body.get('regime', 'C'), max_cycles=body.get('max_cycles', 1),
                   lab_observation=body.get('lab_observation'))

    def as_dict(self):
        return {'scope': self.scope, 'read_roots': list(self.read_roots),
                'artifacts': [dict(item) for item in self.artifacts], 'deployment': deepcopy(self.deployment),
                'authorize_execution': self.authorize_execution, 'regime': self.regime,
                'max_cycles': self.max_cycles,
                **({'lab_observation': deepcopy(self.lab_observation)}
                   if self.lab_observation is not None else {})}


def _artifacts(values, roots):
    if not isinstance(values, (tuple, list)):
        raise ValueError('Terminal artifacts must be an array of local selections.')
    artifacts = []
    for item in values:
        if not isinstance(item, dict) or set(item) != {'path', 'artifact_type', 'version'}:
            raise ValueError('Artifacts require exactly path, artifact_type and version.')
        if item['artifact_type'] not in ('source', 'jar', 'elf'):
            raise ValueError('Artifact type must be source, jar or elf.')
        if not isinstance(item['version'], str) or not item['version'].strip():
            raise ValueError('Artifact version must be explicit nonempty text.')
        path = read_targets((item['path'],), roots)[0]
        artifacts.append({**item, 'path': path})
    return tuple(artifacts)


def load_settings(path) -> TerminalSettings:
    return TerminalSettings.from_dict(json.loads(Path(path).read_text(encoding='utf-8')))


def save_settings(path, settings: TerminalSettings):
    _save_json(path, settings.as_dict())


def _save_json(path, body):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Replace the whole profile only after writing it, so an interrupted edit keeps the old grant.
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(body, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    temporary.replace(path)


def configure(path, *, ask, out, current=None, cwd=None, goal_mode=False) -> TerminalSettings:
    path = Path(path)
    current = current if current is not None else (load_settings(path) if path.exists() else None)
    if current is not None and current.deployment is not None:
        print('当前配置含部署授权，保持原合同；请用 --contract 指定更新后的完整合同。', file=out)
        return current
    cwd = Path.cwd() if cwd is None else Path(cwd).resolve()
    defaults = current.read_roots if current is not None else (str(cwd.resolve()),)
    print('每个新研究使用明确授权；同一会话中的补充不会扩大范围。', file=out)
    print('仅授权读取你明确选择的本地路径；prompt 中出现其他路径不会扩大权限。', file=out)
    print('持续记录已观察用量；缺少的 token 或账单仍为 unknown。', file=out)
    print('配置本身不调用模型；已提交的 prompt 将在保存后运行。', file=out)
    roots_text = ask(f'授权读取路径（多路径用空格分隔，含空格的路径加引号）[{shlex.join(defaults)}]: ')
    roots = _configured_roots(roots_text, defaults, cwd)
    scope = current.scope if current is not None else ''
    if not scope or scope.startswith(_LOCAL_SCOPE_PREFIX):
        scope = _LOCAL_SCOPE_PREFIX + ', '.join(roots)
    settings = TerminalSettings(
        scope=scope, read_roots=roots,
        artifacts=current.artifacts if current is not None else (),
        regime=current.regime if current is not None else 'C',
        max_cycles=current.max_cycles if current is not None else 1,
        lab_observation=current.lab_observation if current is not None else None,
    )
    path = _save_configured_settings(path, settings)
    print(f'范围描述：{settings.scope}', file=out)
    print('实际授权读取：' + shlex.join(settings.read_roots), file=out)
    print(f'终端授权已保存：{path}', file=out)
    return settings


def _save_configured_settings(path, settings):
    unified = path.parent / 'plumb.json'
    if unified.exists() and not settings.artifacts:
        body = json.loads(unified.read_text(encoding='utf-8'))
        body.setdefault('research', {}).update(scope=settings.scope, read_roots=list(settings.read_roots))
        if settings.lab_observation is not None:
            body['research']['lab_observation'] = deepcopy(settings.lab_observation)
        else:
            body['research'].pop('lab_observation', None)
        _save_json(unified, body)
        return unified
    save_settings(path, settings)
    return path


def _configured_roots(text, defaults, cwd):
    if not text.strip():
        return defaults
    paths = [Path(value).expanduser() for value in shlex.split(text)]
    return tuple(str(path if path.is_absolute() else cwd / path) for path in paths)
