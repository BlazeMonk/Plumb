"""Expert knowledge base module — one public callable.

    from plumb.modules.knowledge import mount, KnowledgeError

    report = mount(product_id='example-product')          # workspace from $PLUMB_WORKSPACE
    report = mount('/var/plumb/ws', product_id='p-1')     # …or an explicit workspace path

What one call does: materialize the runtime knowledge layer if it is missing, then create a
directory for **every** roster expert under ``products/<product_id>/experts/`` and mount, by
relative symlink, that expert's vertical knowledge base (``docs``) plus the shared base
(``common``) plus the role dossier (in-tree ``AGENTS.md`` link). Read-only: nothing is copied
and nothing is rendered (D1) — ``kb/`` carries no write bits, which protects against accidents
only; the real boundary is the session sandbox (D5).

Parameters
----------
product_id : str — **required**, the only input that matters.
    Product / research-project identifier. Used verbatim as the directory name
    ``$PLUMB_WORKSPACE/products/<product_id>/``. Charset ``[A-Za-z0-9][A-Za-z0-9_-]{0,100}``
    (same gate as ``plumb.adapters.evidence``): traversal, emptiness, over-length and a leading
    ``.``/``-`` are rejected **before anything is created**. There is no default: guessing a
    product would mount knowledge into the wrong product state.
workspace : str | os.PathLike | None — optional, first positional argument.
    Explicit ``$PLUMB_WORKSPACE`` root (the directory that holds ``kb/`` and ``products/``).
    Omit it to take the value from the environment; if neither is given the call raises
    ``KnowledgePathError`` and creates nothing. A relative path is accepted and realpath-
    normalized before use.
env : os._Environ | None — optional, keyword only.
    Environment mapping used for the ``PLUMB_WORKSPACE`` lookup. Dependency-injection seam for
    tests and for callers that must not read the process environment; defaults to ``os.environ``.
identity : tuple[str, str] | None — optional, keyword only.
    ``(user.name, user.email)`` configured **locally** on the generated ``kb/`` git repository
    when this call has to materialize it; default ``('Plumb KB', 'kb@localhost')``. It exists so
    a machine-generated repository never inherits a developer's global (possibly corporate)
    identity. Ignored when ``kb/`` already exists.

Returns
-------
dict — a mount report; every key is documented here because callers pass it on to the kernel:

``status``            ``'mounted'`` — the only value on success (failures raise instead).
``product_id``        the product id exactly as validated.
``workspace``         realpath of the workspace root.
``kb``                realpath of the runtime knowledge layer (``<workspace>/kb``).
``kb_head_commit``    40-hex git head every mount is pinned to. Provenance, ⛔ a version number
                      (the knowledge tree is content-addressed; there is no semver).
``expert_count``      int — how many experts were mounted (67 for the shipped roster).
``experts``           list of one dict per expert:
                        ``expert_id``        roster identifier (= its directory name)
                        ``path``            the mounted directory (…/experts/<expert_id>)
                        ``manifest_hash``    sha256 over ``doc_id → sha256`` sorted by doc_id and
                                            joined as ``"{doc_id} {sha256}"`` per line — the
                                            cross-session pinning contract; give it to the kernel
                                            for ``taskpack.json``
                        ``profile_hash``     sha256 of that expert's ``AGENTS.md`` bytes (the role
                                            dossier pin, ⛔ semver)
                        ``must_read_count``  entries in the MANIFEST ``must_read`` list
                        ``doc_count``        visible documents (own tree ∪ base, incl. annex)
``product_notes``     ``{'pitfalls': path, 'constraints': path}`` — this product's **writable**
                      pitfall record and constraint document (created on first mount, ⛔ ever
                      overwritten afterwards), also symlinked into every expert directory as
                      ``product_pitfalls.md`` / ``product_constraints.md``.
``index_ref``         path of ``products/<product_id>/experts/INDEX.json``, the product-level
                      record (kb head + the per-expert hashes above).

Per-expert ``MANIFEST.json`` (field set: ``knowledge_metadata_schema.md`` §5.1) carries
``mounted_at``, ``workspace``, ``product_id``, ``expert_id``, ``wo_id`` (**null** — a
product-level mount has no work order; the key is kept for schema compatibility),
``kb_head_commit``, ``kb_tree_clean``, ``docs`` (doc_id → sha256, annex included, overview.md
and AGENTS.md excluded because they are not knowledge documents), ``common_entry_count``
(must be > 0: zero means the embedded base link silently broke), ``must_read``
(``[{doc_id, title, why}]`` = every base ``rule`` document + this expert's ``must_read: true``
documents + ``kb_policy.must_read_extra``; the kernel copies it into ``taskpack.json``),
``size_gate``/``size_gate_fail`` (thresholds used and any over-limit items — publication already
refused those, this is a receipt), ``docs_link``/``common_link`` (forensics: ``readlink``,
``realpath``, ``st_dev``, ``st_ino``), ``profile_hash``. ``manifest_hash`` is ⛔ inside the file
(a self-referential hash cannot be computed) — it is returned instead.

Raises
------
``KnowledgeError`` and its subclasses — ``KnowledgePathError`` (invalid identifier, path
escaping its root, no workspace resolvable), ``KnowledgeMountError`` (``kb/`` tree dirty so the
hash would match no commit, expert without ``AGENTS.md``, broken embedded base link, invalid
``kb_policy``), ``KnowledgeFreezeError`` (materialization or commit failure). A failed call
rolls back everything it created for that product.

Guarantees and non-goals
------------------------
Idempotent: re-mounting the same product yields identical hashes and the same ``kb_head_commit``.
⛔ Writes ``taskpack.json`` (the kernel owns it, from ``must_read`` + ``manifest_hash``).
⛔ Renders the role dossier (D1: assembly only). ⛔ A publish barrier — mount does not care
whether sessions are in flight; "latest wins" is the session's business (D3).

Internal, ⛔ deep-import from outside this module: ``init`` / ``publish_check`` / ``freeze`` /
``resolve`` stay in ``scripts/`` for the CLI and the optimizer publication path; the
work-order-level assembly of design §2.3 is ``_mount_work_order`` and is unexported until that
interface is decided.
"""
from .scripts._paths import KnowledgeError
from .scripts.mount import mount

__all__ = ['mount', 'KnowledgeError']

PUBLIC_SURFACE = ('mount',)
