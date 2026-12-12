# Security Policy

## Authorized Use Only

Plumb is a security research orchestration framework designed exclusively for **authorized testing against software artifacts you own or have explicit permission to evaluate**, deployed inside **isolated private lab environments**.

- Never run Plumb against unauthorized third-party systems, public infrastructure, or production services.
- Keep all local configurations (`plumb.json`), API keys, SSH credentials, lab databases, raw evidence, and private research reports strictly local; never commit them to public repositories.
- Users are solely responsible for complying with applicable laws, contractual scopes, and responsible disclosure practices in their jurisdiction.

## Reporting a Vulnerability in Plumb

If you discover a security issue in Plumb itself (for example, sandbox escape in workspace/tool boundaries, credential leakage, or unsafe SSH/path handling), please report it privately rather than opening a public GitHub issue:

- **GitHub Private Vulnerability Reporting**: Use the **Security → Advisories → Report a vulnerability** flow in this repository.
- **Email**: Send details and reproduction steps to `contact@0day-rubbish.com`.

We aim to acknowledge reports within 72 hours and coordinate remediation promptly.
