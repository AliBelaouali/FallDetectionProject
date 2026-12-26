# الملف الشامل للمشروع من الألف إلى الياء — كشف السقوط بالتصوير الحراري

**المستودع:** `https://github.com/AliBelaouali/FallDetectionProject.git`
**الفرع:** `main` — آخر التزامات العمل: `d8cf8f2`
**التاريخ:** 26 ديسمبر 2026
**العتاد:** M5Stack AtomS3R (ESP32-S3) + مستشعر Melexis MLX90642 (مصفوفة حرارية 32×24)

> **تنويه مهم:** هذا نموذج أولي طلابي للبحث والعرض، وليس جهازاً طبياً ولا معتمداً للسلامة. كل تجربة سقوط مُتحكَّم بها يجب أن تُجرى فوق مرتبة أو سجادة ناعمة، ولا يُجرَّب السقوط على أرضية صلبة أبداً.

---

## 1. الفكرة والهدف

اكتشاف سقوط شخص في الداخل باستخدام **مصفوفة حرارية منخفضة الدقة (768 بكسل)** بدلاً من كاميرا مرئية، مع:

1. معالجة محلية على المتحكم الدقيق (AtomS3R) دون إرسال صور أو بيانات تعريفية.
2. إنذار موضعي فوري (LED + صفارة) مع زر لإلغاء الإنذار الكاذب.
3. عرض حراري حيّ على الحاسوب لمراقبة الوضع واختبار الكشف.
4. تنبيه تلقائي عبر Telegram عند استمرار السقوط، ورسالة تعافٍ عند النهوض.
5. جمع بيانات حقيقية مُوسومة (CSV) تمهيداً لتدريب نموذج تصنيفي مخصّص.

**لماذا حراري وليس كاميرا RGB؟** الخصوصية (لا تُخزَّن صورة وجه ولا هوية)، والعمل في الظلام، وانخفاض حجم البيانات. في المقابل، الدقة المكانية محدودة جداً (32×24 فقط)، ولذلك يعتمد الكشف على شكل الكتلة الدافئة وحركتها لا على تفاصيل الجسم.

---

## 2. العتاد والتوصيل

| العنصر | المواصفة / الدور |
|---|---|
| AtomS3R | ESP32-S3، يعمل بـ MicroPython، فيه زر داخلي على GPIO41 (نشط منخفض) |
| MLX90642 | مصفوفة 32×24 = 768 بكسل، عنوان I2C `0x66`، تردد 8 Hz، وضع Step Mode |
| LED خارجي | على G5 عبر مقاومة 330 Ω |
| صفارة Piezo | على G6 |
| زر الإلغاء | الزر الداخلي GPIO41 (ويمكن تفعيل زر خارجي على G7 عبر `USE_EXTERNAL_CANCEL`) |

**التوصيل الفعلي المُعتمد في `config.py`** (محاذير مهمة):

| طرف MLX90642 | منفذ AtomS3R | ملاحظة |
|---|---|---|
| VDD (2) | **3V3** | **لا يُوصل أبداً بسلك Grove الأحمر 5V** |
| GND (3) | GND (أسود) | أرضية مشتركة |
| SDA (1) | **G1** (`I2C_SDA_PIN = 1`) | محول Lite يبدّل زوجي أصفر/أبيض |
| SCL (4) | **G2** (`I2C_SCL_PIN = 2`) | إذا عكست السلكين، بدّل الرقمين في `config.py` |

يُثبَّت المستشعر على ارتفاع تقريبي **1.5–1.8 م**، ثابتاً، موجهاً إلى منطقة النشاط، وبعيداً عن النوافذ أو مصادر التدفئة. يجب أن تبقى المنطقة فارغة أثناء المعايرة عند التشغيل (12 إطاراً).

---

## 3. بيئة التطوير والاتصال

