from django.apps import AppConfig


class QualityConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "quality"
    verbose_name = "الجودة والخطة التشغيلية"

    def ready(self):
        from core.exports import registry as export_registry
        from core.module_registry import register_module

        from .supervisor_followup_exports import KIND, build_followup_pdf

        # نموذج 19: خلفيٌّ افتراضاً (لا قياسَ p95 يبرّر المتزامن).
        export_registry.register(
            KIND, build=build_followup_pdf, capability="quality.supervisor_followup_view"
        )

        # الوحدة الفرعية أولاً (أطول مسار)
        register_module(
            name="quality_evaluations",
            label="تقييمات الجودة",
            url_prefix="/quality/evaluations/",
            allowed_roles={
                "principal",
                "vice_admin",
                "vice_academic",
                "coordinator",
                "teacher",
                "ese_teacher",
                "specialist",
                "social_worker",
                "psychologist",
                "academic_advisor",
                "nurse",
                "librarian",
                "bus_supervisor",
                "admin_supervisor",
                "admin",
                "secretary",
                "it_technician",
                # v7 — كل الموظفين يُقيَّمون
                "activities_coordinator",
                "e_projects_coordinator",
                "teacher_assistant",
                "ese_assistant",
                "speech_therapist",
                "occupational_therapist",
                "receptionist",
                "transport_officer",
                # أدوارٌ تسمّيها الاستماراتُ الوزاريّةُ نصّاً وتُبذر قوالبُها — فبلا هذه تُقيَّم
                # ولا ترى تقريرَها ولا تُقرّ به، فلا تبدأ مهلةُ التظلّم (المادة 20).
                "student_observer",
                "services_worker",
                "support_companion",
                "messenger",
                "storekeeper",
                "canteen_supervisor",
                "accountant",
                "lab_technician",
            },
            sort_order=21,
            parent="quality",
        )
        # متابعةُ الأداء الإداريّ: بوّابتُها أضيقُ من الأمّ وفيها الموظّفُ المُتابَعُ ليقرأ متابعاتِه وحدَها.
        register_module(
            name="quality_supervisor_followups",
            label="متابعة الأداء الإداري",
            url_prefix="/quality/supervisor-follow-ups/",
            allowed_roles={
                "principal",
                "vice_admin",
                "admin_supervisor",
                "social_worker",
                "psychologist",
                "storekeeper",
                "receptionist",
                "student_affairs_coordinator",
                "it_technician",
                "student_observer",
                # الأكاديميّة (W-20261128-009)
                "vice_academic",
                "activities_coordinator",
                "librarian",
                "e_projects_coordinator",
                "lab_technician",
                "coordinator",
                "academic_advisor",
            },
            sort_order=22,
            parent="quality",
        )
        # سجلُّ الخطط المدرسية: صاحبُ الخطة من أيّ دورٍ للطاقم (W-20261204-004)، والحصرُ في العروض.
        from core.models.access import ALL_STAFF_ROLES

        register_module(
            name="quality_school_plans",
            label="الخطط المدرسية",
            url_prefix="/quality/school-plans/",
            allowed_roles=set(ALL_STAFF_ROLES),
            sort_order=23,
            parent="quality",
        )
        # متابعاتُ الوزارة: مسؤولُ التوصية من أيّ دورٍ للطاقم (W-20261204-005)، والحصرُ في العروض.
        register_module(
            name="quality_ministry_followups",
            label="متابعات الوزارة",
            url_prefix="/quality/ministry-follow-ups/",
            allowed_roles=set(ALL_STAFF_ROLES),
            sort_order=24,
            parent="quality",
        )
        register_module(
            name="quality",
            label="الجودة والتطوير",
            url_prefix="/quality/",
            # بوّابةُ الوحدة يجب أن تسع من تسمّيه صلاحياتُها: كان
            # `academic_advisor` في `OBSERVATION_CREATE` — أي يُنشئ زيارةً
            # إشرافية — و`activities_coordinator` في `OBSERVATION_SELF_CREATE`،
            # وكلاهما محجوبٌ عن `/quality/` كلّها. فالإذنُ مكتوبٌ في موضعٍ
            # وممنوعٌ في آخر، والوسيطُ يسبق الدالّة فيردّهما قبل أن تُقرأ.
            allowed_roles={
                "principal",
                "vice_admin",
                "vice_academic",
                "coordinator",
                "activities_coordinator",
                "e_projects_coordinator",
                "academic_advisor",
                "teacher",
                "ese_teacher",
                "specialist",
                "social_worker",
                # وأخصائيّا النطق والعلاج الوظائفيّ ومساعدا المعلّم في
                # `QUALITY_VIEW` — «يتابعون أهدافهم في الخطة» — وكانت
                # البوّابةُ تردّهم قبل أن تُقرأ صلاحيّتُهم.
                "speech_therapist",
                "occupational_therapist",
                "teacher_assistant",
                "ese_assistant",
                "psychologist",
            },
            sort_order=20,
        )
