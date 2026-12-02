# Tarjim — Business Document

_Draft v0.1 · 2026-12-02 · supersedes nothing (first version)_

> Licence, final name, and the locked P0/P1 list are confirmed at later checkpoints (B, D). This document frames the product.

## 1. Problem statement

Downloading online video **with correct subtitles** — and especially **correct Arabic subtitles** — is painful. Doing it by hand means wrestling yt-dlp flags, discovering MP4 only accepts `mov_text`, converting SRT→ASS, and knowing that ffmpeg's `subtitles` filter breaks Arabic letter-joining while only the `ass` filter with `shaping=complex` fixes it. Existing GUI downloaders are either closed-source, ad-supported, telemetry-heavy, weak on Arabic/RTL, or fragile on unstable networks.

Tarjim collapses this into one tool that is **Arabic-first, local-first, private, and reliable on bad connections**.

## 2. Personas

- **The researcher / journalist** archiving evidence before it disappears; needs reliable capture, metadata, and resumable downloads.
- **The educator / student** saving lectures and courses (that they may legitimately access) with accurate, readable subtitles — often Arabic.
- **The creator** downloading their *own* uploads in full quality.
- **The Arabic-speaking user on an unstable network** (e.g. in Syria/MENA) who needs pause/resume that survives drops, proxy/VPN flexibility, and a UI that respects RTL and Arabic typography.

## 3. Value proposition & positioning

**Open-source · local-first · privacy-respecting · no ads · no telemetry by default · best-in-class Arabic subtitles.**

| vs. | Their gap | Tarjim |
|---|---|---|
| Closed GUI downloaders | ads, telemetry, closed | FOSS, no ads, no telemetry by default |
| cobalt / web services | server-side, no local library | local-first, optional self-host |
| OmniGet / generic tools | weak Arabic/RTL + subtitle burning | Arabic ASS shaping, dual subs, Whisper |
| Raw yt-dlp | expert-only CLI | CLI + TUI + polished Web UI, 7 languages |

## 4. Non-goals (hard line — not revisited)

- **No DRM circumvention** (Widevine/PlayReady/FairPlay, CDM keys, decryption helpers).
- **No paywall / subscription / "premium unlock" / payment bypass.**
- **No bundled, shared, or harvested credentials/cookies.**

If content is DRM-protected or needs a subscription the user lacks, detect it, skip it, and explain clearly (localized).

## 5. Licensing strategy

Decided at **CHECKPOINT D**. Candidates: MIT (max reuse), Apache-2.0 (patent grant), GPL-3.0 (copyleft; required only if we ever reuse GPL code — OmniGet/LibreGet are GPL-3.0, so parity is a **clean-room reimplementation from public feature descriptions**, never code copying).

## 6. Sustainability

- Primary: donations / GitHub Sponsors (FUNDING.yml, if approved).
- Optional later: a **paid hosted sync** service (the self-hostable server stays free). Media is never stored server-side; synced payloads are E2E-encrypted.
- No ads, ever. No selling data.

## 7. Risks & mitigations

| Risk | Mitigation |
|---|---|
| **Platform breakage** (sites change) | Pin yt-dlp, user-controlled engine update with rollback, per-extractor success tracking. |
| **Engine dependency** (yt-dlp/ffmpeg) | Adapter layer; verify engine binaries by SHA-256; direct-HTTP fallback downloader. |
| **Maintenance load** | Small, well-tested core; CI gates; clean-room parity rather than feature sprawl. |
| **Repository takedown** | Relaxed-but-clear LEGAL/DISCLAIMER; no infringing media in repo; no "rip/bypass/unlock" wording. |
| **Region constraints (Syria)** | Verify GitHub / registrar / package-registry / code-signing availability for MK's account before any publish (Checkpoint F). |

## 8. KPIs

- **Crash-free run rate** ≥ 99%.
- **Median time-to-first-byte** per download.
- **Success rate per extractor** (tracked, surfaced in `doctor`).
- **Resume reliability**: % of interrupted jobs that resume cleanly after restart.
- Community: GitHub stars, release cadence, translation completeness per locale.

## 9. Roadmap

- **v2.0 (MVP):** Option-2 core; CLI + TUI + local Web UI; P0 feature set (download/subtitles/formats/pause-resume-cancel/delete-modes/proxy/cookies opt-in); 7 languages; security hardening (H1/M1/M2 fixed); signed-ready packaging.
- **v2.1:** P1 features (SponsorBlock, scheduler, live recording, RSS/channel subscriptions, PO-token, bilingual subs + local Whisper with speaker labels, built-in player, self-host server mode).
- **v3:** P2 (plugin system, local MCP server for AI agents, transcript full-text search + AI summary BYO-key, LAN transfer, Flutter mobile client via the sync API, Tauri native installers if not already shipped).
