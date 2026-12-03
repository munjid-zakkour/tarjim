<div align="center">

# Tarjim · ترجِم

**Lade Video mit Untertiteln herunter — richtig gemacht. Arabisch zuerst, lokal zuerst, datenschutzfreundlich.**

Basiert auf `yt-dlp` + `ffmpeg`. CLI · TUI · lokale Weboberfläche. macOS · Linux · Windows.

Apache-2.0 · keine Werbung · standardmäßig keine Telemetrie

[English](README.md) · [العربية](README.ar.md) · [简体中文](README.zh-Hans.md) · [Español](README.es.md) · [Français](README.fr.md) · [Türkçe](README.tr.md) · Deutsch

</div>

> Übersetzung ist ein Entwurf, bitte prüfen (needs-review). Status: Version `2.0.0` veröffentlicht — signierte Artefakte in den GitHub Releases; PyPI/Docker folgen.

## Warum

Video mit **korrekten Untertiteln** herunterzuladen — besonders korrektes **Arabisch** — ist mühsam. Tarjim bündelt das in einem Werkzeug, mit einer ruhigen, sorgfältigen Oberfläche und sieben Sprachen.

## Funktionen (Ziel v2.0)

- **Quellen:** 1000+ Seiten über yt-dlp, Playlists/Kanäle, direktes HTTP, HLS/DASH.
- **Downloads:** Format-/Qualitätswahl, nur Audio, Pause/Fortsetzen/Abbrechen, **Fortsetzen nach Neustart**, Stapel, parallel, Ratenbegrenzung, automatische Wiederholung.
- **Lösch-Modi:** nur aus dem Verlauf oder aus Verlauf **und** Datenträger (nur innerhalb des Download-Ordners, per Realpath geprüft).
- **Untertitel:** jede Sprache, eingebettet oder separat, SRT/VTT/ASS, ASS-Shaping für Arabisch, lokales Whisper.
- **Zugriff:** Browser-Cookies (optional), `cookies.txt`, Proxy-/VPN-tauglich.
- **Oberflächen:** CLI, TUI und eine lokale Weboberfläche (nur 127.0.0.1, token-geschützt).
- **Datenschutz & Sicherheit:** standardmäßig keine Telemetrie; gehärtet gegen Command-Injection, SSRF und Path-Traversal.

## Installation

Benötigt Python ≥ 3.11 sowie `yt-dlp` und `ffmpeg` im PATH.

```bash
pipx install tarjim            # nach Veröffentlichung — oder aus dem Quellcode:
pip install -e ".[web]"
```

## Schnellstart

```bash
tarjim get "https://example.com/video" -o ~/Downloads
tarjim list
tarjim web
tarjim doctor
```

## Haftungsausschluss

**Sie sind für die Nutzung verantwortlich** und dafür, die Rechte der Inhaber und die Bedingungen der Seiten zu achten. Tarjim umgeht weder DRM noch Bezahlschranken/Abos. Siehe [DISCLAIMER.md](DISCLAIMER.md).

## Lizenz

[Apache-2.0](LICENSE).
