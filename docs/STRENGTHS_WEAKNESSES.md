# Tarjim — Strengths & Weaknesses (SWOT)

_2026-12-02 · honest self-assessment vs OmniGet, VidBee, Arroxy, Parabolic, cobalt._

## Strengths
- **Best-in-class Arabic subtitles** (ASS `shaping=complex`, dual subs) — a genuine differentiator few tools handle well.
- **Local-first & private:** no ads, no telemetry by default, nothing stored server-side.
- **Security-by-design, tested:** command-injection, DNS-rebinding, path-traversal and delete-scope defenses with fuzz tests; 6/7 audit findings closed in code.
- **Three interfaces from one core** (CLI, TUI, Web) + optional self-host sync — breadth most GUI tools lack.
- **Tiny trust surface:** zero-dependency security/core; engines are external, pinned, SHA-verified.

## Weaknesses
- **Engine dependency:** relies on yt-dlp/ffmpeg; site breakage and upstream risk are inherited.
- **Young rebuild:** v2.0 is in progress; some P1 features (SponsorBlock, live recording, subscriptions, torrents) and the TUI are not done yet.
- **Translations:** 5 of 7 locales are machine-drafted (`needs-review`); Arabic reviewed with the maintainer, the rest pending community review.
- **No native installers yet** (Tauri deferred); current distribution is pip/pipx + a CLI image.

## Opportunities
- **Arabic/MENA audience** underserved by polished, private downloaders.
- **AI subtitle workflows** (local Whisper, bring-your-own-key translation/summary) building on the subtitle heritage.
- **Self-host niche** (cobalt/MeTube style) using the same core.

## Threats
- **Platform breakage** and anti-bot measures (mitigated by PO-token support on the roadmap).
- **Repository takedown** pressure (mitigated by a clear legal stance, no infringing samples, neutral wording).
- **Competitor momentum** (OmniGet et al. are GPL and active) — parity must be clean-room.

## vs. competitors (quick read)
| | Tarjim | OmniGet | cobalt | Parabolic |
|---|---|---|---|---|
| Arabic subtitles | ★★★ | ★ | ★ | ★★ |
| Local-first / private | ★★★ | ★★ | ★★ (server) | ★★★ |
| Interfaces | CLI+TUI+Web | GUI | Web/API | GUI |
| Maturity (today) | ★ (rebuild) | ★★★ | ★★★ | ★★★ |
