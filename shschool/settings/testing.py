"""
shschool/settings/testing.py
━━━━━━━━━━━━━━━━━━━━━━━━━━━
إعدادات خاصة بـ CI / pytest فقط.
يُفعَّل عبر: DJANGO_SETTINGS_MODULE=shschool.settings.testing
"""

from .base import *  # noqa

# ── أمان ──────────────────────────────────────────────────────────
DEBUG = False
# مفتاح ثابت للاختبارات فقط — يُولَّد عشوائياً لو أمكن من البيئة
import os as _os

SECRET_KEY = _os.environ.get(
    "SECRET_KEY",
    "ci-testing-only-" + "a1b2c3d4e5f6" * 4,  # 60+ chars, never used in production
)
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]

# ── قاعدة البيانات — PostgreSQL من CI env vars ─────────────────
# القيمُ الافتراضيّةُ هي قيمُ CI حرفيّاً (خدمةُ postgres على localhost)، فلا
# يتغيّر شيءٌ هناك. وإنّما فُتحت للبيئة كي تعمل الاختباراتُ محلّيّاً داخل
# docker حيث القاعدةُ مضيفٌ اسمُه `db` لا `localhost`.
# واسمُ قاعدةِ الاختبار يُشتقّ من قاعدةِ الجلسة، فلا تتصادم شجرتان.
#
# عزلُ 2026-09-08 (`scripts/session-db.sh`) أعطى كلَّ شجرةِ عملٍ قاعدةَ
# تطويرٍ باسمها (`ss_<slug>`) ولم يمسّ قاعدةَ الاختبار — فبقي اسمُها واحداً
# للجميع. وجلستان تختبران معاً تسقط إحداهما في الإعداد بعشراتِ `ERROR`
# ورسالةٍ تُوهم أنّ العطبَ في الشيفرة:
#
#     database "test_db" is being accessed by other users
#     SystemExit: 2
#
# و`DB_NAME` هو ما تمرّره `docker-compose.session.yml` لكلّ شجرة، فمنه
# يُشتقّ الاسم. والبادئةُ `ss_` شرطٌ: بها وحدَها نعرف أنّنا في شجرةِ جلسة —
# فتبقى CI والحزمةُ الأصليّة على `test_db` كما كانتا.
_session_db = _os.environ.get("DB_NAME", "")
_default_test_db = f"test_{_session_db}" if _session_db.startswith("ss_") else "test_db"
TEST_DB_NAME = _os.environ.get("TEST_DB_NAME", _default_test_db)
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": TEST_DB_NAME,
        "USER": _os.environ.get("TEST_DB_USER", "test_user"),
        "PASSWORD": _os.environ.get("TEST_DB_PASSWORD", "test_pass"),
        "HOST": _os.environ.get("TEST_DB_HOST", "localhost"),
        "PORT": _os.environ.get("TEST_DB_PORT", "5432"),
        "TEST": {"NAME": TEST_DB_NAME},
    }
}

# ── Cache — LocMem بدل Redis (أسرع في الاختبارات) ─────────────
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    }
}

# ── البريد الإلكتروني — dummy لا يُرسل شيئاً ──────────────────
EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"

# ── Celery — تشغيل المهام مباشرة بدون broker ──────────────────
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_BROKER_URL = "memory://"
CELERY_RESULT_BACKEND = "cache+memory://"

# ── S3 — معطّل في الاختبارات ───────────────────────────────────
USE_S3 = False

# ── CSP — معطّل لتبسيط الاختبارات ─────────────────────────────
MIDDLEWARE = [m for m in MIDDLEWARE if m != "csp.middleware.CSPMiddleware"]

# ── كلمات المرور — تحقق مبسّط (أسرع) ─────────────────────────
AUTH_PASSWORD_VALIDATORS = []

# والتجزئةُ كذلك. PBKDF2 الافتراضيّ مليونُ دورةٍ **بقصد** — بطيءٌ على من يسرق
# القاعدة، وبطيءٌ بالقدر نفسِه على الاختبارات: ثلثُ ثانيةٍ لكلّ `set_password`
# ولكلّ `check_password`، و`UserFactory` يجزّئ كلمةَ كلّ مستخدمٍ يُنشئه. فكان
# اختبارٌ يبني مدرسةً بتسعةٍ وعشرين مستخدماً يُنفق تسعَ ثوانٍ في التجزئة وحدَها.
# والاختباراتُ تفحص **أنّ** الكلمةَ صحيحة لا **بأيّ خوارزمية** — والإنتاجُ على
# `base.py` لا يمسّه هذا.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# ── Media — مؤقت أثناء الاختبارات ─────────────────────────────
import tempfile

MEDIA_ROOT = tempfile.mkdtemp()

# ── VAPID — قيم وهمية للاختبار ────────────────────────────────
VAPID_PRIVATE_KEY = ""
VAPID_PUBLIC_KEY = ""
VAPID_PUBLIC_KEY_B64 = ""
VAPID_CLAIMS_EMAIL = "test@test.com"

