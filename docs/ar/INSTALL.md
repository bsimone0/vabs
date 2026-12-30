# التثبيت

**اللغة:** [English](../en/INSTALL.md) · [Italiano](../it/INSTALLAZIONE.md) · [中文](../zh/INSTALL.md) · [हिन्दी](../hi/INSTALL.md) · [Español](../es/INSTALL.md) · العربية

*ترجمة بالذكاء الاصطناعي لم يراجعها متحدث أصلي؛ عند الاختلاف تُعتمد النسخة الإيطالية.*

الأنظمة والحدود: [PLATFORMS.md](../en/PLATFORMS.md). رسائل البرنامج بالإنجليزية (افتراضيًا) أو الإيطالية، والتطبيق بلغات أخرى أيضًا (
`/language en|it` في المحادثة، والاسم الإيطالي `/lingua it|en`، أو `VABS_LANG=en|it`)؛ وللأوامر والخيارات أسماء إنجليزية وإيطالية (مثل
`--diagnostics` = `--diagnostica` و`--checks` = `--controlli`). ترجمة المصطلحات: [GLOSSARY.md](../GLOSSARY.md).

**أسهل طريقة: ملف واحد.** يسألك قبل أن يبدأ، وينزّل V.A.B.S في المجلد `vabs` داخل مجلدك الشخصي، ويثبّت ما ينقص، ويمكن تشغيله مرة أخرى للتحديث.

**Windows:** احفظ [vabs-install.cmd](https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.cmd) (زر الفأرة الأيمن، «حفظ الرابط باسم») ثم انقر عليه نقرًا مزدوجًا. قد ينبّهك Windows إلى أن الملف غير معروف: فهو غير موقَّع. يمكنك أولًا فتحه بالمفكرة وقراءته.

**Linux (Debian وUbuntu) وmacOS** (مع Homebrew)، في الطرفية:

```bash
curl -fsSLO https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.sh
bash vabs-install.sh
```

أو خطوة بخطوة:

## Linux ‏(Debian وUbuntu ومشتقاتهما) — موصى به

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
```

ما يفعله `setup.sh`:
1. يثبّت حزم النظام عبر `apt`: ‏`python3` و`python3-venv` و`python3-pip` و`git` و`ripgrep` و`curl`
   و`ca-certificates` و`bubblewrap` و`passt` (عزل الأوامر وشبكته)؛
   إضافةً إلى ما تحتاجه النافذة الأصلية الاختيارية لتطبيق سطح المكتب: `gir1.2-webkit2-4.1` و`gir1.2-gtk-3.0` و(لبناء PyGObject) ‏`gcc` و`pkg-config` و`python3-dev` و`libcairo2-dev` و`libgirepository-2.0-dev`؛ وإن فشل شيء منها يستخدم التطبيق Chrome/Chromium بوضع التطبيق. جزء Python خطوة منفصلة مع بصمات (`requirements-app.lock`)؛ يحتاج Windows إلى WebView2 (موجود في Windows 10/11)، ولا يحتاج macOS إلى شيء؛
2. ينشئ `.venv`، ويضبط pip على الإصدار المحدد (مع بصمة SHA-256)، ويثبّت الاعتماديات من
   `requirements.lock` باستخدام `pip --require-hashes` (إصدارات مجرّبة وبصمات SHA-256 متحقَّق منها). **لا بديل من دون
   بصمات**: إذا تعذّر تثبيت ملف القفل (مثلًا Python خارج 3.10–3.13) يتوقف ويخبرك بما تفعل: استخدم
   Python 3.10–3.13 أو أعد إنشاء القفل عبر `./aggiorna_lock.sh` (يتطلب `uv`)؛
3. ينشئ `.env` من `.env.example` بأذونات 600.

التوزيعات الأخرى: ثبّت الحزم نفسها يدويًا (بأسماء مشابهة)، ثم

```bash
python3 -m venv .venv
.venv/bin/pip install --require-hashes --no-deps -r requirements.lock
cp .env.example .env && chmod 600 .env
```

بعد ذلك الصق مفتاحًا مجانيًا واحدًا على الأقل في `.env` (انظر قسم المفاتيح المجانية في [README](../../README.ar.md)) وتحقّق:

```bash
./vabs.sh --diagnostics          # المفاتيح والمزوّدون والعزل والعتاد (‎--live: يجرّب المزوّدين أيضًا)
./vabs.sh --checks               # فحوص السلامة نفسها التي تجري عند كل تشغيل
```

التعليقات في `.env.example` بالإيطالية.

### الصوت (اختياري، دون اتصال تمامًا) — يتطلب Python 3.11 أو أحدث

```bash
./setup_voice.sh                 # ‏faster-whisper + Vosk من requirements-voice.lock، ويُنزَّل النموذج مرة واحدة
```

يثبّت faster-whisper + Vosk من `requirements-voice.lock`؛ ويُنزَّل النموذج مرة واحدة.

مع Python 3.10 يعمل البرنامج الأساسي كالمعتاد، لكن الصوت على الحاسوب غير متاح: يتوقف `setup_voice.sh` قبل
تثبيت أي شيء، ويوضح `/voice` و`--wake on` السبب، ويذكره التشخيص. ملف قفل الصوت موجود
لـ 3.11+ فقط لأن 3.10 كان سيحتاج إلى `filelock` 4.1.0، وفيه ثغرات معروفة لم تُصلَح إلا لـ 3.11+. لاستخدام
الصوت أعد إنشاء `.venv` باستخدام Python 3.11+ (`rm -rf .venv && ./setup.sh`). ولا بديل هنا أيضًا من دون بصمات.
صوت تطبيق الهاتف (التعرّف في المتصفح والنطق عبر Piper) جزء من البرنامج الأساسي.

الإيقاظ بالصوت («agent wake up»، وبالإيطالية «agente svegliati») يستخدم Vosk ونموذجًا صغيرًا بلغة الواجهة،
يُنزَّل عند أول استخدام مع التحقق من بصمة SHA-256. وأصوات القراءة (Piper) تتبع لغة الواجهة أيضًا.

### أيقونة سطح المكتب والخدمات

- `./setup_desktop.sh` ينشئ مشغّل سطح المكتب.
- `./vabs.sh --web-setup` يثبّت خدمة المستخدم في systemd لتطبيق الويب (تعمل في `~/progetti`) ويضبط
  Tailscale. لا تبدأ أي خدمة مع تشغيل الحاسوب إلا إذا طلبت ذلك.

## macOS ‏(Apple Silicon، لم يُجرَّب بعد)

خطوة بخطوة مع حدود الأمان: [MACOS.md](../en/MACOS.md). باختصار، بعد تثبيت [Homebrew](https://brew.sh):

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
open -e .env
./vabs.sh --diagnostics
./vabs.sh
```

