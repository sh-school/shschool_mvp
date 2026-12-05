# مصدرٌ خارجيّ: مهلةُ الجلسة (الخمول والمطلقة) وحفظُ مسوّدة النماذج الطويلة

> **النوع:** نتيجةُ بحثٍ على الإنترنت + قراءةٌ محلّيّة (ليست وثيقةً وزاريّة). **تاريخ الجلب:** 2026-10-05. **الجالب:** 0301 عبر وكيل بحثٍ. **الغرض:** عصفُ 0102 بأمر المالك: «انتهاء الجلسة أثناء العمل يُضيع ما أدخله المستخدم».
> **خلاصةٌ قصيرة:** لا نصَّ قطريّاً تحقّقنا منه بقيمة مهلة. المعاييرُ الدوليّة تطلب **خمولاً ومطلقةً معاً**؛ ومنصّتُنا مطلقةٌ 3600 ث بلا تجديد، أي تطرد المستخدمَ النشطَ بعد ساعةٍ من الدخول.

## ١) مصدر الحقيقة المحلّيّ
| الموضع | ما فيه | النوع · الثقة |
|---|---|---|
| `shschool/settings/production.py:158-160` | `SESSION_COOKIE_AGE = 3600`، `SESSION_EXPIRE_AT_BROWSER_CLOSE = True`، `SESSION_SAVE_EVERY_REQUEST = False` (تعليق MTG-2026-005: توفير كتابة قاعدةٍ لكلّ طلب)؛ السطر 196 محرّك الجلسات db (أو cache عند USE_REDIS_SESSIONS) | كود · عالية |
| `shschool/settings/staging.py:76` | `SESSION_COOKIE_AGE = 7200` | كود |
| `shschool/settings/base.py:318-319` | `HTTPONLY=True`، `SAMESITE=Lax` | كود |
| `docs/privacy/data_retention.md:46` | حذف `django_session` عند `expire_date < now` (تنظيفٌ لا سياسةُ مهلة) | وثيقةٌ داخليّة |
| `docs/privacy`، `docs/security` | لا نصَّ عن مهلة جلسة أو خمول أو خروج تلقائيّ (بحثٌ نصّيّ واسع، لم تُقرأ كلُّ الملفّات يدويّاً) | لا نص |
| `AAdocs/ministry_data/2026_2027` | لا نصَّ مؤكَّداً؛ ملفٌّ واحدٌ طابق الكلماتِ (`05b_health_safety_deep.md:1952`) ولم يُتحقَّق من سياقه (الأرجح لا علاقةَ له) | لم يُتحقَّق |

**أثرٌ محلّيّ:** ما دام `SESSION_SAVE_EVERY_REQUEST=False` فالمهلةُ مطلقةٌ من لحظة إنشاء الجلسة (لا تجديدَ)؛ ولا خمولَ فعليّاً ولا تحذيراً ولا حفظَ مسوّدة.

## ٢) النصوصُ القطريّة
| المصدر | الحالة | الثقة |
|---|---|---|
| سياسة/معيار الضمان الوطنيّ NIA (v2.1) — NCSA. روابط مرشّحة: https://www.ncsa.gov.qa/en/pages/certification-nia و https://assurance.ncsa.gov.qa/en | بحثٌ فقط، **لم تُجلب الوثيقةُ**؛ المصادر الظاهرة مدوّناتٌ تجاريّة. لم تظهر قيمةُ مهلةٍ | منخفضة · **لم يُتحقَّق منه** |
| القانون 13/2016 (الميزان) | **لم يُفحص** في هذه الجولة؛ المعروف أنّه قانونُ مبادئ بلا رقمِ مهلةٍ لكنّ هذا غيرُ متحقَّقٍ بالجلب | **لم يُتحقَّق منه** |
| إرشاداتُ NCSA لحماية البيانات الشخصيّة | لم يُبحث عنها بجلبٍ فعليّ | **لم يُتحقَّق منه** |

