# Publishing Tarjim — runbook

> **Status (2026-12-03):** `2.0.0` is **published**. Repo: <https://github.com/munjid-zakkour/tarjim>.
> Live on: GitHub Releases (minisign-signed), PyPI, GHCR, and a Homebrew tap.
> This document is the runbook for cutting the **next** release.

## Where 2.0.0 lives

| Channel | Location |
|---|---|
| Source + Releases | `github.com/munjid-zakkour/tarjim` (tag `v2.0.0`, signed `SHA256SUMS` + SBOM + provenance) |
| PyPI | `pip install tarjim` → <https://pypi.org/project/tarjim/> |
| Container | `ghcr.io/munjid-zakkour/tarjim:2.0.0` (and `:latest`) |
| Homebrew | `brew install munjid-zakkour/tarjim/tarjim` (tap: `munjid-zakkour/homebrew-tarjim`, build-tested in CI) |

## Signing

Release checksums are signed with **minisign** in `release.yml` and re-verified against `minisign.pub` (committed) before the release is created. The private key lives locally and as the Actions secret `MINISIGN_SECRET_KEY`. Public key fingerprint:

```
RWTe4Z4JUJ8UEFQjTtHSfthYKQGoZI4pYWlYiLrtPELHFqjd/rnVjr+0
```

Users verify a download with `scripts/verify-release.sh` or `minisign -Vm SHA256SUMS -p minisign.pub && sha256sum -c SHA256SUMS` (see SECURITY.md → *Verifying a release*).

## Cutting the next release (e.g. 2.0.1 / 2.1.0)

1. **Version + changelog:** bump `__version__` in `tarjim/__init__.py` and add a `## [X.Y.Z]` section to `CHANGELOG.md`. Commit to `main`.
2. **Tag → signed GitHub Release:**
   ```bash
   git tag -a vX.Y.Z -m "Tarjim X.Y.Z" && git push origin vX.Y.Z
   ```
   `release.yml` builds wheel+sdist, generates `sbom.cdx.json` + `SHA256SUMS`, **signs + re-verifies** them, attaches a build-provenance attestation, and creates the GitHub Release. (A release created by `GITHUB_TOKEN` does **not** auto-trigger the registry workflows below — they are dispatched deliberately.)
3. **PyPI** (OIDC Trusted Publishing, no token):
   ```bash
   gh workflow run publish-pypi.yml --ref vX.Y.Z
   ```
   A PyPI version is **irreversible** — it can never be re-uploaded, only superseded.
4. **GHCR** (built-in `GITHUB_TOKEN`):
   ```bash
   gh workflow run ghcr.yml --ref vX.Y.Z
   ```
5. **Homebrew tap:** in `munjid-zakkour/homebrew-tarjim`, update `Formula/tarjim.rb` `url`+`sha256` to the new sdist and regenerate resources (`brew update-python-resources`); push. CI there audits + builds + tests the formula.

## What is never done without an explicit, per-step go-ahead

Pushing a tag, dispatching a registry publish, or anything outward-facing. PyPI/GHCR publishing is **not** wired to the tag — each is a separate, deliberate dispatch.
