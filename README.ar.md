<div align="center" dir="rtl">

# ترجِم · Tarjim

**نزّل الفيديو مع ترجماته — بإتقان. عربيٌّ أولًا، محليٌّ أولًا، يحترم خصوصيتك.**

مبنيّ على `yt-dlp` + `ffmpeg`. سطر أوامر · واجهة طرفية · واجهة ويب محلية. ماك · لينكس · ويندوز.

رخصة Apache-2.0 · بلا إعلانات · بلا تتبُّع افتراضيًّا

[English](README.md) · العربية · [简体中文](README.zh-Hans.md) · [Español](README.es.md) · [Français](README.fr.md) · [Türkçe](README.tr.md) · [Deutsch](README.de.md)

</div>

---

> **الحالة:** صدر الإصدار `2.0.0` — ملفّات موقّعة على [إصدارات GitHub](https://github.com/munjid-zakkour/tarjim/releases/tag/v2.0.0) (تحقَّق بـ[`minisign`](SECURITY.md#verifying-a-release))، وعلى [PyPI](https://pypi.org/project/tarjim/)، وكحاوية على [GHCR](https://github.com/munjid-zakkour/tarjim/pkgs/container/tarjim).

## لماذا

تنزيل الفيديو **مع ترجمات صحيحة** — خصوصًا **العربية** — متعب: ضبط خيارات yt-dlp، وأن MP4 لا يقبل إلا `mov_text`، وتحويل SRT إلى ASS، وأن مُرشِّح `subtitles` في ffmpeg يكسر وصل الحروف العربية بينما يُصلحه فقط مُرشِّح `ass` مع `shaping=complex`. يجمع ترجِم ذلك كلّه في أداة واحدة، بواجهة أنيقة هادئة وسبع لغات.

## الميزات (هدف v2.0)

- **المصادر:** 1000+ موقع عبر yt-dlp، قوائم/قنوات، HTTP مباشر، HLS/DASH.
- **التنزيل:** اختيار الصيغة/الجودة، صوت فقط، إيقاف/استئناف/إلغاء، **استئناف بعد إعادة التشغيل**، دفعات، تنزيل متوازٍ، حدّ سرعة، إعادة محاولة، تخطّي المُنزَّل.
- **أنماط الحذف:** من السجلّ فقط، أو من السجلّ **والقرص** — ولا تُحذف الملفات إلا داخل مجلّد التنزيل (بفحص realpath).
- **الترجمات (إرث ترجِم):** أي لغة، محروقة أو منفصلة، SRT/VTT/ASS، تشكيل ASS للعربية، ترجمة مزدوجة، Whisper محلي (بلا إنترنت).
- **الوصول:** كوكيز من المتصفّح (اختياري)، `cookies.txt`، متوافق مع البروكسي/VPN.
- **الواجهات:** سطر أوامر، واجهة طرفية، وواجهة ويب محلية (127.0.0.1 فقط، محميّة بتوكن).
- **7 لغات:** الإنجليزية، العربية، الصينية، الإسبانية، الفرنسية، التركية، الألمانية. دعم RTL كامل.
- **الخصوصية والأمان:** بلا تتبُّع افتراضيًّا؛ محصّن ضد حقن الأوامر وSSRF واجتياز المسارات.

## التثبيت

يتطلّب `yt-dlp` و`ffmpeg` في مسار النظام (وPython ≥ 3.11 لطريقتَي pip/pipx).

```bash
pipx install tarjim                           # مُستحسَن
pip install "tarjim[web]"                     # يشمل واجهة الويب المحلية
brew install munjid-zakkour/tarjim/tarjim     # macOS / Linux
```

**استخدمه دون تثبيت** — بلا `pip install` وبلا بيئة افتراضية تُفعّلها. يبني `uvx`/`pipx run` ترجِم
ويشغّله في بيئة مؤقّتة فوراً (يلزم Python ≥ 3.11 و`yt-dlp`/`ffmpeg`):

```bash
uvx --from "tarjim[web]" tarjim web           # واجهة الويب، تُفتح في متصفّحك
uvx --from tarjim tarjim get "الرابط" --burn  # أو أيّ أمر في سطر الأوامر
pipx run --spec "tarjim[web]" tarjim web      # نفسه عبر pipx
```

تُفتح واجهة الويب على `http://127.0.0.1:<المنفذ>` (محليًّا فقط، مع توكن وصول في الرابط). أضِف `--port 8765` لرابط ثابت.

> يعتمد ترجِم على `yt-dlp` و`ffmpeg` وحزم `typer`/`fastapi`، فهو — بخلاف سكربت يعتمد المكتبة القياسية
> وحدها — ليس ملفّاً واحداً تنسخه؛ و`uvx` هو المكافئ: أمر واحد دون أيّ تثبيت.

> **`uvx` يُشغّل النسخة المنشورة.** أمر `uvx --from "tarjim[web]" …` و`pipx run` يجلبان الإصدار من PyPI —
> ولا يَريان تغييراتك المحلية غير المنشورة في نسخة عمل محلية.

### تشغيل شيفرتك المحلية من أي مكان

تطوّر ترجِم وتريد الأمر `tarjim` بتعديلاتك متاحاً في كل مجلد؟ ثبّته مرة واحدة كأداة **editable** —
يقرأ شجرة عملك، فتظهر التغييرات في التشغيل التالي (والشيفرة المُقدَّمة تعكس الفرع المُفعَّل في git):

```bash
uv tool install --editable "/path/to/tarjim[web]"   # ‏`tarjim` الآن في مسارك، من المصدر
tarjim web -o ~/Downloads                            # شغّله من أي مجلد
```

يحدّد `-o ~/Downloads` مجلد الحفظ (وإلا فالمجلد الحالي). حدّثه لاحقاً بـ`uv tool upgrade tarjim`،
أو أزله بـ`uv tool uninstall tarjim`.

### الحذف

```bash
pipx uninstall tarjim                                        # إن ثُبِّت بـ pipx
pip uninstall tarjim                                         # إن ثُبِّت بـ pip
brew uninstall tarjim && brew untap munjid-zakkour/tarjim    # إن ثُبِّت بـ Homebrew
```

ولحذف السجلّ والإعدادات المحفوظة أيضًا:

```bash
rm -rf "$HOME/Library/Application Support/tarjim"   # macOS
rm -rf "$HOME/.local/share/tarjim"                  # Linux
# ويندوز: احذف %APPDATA%\tarjim
```

## بداية سريعة

```bash
tarjim get "https://example.com/video" -o ~/Downloads
tarjim get "الرابط" --audio              # صوت فقط
tarjim get "الرابط" --burn               # حرق الترجمة العربية داخل الفيديو (تشكيل صحيح)
tarjim get "الرابط" --dual-burn ar+en    # حرق لغتين (العربية أسفل، الإنجليزية أعلى)
tarjim playlist "الرابط" --limit 10      # تنزيل قائمة تشغيل/قناة كاملة (أول 10)
tarjim get "الرابط" --dry-run            # طباعة أمر التنزيل دون تشغيله
tarjim list                              # تنزيلاتك
tarjim resume                            # استئناف المهام المتوقّفة
tarjim web                               # فتح واجهة الويب المحلية
tarjim doctor                            # فحص yt-dlp / ffmpeg
```

## إخلاء المسؤولية

ترجِم أداة تنزيل عامة. **أنت مسؤول عن طريقة استخدامك لها** وعن احترام حقوق أصحاب المحتوى وشروط المواقع. لا يكسر ترجِم حماية DRM ولا يتجاوز الاشتراكات/الدفع. انظر [DISCLAIMER.md](DISCLAIMER.md).

## الرخصة

[Apache-2.0](LICENSE).
