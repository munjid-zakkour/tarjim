# Security Policy

## Supported versions

Tarjim `2.0.0` is released. Security fixes target the latest `2.0.x` and `main`.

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
| **A06 Vulnerable components** | `pip-audit` on every pull request and weekly; Actions pinned by SHA; the yt-dlp and ffmpeg bundled in the installers are verified by SHA-256 at build time. Python dependencies have minimum versions, not a lockfile. | `.github/workflows/audit.yml`, `packaging/build.py` |

The URL/filename sanitizers and the delete-scope logic are covered by property-based **fuzz tests** (`tests/test_security.py`). See the full [threat model](docs/security/THREAT_MODEL.md).

## Verifying a release

Each tagged release ships a `SHA256SUMS` file covering every artifact (wheel, sdist, SBOM), signed with [minisign](https://jedisct1.github.io/minisign/) as `SHA256SUMS.minisig`. The public key is [`minisign.pub`](minisign.pub) in this repository.

Download the release files plus `SHA256SUMS`, `SHA256SUMS.minisig`, and `minisign.pub` into one folder, then:

```bash
# one-liner
minisign -Vm SHA256SUMS -p minisign.pub && sha256sum -c SHA256SUMS

# or, from a checkout
scripts/verify-release.sh /path/to/downloaded/release
```

A good signature means the checksums are authentic; `sha256sum -c` then proves each file matches. If either step fails, **do not use the files**.

### Maintainer: one-time key setup

Signing is dormant until a key is configured — the release still builds, just unsigned. To enable it:

```bash
minisign -G -W -s minisign.key -p minisign.pub   # -W = no password (required for CI)
```

1. Commit `minisign.pub` to the repo root (public — safe to share).
2. Keep `minisign.key` offline and secret (never commit it).
3. Add its contents as the GitHub Actions secret `MINISIGN_SECRET_KEY` (*Settings → Secrets and variables → Actions*).

The release workflow then signs `SHA256SUMS`, re-verifies the signature against `minisign.pub` (failing the release if it doesn't match), and attaches `SHA256SUMS.minisig`.

## Hard line (not implemented, by design)

No DRM circumvention, no paywall/subscription bypass, no bundled/shared/harvested credentials or cookies. DRM-protected or subscription-gated content is detected, skipped, and explained.