- **على الحاسوب:** Thonny + MicroPython لـ ESP32-S3، و`mpremote` للتحكم السريع، وبيئة Python افتراضية `.venv` داخل `Fall Detection/mlx90642_dataset/` لتشغيل سكربتات البيانات والتدريب.
- **المنفذ التسلسلي الفعلي:** `COM8` (تأكَّدنا من قراءة MLX90642 عليه بنجاح عبر `diag_stream.py`). أما `COM3`/`COM4` فهي منافذ بلوتوث فقط ولا تنقل بيانات المستشعر.
- **ملفات تُنسخ إلى جذر الجهاز:** `config.py`, `mlx90642.py`, `i2c_bus.py`, `thermal_features.py`, `fall_detector.py`, `notify.py`, `main.py` (للعمل المستقل) أو `stream_detect.py` (للبثّ إلى الحاسوب)، إضافة إلى `model.py`, `model_features.py`, `model_detector.py`, `diag_stream.py`, `mount_check.py`, `record_real.py`.
- **قاعدة مهمة:** أغلق Thonny قبل تشغيل عارض الحاسوب `pc_thermal_view_tk.py`، لأن المنفذ التسلسلي لا يمكن أن يفتحه برنامجان في الوقت نفسه.

---

## 4. طبقة المستشعر (`mlx90642.py`, `i2c_bus.py`)

- تهيئة المستشعر لوضع **درجة الحرارة** (لا درجات raw)، بمعدل **8 Hz** (`REFRESH_CODE = 4`) و**Step Mode** (`USE_STEP_MODE = True`) لقراءة الإطارات بثبات.
- كل قراءة تُعيد 768 قيمة مضبوطة، حيث **الوحدة = 0.02 °C** (أي `الدرجة = القيمة / 50`).
- قراءة I2C على Blocks قصيرة لتقليل أخطاء الناقل على ESP32-S3.
- خيارات التوجيه `FLIP_X = False`, `FLIP_Y = False`؛ تُغيَّر فقط إذا ظهرت الكتلة الحرارية مقلوبة أو معكوسة في `diag_stream.py`.
- إذا تعذّر العثور على المستشعر عند `0x66`، يطبع `ERROR: no MLX90642 found`، والسبب غالباً التوصيل أو 5V بدل 3V3 أو عكس SDA/SCL.

---

## 5. استخراج الخصائص الحرارية (`thermal_features.py`)

لا تُرسل صورة؛ تُستخرج أرقام فقط:

1. **المعايرة (`calibrate`):** متوسط 12 إطاراً لغرفة فارغة يُخزَّن كخلفية `bg`، مع تحديث بطيء جداً (`alpha = 0.01–0.02`) عندما لا يكون هناك شخص لمراعاة انحراف حرارة الغرفة.
2. **قناع الدفء:** البكسل يُعدّ "شخصاً" إذا تحقّق شرطان معاً:
   - `raw[i] - bg[i] > HOT_DELTA_C * 50` → الفرق عن الخلفية أكبر من **2.0 °C** (عُدِّلت من قيمة أعلى لتحسين الاستجابة).
   - `raw[i] > ABS_HOT_C * 50` → القيمة المطلقة أكبر من **24.0 °C**.
3. **أكبر مكوّن متصل (8-connected):** لتجاهل الأجسام الدافئة الصغيرة (مصابيح، حيوان أليف) عبر `MIN_BLOB_PIXELS = 8`.
4. **الخصائص الناتجة:** `area` (عدد البكسلات)، `x`/`y` (مركز الكتلة المُطبَّع 0..1 مع ترجيح البكسلات الأدفأ)، `height` و`width` (ككسور من 24 و32)، `aspect = height/width`، `fill`، `peak_delta`، و`activity` (متوسط التغيّر المطلق بالدرجات بين إطارين متتاليين).

---

## 6. كاشف السقوط الهيورستي (`fall_detector.py`)

الحالات الممكنة: `EMPTY`, `STANDING`, `SITTING`, `BENDING`, `LYING`, `FALLING`, `FALLEN`, `STANDING_UP`.

**تصنيف الوضعية في كل إطار:**

| الوضعية | الشرط |
|---|---|
| `LYING` | `height ≤ 0.38` و`aspect ≤ 0.80` و`y ≥ 0.55` |
| `STANDING` | `height ≥ 0.55` و`aspect ≥ 1.10` و`y ≤ 0.72` و`activity < 0.22` |
| `STANDING_UP` | وضعية منتصبة بعد فترة `LYING` قريبة (خلال 2.5 ثانية) |
| `BENDING` | منتصب مع نشاط أعلى، أو ارتفاع منخفض مع حركة `ady > 0.015` |
| `SITTING` | `y > 0.50` ولا ينطبق ما سبق |

