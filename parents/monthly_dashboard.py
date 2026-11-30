"""لوحاتُ إنجاز «التقرير الشهري» وقاعدةُ التذكير (W-20261129-006) — قراءةٌ فقط.

الإنجازُ: طلابٌ رُصد لهم الأكاديميُّ والسلوكيُّ من طلاب الإسناد. وعددُ الاستعلامات ثابتٌ
لا يزيد بزيادة المعلّمين.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from django.core.exceptions import PermissionDenied

from core.models import Membership, School

from . import monthly_selectors as selectors
from .models import MonthlyReportCycle

NO_DEPARTMENT = "none"
_STAFF_ROLES = ("teacher", "ese_teacher", "coordinator")


def _percent(done: int, total: int) -> int:
    return done * 100 // total if total else 100


@dataclass
class TeacherRow:
    teacher: Any
    loads: list[selectors.Load] = field(default_factory=list)
    can_remind: bool = False

    @property
    def done(self) -> int:
        return sum(load.done for load in self.loads)

    @property
    def total(self) -> int:
        return sum(load.total for load in self.loads)

    @property
    def percent(self) -> int:
        return _percent(self.done, self.total)

    @property
    def complete(self) -> bool:
        return all(load.complete for load in self.loads)

    @property
    def last_at(self) -> datetime | None:
        return max((load.last_at for load in self.loads if load.last_at), default=None)

    @property
    def status(self) -> str:
        if self.complete:
            return "complete"
        return "running" if self.last_at else "idle"


@dataclass
class Totals:
    """مجاميعُ مجموعةِ معلّمين — للقسم وللمدرسة بالحساب نفسِه."""

    teachers: list[TeacherRow]

    @property
    def done(self) -> int:
        return sum(row.done for row in self.teachers)

    @property
    def total(self) -> int:
        return sum(row.total for row in self.teachers)

    @property
    def percent(self) -> int:
        return _percent(self.done, self.total)

    @property
    def complete_count(self) -> int:
        return sum(row.complete for row in self.teachers)

    @property
    def incomplete_count(self) -> int:
        return len(self.teachers) - self.complete_count


@dataclass
class DepartmentBoard(Totals):
    key: str = ""
    name: str = ""
    coordinators: list[Any] = field(default_factory=list)
    opened: bool = False


@dataclass
class Dashboard(Totals):
    """`teachers` هنا بلا تكرارٍ ولو كان المعلّمُ في قسمين."""

    officer: bool = False
    departments: list[DepartmentBoard] = field(default_factory=list)


@dataclass
class ReminderScope:
    """من يحقّ تذكيرُه (`allowed`)، ومن عليه نواقصُ منهم مع نوع رسالته (`pending`)."""

    allowed: set[Any] = field(default_factory=set)
    pending: dict[Any, str] = field(default_factory=dict)


def _memberships(school: School) -> list[Membership]:
    return list(
        Membership.objects.filter(
            school=school,
            is_active=True,
            department_obj__isnull=False,
            role__name__in=_STAFF_ROLES,
        )
        .select_related("department_obj", "role", "user")
        .order_by("department_obj__sort_order", "department_obj__name", "user__full_name")
    )


def _teacher_rows(loads: list[selectors.Load]) -> dict[Any, TeacherRow]:
    rows: dict[Any, TeacherRow] = {}
    for load in loads:
        rows.setdefault(load.teacher.pk, TeacherRow(load.teacher)).loads.append(load)
    return rows


def _slowest_first(rows: list[TeacherRow]) -> list[TeacherRow]:
    return sorted(rows, key=lambda r: (r.complete, r.percent, r.teacher.full_name))


def _departments(
    memberships: list[Membership], rows: dict[Any, TeacherRow]
) -> list[DepartmentBoard]:
    """الأقسامُ بمعلّميها ذوي الإسناد، الأقلُّ إنجازاً أوّلاً؛ ومن لا قسمَ له في آخرها."""
    names: dict[str, str] = {}
    members: dict[str, set[Any]] = defaultdict(set)
    heads: dict[str, dict[Any, Any]] = defaultdict(dict)
    for membership in memberships:
        key = str(membership.department_obj_id)
        names[key] = membership.department_obj.name
        members[key].add(membership.user_id)
        if membership.role.name == "coordinator":
            heads[key][membership.user_id] = membership.user
    boards = []
    for key, name in names.items():
        teachers = [rows[pk] for pk in members[key] if pk in rows]
        if teachers:
            boards.append(
                DepartmentBoard(
                    _slowest_first(teachers), key, name, coordinators=list(heads[key].values())
                )
            )
    boards.sort(key=lambda b: (b.percent, b.name))
    placed: set[Any] = set().union(*members.values())
    orphans = [row for pk, row in rows.items() if pk not in placed]
    if orphans:
        boards.append(DepartmentBoard(_slowest_first(orphans), NO_DEPARTMENT, "بلا قسم"))
    return boards


def dashboard(cycle: MonthlyReportCycle, user: Any, department: str = "") -> Dashboard:
    """المسؤولُ يرى كلَّ الأقسام، والمنسّقُ قسمَه وحدَه، وغيرُهما 403."""
    school = cycle.school
    officer = selectors.is_officer(user, school)
    own_ids = selectors.coordinator_teacher_ids(user)
    if not officer and not own_ids:
        raise PermissionDenied
    own = user.department_obj if own_ids else None
    own_key = str(own.pk) if own else ""
    if department and not officer and department != own_key:
        raise PermissionDenied

    rows = _teacher_rows(selectors.teacher_loads(school, None if officer else own_ids, cycle))
    for pk, row in rows.items():
        row.can_remind = cycle.is_open and pk in own_ids and pk != user.pk and not row.complete

    everyone = _slowest_first(list(rows.values()))
    if officer:
        boards = _departments(_memberships(school), rows)
    else:
        boards = [DepartmentBoard(everyone, own_key, own.name if own else "قسمي")]
    for board in boards:
        board.opened = not officer or board.key == department
        # زرُّ تذكير المنسّق للمسؤول وحدَه، وفي القسم الذي فيه نواقص.
        if officer and cycle.is_open and board.incomplete_count:
            board.coordinators = [c for c in board.coordinators if c.pk != user.pk]
        else:
            board.coordinators = []
    return Dashboard(everyone, officer, boards)


def reminder_scope(cycle: MonthlyReportCycle, user: Any) -> ReminderScope:
    """المسؤولُ يذكّر منسّقي الأقسام فقط، والمنسّقُ معلّمي قسمه فقط؛ والجامعُ بينهما له الاثنان."""
    school = cycle.school
    officer = selectors.is_officer(user, school)
    own_ids = selectors.coordinator_teacher_ids(user)
    scope = ReminderScope()
    if not officer and not own_ids:
        return scope
    rows = _teacher_rows(selectors.teacher_loads(school, cycle=cycle))
    incomplete = {pk for pk, row in rows.items() if not row.complete}
    if officer:
        memberships = _memberships(school)
        # منسّقُ قسمٍ بلا إسنادٍ يبقى مسموحاً تذكيرُه، ولا نواقصَ لقسمه.
        scope.allowed = {m.user_id for m in memberships if m.role.name == "coordinator"}
        scope.allowed.discard(user.pk)
        for board in _departments(memberships, rows):
            if board.incomplete_count:
                scope.pending.update(
                    {c.pk: "coordinator" for c in board.coordinators if c.pk != user.pk}
                )
    others = own_ids - {user.pk}
    scope.allowed |= others
    scope.pending.update(dict.fromkeys(others & incomplete, "teacher"))
    return scope
