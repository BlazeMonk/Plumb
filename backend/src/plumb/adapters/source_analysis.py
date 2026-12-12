"""Real stdlib source analysis (reproduces experiment C, docs/PROJECT_STATUS §C).

Experiment C proved Plumb can statically research source without running or modelling it: parse the
syntax with the stdlib ``ast`` and surface candidates — imports, functions, classes, HTTP routes,
configuration reads, entrypoints. This is the real thing (code + integration layers), not a mock
(docs/06 §6 不以假充真): the findings come from an actual parse of the given bytes.

What it is NOT (the honest limitations, carried on every result): syntax only. Imports, calls and
decorator paths are *candidates*, not resolved runtime facts; there is no execution, dependency
resolution, type inference, or vulnerability confirmation. The bytes are data — parsed, never
imported or executed.

This is the ``source`` tool binding on the tool axis (docs/04 §8): in-process stdlib, always
available, as opposed to the external JAR/ELF decompiler bindings alongside it in ``plumb.adapters``.
It lives in ``adapters`` (the tool axis) rather than ``workflow``: it is tool-axis tooling the Regime-A
pipeline *consumes*, so the dependency is workflow → adapters, never the reverse.
"""

import ast

from plumb.contracts.artifact import Finding

LIMITATIONS = (
    'Python syntax only; imports, calls and decorators are candidates, not runtime facts.',
    'No execution, dependency resolution, type inference, or vulnerability confirmation.',
)
# Decorator suffixes that declare a web interface — a route candidate, not a confirmed endpoint.
ROUTE_SUFFIXES = frozenset(
    {'get', 'post', 'put', 'delete', 'patch', 'head', 'options', 'route', 'api_route', 'websocket'}
)
# Config-read call targets whose first string argument names an environment key.
CONFIG_CALLS = frozenset({'os.getenv', 'os.environ.get'})


def analyze_source(content: bytes) -> tuple[tuple[Finding, ...], tuple[str, ...]]:
    """Parse ``content`` as Python and return ``(findings, limitations)``.

    A syntax error yields no findings (with the limitations still attached) rather than raising —
    an unparseable file is a real, reportable outcome of static analysis, not a dispatch failure.
    """
    try:
        tree = ast.parse(content, filename='<artifact>', mode='exec')
    except SyntaxError:
        return (), LIMITATIONS + ('Source did not parse as Python; no syntax facts extracted.',)
    collector = _Collector()
    collector.visit(tree)
    return tuple(collector.findings), LIMITATIONS


def _dotted_name(node: ast.expr) -> str:
    # Flatten ``a.b.c`` attribute access to its dotted string; dynamic bases become '<dynamic>'.
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return _dotted_name(node.value) + '.' + node.attr
    return '<dynamic>'


class _Collector(ast.NodeVisitor):
    """Walks the tree once, appending a Finding per candidate. Owner context stays implicit (flat)."""

    def __init__(self) -> None:
        self.findings: list[Finding] = []

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.findings.append(Finding('import', alias.name, node.lineno))

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        module = '.' * node.level + (node.module or '')
        for alias in node.names:
            self.findings.append(Finding('import', f'{module}.{alias.name}', node.lineno))

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.findings.append(Finding('class', node.name, node.lineno))
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.findings.append(Finding('function', node.name, node.lineno))
        for decorator in node.decorator_list:
            self._maybe_route(decorator)
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Call(self, node: ast.Call) -> None:
        target = _dotted_name(node.func)
        if target in CONFIG_CALLS and node.args and isinstance(node.args[0], ast.Constant):
            key = node.args[0].value
            if isinstance(key, str):
                self.findings.append(Finding('config', key, node.lineno))
        self.generic_visit(node)

    def visit_If(self, node: ast.If) -> None:
        if _is_main_guard(node.test):
            self.findings.append(Finding('entrypoint', '__main__', node.lineno))
        self.generic_visit(node)

    def _maybe_route(self, decorator: ast.expr) -> None:
        if not isinstance(decorator, ast.Call):
            return
        identifier = _dotted_name(decorator.func)
        if identifier.rsplit('.', 1)[-1] not in ROUTE_SUFFIXES:
            return
        path = decorator.args[0].value if (
            decorator.args and isinstance(decorator.args[0], ast.Constant)
            and isinstance(decorator.args[0].value, str)
        ) else ''
        self.findings.append(Finding('route', identifier, decorator.lineno, detail=path))


def _is_main_guard(test: ast.expr) -> bool:
    # ``if __name__ == '__main__':`` in either order.
    if not (isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq)):
        return False
    pair = (test.left, test.comparators[0])
    return any(
        isinstance(left, ast.Name) and left.id == '__name__'
        and isinstance(right, ast.Constant) and right.value == '__main__'
        for left, right in (pair, pair[::-1])
    )
