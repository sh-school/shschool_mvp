from django.apps import AppConfig


class PulseConfig(AppConfig):
    """سؤال الأسبوع (PUL-01): أساسٌ بلا واجهة — إجاباتٌ مجهولة بلا مستخدمٍ ولا وقت."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "pulse"
    verbose_name = "سؤال الأسبوع"
