#!/usr/bin/env python3
"""Universal, read-only, cross-stack route & access-control recon script.

Designed for ``vuln_route_bypass`` Wave-0/Wave-1 discovery across any language,
framework, or container stack (JVM/Servlet/Spring/OSGi, Python, Node, Go, PHP,
.NET, Nginx, Apache HTTPD, Envoy, HAProxy).

Runs in a single fast pass over:
  1. Interface inventory (optional): prefix/port/method distribution (keeping low-count
     admin/management prefixes visible alongside high-volume prefixes).
  2. Extracted deployment tree (optional): BOTH loose config files AND inside
     archives (.jar, .war, .ear, .zip, .whl, .egg) for web/context/filter/route/
     proxy descriptors, allowlist/exemption blocks, disabled-filter flags, and
     standard middleware/container version fingerprints.
  3. Restored/first-party source tree (optional): high-risk Access & Dispatch
     primitives (raw URI readers, auth guards/filters, custom path matchers,
     semicolon/matrix handling, internal forwards, and asymmetric method-level
     auth annotations).

Pure Python 3 stdlib, strictly read-only on inputs, writes compact JSON indexes
and a bounded ``recon_summary.md`` under ``--out-dir`` (default ``$PLUMB_SESSION_WORK/recon``).
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ARCHIVE_EXTS = {'.jar', '.war', '.ear', '.zip', '.whl', '.egg'}

CONFIG_NAME_PATTERNS = (
    re.compile(r'^web\.xml$', re.I),
    re.compile(r'(filter|security|auth|servlet|route|router|context|osgi|spring|struts|console|metadata|web|portal|admin|proxy|gateway).*\.(xml|config|cfg|conf|properties|yml|yaml|json)$', re.I),
    re.compile(r'^(nginx|httpd|apache2|envoy|haproxy).*\.conf$', re.I),
    re.compile(r'^\.htaccess$', re.I),
    re.compile(r'^(application|bootstrap|service|routes|urls|middleware|security)\.(yml|yaml|properties|config|py|js|ts|rb|php|json)$', re.I),
    re.compile(r'^MANIFEST\.MF$', re.I),
)

IGNORE_DIRS = {
    '.git', '.svn', 'node_modules', '__pycache__', '.venv', 'venv', 'dist',
    'site-packages', 'test', 'tests', '__tests__', 'docs', 'javadoc',
    'jre', 'jdk',
}

I18N_SKIP_RE = re.compile(
    r'(?:l10n/|i18n/|messages?[_-][a-z]{2}(?:_[A-Z]{2})?\.properties$|'
    r'resources?[_-][a-z]{2}(?:_[A-Z]{2})?\.properties$|'
    r'(?:Application|Message|Error|Label|Text)Resources?.*\.properties$|'
    r'-mbean\.properties$|_[a-z]{2}\.properties$)',
    re.I,
)

THIRD_PARTY_CODE_PREFIXES = (
    'org/apache/', 'org/eclipse/', 'org/springframework/', 'org/codehaus/',
    'org/slf4j/', 'org/joda/', 'org/bouncycastle/', 'org/hibernate/',
    'org/glassfish/', 'org/jboss/', 'org/ietf/', 'org/w3c/', 'org/xml/',
    'com/google/', 'com/fasterxml/', 'com/sun/', 'com/ibm/icu/', 'io/netty/',
    'javax/', 'jakarta/', 'java/', 'sun/', 'net/sf/', 'antlr/', 'ch/qos/',
)

SOURCE_EXTS = {'.java', '.kt', '.go', '.py', '.js', '.ts', '.php', '.cs', '.rb'}

MIDDLEWARE_FINGERPRINT_RE = re.compile(
    r'(jetty|tomcat|catalina|undertow|wildfly|netty|spring-webmvc|spring-security|'
    r'spring-web|struts|jersey|cxf|resteasy|nginx|httpd|apache|envoy|haproxy|'
    r'express|koa|fastify|django|flask|fastapi|uvicorn|gunicorn|gin-gonic|echo)'
    r'[-_./: ]?v?(\d+\.\d+(?:\.\d+){0,2})?',
    re.I,
)

CONTEXT_PATTERNS = (
    re.compile(r'(?:context[-_]?path|contextPath|context-root|Web-ContextPath|contextRoot)\s*["\']?\s*[:=><]\s*["\']?((?:/|\$\{)[^"\'<>\s,;)]+)', re.I),
    re.compile(r'<\s*property\s+name=["\']contextPath["\']\s+value=["\']([^"\']+)["\']', re.I),
    re.compile(r'<\s*context-root\s*>\s*([^<\s]+)\s*<', re.I),
    re.compile(r'server\.servlet\.context-path\s*[:=]\s*(\S+)', re.I),
    re.compile(r'setContextPath\(\s*["\']([^"\']+)["\']\s*\)'),
    re.compile(r'location\s+(?:=|\^~|~\*|~)?\s*(/[^\s{;]+)\s*\{', re.I),
    re.compile(r'(?:ProxyPass|Alias|ScriptAlias)\s+(/[^\s]+)\s+([^\s]+)', re.I),
)

FILTER_BINDING_RE = re.compile(
    r'(?:<filter-class>\s*([^<\s]+)\s*</filter-class>|'
    r'<url-pattern>\s*([^<\s]+)\s*</url-pattern>|'
    r'pathSpec["\'\s:=><]+([^"\'<>]+)|'
    r'class=["\']([^"\']*(?:Filter|Interceptor|Guard|Matcher|Servlet|Handler)[^"\']*)["\'])',
    re.I,
)

ALLOWLIST_HINT_RE = re.compile(
    r'(exceptional|authExceptions|exempt|allowlist|whitelist|excludePath|excludedPaths|'
    r'permitAll|anonymous|publicPath|unauthenticated|skipAuth|noAuth|freeEntry|'
    r'name=["\']includes["\']|name=["\']excludes["\']|pathSpec|'
    r'(?:login|auth)Required["\'\s:=><]+false|'
    r'filter\.enable\w*\s*[:=]\s*false)',
    re.I,
)

DISABLED_FILTER_RE = re.compile(
    r'([A-Za-z0-9_.-]*(?:auth|access|security|filter|csrf|session)[A-Za-z0-9_.-]*\.enable\w*\s*[:=]\s*false)',
    re.I,
)

RAW_URI_RE = re.compile(
    r'\b(getRequestURI|getRawPath|raw_uri|originalUrl|RequestURI|REQUEST_URI|RawPath|rawPath|request\.uri)\b'
)
GUARD_CLASS_RE = re.compile(
    r'(implements\s+[^{]*\bFilter\b|extends\s+[^{]*(?:OncePerRequestFilter|HandlerInterceptor|GenericFilterBean)|'
    r'class\s+\w*(?:Auth|Session|Access|Security|Route|Path|Permission|Guard)\w*(?:Filter|Interceptor|Middleware|Matcher|Guard)\b|'
    r'def\s+(?:is_?exceptional|is_?auth_?required|check_?auth|verify_?session|skip_?auth)\b|'
    r'\b(?:isAuthRequired|AntPathMatcher|PathMatcher|PatternMatcher|URIPatternMatcher)\b)'
)
PARAM_STRIP_RE = re.compile(
    r'(;jsessionid|indexOf\(\s*["\'];|split\(\s*["\'];|matrix|stripPathParam|removeSemicolon)',
    re.I,
)
FORWARD_RE = re.compile(
    r'(getRequestDispatcher|\.forward\s*\(|\.include\s*\(|X-Accel-Redirect|sendRedirect|RequestProcessor)',
)
AUTH_ANNO_RE = re.compile(
    r'(@(?:RolesAllowed|PreAuthorize|Secured|PermitAll|DenyAll|Anonymous|RequiresAuthentication|RequiresRoles|RequiresPermissions)|'
    r'@(?:login_required|permission_required|auth_required))',
)
ENDPOINT_ANNO_RE = re.compile(
    r'@(?:GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS|RequestMapping|GetMapping|PostMapping|PutMapping|DeleteMapping|Path)\b'
)


def _is_config_name(name: str) -> bool:
    base = os.path.basename(name)
    return any(p.search(base) for p in CONFIG_NAME_PATTERNS)


def _extract_matching_lines(text: str, regex: re.Pattern[str], max_lines: int = 25) -> list[str]:
    out: list[str] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if regex.search(line):
            cleaned = line.strip()
            if cleaned:
                out.append(f'L{lineno}: {cleaned[:220]}')
                if len(out) >= max_lines:
                    break
    return out


def _extract_allowlist_snippets(text: str, max_snippets: int = 40) -> list[str]:
    lines = text.splitlines()
    hits: list[str] = []
    i = 0
    while i < len(lines) and len(hits) < max_snippets:
        if ALLOWLIST_HINT_RE.search(lines[i]):
            start = max(0, i - 1)
            end = min(len(lines), i + 12)
            for j in range(start, end):
                ln = lines[j].strip()
                if ln:
                    hits.append(f'L{j + 1}: {ln[:220]}')
                    if len(hits) >= max_snippets:
                        break
            i = end
        else:
            i += 1
    return hits


def scan_interfaces(interfaces_arg: str | None) -> dict[str, Any]:
    if not interfaces_arg:
        return {'provided': False, 'total_rows': 0, 'prefixes': [], 'ports': []}
    target = Path(interfaces_arg)
    files: list[Path] = []
    if target.is_file():
        files = [target]
    elif target.is_dir():
        for ext in ('*.csv', '*.jsonl', '*.json'):
            files.extend(sorted(target.rglob(ext)))
    prefix_counts: Counter[str] = Counter()
    port_counts: Counter[str] = Counter()
    method_counts: Counter[str] = Counter()
    sample_by_prefix: dict[str, list[str]] = defaultdict(list)
    total = 0

    def _consume_row(row: dict[str, Any]) -> None:
        nonlocal total
        path = str(
            row.get('listen_or_entry_path') or row.get('path') or row.get('uri')
            or row.get('url') or row.get('endpoint') or row.get('route')
            or row.get('path_pattern') or ''
        ).strip()
        if not path:
            return
        total += 1
        # Strip scheme/host if full URL
        m_url = re.match(r'^https?://([^/]+)(/.*)?$', path, re.I)
        host_port = str(
            row.get('bind_scope') or row.get('port') or row.get('listener')
            or row.get('host_port') or row.get('endpoint_host') or ''
        ).strip()
        if m_url:
            if not host_port:
                host_port = m_url.group(1)
            path = m_url.group(2) or '/'
        if host_port:
            port_counts[host_port] += 1
        method = str(row.get('method') or row.get('http_method') or row.get('protocol') or '').strip().upper()
        if method:
            method_counts[method] += 1
        if path.startswith('/'):
            segs = [s for s in path.split('?', 1)[0].split('/') if s]
            prefix = '/' + segs[0] if segs else '/'
        else:
            prefix = path.split(':', 1)[0] + ':' if ':' in path else path[:40]
        prefix_counts[prefix] += 1
        if len(sample_by_prefix[prefix]) < 4 and path not in sample_by_prefix[prefix]:
            sample_by_prefix[prefix].append(path[:140])

    for f in files:
        try:
            if f.suffix.lower() == '.csv':
                with f.open(newline='', encoding='utf-8', errors='replace') as fh:
                    for row in csv.DictReader(fh):
                        if isinstance(row, dict):
                            _consume_row(row)
            elif f.suffix.lower() == '.jsonl':
                with f.open(encoding='utf-8', errors='replace') as fh:
                    for line in fh:
                        line = line.strip()
                        if line.startswith('{'):
                            try:
                                _consume_row(json.loads(line))
                            except Exception:
                                pass
            elif f.suffix.lower() == '.json' and f.stat().st_size < 50 * 1024 * 1024:
                data = json.loads(f.read_text(encoding='utf-8', errors='replace'))
                if isinstance(data, list):
                    for item in data:
                        if isinstance(item, dict):
                            _consume_row(item)
                elif isinstance(data, dict):
                    for k in ('interfaces', 'endpoints', 'routes', 'rows', 'items', 'entries'):
                        if isinstance(data.get(k), list):
                            for item in data[k]:
                                if isinstance(item, dict):
                                    _consume_row(item)
        except Exception:
            continue

    prefixes = [
        {'prefix': p, 'count': cnt, 'samples': sample_by_prefix[p]}
        for p, cnt in prefix_counts.most_common()
    ]
    return {
        'provided': True,
        'files_scanned': [str(f) for f in files[:20]],
        'total_rows': total,
        'unique_prefix_count': len(prefixes),
        'prefixes': prefixes,
        'ports': [{'port': p, 'count': cnt} for p, cnt in port_counts.most_common(30)],
        'methods': dict(method_counts.most_common(15)),
    }


def _analyze_config_text(source_ref: str, text: str, results: dict[str, Any]) -> None:
    contexts: list[str] = []
    for pat in CONTEXT_PATTERNS:
        for m in pat.finditer(text):
            val = m.group(1).strip()
            if val and len(val) < 120 and val not in contexts:
                contexts.append(val)

    bindings = []
    for m in FILTER_BINDING_RE.finditer(text):
        val = next((g for g in m.groups() if g), '').strip()
        if val and val not in bindings:
            bindings.append(val[:180])
            if len(bindings) >= 40:
                break

    allowlist_lines = _extract_allowlist_snippets(text, max_snippets=35)
    disabled_flags = sorted({m.group(1).strip() for m in DISABLED_FILTER_RE.finditer(text)})[:20]

    if contexts or allowlist_lines or disabled_flags or (bindings and ('filter' in source_ref.lower() or 'web.xml' in source_ref.lower() or 'security' in source_ref.lower() or 'osgi' in source_ref.lower() or 'struts' in source_ref.lower() or 'conf' in source_ref.lower())):
        entry = {
            'source_ref': source_ref,
            'contexts': contexts[:20],
            'disabled_flags': disabled_flags,
            'filter_or_route_bindings': bindings[:25],
            'allowlist_snippets': allowlist_lines[:30],
        }
        results['config_entries'].append(entry)
        for ctx in contexts:
            results['discovered_contexts'].setdefault(ctx, []).append(source_ref)


def scan_extracted(extracted_arg: str | None) -> dict[str, Any]:
    results: dict[str, Any] = {
        'provided': bool(extracted_arg),
        'loose_configs_scanned': 0,
        'archives_scanned': 0,
        'archive_members_scanned': 0,
        'discovered_contexts': {},
        'middleware_fingerprints': {},
        'config_entries': [],
    }
    if not extracted_arg:
        return results
    root = Path(extracted_arg)
    if not root.exists():
        results['error'] = f'not_found: {root}'
        return results

    fp_map: dict[str, set[str]] = defaultdict(set)
    import hashlib
    seen_cfg_hashes: dict[str, dict[str, Any]] = {}

    def _is_instance_priority(ref: str) -> int:
        rl = ref.lower()
        return 1 if any(k in rl for k in ('/instances/', '/deploy/', '/webapps/', '/etc/', '/conf/', '/config/', '/runtime/')) else 0

    def _record_fp(name: str) -> None:
        for m in MIDDLEWARE_FINGERPRINT_RE.finditer(name):
            tech = m.group(1).lower()
            ver = m.group(2) or 'observed'
            if len(fp_map[tech]) < 8:
                fp_map[tech].add(ver)

    def _maybe_analyze(source_ref: str, text: str) -> None:
        if I18N_SKIP_RE.search(source_ref):
            return
        h = hashlib.sha1(text.encode('utf-8', errors='ignore')).hexdigest()[:16]
        if h in seen_cfg_hashes:
            prev = seen_cfg_hashes[h]
            prev['duplicate_count'] = prev.get('duplicate_count', 0) + 1
            if _is_instance_priority(source_ref) > _is_instance_priority(prev['source_ref']):
                prev['source_ref'] = source_ref
            return
        before = len(results['config_entries'])
        _analyze_config_text(source_ref, text, results)
        if len(results['config_entries']) > before:
            entry = results['config_entries'][-1]
            entry['duplicate_count'] = 0
            seen_cfg_hashes[h] = entry

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS]
        for fname in filenames:
            fpath = Path(dirpath) / fname
            _record_fp(fname)
            ext = fpath.suffix.lower()

            if ext in ARCHIVE_EXTS:
                results['archives_scanned'] += 1
                try:
                    with zipfile.ZipFile(fpath, 'r') as zf:
                        for info in zf.infolist():
                            if info.is_dir() or info.file_size > 2 * 1024 * 1024:
                                continue
                            mname = info.filename
                            if not _is_config_name(mname) or I18N_SKIP_RE.search(mname):
                                continue
                            results['archive_members_scanned'] += 1
                            try:
                                raw = zf.read(info)
                                text = raw.decode('utf-8', errors='replace')
                            except Exception:
                                continue
                            if mname.endswith('MANIFEST.MF'):
                                for m in re.finditer(r'Web-ContextPath\s*:\s*(\S+)', text, re.I):
                                    ctx = m.group(1).strip()
                                    results['discovered_contexts'].setdefault(ctx, []).append(f'{fpath}::{mname}')
                                for m in re.finditer(r'Bundle-SymbolicName\s*:\s*([^;\r\n]+)', text, re.I):
                                    _record_fp(m.group(1))
                                continue
                            _maybe_analyze(f'{fpath}::{mname}', text)
                except Exception:
                    continue
            elif _is_config_name(fname):
                try:
                    if fpath.stat().st_size > 2 * 1024 * 1024:
                        continue
                    results['loose_configs_scanned'] += 1
                    text = fpath.read_text(encoding='utf-8', errors='replace')
                    _maybe_analyze(str(fpath), text)
                except Exception:
                    continue

    # Sort config_entries: prioritize active/instance configs + allowlists + disabled flags + contexts
    results['config_entries'].sort(
        key=lambda e: (
            _is_instance_priority(e['source_ref']) * 50
            + len(e['disabled_flags']) * 15
            + len(e['allowlist_snippets']) * 4
            + len(e['contexts']) * 6
            + len(e['filter_or_route_bindings'])
        ),
        reverse=True,
    )
    results['middleware_fingerprints'] = {k: sorted(v) for k, v in sorted(fp_map.items())}
    results['discovered_contexts'] = {
        k: sorted(set(v))[:10] for k, v in sorted(results['discovered_contexts'].items())
    }
    return results


def scan_code(code_arg: str | None) -> dict[str, Any]:
    res: dict[str, Any] = {
        'provided': bool(code_arg),
        'files_scanned': 0,
        'guards_and_matchers': [],
        'raw_uri_readers': [],
        'param_strippers': [],
        'internal_forwards': [],
        'asymmetric_auth_resources': [],
    }
    if not code_arg:
        return res
    root = Path(code_arg)
    if not root.exists():
        res['error'] = f'not_found: {root}'
        return res

    import hashlib
    seen_guard_hashes: dict[str, dict[str, Any]] = {}

    def _code_priority(ref: str) -> int:
        rl = ref.lower()
        return 1 if any(k in rl for k in ('/instances/', '/deploy/', '/webapps/', 'bundle', 'app')) else 0

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS]
        norm_dir = dirpath.replace('\\', '/')
        if any(('/' + tp) in (norm_dir + '/') for tp in THIRD_PARTY_CODE_PREFIXES):
            continue
        for fname in filenames:
            fpath = Path(dirpath) / fname
            if fpath.suffix.lower() not in SOURCE_EXTS:
                continue
            try:
                if fpath.stat().st_size > 1024 * 1024:
                    continue
                text = fpath.read_text(encoding='utf-8', errors='replace')
            except Exception:
                continue
            res['files_scanned'] += 1
            sref = str(fpath)

            has_raw = bool(RAW_URI_RE.search(text))
            has_guard = bool(GUARD_CLASS_RE.search(text))
            has_param = bool(PARAM_STRIP_RE.search(text))
            has_fwd = bool(FORWARD_RE.search(text))

            if has_guard:
                gh = f'{fname}:{hashlib.sha1(text.encode("utf-8", errors="ignore")).hexdigest()[:12]}'
                if gh in seen_guard_hashes:
                    prev = seen_guard_hashes[gh]
                    prev['duplicate_count'] = prev.get('duplicate_count', 0) + 1
                    if _code_priority(sref) > _code_priority(prev['file']):
                        prev['file'] = sref
                else:
                    gobj = {
                        'file': sref,
                        'has_raw_uri': has_raw,
                        'has_param_strip': has_param,
                        'duplicate_count': 0,
                        'guard_lines': _extract_matching_lines(text, GUARD_CLASS_RE, 8),
                        'raw_uri_lines': _extract_matching_lines(text, RAW_URI_RE, 6) if has_raw else [],
                        'param_lines': _extract_matching_lines(text, PARAM_STRIP_RE, 6) if has_param else [],
                    }
                    res['guards_and_matchers'].append(gobj)
                    seen_guard_hashes[gh] = gobj
            elif has_raw:
                res['raw_uri_readers'].append({
                    'file': sref,
                    'lines': _extract_matching_lines(text, RAW_URI_RE, 5),
                })

            if has_param and not has_guard:
                res['param_strippers'].append({
                    'file': sref,
                    'lines': _extract_matching_lines(text, PARAM_STRIP_RE, 5),
                })

            if has_fwd:
                res['internal_forwards'].append({
                    'file': sref,
                    'lines': _extract_matching_lines(text, FORWARD_RE, 5),
                })

            # Detect classes/modules with endpoint annotations where some methods have auth annotations and some do not
            ep_hits = len(ENDPOINT_ANNO_RE.findall(text))
            auth_hits = len(AUTH_ANNO_RE.findall(text))
            if ep_hits >= 2 and 0 < auth_hits < ep_hits:
                res['asymmetric_auth_resources'].append({
                    'file': sref,
                    'endpoint_annotations': ep_hits,
                    'auth_annotations': auth_hits,
                })

    # Prioritize guards that ALSO read raw URI or strip params
    res['guards_and_matchers'].sort(
        key=lambda g: (int(g['has_raw_uri']) * 4 + int(g['has_param_strip']) * 3 + len(g['guard_lines'])),
        reverse=True,
    )
    res['asymmetric_auth_resources'].sort(
        key=lambda r: (r['endpoint_annotations'] - r['auth_annotations']),
        reverse=True,
    )
    return res


def render_summary(iface: dict[str, Any], cfg: dict[str, Any], code: dict[str, Any], out_dir: str = '$PLUMB_SESSION_WORK/recon') -> str:
    lines: list[str] = [
        '# Route Surface Recon Summary (Automated Wave-0 Index)',
        '',
        '> Read-only structural index across interface inventory, loose configs, archive-embedded descriptors, and source primitives.',
        '> Use this index to drive Wave-1 verbatim allowlist extraction and Wave-2 mechanism audits without repetitive blind scans.',
        '',
    ]

    # 1. Middleware fingerprints
    lines.append('## 1. Middleware / Container Version Fingerprints')
    fps = cfg.get('middleware_fingerprints') or {}
    if fps:
        for tech, vers in fps.items():
            lines.append(f'- **{tech}**: {", ".join(vers)}')
    else:
        lines.append('- (none detected in extracted filenames/manifests; check runtime process/libs)')
    lines.append('')

    # 2. Interface prefixes
    lines.append(f"## 2. Interface Inventory Prefixes (total={iface.get('total_rows', 0)}, unique={iface.get('unique_prefix_count', 0)})")
    if iface.get('ports'):
        lines.append('- **Ports**: ' + ', '.join(f"{p['port']}({p['count']})" for p in iface['ports'][:12]))
    for item in (iface.get('prefixes') or [])[:35]:
        samples = ', '.join(f'`{s}`' for s in item['samples'][:2])
        lines.append(f"- `{item['prefix']}` ({item['count']}): {samples}")
    lines.append('')

    # 3. Discovered independent contexts (disk + archives)
    ctxs = cfg.get('discovered_contexts') or {}
    lines.append(f'## 3. Independently Declared Web / Service Contexts (disk + archives, count={len(ctxs)})')
    for ctx, refs in list(ctxs.items())[:40]:
        lines.append(f"- `{ctx}` <- {', '.join(f'`{r}`' for r in refs[:3])}")
    lines.append('')

    # 4. Top config entries with allowlists / disabled filters / filter bindings
    entries = cfg.get('config_entries') or []
    lines.append(
        f"## 4. High-Signal Declarative Configs (loose={cfg.get('loose_configs_scanned', 0)}, "
        f"archives={cfg.get('archives_scanned', 0)}, archive_members={cfg.get('archive_members_scanned', 0)}, "
        f"matched={len(entries)})"
    )
    for e in entries[:25]:
        tags = []
        if e['contexts']:
            tags.append('contexts=' + ','.join(e['contexts'][:5]))
        if e['disabled_flags']:
            tags.append('DISABLED=' + ','.join(e['disabled_flags'][:4]))
        if e['allowlist_snippets']:
            tags.append(f"allowlist_hits={len(e['allowlist_snippets'])}")
        if e['filter_or_route_bindings']:
            tags.append(f"bindings={len(e['filter_or_route_bindings'])}")
        lines.append(f"- `{e['source_ref']}` ({'; '.join(tags)})")
        for snip in e['allowlist_snippets'][:6]:
            lines.append(f'  - `{snip}`')
    lines.append('')

    # 5. Source-level guards & matchers
    guards = code.get('guards_and_matchers') or []
    lines.append(f"## 5. First-Party Access Guards & Path Matchers (scanned_files={code.get('files_scanned', 0)}, guards={len(guards)})")
    for g in guards[:30]:
        flags = []
        if g['has_raw_uri']:
            flags.append('RAW_URI')
        if g['has_param_strip']:
            flags.append('PARAM_STRIP')
        flag_txt = f" [{', '.join(flags)}]" if flags else ''
        lines.append(f"- `{g['file']}`{flag_txt}")
        for ln in (g['raw_uri_lines'][:2] + g['param_lines'][:2] + g['guard_lines'][:2]):
            lines.append(f'  - `{ln}`')
    lines.append('')

    # 6. Asymmetric method-level auth annotations & internal forwards
    asym = code.get('asymmetric_auth_resources') or []
    lines.append(f'## 6. Asymmetric Method-Level Auth Resources (count={len(asym)})')
    for a in asym[:20]:
        lines.append(f"- `{a['file']}` (endpoints={a['endpoint_annotations']}, auth_annotations={a['auth_annotations']})")
    lines.append('')

    fwds = code.get('internal_forwards') or []
    lines.append(f'## 7. Internal Forward / Dispatcher Call Sites (files={len(fwds)})')
    for f in fwds[:15]:
        lines.append(f"- `{f['file']}` ({len(f['lines'])} hits)")

    body = '\n'.join(lines) + '\n'
    # Keep summary compact (<= 28 KiB) so parent & subagents can read it in 1 call
    if len(body.encode('utf-8')) > 28 * 1024:
        body = body.encode('utf-8')[:27500].decode('utf-8', errors='ignore') + f'\n\n...(truncated; see full JSON files in {out_dir})\n'
    return body


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description='Universal read-only route & access-control recon across interfaces, loose configs, archives, and source.'
    )
    parser.add_argument('--interfaces', default=None, help='Path to interface inventory file or directory')
    parser.add_argument('--extracted', default=None, help='Path to extracted deployment tree (loose + archives)')
    parser.add_argument('--code', default=None, help='Path to restored/first-party source root')
    default_out = os.path.join(os.environ.get('PLUMB_SESSION_WORK') or '.', 'recon')
    parser.add_argument('--out-dir', default=default_out, help='Output directory under $PLUMB_SESSION_WORK/recon')
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    iface = scan_interfaces(args.interfaces)
    cfg = scan_extracted(args.extracted)
    code = scan_code(args.code)

    (out_dir / 'interface_prefixes.json').write_text(json.dumps(iface, ensure_ascii=False, indent=2), encoding='utf-8')
    (out_dir / 'configs_and_contexts.json').write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')
    (out_dir / 'access_primitives.json').write_text(json.dumps(code, ensure_ascii=False, indent=2), encoding='utf-8')
    summary = render_summary(iface, cfg, code, str(out_dir))
    (out_dir / 'recon_summary.md').write_text(summary, encoding='utf-8')

    brief = {
        'ok': True,
        'out_dir': str(out_dir),
        'summary_path': str(out_dir / 'recon_summary.md'),
        'summary_bytes': len(summary.encode('utf-8')),
        'counts': {
            'interface_rows': iface.get('total_rows', 0),
            'interface_prefixes': iface.get('unique_prefix_count', 0),
            'discovered_contexts': len(cfg.get('discovered_contexts') or {}),
            'loose_configs_scanned': cfg.get('loose_configs_scanned', 0),
            'archives_scanned': cfg.get('archives_scanned', 0),
            'archive_members_scanned': cfg.get('archive_members_scanned', 0),
            'high_signal_configs': len(cfg.get('config_entries') or []),
            'middleware_fingerprints': list((cfg.get('middleware_fingerprints') or {}).keys()),
            'source_files_scanned': code.get('files_scanned', 0),
            'guards_and_matchers': len(code.get('guards_and_matchers') or []),
            'raw_uri_guards': sum(1 for g in (code.get('guards_and_matchers') or []) if g.get('has_raw_uri')),
            'asymmetric_auth_resources': len(code.get('asymmetric_auth_resources') or []),
            'internal_forward_files': len(code.get('internal_forwards') or []),
        },
    }
    print(json.dumps(brief, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