**منطق تأكيد السقوط:**

1. **الانهيار المفاجئ:** انتقال من وضعية منتصبة/جلوس/انحناء إلى `LYING` مع هبوط مركز الكتلة `dy > 0.16`، أو حركة `motion > 0.055` مع `dy > 0.02`، أو نشاط إطارات `activity > 0.8` ⇒ يُفعَّل `pending` ويُسجَّل لحظة أول إطار منخفض (`lying_since`).
2. **الثبات:** يجب أن تبقى الوضعية `LYING` مدة `FALL_CONFIRM_S = 1.2` ثانية ⇒ يُصدر `ALERT_STARTED` وتنتقل الحالة إلى `FALLING` مع تشغيل LED/الصفارة فوراً. إن نهض الشخص قبل ذلك (`lost_lying`) يُرفض المرشّح ولا إنذار.
3. **نافذة الإلغاء (`CANCEL_WINDOW_S = 10` ثوانٍ):** الضغط على الزر يُلغي الإنذار فوراً (`alert_cancelled`, `notify="false alarm cancelled by resident"`).
4. **إصلاح الاستعادة الذي أجريناه:** في النسخة السابقة كان إلغاء الإنذار التلقائي يحدث فقط عند `STANDING` بعد السقوط؛ عدّلنا الشرط ليشمل **أي وضعية غير طاحنة** (`STANDING / STANDING_UP / SITTING / BENDING`) تستمر لمدة `RECOVERY_S = 0.8` ثانية. بذلك يُلغى الإنذار فعلياً عند نهوض الشخص حتى لو مرّت الوضعية بجلوس أو انحناء، ويُرسل `notify="resident stood up - no fall confirmed"`.
5. **تثبيت الوضعيات الطبيعية:** `STATE_HOLD_S = 0.35` ثانية لمنع التذبذب، و`STANDING_UP` يُبلَّغ عنها عند الانتقال من lying إلى منتصب خلال 2.5 ثانية.

**القيم المضبوطة بعد التجارب في `config.py`:**

```python
HOT_DELTA_C = 2.0
ABS_HOT_C = 24.0
MIN_BLOB_PIXELS = 8
UPRIGHT_MIN_HEIGHT = 0.55
UPRIGHT_MIN_ASPECT = 1.10
LYING_MAX_HEIGHT = 0.38
LYING_MAX_ASPECT = 0.80
LYING_MIN_CY = 0.55
MOTION_ALERT = 0.055
CY_DROP_ALERT = 0.16
FALL_CONFIRM_S = 1.2
CANCEL_WINDOW_S = 10
RECOVERY_S = 0.8
STATE_HOLD_S = 0.35
USE_MODEL_DETECTOR = False
```

**القرار التقني الحالي:** `USE_MODEL_DETECTOR = False`، أي أننا نعتمد على الكاشف الهيورستي المضبوط لأن النموذج المدرَّب على البيانات الحقيقية لم يكن موثوقاً بعد (انظر القسم 10).

---

## 7. وضع الجهاز المستقل (`main.py`, `notify.py`)

عند تشغيل `main.py` على الجهاز (بدون حاسوب):

- معايرة الخلفية عند الإقلاع، ثم قراءة مستمرة وتغذية `FallDetector` (أو `model_detector.py` إذا فُعّل النموذج).
- عند `alert_started`: تشغيل LED وصفارة، وطباعة الحالة إلى REPL.
- الضغط على الزر GPIO41 يلغي الإنذار فوراً؛ الضغط المطوّل `CALIBRATE_HOLD_MS = 2500` يعيد المعايرة.
- إن انقضت نافذة الإلغاء دون تدخّل، يُرسل إشعار عبر `ALERT_URL` (Webhook) أو `TELEGRAM_TOKEN`/`TELEGRAM_CHAT_ID` إن كانت مُعدّة في `config.py`، وإلا يعمل الجهاز محلياً بالكامل (`offline`).

