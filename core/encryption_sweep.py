"""W-20261214-001: كنسُ الحقول المشفَّرة — يُشفّر ما بقي من نصٍّ صريحٍ في عمودٍ صار `EncryptedTextField`.

مكوّنٌ مشتركٌ لبطاقات U-12 الثلاث: السجلُّ `FIELDS` واحدٌ يُضاف إليه في كلّ بطاقة، والهجرةُ
والأمرُ يقرآنه فلا تتكرّر القائمة. لا يُطبع نصٌّ ولا قيمةٌ هنا؛ الأعدادُ وحدها.
"""

from __future__ import annotations

from typing import Any

from django.db import connections, router, transaction

#: بادئةُ رمز Fernet — ما بدأ بها فهو مشفَّر.
FERNET_PREFIX = "gAAAAA"

#: (التطبيق، النموذج، الحقول) — يُضاف إليه في كلّ بطاقة من U-12.
FIELDS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("operations", "AbsenceExcuse", ("notes", "override_reason", "rejection_reason")),
    ("operations", "TardinessExcuse", ("reason",)),
    ("operations", "ExcusedExit", ("reason",)),
    ("operations", "ExitPermit", ("note",)),
    ("operations", "StudentAttendance", ("excuse_notes",)),
    ("operations", "AbsenceActionLog", ("note",)),
    ("operations", "GuardianContact", ("note",)),
    ("assessments", "StudentAssessmentGrade", ("notes",)),
    ("staff_affairs", "LeaveRequest", ("reason", "rejection_reason")),
    ("staff_affairs", "StaffAttendance", ("accepted_excuse",)),
    ("staff_affairs", "PermitRequest", ("reason",)),
    ("operations", "TeacherAbsence", ("reason_notes",)),
    ("operations", "ClassExit", ("followup_reason",)),
    ("assessments", "ExamDeprivation", ("note",)),
    ("assessments", "ExamMisconduct", ("note",)),
    (
        "exam_control",
        "ExamIncident",
        ("description", "injuries", "action_taken", "attachments", "recommendations"),
    ),
)


def _where(model: Any, field: str) -> tuple[Any, str, str, str]:
    """(الاتصال، الجدول، عمود الحقل، عمود المفتاح) بأسماءٍ مقتبسة من الميتا."""
    conn = connections[router.db_for_write(model)]
    qn = conn.ops.quote_name
    return (
        conn,
        qn(model._meta.db_table),
        qn(model._meta.get_field(field).column),
        qn(model._meta.pk.column),
    )


def plaintext_pks(model: Any, field: str, batch: int = 500, after: Any = None) -> list[Any]:
    """مفاتيحُ الصفوف التي قيمتُها غير فارغةٍ ولا تبدأ ببادئة Fernet، مرتّبةً بالمفتاح وبحدّ `batch`.

    استعلامٌ خامٌ على `db_table` كي لا يمرّ بفكّ التشفير. `after` يحصر ما بعد مفتاحٍ معيَّن
    فيتقدّم الكنسُ دائماً حتى لو تعذّر التشفير (لا حلقةَ لا تنتهي).
    """
    conn, table, col, pk_col = _where(model, field)
    sql = (
        f"SELECT {pk_col} FROM {table} "  # noqa: S608 — أسماءٌ من الميتا لا من مدخلات
        f"WHERE {col} IS NOT NULL AND {col} <> '' AND {col} NOT LIKE %s"
    )
    params: list[Any] = [FERNET_PREFIX + "%"]
    if after is not None:
        sql += f" AND {pk_col} > %s"
        params.append(after)
    sql += f" ORDER BY {pk_col} LIMIT %s"
    params.append(batch)
    with conn.cursor() as cursor:
        cursor.execute(sql, params)
        return [row[0] for row in cursor.fetchall()]


def count_plaintext(model: Any, field: str) -> int:
    """عددُ الصفوف الصريحة في حقلٍ (عدٌّ لا نصّ)."""
    conn, table, col, _pk = _where(model, field)
    sql = (
        f"SELECT COUNT(*) FROM {table} "  # noqa: S608
        f"WHERE {col} IS NOT NULL AND {col} <> '' AND {col} NOT LIKE %s"
    )
    with conn.cursor() as cursor:
        cursor.execute(sql, [FERNET_PREFIX + "%"])
        return int(cursor.fetchone()[0])


def sweep(model: Any, fields: Any, batch: int = 500) -> dict[str, int]:
    """يشفّر كلَّ صفٍّ صريحٍ في الحقول: يقرؤه بالـORM (يُعاد صريحاً) ثمّ يكتبه فيُشفَّر عند الحفظ.

    متكرّرٌ بلا أثر: الصفُّ المشفَّر والفارغ لا يُلمسان، فالتشغيلُ الثاني يعطي 0.
    """
    db = router.db_for_write(model)
    # _base_manager: السجلّ المضاف إليه فقط (AbsenceActionLog) يرفض مديرُه الافتراضيّ update.
    manager = model._base_manager.using(db)
    done: dict[str, int] = {}
    for field in fields:
        n = 0
        after = None
        while True:
            pks = plaintext_pks(model, field, batch, after=after)
            if not pks:
                break
            for pk in pks:
                # القراءةُ والكتابةُ في معاملةٍ واحدة بقفل الصفّ (لصفٍّ واحدٍ لا للدفعة): فمن
                # مسح النصَّ في اللحظة نفسها لا يعيده الكنسُ (tardiness_delete).
                with transaction.atomic(using=db):
                    value = (
                        manager.select_for_update()
                        .filter(pk=pk)
                        .values_list(field, flat=True)
                        .first()
                    )
                    if value:
                        manager.filter(pk=pk).update(**{field: value})
                        n += 1
            after = pks[-1]
        done[field] = n
    return done
