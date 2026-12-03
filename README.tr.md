<div align="center">

# Tarjim · ترجِم

**Videoyu altyazısıyla indir — düzgünce. Arapça öncelikli, yerel öncelikli, gizliliğe saygılı.**

`yt-dlp` + `ffmpeg` üzerine kurulu. CLI · TUI · yerel Web arayüzü. macOS · Linux · Windows.

Apache-2.0 · reklamsız · varsayılan olarak telemetri yok

[English](README.md) · [العربية](README.ar.md) · [简体中文](README.zh-Hans.md) · [Español](README.es.md) · [Français](README.fr.md) · Türkçe · [Deutsch](README.de.md)

</div>

> Çeviri taslaktır, gözden geçirilmeli (needs-review). Durum: `2.0.0` sürümü yayımlandı — GitHub Releases'te imzalı dosyalar; PyPI/Docker yakında.

## Neden

Videoyu **doğru altyazılarla** —özellikle doğru **Arapça** altyazılarla— indirmek zahmetlidir. Tarjim bunu tek bir araçta toplar; sade, özenli bir arayüz ve yedi dil ile.

## Özellikler (v2.0 hedefi)

- **Kaynaklar:** yt-dlp ile 1000'den fazla site, oynatma listeleri/kanallar, doğrudan HTTP, HLS/DASH.
- **İndirmeler:** biçim/kalite seçimi, yalnızca ses, duraklat/sürdür/iptal, **yeniden başlatmadan sonra sürdürme**, toplu, eşzamanlı, hız sınırı, otomatik yeniden deneme.
- **Silme modları:** yalnızca geçmişten veya geçmiş **ve** diskten (yalnızca indirme klasörü içinde, gerçek yol doğrulamasıyla).
- **Altyazılar:** herhangi bir dil, gömülü veya ayrı, SRT/VTT/ASS, Arapça için ASS şekillendirme, yerel Whisper.
- **Erişim:** tarayıcı çerezleri (isteğe bağlı), `cookies.txt`, proxy/VPN uyumlu.
- **Arayüzler:** CLI, TUI ve yerel Web arayüzü (yalnızca 127.0.0.1, belirteçle korumalı).
- **Gizlilik ve güvenlik:** varsayılan telemetri yok; komut enjeksiyonu, SSRF ve yol geçişine karşı sertleştirilmiş.

## Kurulum

Python ≥ 3.11 ve PATH'te `yt-dlp` ile `ffmpeg` gerekir.

```bash
pipx install tarjim            # yayımlandıktan sonra — ya da kaynaktan:
pip install -e ".[web]"
```

## Hızlı başlangıç

```bash
tarjim get "https://example.com/video" -o ~/Downloads
tarjim list
tarjim web
tarjim doctor
```

## Sorumluluk reddi

Aracı **nasıl kullandığınızdan siz sorumlusunuz**; içerik sahiplerinin haklarına ve sitelerin koşullarına uyun. Tarjim DRM'yi aşmaz, ödeme duvarlarını/abonelikleri atlatmaz. Bkz. [DISCLAIMER.md](DISCLAIMER.md).

## Lisans

[Apache-2.0](LICENSE).