**حالة الجهاز الآن:** نُسخ `stream_detect.py` إلى `:main.py` على AtomS3R ليُرسل الإطارات وحالة الكشف إلى الحاسوب. للعودة إلى التشغيل المستقل، انسخ `fall_project/main.py` إلى `:main.py` على الجهاز وأعد التشغيل.

---

## 8. البثّ والعرض الحيّ على الحاسوب

### 8.1 بروتوكول البثّ (`stream_detect.py`)

سطر واحد كل إطارين تقريباً، بصيغة:

```
F,<n>,<state>,<posture>,<area>,<y>,<h>,<asp>,<alert>,<pending>,<v0>..,<v767>
```

حيث `alert`/`pending` هما `0` أو `1`، و`v0..v767` قيم حرارية صحيحة. يطبع `CALIBRATED_GO` بعد المعايرة.

### 8.2 العارض (`pc_thermal_view_tk.py`)

- مبني بـ **Tkinter** (اخترناه لأن عرض matplotlib كان غير موثوق على Windows)، ويحتاج `numpy`, `pyserial`، واختيارياً `Pillow` لإرسال صورة Telegram.
- يرسم خريطة حرارية 32×24 مكبّرة 18× بسلم ألوان inferno-like من 20 إلى 36 °C، مع سلسلة ألوان ووضع الحالة والزمن.
- **عند الإنذار:** يتحول خلفية النافذة إلى الأحمر الداكن (`#5a0000`)، وبعد 5 ثوانٍ من عدم الحل يُصدر صفارة `winsound.Beep(2000, 400)` كل ثانيتين في خيط منفصل غير حاجز.
- **بعد 30 ثانية (`ALERT_AFTER_S = 30`):** يرسل **مرة واحدة** رسالة Telegram مع صورة الإطار الحراري: `⚠️ سقوط محتمل: الشخص مازال طايح منذ ... ثانية. المرجو التحقق.`
- **عند التعافي بعد إرسال الرسالة:** يرسل رسالة نصية: `✅ الشخص ناض/تحرك بعد حوالي ... ثانية من السقوط.`
- **إعداد Telegram بدون أسرار في Git:** يقرأ `TELEGRAM_TOKEN` و`TELEGRAM_CHAT_ID` من متغيرات البيئة، أو من ملف محلي `telegram_local.json` بجانب السكربت (مستثنى عبر `.gitignore`)، ويوجد `telegram_local.json.example` كقالب. أُزيل الرمز الذي كان مكتوباً مباشرة في الملف قبل الرفع؛ **ويُنصح بإبطال الرمز القديم من BotFather وتوليد رمز جديد** لأنه ظهر سابقاً في المحادثة.

**أمر التشغيل:**

```powershell
python "Fall Detection\fall_project\pc_thermal_view_tk.py" COM8
```

### 8.3 عارضات و أدوات مساعدة أخرى

| الملف | الوظيفة |
|---|---|
| `diag_stream.py` | خريطة ASCII في REPL للتحقق من التوصيل واتجاه الصورة |
| `mount_check.py` | مساعدة على ضبط اتجاه التركيب (أعلى/أسفل الصورة) |
| `presence_check.py` | فحص وجود شخص في المجال |
| `live_check.py`, `stream_rt.py`, `pc_console_view.py`, `pc_thermal_view.py`, `heat_view.py` | أدوات فحص وعرض بديلة |
| `test_fall.py` | اختبار محدود بـ 110 ثانية يطبع الحالات ويُبرز `ALERT_STARTED` و`ALERT_CANCELLED` |
| `simulate_detector.py` | محاكاة الكاشف على الحاسوب |

---

## 9. اختبار الكاشف والنتائج

شغّلنا `test_fall.py` مع أداء حركة سقوط مُتحكَّم بها ثم نهوض:

- ظهر **`*** ALERT_STARTED ***`** عند تحقق الانهيار وثبات الوضعية المنخفضة ⇒ الكاشف يعمل.
- ظهر **`*** ALERT_CANCELLED ***`** بعد نهوض الشخص ⇒ أثبت تعديل إلغاء الإنذار عند الاستعادة فاعليته (لم يعد الإنذار يبقى معلّقاً إذا لم يُضغط الزر).
- اختُبر إرسال Telegram بنجاح بعد تصحيح `chat_id` إلى `1683793582`، ثم نُقلت البيانات إلى الملف المحلي غير المرفوع.

