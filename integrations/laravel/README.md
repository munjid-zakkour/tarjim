# ترجِم × Laravel + Filament — لوحة تحكم

ملفات جاهزة تحوّل ترجِم إلى لوحة تحكم داخل مشروع Laravel: تضيف الروابط من المتصفح،
وتُنفَّذ المهام في طابور Laravel في الخلفية، وتتابع الحالة والنتائج حيّة.
(منقولة من لوحة vidsub ومحدَّثة لواجهة Filament 4/5.)

*Laravel + Filament panel for Tarjim: add links in the browser, jobs run on the Laravel
queue, live status table. Ported from vidsub's panel; Filament 4/5 API.*

## الملفات

```
app/Services/TarjimService.php                          غلاف حول أمر tarjim (يستهلك --json)
app/Models/VideoJob.php                                 النموذج + الحالات + خيارات ترجِم
app/Jobs/ProcessVideoJob.php                            مهمة الطابور (المهلة من TARJIM_TIMEOUT)
app/Filament/Resources/VideoJobResource.php             المورد: نموذج الإدخال + الجدول
app/Filament/Resources/VideoJobResource/Pages/*.php     صفحات القائمة/الإنشاء/التعديل
database/migrations/*_create_video_jobs_table.php       الجدول
config/tarjim.php                                       المسار والمخرجات والمهلة
resources/views/filament/video-job-error.blade.php      تفاصيل الفشل أو التحذير
tests/run.php                                           اختبار TarjimService بلا Laravel
```

## التركيب

**1) انسخ المجلدات** `app` و`config` و`database` و`resources` فوق مشروع Laravel 11+
مع Filament 4 أو 5 (المسارات مطابقة للمعيار).

**2) الإعدادات** في `.env`:
```env
TARJIM_BINARY=/Users/you/.local/bin/tarjim
TARJIM_OUTPUT_DIR=/Users/you/Movies/tarjim
TARJIM_TIMEOUT=7200
QUEUE_CONNECTION=database
# اختياري: ترجمة أدق بـ Claude لتوليد الترجمات (وإلا Argos بلا إنترنت)
ANTHROPIC_API_KEY=...
```
> استخدم **المسار المطلق** لأمر ترجِم (`which tarjim`): عمّال الطابور يعملون غالبًا بـ
> PATH مختصر. وعلى Mac يعمل تطبيق سطح المكتب كأداة أيضًا:
> `TARJIM_BINARY=/Applications/Tarjim.app/Contents/MacOS/Tarjim`.

**3) الترحيل والتشغيل:**
```bash
php artisan migrate
php artisan queue:table && php artisan migrate   # إن لم يكن جدول الطابور موجودًا
php artisan queue:work --timeout=7200 --tries=2
```
> `--timeout` **يجب** أن يساوي `TARJIM_TIMEOUT` أو يتجاوزه، وإلا قتل العامل مهمة
> سليمة أثناء الترميز.

**4) تحقق من الاتصال** قبل أول مهمة:
```php
app(\App\Services\TarjimService::class)->version();   // "tarjim 2.0.0"
app(\App\Services\TarjimService::class)->doctor();    // تقرير الأدوات
```

## ما تفعله اللوحة

- **إضافة رابط** مع اسم الإخراج والإعداد المسبق والوضع واللغات والزوج المدموج وسقف الدقة
  والإزاحة والترميز بالعتاد — والمهمة تُرسل للطابور **فور الحفظ** (الروابط الموقّعة تنتهي بسرعة).
- **الترجمات الخارجية** (KeyValue): `ar` ← رابط، `en` ← رابط — لمنصات مثل Coursera.
- **جدول حيّ** يتحدّث كل 5 ثوانٍ: الحالة، لغات الترجمة الناتجة، الحجم، مدة المعالجة.
- **إعادة تشغيل** الفاشل بزر، و**تشغيل جماعي** للمحدد (يتخطى ما يعمل الآن).
- **سبب الفشل** — أو **التحذير** لمهمة اكتملت بلا ترجمة عربية مثلًا — في نافذة منبثقة.