# ── FERNET — مفتاح وهمي للاختبار ──────────────────────────────
# يجب أن يكون base64 url-safe 32 bytes
FERNET_KEY = "dGVzdC1mZXJuZXQta2V5LTMyLWJ5dGVzLWZvcmNpLS0="

# Rate Limiting disabled in tests
RATELIMIT_ENABLE = False

# ── django-axes — معطّل في الاختبارات ─────────────────────────
# يمنع قفل حسابات الاختبار بعد 5 محاولات فاشلة
# ✅ v5.4: AXES_ENABLED=False يُعطّل كل منطق axes أثناء pytest
AXES_ENABLED = False

# الإلزامُ بالمصادقة الثنائيّة يُطفأ في الاختبارات كما axes: آلافُ الاختبارات تدخل بحساباتِ
# كادرٍ بلا TOTP. واختباراتُ الوسيط نفسِه تشغّله بـ`override_settings`.
TWO_FACTOR_REQUIRED_FOR_STAFF = False
# الاختباراتُ القائمةُ تفترض السلوكَ السابق؛ واختباراتُ الحصر تُشغّله بـ override_settings.
SCHEDULE_DEVELOPER_ONLY = False

# ميزانيةُ توليد الجدول في الاختبارات: ثوانٍ لا دقيقة — فاختبارُ «حصّةٍ مستحيلة»
# كان يبحث دقيقتين كاملتين قبل أن يُقرّ بالعجز.
SCHEDULE_TIME_BUDGET_SECONDS = 4

# ── مدقّق الهجرات — بوّابة migration-linter وحدها تستدعيه (P4-1) ──
# لا نموذجَ له ولا هجرة: تسجيلٌ يُتيح أمرَ `lintmigrations` فقط. والحزمةُ في
# requirements-dev.txt وحده (لا تدخل صورةَ الإنتاج)، فوظيفة pytest العاديّة
# (التي لا تثبّتها) لا تُكسَر — التسجيلُ مشروطٌ بوجودها فعلاً.
try:
    import django_migration_linter  # noqa: F401

    INSTALLED_APPS = [*INSTALLED_APPS, "django_migration_linter"]
except ImportError:
    pass

# استثناءٌ واحدٌ بالاسم، لا إسكاتٌ للبوّابة: هجرةُ حذف `operations.StaffEvaluation` هي الخطوة 2 من
# «توسيعٌ ثمّ تقليص» (CLAUDE.md، ADR-0002 §4) — الخطوةُ 1 (#417) أوقفت كلَّ قارئٍ وكاتب وعدُّ الإنتاج صفر.
# والمدقّقُ: `ignore_name_contains` سلسلةٌ واحدة، و`ignore_name` قائمةٌ بأسماءٍ مطابقةٍ تمامًا؛
# فأيُّ حذفٍ آخرَ يُسقطه كما كان، ويحتاج استثناءَه المسمّى.
# وكذلك N-076 (2 من 2): هجرةُ 0092 تحذف عمودَ `Profile.birth_date` وهو الخطوة 2 المقصودة بعد
# استقرار الخطوة 1 (#1584) — الحقلُ خارج الكود والحالة ولا كاتبَ للعمود منذ نشرها.
MIGRATION_LINTER_OPTIONS = {
    "ignore_name_contains": "delete_staffevaluation",
    # وكذلك تقليص Wing.supervisor (2 من 2): هجرة 0094 تحذف عمودَ `core_wing.supervisor_id` وهو الخطوة 2
    # المقصودة بعد استقرار الخطوة 1 (#1589) — الحقلُ خارج الكود والحالة ولا كاتبَ للعمود منذ نشرها.
    "ignore_name": [
        "0092_profile_drop_birth_date_column",
        "0094_wing_drop_supervisor_column",
    ],
}

# مركزُ قيادة الجودة: الجمعُ الذاتيُّ عند قراءة لقطةٍ قديمة يُطلق خيطاً خلفيّاً — لا مكانَ له في اختبارٍ يقرأ الصفحة؛
# ويُختبَر `command_center.refresh` مباشرةً وبإعدادٍ صريح.
QCC_LAZY_REFRESH = False
QCC_NOTIFY_ENABLED = False  # تُفعَّل صراحةً في tests/test_command_center_alerts.py

# التجميدُ مطفأٌ في الاختبارات ليبقى سلوكُ الأهل المُختبَر على حاله؛ وملفّاتُ التجميد ترفعه صراحةً (W-20261008-013).
PARENTS_FROZEN = False

# مضيفو اشتراكات Push في الاختبارات: أسماءٌ محجوزةٌ لا تُحلّ (RFC 2606) تُضاف إلى قائمة المزوّدين،
# فتبقى اختباراتُ السقف والميزانية على عناوينها؛ ورفضُ ما عداها يُختبَر في test_api_audit_fixes.py.
PUSH_ENDPOINT_ALLOWED_HOSTS = [
    *PUSH_ENDPOINT_ALLOWED_HOSTS,  # noqa: F405
    "push.example",
    "push.example.com",
    "push.example.invalid",
    "push.example.test",
    "unique.endpoint.com",
]
