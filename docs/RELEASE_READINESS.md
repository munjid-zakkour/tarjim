# Tarjim — Release Readiness (CHECKPOINT F)

_2026-12-03 · **`2.0.0` released.** Live on GitHub Releases (minisign-signed), PyPI, GHCR, and a Homebrew tap. This document records the Definition-of-Done status at GA and the runbook for the next release._

## Definition of Done — status

| Criterion | Status | Notes |
|---|---|---|
| P0 features implemented | ✅ | Download/subtitles/formats/pause-resume-cancel/delete-modes/proxy/cookies across CLI+TUI+Web. Playlist/course/HLS via yt-dlp. |
| P1 tracked | ✅ | Shipped: subscriptions, batch + concurrency, gallery-dl, recode/remux, live, hwaccel, loudnorm, presets, aria2c, scheduler, SSE, PO-token, Whisper diarization, torrents, bilingual subs, history filters. |
| Zero known high/critical vulns | ✅ | gitleaks/semgrep/trivy/osv clean; H1/H2/M1/M2/L1/L2 closed. F1 (SSRF) only applies to a future exposed server mode. |
| Injection/SSRF/traversal/delete-scope tests incl. fuzzing | ✅ | `tests/test_security.py` + arg-building + engine download tests (engines 87% covered). |
| 7 locales; Arabic reviewed; RTL; a11y | 🟡 | 7 locales present (5 drafts needs-review, via Crowdin later); Arabic reviewed. High-contrast mode (`prefers-contrast`) + keyboard focus ring shipped. RTL Playwright screenshots + axe checks: pending. |
| Light/dark/system themes + accent | 🟡 | Web UI light/dark via `prefers-color-scheme`; high-contrast done; **accent-colour customizer still pending.** |
| Pause/resume/cancel/resume-after-restart; delete modes w/ trash | ✅ | State machine + crash-resume verified; `rm --files` sends to the system **Trash** by default (send2trash), `--permanent` to hard-delete, realpath-confined. |
| Works with no/manual/system proxy + VPN | 🟡 | Proxy passthrough implemented; full documented test matrix still pending. |
| Cookies opt-in, domain-scoped, never logged; Chrome 127+ documented | ✅ | Opt-in; redacted from stored commands; documented in USER_GUIDE/SECURITY. |
| No DRM/paywall-bypass code | ✅ | None anywhere; enforced by policy + PR checklist. |
| All docs exist, accurate, linked | ✅ | README×7, USER_GUIDE, ARCHITECTURE, SECURITY, THREAT_MODEL, SWOT, BUSINESS, HOW_IT_WAS_BUILT, LEGAL, DISCLAIMER, CONTRIBUTING, THIRD_PARTY_NOTICES, CHANGELOG, CODE_OF_CONDUCT. |
| Signed artifacts + SBOM + checksums + attestations | ✅ | `release.yml` builds wheel+sdist, SBOM (CycloneDX), `SHA256SUMS` **minisign-signed + re-verified**, build-provenance attestation. Verified end-to-end for v2.0.0. |
| Cross-platform CI | ✅ | Main repo: ruff + pytest on Linux (3.11/3.12) + Windows + macOS, Actions SHA-pinned. Tap repo: audit + build-from-source + `brew test` on Linux. |

Legend: ✅ done · 🟡 partial / follow-up.

## Published channels (v2.0.0)

- **GitHub Releases:** tag `v2.0.0` — signed `SHA256SUMS` + `.minisig`, SBOM, provenance.
- **PyPI:** `pip install tarjim` (OIDC Trusted Publishing, no stored token).
- **GHCR:** `ghcr.io/munjid-zakkour/tarjim:2.0.0` and `:latest`.
- **Homebrew:** `brew install munjid-zakkour/tarjim/tarjim` (tap CI build-tests the formula).

## Release runbook (next version)

See [PUBLISHING.md](PUBLISHING.md): bump version + changelog → push tag (signed GitHub Release) → dispatch `publish-pypi.yml` and `ghcr.yml` → bump the Homebrew formula.

## Follow-ups after GA

- Native-speaker review of the 5 draft locales (Crowdin).
- Accent-colour customizer; RTL Playwright screenshots + axe a11y checks.
- Documented proxy/VPN test matrix.
- Keep a durable backup of the minisign private key (needed to sign future releases).

## Not done on purpose
PyPI/GHCR publishing is **not** wired into the tag workflow — each reaches a public registry only via a separate, deliberate `workflow_dispatch`.
