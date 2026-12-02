# Security Policy

## Supported versions

Tarjim is pre-release (`2.0.0-dev`). Security fixes target the latest `main`/`rebuild` branch until the first tagged release.

## Reporting a vulnerability

Please report privately via **GitHub Security Advisories** (the repository's *Security → Report a vulnerability*). Do not open a public issue for a vulnerability. We aim to acknowledge within a few days.

## Design posture

- **No telemetry by default.** Any future crash reporting is opt-in and scrubbed.
- **Local-first.** The Web UI binds to `127.0.0.1` only unless you explicitly pass `--allow-lan` (which also requires `--password`).
- **Least privilege.** Zero-dependency security core; engine subprocesses run with argument arrays only.

## Controls (mapped to OWASP Top 10)

| Risk | Control | Where |
|---|---|---|
| **A03 Injection** (command/argument) | Argument arrays only (no shell); URLs validated and may not start with `-`; `--` before every positional URL; scheme allowlist. | `tarjim/security/argguard.py` |
| **A10 SSRF** (server mode) | Planned: block private/loopback/link-local/metadata ranges after DNS and on redirects. | `tarjim/security/ssrf.py` (tracked) |
| **A01 Broken Access Control** (Web) | Per-session token (constant-time compare); Host/Origin must be loopback (DNS-rebinding defense); non-local bind requires a password. | `tarjim/api/server.py` |
| **A05 Misconfiguration** | Strict CSP (no inline scripts), `X-Frame-Options`, `nosniff`, `Referrer-Policy`; non-root container + HEALTHCHECK. | `tarjim/api/server.py`, `Dockerfile` |
| Path traversal / unsafe delete | Filename sanitizer (reserved names, trailing dots, bidi U+202E, NFC); realpath-inside-root for writes/deletes. | `tarjim/security/sanitize.py`, `paths.py` |
| **A06 Vulnerable components** | Lockfile-pinned CI, `osv-scanner`, Actions pinned by SHA; engine binaries verified by SHA-256 before use. | CI, `engines/` |

The URL/filename sanitizers and the delete-scope logic are covered by property-based **fuzz tests** (`tests/test_security.py`). See the full [threat model](docs/security/THREAT_MODEL.md).

## Hard line (not implemented, by design)

No DRM circumvention, no paywall/subscription bypass, no bundled/shared/harvested credentials or cookies. DRM-protected or subscription-gated content is detected, skipped, and explained.