الصوت: `./setup_voice.sh` (يثبّت ffmpeg عبر Homebrew). المهام المجدولة والتشغيل التلقائي والإيقاظ بالصوت وتطبيق الويب
تستخدم وكلاء launchd في `~/Library/LaunchAgents`. عزل الأوامر عبر `sandbox-exec` فقط إذا نجح اختبار ذاتي حقيقي عند
التشغيل؛ وإلا فكل أمر يسأل نعم/لا. أجهزة Mac بمعالج Intel: بعض الحزم المحددة ليس لها بناء جاهز.

## Windows 10/11 x64 (مجرَّب جزئيًا)

خطوة بخطوة مع حدود الأمان وحل المشكلات: [WINDOWS.md](../en/WINDOWS.md). باختصار:

المتطلبات: Python 3.10–3.13 x64 من python.org (وليس نسخة Microsoft Store)، ولأداة الصدفة Git for
Windows (يأتي معه Git Bash). لا حاجة إلى WSL ولا إلى صلاحيات المسؤول.

```powershell
git clone https://github.com/bsimone0/vabs.git
cd vabs
powershell -ExecutionPolicy Bypass -File .\install.ps1      # ‎-Autostart = فتح V.A.B.S عند تسجيل الدخول (إن أردت فقط)
notepad .env                                                # مفاتيحك المجانية
.\vabs.cmd                                                  # أو ‎.\vabs.cmd --tui
```

ينطبق `-ExecutionPolicy Bypass` على عملية PowerShell تلك فقط؛ ولا تتغير سياسة النظام. يستخدم المثبّت
حزمًا ببصمات SHA-256 متحقَّق منها فقط، ويقصر `.env` على مستخدمك (`icacls`)، ويشغّل `--diagnostics`.