## ٣) المعاييرُ الدوليّة (جلبٌ فعليّ؛ الاقتباسُ عبر أداة تلخيصٍ وسيطة فلا يُعدّ حرفيّاً مضموناً)
| المصدر · الرابط | القيمة | النوع · الثقة |
|---|---|---|
| NIST SP 800-63B-3 §4.2.3 — https://pages.nist.gov/800-63-3/sp800-63b.html | AAL2: «authentication of the subscriber SHALL be repeated at least once per 12 hours during an extended usage session, regardless of user activity. Reauthentication of the subscriber SHALL be repeated following any period of inactivity lasting 30 minutes or longer.» | معيار · عالية · حرفيٌّ غيرُ مضمون |
| OWASP ASVS 4.0.3 V3.3.2 — https://github.com/OWASP/ASVS/blob/v4.0.3/4.0/en/0x12-V3-Session-management.md | L1: 30 يوماً؛ L2: 12 ساعة أو 30 دقيقة خمول؛ L3: 12 ساعة أو 15 دقيقة خمول مع 2FA | معيار · عالية |
| OWASP Session Management Cheat Sheet — https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html | «All sessions should implement an idle or inactivity timeout»، و«…an absolute timeout, regardless of session activity». القيمُ المقترحة: خمولٌ 2-5 دقائق للعالية القيمة و15-30 للمنخفضة، ومطلقةٌ 4-8 ساعات لموظّفي المكاتب | إرشاد · القيمُ **ملخّص** غيرُ مؤكَّدة |

## ٤) إمكانيةُ الوصول وحفظُ المسوّدة (W3C)
| المصدر · الرابط | النصّ | الثقة |
|---|---|---|
| WCAG 2.2.1 Timing Adjustable (A) — https://www.w3.org/TR/WCAG22/#timing-adjustable | «The user is warned before time expires and given at least 20 seconds to extend the time limit with a simple action… at least ten times» (أحدُ ثلاثة خيارات) | عالية |
| WCAG 2.2.6 Timeouts (AAA) — https://www.w3.org/WAI/WCAG22/Understanding/timeouts.html | «Users are warned of the duration of any user inactivity that could cause data loss, unless the data is preserved for more than 20 hours when the user does not take any actions.» | عالية |
| WCAG 3.3.7 Redundant Entry | **لم يصل نصُّه** (الجلبُ مقطوع) فلا يُنسَب له شيء | لم يُتحقَّق |
| الحفظ التلقائيّ الدوريّ، تحذيرٌ قبل الانتهاء، إعادةُ مصادقةٍ منبثقة | ممارسةٌ هندسيّةٌ عامّة **بلا مصدرٍ مجلوب**. تنبيه: لا أسرارَ في LocalStorage بحسب سياسة المشروع، فالمسوّدةُ الحسّاسة تُحفظ في الخادم | غيرُ موثَّق |

## ٥) ما لم يُتحقَّق منه
نصُّ NIA ومجالُ Access Control فيه؛ القانون 13/2016 وإرشاداتُ NCSA؛ ASVS 5.0 وNIST 800-63B Rev.4؛ حرفيّةُ قيم OWASP Cheat Sheet؛ نصُّ WCAG 3.3.7؛ وأيُّ مصدرٍ لممارسات حفظ المسوّدة.

## ٦) خلاصةٌ هندسيّة (توصيةٌ لا نصٌّ معياريّ)
مهلةُ المنصّة المطلقة (3600 ث بلا تجديد) أقصرُ بكثيرٍ من حدّ 12 ساعة المطلق، لكنّها ليست «خمولاً»: يُطرد النشطُ بعد ساعةٍ. والتحسينُ المتوافق: تجديدٌ انزلاقيّ (`SESSION_SAVE_EVERY_REQUEST=True` أو بديلٌ بكلفةٍ أقلّ) مع مطلقةٍ منفصلة 8-12 ساعة وخمولٍ 30 دقيقة، وتحذيرٌ ≥ 20 ثانية قبل الانتهاء مع تمديد، وحفظُ مسوّدةٍ في الخادم. القرارُ للمالك.
