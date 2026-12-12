"""CLI entrypoint for the control plane (docs/06 §4 P3) — a thin shell over ``PlumbService``.

``plumb <subcommand>`` (status / plan / approve / reject / stop / inject-note / report) is stdlib
``argparse`` only (zero runtime dependencies, docs/06 §4 P3): it parses argv, calls the one service
operation, and prints the result as JSON. All orchestration lives in ``plumb.service``; this package
adds no behavior of its own.
"""
