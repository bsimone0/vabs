# المساهمة في V.A.B.S

**اللغة:** [English](CONTRIBUTING.md) · [Italiano](CONTRIBUTING.it.md) · [中文](CONTRIBUTING.zh.md) · [हिन्दी](CONTRIBUTING.hi.md) · [Español](CONTRIBUTING.es.md) · العربية

*ترجمة بالذكاء الاصطناعي لم يراجعها متحدث أصلي؛ عند الاختلاف تُعتمد النسخة الإيطالية.*

شكرًا! تُوزَّع كل مساهمة بترخيص المشروع (GPL-3.0-or-later): بإرسال تغيير توافق
على نشره بذلك الترخيص.

## قواعد المشروع

1. **يجب أن يعمل مجانًا دائمًا.** لا يجوز اشتراط أي API أو مكتبة أو خدمة مدفوعة. يجب أن يكون للمزوّد في `vabs/providers.py`
   خطة مجانية موثّقة (`free_evidence`)؛ ويضع `vabs/freeguard.py` ما عداها جانبًا. لا تُستخدم المفاتيح والاشتراكات المدفوعة إلا إذا ربطها المستخدم
   وسمح بالإنفاق (`vabs/collegamenti.py` و`vabs/chatgpt.py`): مغلقة افتراضيًا وبسقف، ولا يستخدمها الضيوف أبدًا، ولا يقررها نموذج أبدًا.
2. **الأمان أولًا.** لا أسرار تُرسل إلى النماذج (المرور دائمًا عبر المرشّح)، ولا أمر جديدًا يتجاوز
   `vabs/safety.py` أو العزل في `vabs/sandbox.py`، والمفاتيح في `.env` فقط. إذا مسّ تغيير هذه الملفات فاشرح
   في الطلب ما الذي يتغير في الأمان.
3. **شيفرة كاملة.** لا TODO ولا دوال ناقصة.
4. **لكل تغيير اختبار** في `tests/` ‏(`tests/test_<nome>.py`، يُشغَّل عبر `python -m tests.test_<nome>`؛ ‏`<nome>` = الاسم).
   لا تستخدم الاختبارات الشبكة: يحاكي `tests/stubs.py` ‏openai/httpx. ويجب أن يفشل الاختبار من دون تغييرك.
5. **اللغات**: تُكتب الرسالة الجديدة بالإيطالية في الشيفرة، قصيرة وواضحة، وتوضع إنجليزيتها في `vabs/i18n_en.py` (بالعلامات `{0}` نفسها؛ ويترجمها `vabs/i18n.py`
   حيث تُعرض؛ ويفحص `tests/test_fix124.py` القائمة). وتوضع نصوص التطبيق أيضًا في `vabs/i18n_web.py` و`vabs/i18n_world.py`. الوثائق الكاملة
   بالإنجليزية والإيطالية: أي تغيير في وثيقة يجب أن يُجرى في اللغة الأخرى أيضًا (المسرد في
   [docs/GLOSSARY.md](docs/GLOSSARY.md)). يمكن كتابة issues وpull requests بالإنجليزية أو الإيطالية.
6. **أين نتحدث**: الأسئلة والأفكار في [Discussions](https://github.com/bsimone0/vabs/discussions)؛ والأخطاء
   والطلبات عبر نماذج issues.

## بيئة التطوير

```bash
./setup.sh
source .venv/bin/activate
for t in tests/test_*.py; do python -m tests.$(basename "$t" .py) < /dev/null | tail -1; done
./vabs.sh --checks      # فحوص السلامة (نفسها عند كل تشغيل)
./vabs.sh --diagnostica    # الحالة العامة دون نماذج
```

يشغّل `--checks` فحوص السلامة (نفسها عند كل تشغيل)؛ ويفحص `--diagnostica` الحالة العامة
دون نماذج.

على حاسوب قليل الذاكرة حدّ كل اختبار: `(ulimit -v 2000000; timeout -s KILL 120 python -m tests.test_x)`.

## الاعتماديات

- أضف الحزمة بنطاق إصدارات في `requirements.txt` (أو `requirements-voice.txt`) مع حد أعلى
  وتعليق يوضح سبب الحاجة إليها. تحقق من توافق الترخيص مع GPL-3.0
  ([docs/en/THIRD-PARTY-LICENSES.md](docs/en/THIRD-PARTY-LICENSES.md)).
- أعد إنشاء ملفات القفل عبر `./aggiorna_lock.sh` (يتطلب [uv](https://github.com/astral-sh/uv) لهذه الخطوة فقط):
  لا تتغير الإصدارات الموجودة إلا عند الحاجة. لترقية واحدة: `./aggiorna_lock.sh --upgrade-package NOME`.
- تحقّق: `python lockcheck.py` ‏(Linux x86_64/aarch64 وWindows x64، ‏Python 3.10–3.13) و
  `pip-audit -r requirements-voice.lock --no-deps --disable-pip`.

## Pull requests

- تغيير واحد لكل طلب، مع وصف ما يتغير وكيف اختبرته (الأوامر والنتيجة).
- حدّث `CHANGELOG.md` و`CHANGELOG.it.md` (قسم «Unreleased» / «Non rilasciato») والوثائق بالإنجليزية
  والإيطالية إذا تغيّر الاستخدام.
- لا تُدرج أبدًا ملفات `.env` أو سجلات أو محادثات أو جلسات أو قواعد بيانات أو رموزًا أو بيانات شخصية. قبل الإرسال:
  `git diff --check` وفحص للأسرار، مثل `gitleaks git`.

## الإبلاغ عن مشكلة أمنية

لا تفتح issue عامة: اتبع [SECURITY.md](SECURITY.ar.md).