الصوت: أضف `-Voice` إلى `install.ps1`. على Windows **لا يوجد عزل كامل**: تعمل الأوامر بمستوى سلامة منخفض، وكل
أمر صدفة يسأل نعم/لا (حتى في الوضع التلقائي)، وأداة Bash الخاصة بـ Claude معطّلة.
كي لا تبقى المفاتيح في ملف مقروء استخدم خزنة يحميها حسابك في Windows ‏(DPAPI، دون كلمة مرور):
`.\vabs.cmd --vault-create "$env:LOCALAPPDATA\vabs\keys.vault" --dpapi`، ثم ابدأ عبر
`.\vabs.cmd --vault "$env:LOCALAPPDATA\vabs\keys.vault"` واحذف المفاتيح من `.env`. الفروق بين الأنظمة: [PLATFORMS.md](../en/PLATFORMS.md).

## Android وiPhone

كلاهما يستخدم الحاسوب الذي يعمل عليه V.A.B.S. **Android**: تطبيق الويب (PWA) من Chrome، أو التطبيق الأصلي الذي تبنيه بنفسك
عبر `./android/build.sh` ‏(JDK + Android SDK، دون Play Store). **iPhone**: تطبيق الويب فقط، من Safari عبر مشاركة ← إضافة
إلى الشاشة الرئيسية (الإشعارات فقط بعد تثبيته، iOS 16.4+)؛ لا يوجد تطبيق أصلي؛ والتعرّف على الكلام في تطبيق الويب على iPhone
غير متحقَّق منه؛ ولم يُجرَّب بعد. انظر «Install on every system» في [guide.html](../guide.html).

## التحديث

```bash
./update.sh                                                   # Linux: ‏git pull --ff-only + حزم ببصمات
```

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Update   # Windows
```

يتوقف كلاهما دون تغيير أي شيء إذا كانت لديك تعديلات محلية أو لم يكن التحديث تقدّمًا مباشرًا.

على Linux تعيد خدمة التطبيق تشغيل نفسها بعد ذلك خلال دقيقتين تقريبًا، عندما لا تكون تعمل؛ وتجرّب الشيفرة الجديدة أولًا، فإن لم تبدأ بقيت السابقة. أما نافذة تطبيق
الحاسوب والإيقاظ بالصوت (`vabs-wake`) فيجب إغلاقهما وفتحهما يدويًا.

## إعدادات مفيدة (في `.env`)

| المتغير | الأثر |
|---|---|
| `VABS_SANDBOX_MEM` / `VABS_SANDBOX_TASKS` | أقصى ذاكرة (افتراضيًا `3G`) وعدد عمليات (`512`) لكل أمر داخل العزل |
| `VABS_SANDBOX_LIMITS=off` | يزيل حدود الموارد |
| `VABS_SANDBOX_HOME_ALLOW="a:b"` | يُظهر مسارات أخرى من مجلد المنزل، للقراءة فقط |
| `VABS_SANDBOX_ENV_ALLOW="NOME:ALTRO"` | يسمح بدخول متغيرات بيئة أخرى (لا التي توحي أسماؤها بأسرار أبدًا) |
| `VABS_TRUST_DAYS` | أيام صلاحية ثقة المسؤول لجهاز (افتراضيًا 7) |
| `VABS_LOCAL_MAX_GB` | أقصى ذاكرة لنموذج محلي (افتراضيًا تُحسب من العتاد) |
| `VABS_BUDGET_CLAUDE_USD_DAY` | سقف يومي (آخر 24 ساعة، 5 $ ما لم تغيّره) للتكلفة التي يذكرها Claude Code؛ عند بلوغه يتوقف Claude وتجيب النماذج المجانية |
| `VABS_MEMORY=off` | لا ملخصات للمحادثات ولا بحث في السابقة (مثل الإعدادات ← الذاكرة، لكن هذا هو الحاكم) |
| `VABS_BUDGET_FREE_TOKENS_DAY` / `VABS_BUDGET_TOKENS_DAY_GROQ` | سقف يومي لرموز النماذج المجانية، كلها معًا أو لمزوّد واحد؛ عند بلوغه لا طلبات جديدة |

## إلغاء التثبيت

```bash
./uninstall.sh                # Linux: خدمات المستخدم والتشغيل التلقائي والمشغّل و‎.venv والسجلات
./uninstall.sh --purge-data   # ومعها ‎~/.local/share/vabs (المحادثات والذاكرة والخزنة) بعد التأكيد
```

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1              # Windows: ‏.venv والسجلات والبدء عند الدخول
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1 -PurgeData   # ومعها ‎%LOCALAPPDATA%\vabs بعد التأكيد
```

لا تحذف برامج الإزالة أبدًا `.env` (مفاتيحك) ولا مجلد الشيفرة ولا `~/vabs-vault` (الملاحظات): احذفها بنفسك إن
لم تعد تحتاج إليها.