---

## 10. جمع البيانات الحقيقية والتدريب

### 10.1 التسجيل على الجهاز (`record_real.py` و`pc_record_view.py`)

- `record_real.py` يعمل من Thonny، يطلب التسمية (`falling`, `falled`, `walking`, `sitting`, `sitdown`, `lying`, `sleeping`, `empty`) وبيانات المشهد، ثم يحفظ CSV على ذاكرة الجهاز بالصيغة نفسها التي تستخدمها مجموعة البيانات (768 قيمة لكل إطار). لا يحتاج Wi-Fi.
- يعيد محاولة القراءة عند أخطاء I2C العابرة، ويُفرّغ كل 8 صفوف، ويعطي تغذية راجعة حيّة عن موضع الشخص (TOP/MID/BOTTOM) لضبط التركيب.
- `pc_record_view.py` يوفّر تسجيلاً مع عرض حراري حيّ على الحاسوب عبر المنفذ التسلسلي.
- تُنسخ الملفات بعد ذلك إلى `Fall Detection/mlx90642_dataset/data_real/<label>/`.

**البيانات المجموعة حالياً (15 ملف CSV، نحو 10.6 MB):**

| التسمية | عدد التسجيلات |
|---|---|
| `empty` | 2 |
| `falled` | 2 |
| `falling` | 2 |
| `lying` | 2 |
| `sitdown` | 2 |
| `sitting` | 2 |
| `walking` | 2 |
| `sleeping` | 1 |

### 10.2 خط أنابيب البيانات (`mlx90642_dataset/scripts/`)

| السكربت | الدور |
|---|---|
| `inspect_original.py`, `validate_dataset.py`, `analyze_statistics.py` | فحص المجموعة الأصلية وتحليلها |
| `build_dataset.py` | بناء `generated/features.csv`, `labels.csv`, `metadata.csv` من المجموعة الأصلية المُكيَّفة |
| `extract_features.py`, `common.py` | استخراج الخصائص المشتركة |
| `visualize_frames.py` | توليد الرسوم في `generated/figures/` |
| `train_baseline.py` | خط الأساس على خصائص المجموعة الأصلية |
| `train_device_model.py` | تصدير نموذج RandomForest خفيف إلى `model.py` (12 شجرة، عمق 9، pure Python بلا numpy على ESP32) |
| `train_real_model.py` | التدريب على CSV الحقيقية في `data_real/` وتصدير `fall_project/model.py` + تقرير `generated/reports/real_model_metrics.json` |

**إعدادات `train_real_model.py`:** نافذة 32 إطاراً بخطوة `STRIDE = 4`، `RandomForestClassifier(n_estimators=12, max_depth=9)`، خريطة تسميات (`sitdown` مستبعد عمداً لأنه ليس انحناءً عند الخصر موثّقاً)، وتقسيم Stratified Recording Holdout.

**النتيجة الفعلية للتدريب على البيانات الحقيقية:**

```
files_used = 13
windows = 413   (train = 215, test = 198)
test_accuracy = 0.0505
```

أي أن دقة النموذج ضعيفة جداً (لا تتجاوز التخمين العشوائي تقريباً) بسبب قلة التسجيلات وعدم توازن الفئات وتشابه الإطارات داخل التسجيل الواحد. **لذلك قررنا الإبقاء على `USE_MODEL_DETECTOR = False`** واستخدام الكاشف الهيورستي في العرض الحالي، مع الاحتفاظ بـ `model.py` كأثر للتجربة وليس كنموذج معتمد.

---

## 11. المستودع، Git، والأمان

