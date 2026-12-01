"""أجنحةُ الاختبار بمشرفيها — بالتعيين (`WingAssignment`) لا بالعمود المهجور `Wing.supervisor`."""

import datetime as dt
from typing import Any

from core.models import Wing, WingAssignment

#: بدايةٌ قديمةٌ فيحمل المعيَّنُ الجناحَ في كلّ يومٍ يقرؤه الاختبار.
SINCE = dt.date(2000, 1, 1)


def hold(wing: Wing, user: Any, start: dt.date = SINCE) -> WingAssignment:
    """يعيّن `user` مشرفاً للجناح تعييناً مفتوحاً."""
    return WingAssignment.objects.create(
        wing=wing, role="wing_supervisor", user=user, start_date=start
    )


def held_wing(*, supervisor: Any = None, **fields: Any) -> Wing:
    """جناحٌ، ومعه تعيينُ مشرفه إن سُمّي."""
    wing = Wing.objects.create(**fields)
    if supervisor is not None:
        hold(wing, supervisor)
    return wing
