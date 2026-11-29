"""عزلُ جدولَي التقرير الشهري على مستوى الصفّ (W-20261129-003)."""

from django.db import migrations

TABLES = ("parents_monthlyreportcycle", "parents_monthlyreportentry")


def _enable(table: str) -> str:
    predicate = f"{table}.school_id = public.app_rls_school()"
    return f"""
ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS school_isolation ON public.{table};

CREATE POLICY school_isolation ON public.{table}
    USING ({predicate})
    WITH CHECK ({predicate});
"""


def _disable(table: str) -> str:
    return f"""
DROP POLICY IF EXISTS school_isolation ON public.{table};
ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY;
"""


class Migration(migrations.Migration):
    dependencies = [
        ("parents", "0004_monthly_report"),
        ("core", "0037_rls_tenant_identity_from_db_role"),
    ]

    operations = [
        migrations.RunSQL(sql=_enable(table), reverse_sql=_disable(table)) for table in TABLES
    ]