- **الاستنساخ:** `git clone https://github.com/AliBelaouali/FallDetectionProject.git` داخل `C:\Users\pc\Downloads\ENSAM\IOT\Project\Detection_chute_iot`.
- **الالتزامات:** `4f0f33c` (Initial commit)، `d137a11` (Add files via upload)، ثم **`d8cf8f2`** الذي أضاف كامل مجلد `Fall Detection/` و`README.md` و`.gitignore` وحذف الأرشيف القديم `Fall Detection.zip` (5.5 MB) لأن محتواه أُدرج كملفات منفصلة ومُحدَّثة، ثم **`df0c4f8`** الذي حذف الأرشيف المكرر `Fall Detection/fall_project.rar`، وأخيراً **`4d42c1e`** الذي أضاف هذه الفiche.
- **`.gitignore`:** يستثني `.venv/`, `__pycache__/`, `*.py[cod]`, `.uv-cache/`, `telegram_local.json`, `*.local.json`, وملفات المحرر والنظام.
- **الأمان:** أُزيل رمز Telegram من الكود المرفوع، لكن **`config.py` ما زال يحتوي على بيانات شبكة Wi-Fi اختبارية**؛ يُستحسن تفريغها أو نقلها إلى ملف محلي قبل مشاركة المستودع على نطاق أوسع، كما يُستحسن إبطال رمز بوت Telegram القديم وتوليد جديد.

**أوامر الرفع:**
```powershell
cd "C:\Users\pc\Downloads\ENSAM\IOT\Project\Detection_chute_iot"
git add -A
git commit -m "Add AtomS3R/MLX90642 fall detection firmware, PC viewer and dataset pipeline"
git push origin main
```

---

## 12. أوامر التشغيل السريعة (Cheat Sheet)

```powershell
# 1) تهيئة بيئة الحاسوب (مرة واحدة)
cd "C:\Users\pc\Downloads\ENSAM\IOT\Project\Detection_chute_iot"
python -m venv "Fall Detection\mlx90642_dataset\.venv"
& "Fall Detection\mlx90642_dataset\.venv\Scripts\Activate.ps1"
pip install -r "Fall Detection\mlx90642_dataset\requirements.txt"

# 2) فحص المستشعر على الجهاز
mpremote connect COM8 run "Fall Detection\fall_project\diag_stream.py"

# 3) نسخ بثّ الكشف إلى الجهاز كـ main.py ثم إعادة التشغيل
mpremote connect COM8 cp "Fall Detection\fall_project\stream_detect.py" :main.py
mpremote connect COM8 reset

# 4) العرض الحيّ على الحاسوب (بعد إغلاق Thonny)
python "Fall Detection\fall_project\pc_thermal_view_tk.py" COM8

# 5) إعداد Telegram (محلياً، غير مرفوع)
copy "Fall Detection\fall_project\telegram_local.json.example" "Fall Detection\fall_project\telegram_local.json"
# ثم املأ token و chat_id

# 6) تدريب نموذج على البيانات الحقيقية
python "Fall Detection\mlx90642_dataset\scripts\train_real_model.py"

# 7) العودة للتشغيل المستقل على الجهاز
mpremote connect COM8 cp "Fall Detection\fall_project\main.py" :main.py
mpremote connect COM8 reset
```

---

## 13. استكشاف الأخطاء الشائعة

| العَرَض | السبب المحتمل | الحل |
|---|---|---|
| `ERROR: no MLX90642 found` | توصيل خاطئ، 5V بدل 3V3، أو عكس SDA/SCL | تحقق من الجدول في القسم 2، ثم بدّل `I2C_SDA_PIN`/`I2C_SCL_PIN` |
| خريطة حرارية مقلوبة أو معكوسة | اتجاه تركيب المستشعر | اضبط `FLIP_X` / `FLIP_Y` في `config.py` |
| العارض لا يفتح المنفذ | Thonny أو برنامج آخر يشغّل COM8 | أغلق Thonny ثم أعد تشغيل `pc_thermal_view_tk.py` |
| لا تظهر بيانات على COM8 | المنفذ المختار بلوتوث (COM3/COM4) | استخدم COM8 وتحقق من مدير الأجهزة |
| إنذارات كاذبة عند الجلوس أو الانحناء | عتبات الوضعية غير ملائمة للغرفة | أعد المعايرة (إبقاء الغرفة فارغة 12 إطاراً) واضبط `HOT_DELTA_C`, `UPRIGHT_MIN_HEIGHT`, `LYING_MAX_HEIGHT` |
| الإنذار لا يُلغى عند النهوض | نسخة قديمة من `fall_detector.py` | تأكد من وجود شرط `posture in (STANDING, STANDING_UP, SITTING, BENDING)` في سطر الإلغاء |
| Telegram لا يرسل | ملف `telegram_local.json` غير موجود أو الرمز منتهٍ | أنشئ الملف من المثال، أو تحقق من `TELEGRAM_TOKEN`/`TELEGRAM_CHAT_ID` |
| دقة النموذج منخفضة | عدد التسجيلات الحقيقية قليل | واصل جمع بيانات متوازنة قبل تفعيل `USE_MODEL_DETECTOR = True` |

