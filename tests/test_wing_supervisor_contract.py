"""حارسة عقد تقليص Wing.supervisor بعد الخطوة 2 (0094): العمود والحقل خرجا معًا.

الخطوة 1 (0093) كانت تكتب في العمود وتقرؤه؛ بعد حذفه لم يبقَ ما يُختبر بالكتابة إليه.
هذان الاختباران يثبتان أن القاعدة والنموذج لا يحملان المشرف الإداريّ للجناح بعد الآن.
"""

import pytest
from django.core.exceptions import FieldDoesNotExist
from django.db import connection

from core.models import Wing

pytestmark = pytest.mark.django_db


def test_core_wing_table_has_no_supervisor_id_column():
    with connection.cursor() as cursor:
        columns = {
            c.name for c in connection.introspection.get_table_description(cursor, "core_wing")
        }
    assert "supervisor_id" not in columns


def test_wing_model_has_no_supervisor_field():
    with pytest.raises(FieldDoesNotExist):
        Wing._meta.get_field("supervisor")
