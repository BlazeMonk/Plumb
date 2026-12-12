#!/usr/bin/env python3
"""Universal, read-only, cross-stack code & command execution recon + preflight tool.

Designed for ``vuln_code_exec`` Wave-0 discovery and Wave-3 preflight across any
language, framework, or runtime stack (JVM, Python, Node/JS/TS, Go, PHP, .NET,
Ruby, Rust, Shell, Nginx/Apache/HAProxy/cron/systemd configs).

Modes:
  1. Recon mode (default):
     Runs a single fast, read-only pass over:
       - Interface inventory (optional): indexes high-signal execution-surface
         routes and prefix/protocol distribution (keeping low-volume admin,
         script, debug, console, job, plugin, and REST/SOAP prefixes visible).
       - Restored/first-party source tree (optional): separates first-party code
         from third-party libraries and indexes execution primitives grouped
         into the 5 orthogonal semantic clusters aligned to ``ce01..ce18``,
         plus first-party wrapper/facade call sites so multi-hop/stored chains
         are not missed.
       - Extracted deployment tree (optional): indexes loose configs, scripts,
         and archive metadata (``META-INF/services``, manifests, lockfiles) to
         build a cross-stack engine/version inventory supporting ``g6``
         three-evidence attribution and ``g8``/``g9`` descriptor/stateful audit.
     Writes compact JSON indexes and a bounded ``recon_summary.md`` under
     ``--out-dir`` (default ``$PLUMB_SESSION_WORK/recon``).

  2. Preflight mode (``--preflight-out <OUT_DIR> --checker <static_audit_check.py>``):
     Loads the packaged ``$PLUMB_SESSION_OUT`` directory, invokes the expert-local
     ``static_audit_check.py:check(snapshot)``, and also flags anti-shortcut
     warnings (e.g. identical evidence_refs copied across most semantic units or
     single-sink saturation in a multi-callsite cluster).

Pure Python 3 stdlib, strictly read-only on inputs.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import os
import re
import sys
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

ARCHIVE_EXTS = {'.jar', '.war', '.ear', '.zip', '.whl', '.egg', '.nupkg'}

SOURCE_EXTS = {
    '.java', '.kt', '.groovy', '.scala', '.jsp', '.jspx', '.jsf', '.xhtml',
    '.py', '.js', '.mjs', '.cjs', '.ts', '.tsx', '.jsx',
    '.go', '.php', '.phtml', '.rb', '.erb', '.cs', '.vb', '.cshtml', '.aspx',
    '.rs', '.c', '.cc', '.cpp', '.h', '.hpp',
    '.sh', '.bash', '.zsh', '.ksh', '.bat', '.cmd', '.ps1', '.lua', '.pl',
}

CONFIG_EXTS = {
    '.xml', '.yml', '.yaml', '.json', '.properties', '.conf', '.cfg', '.ini',
    '.toml', '.htaccess', '.service', '.timer', '.cron', '.wsdl', '.wadl',
}

IGNORE_DIRS = {
    '.git', '.svn', '.hg', 'node_modules', '__pycache__', '.venv', 'venv',
    'site-packages', 'dist-packages', 'test', 'tests', '__tests__',
    'javadoc', 'apidocs', 'jre', 'jdk',
}

# Common third-party library package/path prefixes (used ONLY to separate
# first-party business callers from vendored library internals, never to hide
# engine presence in the engine inventory).
THIRD_PARTY_PATH_MARKERS = (
    '/org/apache/', '/org/eclipse/', '/org/springframework/', '/org/codehaus/',
    '/org/slf4j/', '/org/joda/', '/org/bouncycastle/', '/org/hibernate/',
    '/org/glassfish/', '/org/jboss/', '/org/ietf/', '/org/w3c/', '/org/xml/',
    '/org/omg/', '/org/objectweb/', '/org/junit/', '/org/hamcrest/',
    '/org/mozilla/', '/org/python/', '/org/yaml/', '/org/antlr/',
    '/org/quartz/', '/org/freemarker/', '/org/thymeleaf/',
    '/com/fasterxml/', '/com/google/', '/com/sun/', '/com/oracle/',
    '/com/ibm/', '/com/ctc/', '/com/thoughtworks/', '/com/mchange/',
    '/net/sf/', '/io/netty/', '/io/swagger/', '/io/undertow/',
    '/javax/', '/jakarta/', '/sun/', '/jdk/', '/java/',
    '/freemarker/', '/groovy/', '/bsh/', '/jython/', '/mvel2/', '/ognl/',
    '/vendor/', '/third_party/', '/node_modules/', '/site-packages/',
    'jython-standalone', 'groovy-all', 'spring-expression', 'commons-jexl',
)

COMPILED_STDLIB_FILE_RE = re.compile(r'\$py\.java$', re.I)
PROCESS_OR_SHELL_CONTEXT_RE = re.compile(
    r'\b(?:Runtime\.getRuntime\(\)\.exec|ProcessBuilder|os\.system|os\.popen|'
    r'subprocess\.|child_process|execSync|spawnSync|execFile|exec\.Command|'
    r'Process\.Start|ProcessStartInfo|shell_exec|passthru|proc_open|popen|'
    r'Open3\.|IO\.popen|/bin/(?:sh|bash|zsh)|cmd\.exe|powershell)\b',
    re.I,
)

# 5 orthogonal semantic clusters aligned to ce01..ce18
CLUSTER_RULES: dict[str, list[tuple[str, re.Pattern[str]]]] = {
    'w2_1_os_shell': [
        ('os_cmd_exec', re.compile(
            r'\b(?:Runtime\.getRuntime\(\)\.exec|ProcessBuilder|os\.system|os\.popen|'
            r'subprocess\.(?:Popen|run|call|check_output|check_call)|'
            r'child_process|execSync|spawnSync|execFile|exec\.Command|'
            r'Process\.Start|ProcessStartInfo|shell_exec|passthru|proc_open|popen|'
            r'Open3\.capture|IO\.popen|system\s*\()\b',
        )),
        ('shell_reparse', re.compile(
            r'(?:/bin/(?:sh|bash|zsh|ksh)\b|\bcmd(?:\.exe)?\s+/c|\bpowershell(?:\.exe)?\s+-|'
            r'\bshell\s*=\s*True|\bshell\s*:\s*true|\beval\s+["\'$])',
            re.I,
        )),
        ('external_delegate', re.compile(
            r'\b(?:ffmpeg|convert|magick|gs|ghostscript|wkhtmltopdf|soffice|libreoffice|'
            r'exiftool|pdftotext|mutool|graphviz|dot|git\s+|ssh\s+|curl\s+|wget\s+|'
            r'tar\s+|unzip\s+|rsync\s+)\b',
            re.I,
        )),
    ],
    'w2_2_expr_template': [
        ('expr_lang_eval', re.compile(
            r'\b(?:JexlBuilder|JexlEngine|createExpression|createScript|JexlExpression|'
            r'SpelExpressionParser|parseExpression|StandardEvaluationContext|'
            r'Ognl\.getValue|Ognl\.setValue|OgnlUtil|MVEL\.eval|MVEL\.compileExpression|'
            r'ELProcessor|ExpressionFactory|ValueExpression|MethodExpression|'
            r'AviatorEvaluator|JsonPath\.|JXPathContext|XPathExpression|cel\.Env)\b',
        )),
        ('template_render', re.compile(
            r'\b(?:Velocity\.evaluate|VelocityEngine|freemarker\.template|'
            r'Template\s*\(|StringTemplateLoader|TemplateEngine\.process|'
            r'PebbleEngine|Handlebars|Mustache|jinja2\.Template|from_string|'
            r'Environment\s*\(|render_template_string|ejs\.render|pug\.render|'
            r'nunjucks\.renderString|Twig\\|Smarty|RazorEngine|ERB\.new|'
            r'text/template|html/template)\b',
        )),
        ('decode_before_exec', re.compile(
            r'\b(?:Base64\.getDecoder|Base64\.decode|base64\.b64decode|Buffer\.from|'
            r'URLDecoder\.decode|unquote|StringEscapeUtils)\b',
        )),
    ],
    'w2_3_script_native_load': [
        ('script_engine_eval', re.compile(
            r'\b(?:ScriptEngineManager|ScriptEngine|getEngineByName|getEngineByExtension|'
            r'Compilable|Invocable|GroovyShell|GroovyClassLoader|GroovyScriptEngine|'
            r'Interpreter\s*\(|bsh\.|PythonInterpreter|Context\.enter|evaluateString|'
            r'Graal|Polyglot|vm\.runIn|vm\.Script|new\s+Function\s*\(|'
            r'create_function|LuaState|JRuby|ScriptingContainer)\b',
        )),
        ('dynamic_eval_call', re.compile(
            r'\b(?:eval|exec|compile|assert)\s*\(',
        )),
        ('remote_or_class_load', re.compile(
            r'\b(?:Class\.forName|URLClassLoader|defineClass|loadClass|'
            r'InitialContext|DirContext|JdbcRowSetImpl|\.lookup\s*\(|'
            r'System\.loadLibrary|System\.load\b|ctypes\.CDLL|dlopen|'
            r'Assembly\.Load|Activator\.CreateInstance|importlib\.import_module|'
            r'__import__|require\.resolve)\b',
        )),
    ],
    'w2_4_descriptor_job_plugin': [
        ('job_scheduler', re.compile(
            r'\b(?:Scheduler|JobDetail|CronTrigger|CronExpression|ScheduledExecutorService|'
            r'Quartz|@Scheduled|TimerTask|JobBuilder|Celery|APScheduler|cron\.New|'
            r'TaskScheduler|Hangfire|BackgroundJob)\b',
        )),
        ('plugin_action_loader', re.compile(
            r'\b(?:ServiceLoader\.load|BundleContext|installBundle|PluginManager|'
            r'RepositoryAdmin|Resolver\.deploy|\.deploy\s*\(|ModuleLoader|'
            r'ExtensionPoint|ActionFactory|CommandFactory|HandlerFactory|'
            r'WorkflowExecutor|ActivityPerformer|PolicyExecutor|RuleEngine|KieSession)\b',
        )),
        ('custom_dsl_or_compiler', re.compile(
            r'\b(?:JavaCompiler|ToolProvider\.getSystemJavaCompiler|ClassPool|'
            r'CtClass|MethodHandles|ScriptSource|DynamicScript|parseRule|compileRule)\b',
        )),
    ],
    'w2_5_stateful_sources': [
        ('web_map_helper', re.compile(
            r'\b(?:RewriteMap\s+\S+\s+prg:|ExtFilterDefine|ScriptAlias|Action\s+|'
            r'content_by_lua|access_by_lua|set_by_lua|fastcgi_param|cgi-bin)\b',
            re.I,
        )),
        ('recovery_upgrade_hook', re.compile(
            r'\b(?:restore|backup|upgrade|migrate|recovery|healthcheck|watchdog|'
            r'postinstall|preinstall|on_failure|error_handler|hook_script)\b',
            re.I,
        )),
        ('log_or_audit_parser', re.compile(
            r'\b(?:AuditLog|LogParser|syslog|logrotate|parseLog|tail\s+-f|journalctl)\b',
            re.I,
        )),
    ],
}

# Engine / dependency fingerprint patterns (for g6 three-evidence attribution)
ENGINE_ARTIFACT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ('jexl', re.compile(r'commons-jexl\d*[-_]?([\w.]+)?', re.I)),
    ('spel', re.compile(r'spring-expression[-_]?([\w.]+)?', re.I)),
    ('ognl', re.compile(r'\bognl[-_]?([\w.]+)?', re.I)),
    ('mvel', re.compile(r'\bmvel\d*[-_]?([\w.]+)?', re.I)),
    ('groovy', re.compile(r'\bgroovy(?:-[\w-]+)?[-_]([\d][\w.]+)', re.I)),
    ('rhino', re.compile(r'\brhino[-_]?([\w.]+)?|\bjs-1\.[\w.]+', re.I)),
    ('nashorn', re.compile(r'nashorn[-_]?([\w.]+)?', re.I)),
    ('graaljs', re.compile(r'graal(?:js|vm)[-_]?([\w.]+)?', re.I)),
    ('beanshell', re.compile(r'\bbsh[-_]?([\w.]+)?|beanshell[-_]?([\w.]+)?', re.I)),
    ('jython', re.compile(r'jython[-_]?([\w.]+)?', re.I)),
    ('freemarker', re.compile(r'freemarker[-_]?([\w.]+)?', re.I)),
    ('velocity', re.compile(r'velocity(?:-[\w-]+)?[-_]?([\w.]+)?', re.I)),
    ('thymeleaf', re.compile(r'thymeleaf[-_]?([\w.]+)?', re.I)),
    ('pebble', re.compile(r'pebble[-_]?([\w.]+)?', re.I)),
    ('handlebars', re.compile(r'handlebars[-_]?([\w.]+)?', re.I)),
    ('jinja2', re.compile(r'jinja2[-_]?([\w.]+)?', re.I)),
    ('quartz', re.compile(r'quartz[-_]?([\w.]+)?', re.I)),
    ('drools', re.compile(r'drools[-_]?([\w.]+)?', re.I)),
    ('ant_or_maven', re.compile(r'\bant[-_]([\d][\w.]+)', re.I)),
]

EXEC_ROUTE_KEYWORDS = re.compile(
    r'(?:script|eval|exec|run|test|cmd|command|shell|template|expr|expression|'
    r'threshold|measurable|rule|policy|workflow|process|job|schedul|cron|task|'
    r'plugin|bundle|module|extension|import|export|upload|backup|restore|upgrade|'
    r'hook|webhook|debug|console|diagnostic|health|tool|wizard|admin|action|dsl)',
    re.I,
)

MAX_TEXT_BYTES = 1_500_000
MAX_ARCHIVE_MEMBERS = 4000
RESTORED_ARCHIVE_DIR_RE = re.compile(r'^.+__[0-9a-f]{8}$', re.I)

CLUSTER_SHARD_META: dict[str, dict[str, Any]] = {
    'w2_1_os_shell': {
        'shard_file': 'cluster_w2_1.json',
        'units': ['ce01-os-command-string', 'ce02-structured-command-argv', 'ce03-external-program-delegate', 'ce17-recursive-shell'],
    },
    'w2_2_expr_template': {
        'shard_file': 'cluster_w2_2.json',
        'units': ['ce05-expression-language', 'ce06-template-engine', 'ce18-encoding-normalization'],
    },
    'w2_3_script_native_load': {
        'shard_file': 'cluster_w2_3.json',
        'units': ['ce04-native-code-eval', 'ce07-remote-code-loading', 'ce08-script-engine'],
    },
    'w2_4_descriptor_job_plugin': {
        'shard_file': 'cluster_w2_4.json',
        'units': ['ce09-action-descriptor', 'ce10-job-or-scheduler', 'ce11-plugin-loader', 'ce12-custom-dsl'],
    },
    'w2_5_stateful_sources': {
        'shard_file': 'cluster_w2_5.json',
        'units': ['ce13-stateful-log-parser', 'ce14-web-server-map-helper', 'ce15-configuration-dsl', 'ce16-recovery-script'],
    },
}


def _logical_source_key(rel_posix: str) -> str:
    """Strip restored-archive hash prefix (if any) to deduplicate identical JAR/bundle replicas."""
    parts = rel_posix.split('/', 1)
    if len(parts) == 2 and RESTORED_ARCHIVE_DIR_RE.match(parts[0]):
        return parts[1]
    return rel_posix


def _is_third_party_path(rel_posix: str) -> bool:
    padded = '/' + rel_posix.lstrip('/')
    if COMPILED_STDLIB_FILE_RE.search(padded):
        return True
    return any(marker in padded for marker in THIRD_PARTY_PATH_MARKERS)


def _norm_prefix(path_val: str) -> str:
    p = (path_val or '').strip()
    if not p:
        return '<empty>'
    p = p.split('?', 1)[0].split('#', 1)[0]
    parts = [seg for seg in p.split('/') if seg]
    if not parts:
        return '/'
    if len(parts) == 1:
        return '/' + parts[0]
    return '/' + parts[0] + '/' + parts[1]


def scan_interfaces(interfaces_arg: Path | None) -> dict[str, Any]:
    if not interfaces_arg or not interfaces_arg.exists():
        return {'present': False, 'total_rows': 0, 'prefixes': [], 'exec_routes': []}

    csv_files: list[Path] = []
    if interfaces_arg.is_file():
        if interfaces_arg.suffix.lower() == '.json':
            try:
                loc = json.loads(interfaces_arg.read_text(encoding='utf-8'))
            except (OSError, json.JSONDecodeError):
                loc = {}
            inv_dir = loc.get('inventory_dir_abs') or loc.get('interfaces_dir')
            if inv_dir and Path(inv_dir).is_dir():
                csv_files = sorted(Path(inv_dir).glob('*.csv'))
            else:
                csv_files = sorted(interfaces_arg.parent.glob('interfaces*.csv'))
        elif interfaces_arg.suffix.lower() == '.csv':
            csv_files = [interfaces_arg]
    elif interfaces_arg.is_dir():
        csv_files = sorted(interfaces_arg.glob('*.csv'))
        if not csv_files:
            csv_files = sorted(interfaces_arg.rglob('interfaces*.csv'))

    prefix_counts: Counter[str] = Counter()
    proto_counts: Counter[str] = Counter()
    auth_counts: Counter[str] = Counter()
    exec_routes: list[dict[str, Any]] = []
    total_rows = 0

    for cf in csv_files:
        try:
            with cf.open('r', encoding='utf-8', errors='replace', newline='') as fh:
                reader = csv.DictReader(fh)
                for row in reader:
                    total_rows += 1
                    path_val = (
                        row.get('listen_or_entry_path')
                        or row.get('path')
                        or row.get('endpoint')
                        or row.get('uri')
                        or ''
                    ).strip()
                    proto = (row.get('protocol') or 'unknown').strip().lower()
                    auth = (row.get('auth_boundary') or row.get('auth') or 'unknown').strip()
                    handler = (
                        row.get('handler')
                        or row.get('controller')
                        or row.get('source_path')
                        or ''
                    ).strip()
                    method = (row.get('http_method') or row.get('method') or '').strip()
                    iface_id = (row.get('interface_id') or row.get('id') or '').strip()

                    prefix_counts[_norm_prefix(path_val)] += 1
                    proto_counts[proto] += 1
                    auth_counts[auth] += 1

                    hay = f'{path_val} {handler} {row.get("operation") or ""}'
                    if EXEC_ROUTE_KEYWORDS.search(hay):
                        if len(exec_routes) < 500:
                            exec_routes.append({
                                'shard': cf.name,
                                'interface_id': iface_id,
                                'protocol': proto,
                                'method': method,
                                'path': path_val[:200],
                                'auth_boundary': auth[:80],
                                'handler': handler[:200],
                            })
        except OSError:
            continue

    top_prefixes = [{'prefix': k, 'count': v} for k, v in prefix_counts.most_common(40)]
    low_prefixes = [
        {'prefix': k, 'count': v}
        for k, v in sorted(prefix_counts.items(), key=lambda kv: (kv[1], kv[0]))
        if 1 <= v <= 15
    ][:30]
    return {
        'present': True,
        'shard_count': len(csv_files),
        'total_rows': total_rows,
        'protocols': dict(proto_counts.most_common(20)),
        'auth_boundaries': dict(auth_counts.most_common(20)),
        'top_prefixes': top_prefixes,
        'low_volume_prefixes': low_prefixes,
        'exec_route_count': len(exec_routes),
        'exec_routes': exec_routes,
    }


def _scan_code_chunk(chunk: list[tuple[str, str, str, str]]) -> list[dict[str, Any]]:
    """Worker: scan a batch of (abs_path, rel_posix, logical_key, ext) first-party files."""
    results: list[dict[str, Any]] = []
    for abs_path, rel, logical_key, ext in chunk:
        try:
            text = Path(abs_path).read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        fn = Path(abs_path).name
        stem = Path(abs_path).stem
        lines: list[str] | None = None
        matched_entries: list[tuple[str, str, list[dict[str, Any]]]] = []
        file_matched_rules: list[str] = []
        matched_clusters: set[str] = set()
        has_proc_or_shell = ext in {'.sh', '.bash', '.zsh', '.ksh', '.bat', '.cmd', '.ps1'} or bool(
            PROCESS_OR_SHELL_CONTEXT_RE.search(text)
        )
        for cname, rules in CLUSTER_RULES.items():
            for rname, pat in rules:
                if not pat.search(text):
                    continue
                if rname == 'external_delegate' and not has_proc_or_shell and ext not in CONFIG_EXTS:
                    continue
                if rname == 'dynamic_eval_call' and ext not in SOURCE_EXTS:
                    continue
                if rname == 'decode_before_exec' and not file_matched_rules:
                    if not re.search(r'(?:servlet|controller|action|command|handler|resource|service|bean|eval|script|exec)', fn, re.I):
                        continue
                if lines is None:
                    lines = text.splitlines()
                hit_lines: list[dict[str, Any]] = []
                for idx, line in enumerate(lines, 1):
                    s = line.strip()
                    if not s or s.startswith(('*', '//', '/*', '#!')):
                        continue
                    if pat.search(s):
                        hit_lines.append({'line': idx, 'snippet': s[:160]})
                        if len(hit_lines) >= 3:
                            break
                if hit_lines:
                    file_matched_rules.append(f'{cname}:{rname}')
                    matched_clusters.add(cname)
                    matched_entries.append((cname, rname, hit_lines))
        if matched_entries:
            is_wrapper = bool(re.search(
                r'(?:executor|performer|runner|helper|util|builder|factory|command|manager|engine|loader|evaluator|invoker|compiler|processor|service|handler|servlet|action|controller)',
                stem,
                re.I,
            ))
            results.append({
                'rel': rel,
                'logical_key': logical_key,
                'stem': stem,
                'is_wrapper': is_wrapper,
                'signals': sorted(set(file_matched_rules)),
                'clusters': sorted(matched_clusters),
                'matches': matched_entries,
            })
    return results


def scan_code_tree(code_root: Path | None) -> dict[str, Any]:
    if not code_root or not code_root.exists():
        return {'present': False, 'files_scanned': 0, 'clusters': {}}

    files_scanned = 0
    first_party_files = 0
    third_party_files = 0

    cluster_hits_by_key: dict[str, dict[str, dict[str, dict[str, Any]]]] = {
        cname: {rname: {} for rname, _ in rules}
        for cname, rules in CLUSTER_RULES.items()
    }
    first_party_raw_totals: dict[str, Counter[str]] = {
        cname: Counter() for cname in CLUSTER_RULES
    }
    third_party_summary: dict[str, Counter[str]] = {
        cname: Counter() for cname in CLUSTER_RULES
    }
    first_party_file_clusters: dict[str, set[str]] = defaultdict(set)
    wrapper_by_cluster: dict[str, dict[str, dict[str, Any]]] = {
        cname: {} for cname in CLUSTER_RULES
    }

    seen_first_party_sig: dict[tuple[str, int], int] = {}
    work_items: list[tuple[str, str, str, str]] = []
    for dirpath, dirnames, filenames in os.walk(code_root):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS and not d.startswith('.')]
        for fn in filenames:
            p = Path(dirpath) / fn
            ext = p.suffix.lower()
            if ext not in SOURCE_EXTS and ext not in CONFIG_EXTS:
                continue
            try:
                sz = p.stat().st_size
            except OSError:
                continue
            if sz == 0 or sz > MAX_TEXT_BYTES:
                continue

            files_scanned += 1
            rel = p.relative_to(code_root).as_posix()
            if _is_third_party_path(rel):
                third_party_files += 1
                continue
            first_party_files += 1

            logical_key = _logical_source_key(rel)
            sig = (logical_key, sz)
            if sig in seen_first_party_sig:
                seen_first_party_sig[sig] += 1
                continue
            seen_first_party_sig[sig] = 1
            work_items.append((str(p), rel, logical_key, ext))

    # Parallel multi-core scan over deduplicated first-party files
    all_hits: list[dict[str, Any]] = []
    if len(work_items) >= 500:
        workers = min(8, max(2, os.cpu_count() or 4))
        chunk_size = max(200, (len(work_items) + workers * 4 - 1) // (workers * 4))
        chunks = [work_items[i:i + chunk_size] for i in range(0, len(work_items), chunk_size)]
        try:
            with ProcessPoolExecutor(max_workers=workers) as pool:
                for batch in pool.map(_scan_code_chunk, chunks):
                    all_hits.extend(batch)
        except (OSError, PermissionError):
            all_hits = _scan_code_chunk(work_items)
    else:
        all_hits = _scan_code_chunk(work_items)

    # Map logical_key -> total replica count across identical JAR/bundle copies
    replica_counts: Counter[str] = Counter()
    for (lkey, _sz), cnt in seen_first_party_sig.items():
        replica_counts[lkey] += cnt

    for item in all_hits:
        rel = item['rel']
        logical_key = item['logical_key']
        reps = replica_counts.get(logical_key, 1)
        for cname, rname, hit_lines in item['matches']:
            first_party_file_clusters[logical_key].add(cname)
            first_party_raw_totals[cname][rname] += reps
            bucket = cluster_hits_by_key[cname][rname]
            if logical_key not in bucket:
                bucket[logical_key] = {
                    'logical_path': logical_key,
                    'file': rel,
                    'replicas': reps,
                    'lines': hit_lines,
                }
        if item['is_wrapper']:
            for cname in item['clusters']:
                if logical_key not in wrapper_by_cluster[cname]:
                    wrapper_by_cluster[cname][logical_key] = {
                        'symbol': item['stem'],
                        'logical_path': logical_key,
                        'file': rel,
                        'signals': item['signals'],
                    }

    # Build per-cluster zero-truncation payloads + compact index
    clusters_out: dict[str, Any] = {}
    all_wrappers: list[dict[str, Any]] = []
    for cname, rules_map in cluster_hits_by_key.items():
        hits_lists = {r: list(kmap.values()) for r, kmap in rules_map.items()}
        wrappers_list = list(wrapper_by_cluster[cname].values())
        all_wrappers.extend(wrappers_list)
        clusters_out[cname] = {
            'cluster': cname,
            'shard_file': CLUSTER_SHARD_META[cname]['shard_file'],
            'units': CLUSTER_SHARD_META[cname]['units'],
            'unique_first_party_hits': {r: len(v) for r, v in hits_lists.items()},
            'raw_first_party_hits': dict(first_party_raw_totals[cname]),
            'third_party_file_hits': dict(third_party_summary[cname]),
            'wrapper_candidates': wrappers_list,
            'hits': hits_lists,
        }

    return {
        'present': True,
        'root': str(code_root),
        'files_scanned': files_scanned,
        'first_party_files': first_party_files,
        'third_party_files': third_party_files,
        'unique_first_party_exec_signal_files': len(first_party_file_clusters),
        'wrapper_candidates': all_wrappers[:200],
        'clusters': clusters_out,
    }


def scan_extracted_tree(extracted_root: Path | None) -> dict[str, Any]:
    if not extracted_root or not extracted_root.exists():
        return {'present': False, 'engines': [], 'script_engine_services': [], 'scripts_and_descriptors': []}

    engines: dict[str, set[str]] = defaultdict(set)
    script_engine_services: list[dict[str, Any]] = []
    scripts_and_descriptors: list[dict[str, Any]] = []
    archives_scanned = 0

    for dirpath, dirnames, filenames in os.walk(extracted_root):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS]
        for fn in filenames:
            p = Path(dirpath) / fn
            rel = p.relative_to(extracted_root).as_posix()
            ext = p.suffix.lower()

            for ename, epat in ENGINE_ARTIFACT_PATTERNS:
                m = epat.search(fn)
                if m:
                    ver = next((g for g in m.groups() if g), 'detected')
                    engines[ename].add(f'{ver} ({rel})')

            # Track standalone shell/recovery/cron/web-server scripts & descriptors
            if ext in {'.sh', '.bash', '.bat', '.cmd', '.ps1', '.htaccess', '.cron', '.service', '.timer'} or re.search(
                r'(?:nginx|httpd|apache2|haproxy|cron|job|schedul|plugin|restore|backup|upgrade|script)',
                fn,
                re.I,
            ):
                if ext in SOURCE_EXTS or ext in CONFIG_EXTS:
                    if len(scripts_and_descriptors) < 300:
                        scripts_and_descriptors.append({'path': rel, 'ext': ext})

            # Inspect archives (read-only) for META-INF/services ScriptEngineFactory & lockfiles
            if ext in ARCHIVE_EXTS:
                archives_scanned += 1
                try:
                    with zipfile.ZipFile(p, 'r') as zf:
                        for idx, info in enumerate(zf.infolist()):
                            if idx >= MAX_ARCHIVE_MEMBERS:
                                break
                            name = info.filename
                            low = name.lower()
                            if 'meta-inf/services/javax.script.scriptenginefactory' in low or (
                                'meta-inf/services/' in low and any(k in low for k in ('script', 'expression', 'template', 'el'))
                            ):
                                try:
                                    raw = zf.read(info)[:8192].decode('utf-8', errors='replace')
                                    impls = [ln.strip() for ln in raw.splitlines() if ln.strip() and not ln.strip().startswith('#')]
                                except Exception:
                                    impls = []
                                if len(script_engine_services) < 120:
                                    script_engine_services.append({
                                        'archive': rel,
                                        'service_file': name,
                                        'implementations': impls[:20],
                                    })
                            elif low.endswith(('package.json', 'requirements.txt', 'go.mod', 'composer.json')):
                                try:
                                    raw = zf.read(info)[:65536].decode('utf-8', errors='replace')
                                except Exception:
                                    raw = ''
                                for ename, epat in ENGINE_ARTIFACT_PATTERNS:
                                    if epat.search(raw):
                                        engines[ename].add(f'manifest ({rel}!{name})')
                except (OSError, zipfile.BadZipFile, RuntimeError):
                    continue
            elif fn.lower() in {'package.json', 'requirements.txt', 'go.mod', 'composer.json', 'pom.xml', 'build.gradle'}:
                try:
                    raw = p.read_text(encoding='utf-8', errors='replace')[:65536]
                except OSError:
                    raw = ''
                for ename, epat in ENGINE_ARTIFACT_PATTERNS:
                    if epat.search(raw):
                        engines[ename].add(f'manifest ({rel})')

    engines_list = [
        {'engine': k, 'evidence_count': len(v), 'samples': sorted(v)[:8]}
        for k, v in sorted(engines.items())
    ]
    return {
        'present': True,
        'root': str(extracted_root),
        'archives_scanned': archives_scanned,
        'engines': engines_list,
        'script_engine_services': script_engine_services,
        'scripts_and_descriptors': scripts_and_descriptors,
    }


def write_recon_summary(
    out_dir: Path,
    iface_data: dict[str, Any],
    code_data: dict[str, Any],
    ext_data: dict[str, Any],
) -> None:
    lines: list[str] = [
        '# Code & Command Execution Recon Summary (Wave 0)',
        '',
        '## 1. Corpus Overview',
        f"- Interface inventory: present={iface_data.get('present')}, rows={iface_data.get('total_rows', 0)}, "
        f"exec-signal routes={iface_data.get('exec_route_count', 0)}, protocols={iface_data.get('protocols', {})}",
        f"- Source tree: present={code_data.get('present')}, scanned={code_data.get('files_scanned', 0)} "
        f"(first_party={code_data.get('first_party_files', 0)}, third_party={code_data.get('third_party_files', 0)}, "
        f"unique_first_party_exec_signals={code_data.get('unique_first_party_exec_signal_files', 0)})",
        f"- Extracted tree: present={ext_data.get('present')}, archives_scanned={ext_data.get('archives_scanned', 0)}, "
        f"engines_detected={len(ext_data.get('engines', []))}, script_engine_spi={len(ext_data.get('script_engine_services', []))}, "
        f"scripts_and_descriptors={len(ext_data.get('scripts_and_descriptors', []))}",
        '',
        '## 2. Zero-Truncation Sharded First-Party Execution Clusters (W2-1..W2-5)',
    ]

    for cname, cdata in (code_data.get('clusters') or {}).items():
        ufp = cdata.get('unique_first_party_hits') or {}
        tp = cdata.get('third_party_file_hits') or {}
        shard = cdata.get('shard_file', '')
        lines.append(f'### `{cname}` -> `{out_dir / shard}` (units: {", ".join(cdata.get("units", []))})')
        lines.append(f'- unique first_party hits (0 truncation): `{json.dumps(ufp, ensure_ascii=False)}` | wrappers={len(cdata.get("wrapper_candidates") or [])}')
        lines.append(f'- third_party library hits (engine awareness only, DO NOT use as negative proof): `{json.dumps(tp, ensure_ascii=False)}`')
        for rname, hits in (cdata.get('hits') or {}).items():
            if not hits:
                continue
            sample_files = [f"{h['logical_path']}:{h['lines'][0]['line']}" for h in hits[:6]]
            lines.append(f'  - `{rname}` ({len(hits)} unique): ' + ', '.join(sample_files))

    lines.extend(['', '## 3. Detected Engines & Script SPI (for g6 Three-Evidence Attribution)'])
    for eng in (ext_data.get('engines') or [])[:25]:
        lines.append(f"- **{eng['engine']}** ({eng['evidence_count']}): {', '.join(eng['samples'][:4])}")
    for spi in (ext_data.get('script_engine_services') or [])[:20]:
        lines.append(f"- SPI `{spi['archive']}` -> `{spi['implementations']}`")

    lines.extend(['', '## 4. High-Signal Execution Routes (Top 35 Sample; full list in exec_routes.json)'])
    for r in (iface_data.get('exec_routes') or [])[:35]:
        lines.append(f"- `[{r['protocol']}] {r['method']} {r['path']}` (auth=`{r['auth_boundary']}`, handler=`{r['handler']}`, shard=`{r['shard']}`)")

    lines.extend([
        '',
        '## 5. Sharded Recon Index Files (Read ONLY your assigned shard in Wave 2)',
        f"- `{out_dir / 'clusters_index.json'}` (compact shard directory & counts)",
        f"- `{out_dir / 'cluster_w2_1.json'}` .. `{out_dir / 'cluster_w2_5.json'}` (zero-truncation deduplicated per-cluster first-party hits)",
        f"- `{out_dir / 'exec_routes.json'}` (execution-surface routes & prefix distribution)",
        f"- `{out_dir / 'engine_inventory.json'}` (installed engines, SPI factories, scripts/descriptors)",
    ])
    (out_dir / 'recon_summary.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def run_preflight(out_dir: Path, checker_path: Path) -> dict[str, Any]:
    if not out_dir.is_dir():
        return {'ok': False, 'error': f'out_dir not found: {out_dir}'}
    if not checker_path.is_file():
        return {'ok': False, 'error': f'checker not found: {checker_path}'}

    spec = importlib.util.spec_from_file_location('vuln_code_exec_checker', checker_path)
    if spec is None or spec.loader is None:
        return {'ok': False, 'error': f'unable to load checker: {checker_path}'}
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    matrix_path = out_dir / 'coverage_matrix.csv'
    recon_path = out_dir / 'coverage_reconciliation.json'
    report_path = out_dir / 'analysis_report.md'
    missing = [p.name for p in (matrix_path, recon_path, report_path) if not p.is_file()]
    if missing:
        return {'ok': False, 'error': f'missing required packaged files: {missing}'}

    rows: list[dict[str, Any]] = []
    with matrix_path.open('r', encoding='utf-8', newline='') as fh:
        for row in csv.DictReader(fh):
            parsed = dict(row)
            for jf in ('evidence_refs', 'point_ids', 'gap_ids'):
                raw = parsed.get(jf) or '[]'
                try:
                    parsed[jf] = json.loads(raw)
                except json.JSONDecodeError:
                    parsed[jf] = []
            rows.append(parsed)

    recon = json.loads(recon_path.read_text(encoding='utf-8'))
    documents: dict[str, str] = {
        'analysis_report.md': report_path.read_text(encoding='utf-8', errors='replace'),
    }
    points: dict[str, Any] = {}
    pts_dir = out_dir / 'points'
    if pts_dir.is_dir():
        for pdir in sorted(pts_dir.iterdir()):
            if not pdir.is_dir():
                continue
            pid = pdir.name
            pj = pdir / 'point.json'
            if pj.is_file():
                points[pid] = json.loads(pj.read_text(encoding='utf-8'))
            for doc in sorted(pdir.iterdir()):
                if doc.is_file() and doc.name != 'point.json':
                    documents[f'points/{pid}/{doc.name}'] = doc.read_text(encoding='utf-8', errors='replace')

    snapshot = {
        'expert_id': 'vuln_code_exec',
        'coverage_policy': {
            'version': 1,
            'unit': 'semantic_unit',
            'required_sub_item_ids': list(getattr(mod, 'SEMANTIC_UNIT_IDS', ())),
        },
        'rows': rows,
        'groups': recon.get('groups') or [],
        'traces': recon.get('traces') or [],
        'gaps': recon.get('gaps') or [],
        'points': points,
        'documents': documents,
    }
    problems = mod.check(snapshot)

    # Anti-shortcut breadth warnings (advisory for W3-QA / Lead self-check)
    warnings: list[str] = []
    ev_signatures = Counter(json.dumps(sorted(r.get('evidence_refs') or [])) for r in rows)
    if ev_signatures:
        top_ev, top_cnt = ev_signatures.most_common(1)[0]
        if top_cnt >= 12:
            warnings.append(
                f'rubber_stamp_evidence_refs: {top_cnt}/{len(rows)} semantic rows share identical evidence_refs ({top_ev[:120]}); verify each unit cites its own sweep evidence.'
            )
    loc_counts = Counter(str(r.get('row_locator') or '').strip() for r in rows)
    if loc_counts:
        top_loc, top_lcnt = loc_counts.most_common(1)[0]
        if top_lcnt >= 10:
            warnings.append(
                f'rubber_stamp_row_locator: {top_lcnt}/{len(rows)} semantic rows reuse identical row_locator {top_loc!r}.'
            )
    cand_rows = [r for r in rows if r.get('result') == 'candidate']
    return {
        'ok': len(problems) == 0,
        'problem_count': len(problems),
        'problems': problems,
        'warnings': warnings,
        'summary': {
            'semantic_rows': len(rows),
            'candidate_rows': len(cand_rows),
            'point_count': len(points),
            'point_ids': sorted(points.keys()),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description='Read-only cross-stack code/command execution Wave-0 recon and Wave-3 preflight tool.'
    )
    parser.add_argument('--interfaces', type=Path, default=None, help='Interface inventory dir, CSV, or interface_location.json')
    parser.add_argument('--extracted', type=Path, default=None, help='Extracted deployment tree root')
    parser.add_argument('--code', type=Path, default=None, help='Restored or first-party source code root')
    parser.add_argument('--out-dir', type=Path, default=None, help='Recon output dir (default: $PLUMB_SESSION_WORK/recon)')
    parser.add_argument('--preflight-out', type=Path, default=None, help='Run local preflight against packaged $PLUMB_SESSION_OUT')
    parser.add_argument('--checker', type=Path, default=None, help='Path to docs/scripts/static_audit_check.py for --preflight-out')
    args = parser.parse_args(argv)

    if args.preflight_out is not None:
        checker = args.checker or (Path(__file__).resolve().parent / 'static_audit_check.py')
        result = run_preflight(args.preflight_out, checker)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get('ok') else 2

    out_dir = args.out_dir
    if out_dir is None:
        work_env = os.environ.get('PLUMB_SESSION_WORK', '').strip()
        out_dir = Path(work_env) / 'recon' if work_env else Path('recon')
    out_dir.mkdir(parents=True, exist_ok=True)

    iface_data = scan_interfaces(args.interfaces)
    code_data = scan_code_tree(args.code)
    ext_data = scan_extracted_tree(args.extracted)

    (out_dir / 'exec_routes.json').write_text(json.dumps(iface_data, ensure_ascii=False, indent=2), encoding='utf-8')
    (out_dir / 'engine_inventory.json').write_text(json.dumps(ext_data, ensure_ascii=False, indent=2), encoding='utf-8')

    # Write 5 standalone zero-truncation sharded cluster files + compact clusters_index.json
    shard_index: dict[str, Any] = {}
    for cname, cdata in (code_data.get('clusters') or {}).items():
        shard_name = cdata['shard_file']
        (out_dir / shard_name).write_text(json.dumps(cdata, ensure_ascii=False, indent=2), encoding='utf-8')
        shard_index[cname] = {
            'shard_file': str(out_dir / shard_name),
            'units': cdata['units'],
            'unique_first_party_hits': cdata['unique_first_party_hits'],
            'raw_first_party_hits': cdata['raw_first_party_hits'],
            'third_party_file_hits': cdata['third_party_file_hits'],
            'wrapper_count': len(cdata['wrapper_candidates']),
        }
    compact_code_index = {
        'present': code_data.get('present'),
        'root': code_data.get('root'),
        'files_scanned': code_data.get('files_scanned', 0),
        'first_party_files': code_data.get('first_party_files', 0),
        'third_party_files': code_data.get('third_party_files', 0),
        'unique_first_party_exec_signal_files': code_data.get('unique_first_party_exec_signal_files', 0),
        'shards': shard_index,
    }
    (out_dir / 'clusters_index.json').write_text(json.dumps(compact_code_index, ensure_ascii=False, indent=2), encoding='utf-8')
    write_recon_summary(out_dir, iface_data, code_data, ext_data)

    print(json.dumps({
        'ok': True,
        'out_dir': str(out_dir),
        'summary_path': str(out_dir / 'recon_summary.md'),
        'cluster_shards': {k: v['shard_file'] for k, v in shard_index.items()},
        'interfaces_scanned': iface_data.get('total_rows', 0),
        'exec_route_count': iface_data.get('exec_route_count', 0),
        'code_files_scanned': code_data.get('files_scanned', 0),
        'first_party_files': code_data.get('first_party_files', 0),
        'unique_first_party_exec_signal_files': code_data.get('unique_first_party_exec_signal_files', 0),
        'engines_detected': [e['engine'] for e in ext_data.get('engines', [])],
        'script_engine_spi_count': len(ext_data.get('script_engine_services', [])),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