---

## 14. ما تبقّى وخطة التطوير

1. **توسيع مجموعة البيانات الحقيقية:** تسجيلات أكثر لكل فئة، خصوصاً `falling`, `falled`, `bending` (انحناء حقيقي عند الخصر)، وب多音字的拼音/غرف وتوزيعات مختلفة، مع توثيق `scene`/`lighting`/`heat_source`.
2. **إعادة التدريب والتحقق:** تشغيل `train_real_model.py` بعد توازن الفئات، واستخدام تقسيم حسب التسجيل (لا عشوائي على الإطارات) لتجنّب التسريب، ثم مقارنة دقة النموذج بالكاشف الهيورستي قبل تفعيله.
3. **ضبط التركيب والعتبات ميدانياً:** معايرة خلفية عند كل تغيير في الغرفة، والتحقق من زاوية الرؤية بارتفاع 1.5–1.8 م.
4. **تحسين التنبيهات:** ضبط زمن الـ 30 ثانية حسب الحاجة، وإضافة نافذة تأكيد متعددة المستشعرات أو دمج زر الإلغاء المادي بشكل أوضح.
5. **تنظيف الأمان:** إبطال رمز Telegram القديم، وحذف بيانات Wi-Fi الاختبارية من `config.py` قبل التسليم النهائي.
6. **التوثيق للفريق:** هذا الملف + `Fall Detection/fall_project/README.md` + تقارير `mlx90642_dataset/reports/`.

---

## 15. ملحق: خريطة الملفات الرئيسية

```
Detection_chute_iot/
├── README.md                         # نظرة عامة وبدء سريع (إنجليزي)
├── .gitignore                        # استثناء البيئات والكاش والأسرار
├── FICHE_PROJET_AR.md                # هذا الملف الشامل (عربي)
└── Fall Detection/
    ├── fall_project/
    │   ├── config.py                 # كل الثوابت والإعدادات (العتبات، Wi-Fi، I2C...)
    │   ├── mlx90642.py / i2c_bus.py  # تعامل المستشعر مع I2C
    │   ├── thermal_features.py       # الخلفية + خصائص الكتلة الدافئة
    │   ├── fall_detector.py          # آلة الحالات والكشف الهيورستي (المعتمدة حالياً)
    │   ├── main.py / notify.py       # التطبيق المستقل على الجهاز + الإشعارات
    │   ├── stream_detect.py          # بثّ الإطارات + حالة الكشف إلى الحاسوب
    │   ├── pc_thermal_view_tk.py     # العرض الحيّ + التنبيه + Telegram
    │   ├── record_real.py / pc_record_view.py  # تسجيل البيانات الحقيقية
    │   ├── model.py / model_features.py / model_detector.py  # مسار النموذج (معطّل حالياً)
    │   ├── diag_stream.py / mount_check.py / presence_check.py / test_fall.py  # أدوات الفحص
    │   ├── telegram_local.json.example # قالب أسرار Telegram (محلي غير مرفوع)
    │   └── README.md                 # دليل التوصيل والتشغيل التفصيلي
    └── mlx90642_dataset/
        ├── requirements.txt          # numpy, pandas, scikit-learn, matplotlib, pillow, pyserial
        ├── data_real/<label>/*.csv   # 15 تسجيلاً حقيقياً
        ├── features.csv / labels.csv / metadata.csv
        ├── generated/                # خصائص ورسوم وتقارير النماذج
        ├── reports/                  # تقارير تحليل المجموعة وخط الأنابيب
        └── scripts/                  # بناء المجموعة وتدريب النماذج وتحليلها
```
