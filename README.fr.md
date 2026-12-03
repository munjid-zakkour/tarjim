<div align="center">

# Tarjim · ترجِم

**Téléchargez la vidéo avec ses sous-titres — proprement. Priorité à l'arabe, local d'abord, respectueux de la vie privée.**

Fondé sur `yt-dlp` + `ffmpeg`. CLI · TUI · interface web locale. macOS · Linux · Windows.

Apache-2.0 · sans pub · sans télémétrie par défaut

[English](README.md) · [العربية](README.ar.md) · [简体中文](README.zh-Hans.md) · [Español](README.es.md) · Français · [Türkçe](README.tr.md) · [Deutsch](README.de.md)

</div>

> Traduction en brouillon, à relire (needs-review). État : version `2.0.0` publiée — artefacts signés sur les Releases GitHub ; PyPI/Docker à venir.

## Pourquoi

Télécharger une vidéo avec des **sous-titres corrects** — surtout en **arabe** — est pénible. Tarjim réunit tout cela en un seul outil, avec une interface soignée et sept langues.

## Fonctionnalités (cible v2.0)

- **Sources :** plus de 1000 sites via yt-dlp, playlists/chaînes, HTTP direct, HLS/DASH.
- **Téléchargements :** choix du format/qualité, audio seul, pause/reprise/annulation, **reprise après redémarrage**, lots, concurrence, limite de débit, nouvelles tentatives.
- **Modes de suppression :** de l'historique seul, ou de l'historique **et** du disque (uniquement dans le dossier de téléchargement, vérifié par chemin réel).
- **Sous-titres :** toute langue, incrustés ou séparés, SRT/VTT/ASS, mise en forme ASS pour l'arabe, Whisper local.
- **Accès :** cookies du navigateur (optionnel), `cookies.txt`, compatible proxy/VPN.
- **Interfaces :** CLI, TUI et une interface web locale (127.0.0.1 uniquement, protégée par jeton).
- **Vie privée et sécurité :** aucune télémétrie par défaut ; durci contre l'injection de commandes, le SSRF et la traversée de chemin.

## Installation

Nécessite Python ≥ 3.11, plus `yt-dlp` et `ffmpeg` dans le PATH.

```bash
pipx install tarjim            # après publication — ou depuis les sources :
pip install -e ".[web]"
```

## Démarrage rapide

```bash
tarjim get "https://example.com/video" -o ~/Downloads
tarjim list
tarjim web
tarjim doctor
```

## Avertissement

**Vous êtes responsable de l'usage** que vous faites de l'outil et du respect des droits des ayants droit et des conditions des sites. Tarjim ne contourne ni les DRM ni les paywalls/abonnements. Voir [DISCLAIMER.md](DISCLAIMER.md).

## Licence

[Apache-2.0](LICENSE).
