# Tarjim — Release Readiness (CHECKPOINT F)

_2026-12-02 · `2.0.0-dev`. **Nothing has been published.** This document is the pre-release checklist and the release runbook._

## Definition of Done — status

| Criterion | Status | Notes |
|---|---|---|
| P0 features implemented | 🟡 mostly | Core download/subtitles/formats/pause-resume-cancel/delete-modes/proxy/cookies/CLI+TUI+Web done. Playlist/course/HLS handled by yt-dlp; a few P0 polish items remain. |
| P1 tracked | 🟡 | Many P1 done (subscriptions, batch, gallery-dl, recode/remux, live, hwaccel, loudnorm, presets). Remaining (PO-token, Whisper diarization, torrents) to be GitHub issues. |
| Zero known high/critical vulns | ✅ | gitleaks/semgrep/trivy/osv clean; H1/H2/M1/M2/L1/L2 closed. F1 (SSRF) only applies to a future exposed server mode. |
| Injection/SSRF/traversal/delete-scope tests incl. fuzzing | ✅ | `tests/test_security.py` + arg-building tests. |
| 7 locales; Arabic reviewed; RTL; a11y | 🟡 | 7 locales present (5 drafts needs-review); Arabic reviewed with maintainer. Parity test guards drift. RTL Playwright screenshots + axe checks: pending. |
| Light/dark/system themes + accent | 🟡 | Web UI light/dark via `prefers-color-scheme`; accent customizer pending. |
| Pause/resume/cancel/resume-after-restart; delete modes w/ trash | 🟡 | State machine + resume verified; file-delete is root-confined. **Trash (send2trash) not yet wired** — deletes are permanent-within-root; add trash before GA. |
| Works with no/manual/system proxy + VPN | 🟡 | Proxy passthrough implemented; full documented test matrix pending. |
| Cookies opt-in, domain-scoped, never logged; Chrome 127+ documented | ✅ | Opt-in; redacted from stored commands; documented in USER_GUIDE/SECURITY. |
| No DRM/paywall-bypass code | ✅ | None anywhere; enforced by policy + PR checklist. |
| All docs exist, accurate, linked | ✅ | README×7, USER_GUIDE, ARCHITECTURE, SECURITY, THREAT_MODEL, SWOT, BUSINESS, HOW_IT_WAS_BUILT, LEGAL, DISCLAIMER, CONTRIBUTING, THIRD_PARTY_NOTICES, CHANGELOG, CODE_OF_CONDUCT. |
| Signed artifacts + SBOM + checksums + attestations | 🟡 ready | Package builds; SBOM (CycloneDX) + SHA256SUMS generate locally; `release.yml` produces them + provenance attestation on tag. **Signing needs a key (below).** |
| Cross-platform CI | ✅ | ruff + pytest on Linux (3.11/3.12) + Windows + macOS; Actions SHA-pinned. |

Legend: ✅ done · 🟡 partial/ready-pending-input.

## Release runbook (when you choose to publish)

1. Finalize the version in `tarjim/__init__.py` and `CHANGELOG.md`.
2. Create the GitHub repo and push (your decision — see approvals below).
3. Push a tag `vX.Y.Z`. `release.yml` then: builds wheel+sdist, generates `sbom.cdx.json` + `SHA256SUMS`, signs them if a key is configured, attaches a **build-provenance attestation**, and creates the GitHub Release with all artifacts.
4. (Optional, separate decision) publish to PyPI / Docker / Homebrew / winget / Flathub.

## Needs your action before any publish

- **Approval to publish.** Standing instruction honored: nothing is pushed/released without your explicit go-ahead.
- **Accounts & names:** GitHub org (`tarjimhq` is free), PyPI/crates names (free as of 2026-12-02 — not reserved), domains (`tarjim.io`/`.sh` free).
- **Signing keys:** generate a **minisign** key (`minisign -G`) and add the secret `MINISIGN_SECRET_KEY`; publish the public key in the repo. (Or cosign/Sigstore.)
- **Code-signing certs** (optional): Windows (Authenticode) and macOS (Developer ID + notarization) for native installers — document unsigned-install steps otherwise.
- **Region check (Syria):** verify GitHub Releases, PyPI, the registrar and any code-signing CA are usable from your account before relying on them.

## Not done on purpose
PyPI/Docker auto-publish is **not** wired into the tag workflow, so an artifact can never reach a public registry without a separate, deliberate step.
