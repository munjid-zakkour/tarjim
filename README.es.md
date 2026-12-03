<div align="center">

# Tarjim · ترجِم

**Descarga vídeo con sus subtítulos — bien hecho. Prioriza el árabe, es local y respeta tu privacidad.**

Construido sobre `yt-dlp` + `ffmpeg`. CLI · TUI · interfaz web local. macOS · Linux · Windows.

Apache-2.0 · sin anuncios · sin telemetría por defecto

[English](README.md) · [العربية](README.ar.md) · [简体中文](README.zh-Hans.md) · Español · [Français](README.fr.md) · [Türkçe](README.tr.md) · [Deutsch](README.de.md)

</div>

> Traducción en borrador, pendiente de revisión (needs-review). Estado: versión `2.0.0` publicada — artefactos firmados en GitHub Releases; PyPI/Docker próximamente.

## Por qué

Descargar vídeo con **subtítulos correctos** —sobre todo en **árabe**— es engorroso. Tarjim lo reduce a una sola herramienta, con una interfaz cuidada y siete idiomas.

## Funciones (objetivo v2.0)

- **Fuentes:** más de 1000 sitios vía yt-dlp, listas/canales, HTTP directo, HLS/DASH.
- **Descargas:** selección de formato/calidad, solo audio, pausar/reanudar/cancelar, **reanudar tras reinicio**, lotes, concurrencia, límite de velocidad, reintentos.
- **Modos de borrado:** solo del historial, o del historial **y** del disco (solo dentro de la carpeta de descargas, verificado por ruta real).
- **Subtítulos:** cualquier idioma, incrustar o guardar aparte, SRT/VTT/ASS, modelado ASS para árabe, Whisper local.
- **Acceso:** cookies del navegador (opcional), `cookies.txt`, compatible con proxy/VPN.
- **Interfaces:** CLI, TUI y una interfaz web local (solo 127.0.0.1, protegida con token).
- **Privacidad y seguridad:** sin telemetría por defecto; endurecido contra inyección de comandos, SSRF y path traversal.

## Instalación

Requiere Python ≥ 3.11, más `yt-dlp` y `ffmpeg` en el PATH.

```bash
pipx install tarjim            # tras publicarse — o desde el código:
pip install -e ".[web]"
```

## Inicio rápido

```bash
tarjim get "https://example.com/video" -o ~/Downloads
tarjim list
tarjim web
tarjim doctor
```

## Aviso legal

**Usted es responsable del uso que haga** de la herramienta y de respetar los derechos de los propietarios del contenido y los términos de los sitios. Tarjim no elude DRM ni muros de pago/suscripciones. Véase [DISCLAIMER.md](DISCLAIMER.md).

## Licencia

[Apache-2.0](LICENSE).