## أمثلة استدعاء برمجي

```php
use App\Services\TarjimService;

// فيديو واحد بترجمات خارجية
$job = app(TarjimService::class)->get($url, [
    'name' => 'المحاضرة 01',
    'mode' => 'both',
    'dual' => 'ar+en',
    'hw'   => true,
    'subs' => ['ar' => $arVttUrl, 'en' => $enVttUrl],
]);
// $job['files'] (مسارات), $job['state'] ('completed'), $job['error'] (تحذير إن وُجد)

// دورة كاملة (المحاضرات تُعالَج بالتتابع، مرقّمة 01 - …)
$res = app(TarjimService::class)->course($lectures, ['dual' => 'ar+en'], 'Revenue Management');
// $res['ok'], $res['results'] (مهمة ترجِم لكل محاضرة)

// معاينة بلا تنزيل
app(TarjimService::class)->dryRun($url, ['name' => 'test']);
```

خيارات `get` المدعومة: `name mode langs dual subs hw preset profile max_height max_size
clip clean_subs sub_offset cookies audio crf whisper sponsorblock thumbnail no_archive gen_langs`.

## الفروق عن لوحة vidsub

- **Filament 4/5**: لوحة vidsub كُتبت بواجهة Filament 3 (`Form`، `BadgeColumn`، `Tables\Actions`)
  التي لا تعمل على Filament 4 فما فوق؛ هذه محدَّثة (`Schema`، `recordActions`، `Heroicon`).
- **الملفات الناقصة كُتبت**: النموذج ومهمة الطابور والترحيل والإعدادات والعرض والصفحات
  كانت موصوفة فقط في دليل vidsub.
- `get` يعيد مهمة ترجِم (`files` قائمة مسارات)، ومهمة الطابور تستخرج منها اللغات والحجم.
- عند الفشل يظهر سبب ترجِم نفسه (مثل `HTTP Error 403`) لا آخر سطور السجل.
- `course`: لا `--parallel` (ترجِم يعالج المحاضرات بالتتابع — الترميز يستهلك الجهاز كله أصلًا).
- لا `--keep`: ترجِم يُبقي ملفات الترجمة دائمًا.

## الاختبار

```bash
php integrations/laravel/tests/run.php                                   # TarjimService مع أداة وهمية
TARJIM_REAL_BINARY=$(which tarjim) php integrations/laravel/tests/run.php # + ترجِم الحقيقي يقبل كل الخيارات
```
يعمل أيضًا ضمن `pytest` (`tests/test_laravel_integration.py`) حين يتوفر PHP.
جُرّبت اللوحة يدويًا على **Laravel 13.45 + Filament 5.12.5**: النموذج، الإرسال التلقائي للطابور،
مهمة حقيقية (وضع hard مع ترجمة عربية خارجية)، مسار الفشل وإعادة المحاولة، ونافذة الخطأ.

## ملاحظات تشغيلية

- **التوازي:** عامل طابور واحد يكفي عادةً؛ ترجِم يُسلسل الحرق داخليًا، وعدة عمّال يعني عدة
  عمليات ترجِم منفصلة تتزاحم على المعالج.
- **المساحة:** الوضع `both` يُنتج ملفين لكل فيديو — راقب مساحة `TARJIM_OUTPUT_DIR`.
- **الأمان:** لا تعرض اللوحة للإنترنت دون مصادقة — إنها تنفّذ أوامر على خادمك (بلا shell،
  لكنها تنزّل أي رابط يُعطى لها). استخدم صلاحيات Filament واحصر الوصول.
- **الروابط الموقّعة:** فشل بـ 403 غالبًا انتهاء صلاحية الرابط لا عطل — الصق رابطًا جديدًا وأعد التشغيل.
