#!/usr/bin/env bash
# W-20261208-006: تحويلُ مصادر أرشيف Ubuntu إلى قائمة مرايا (mirror+file) حتى يتحوّل apt تلقائيًّا
# إلى خادمٍ بديل حين يتعطّل الخادمُ الحاليّ (us-west-2.ec2 مثلًا في 2026-12-08).
#
# الاستعمال: mirror_fallback.sh <ملف-القائمة> <ملفات-المصادر...>
#   - الخادمُ الحاليّ أولًا في القائمة، ثم archive.ubuntu.com إن لم يكن بينها.
#   - security.ubuntu.com (جيب الأمن) لا يُمسّ؛ لا يُكتب اسمُ إصدارٍ، فيعمل مع noble وresolute وغيرهما.
#   - ملفٌّ غيرُ موجود يُتخطّى، والتشغيلُ الثاني لا يغيّر شيئًا (idempotent).
set -euo pipefail

readonly ARCHIVE_DEFAULT="http://archive.ubuntu.com/ubuntu/"
# أيُّ مضيفٍ ينتهي بـarchive.ubuntu.com (إقليميّ أو الأصليّ)، وتُقطع الكلمةُ عند المسافة أو نهاية السطر
readonly URI_RE='https?://([A-Za-z0-9-]+\.)*archive\.ubuntu\.com/[^[:space:]]*'

if [ "$#" -lt 2 ]; then
  echo "الاستعمال: $0 <ملف-القائمة> <ملفات-المصادر...>" >&2
  exit 2
fi
list_file="$1"
shift

# جمعُ المرايا بترتيب ظهورها في الملفات بلا تكرار
uris=()
for src in "$@"; do
  [ -f "$src" ] || continue
  while IFS= read -r uri; do
    seen=0
    for known in ${uris[@]+"${uris[@]}"}; do
      if [ "$known" = "$uri" ]; then
        seen=1
        break
      fi
    done
    if [ "$seen" -eq 0 ]; then
      uris+=("$uri")
    fi
  done < <(grep -Eo "$URI_RE" "$src" || true)
done

if [ "${#uris[@]}" -eq 0 ]; then
  echo "لا مصدر archive.ubuntu.com في الملفات؛ لا تغيير"
  exit 0
fi

# archive.ubuntu.com نفسه احتياطيٌّ أخير إن لم يكن الخادمُ الحاليّ هو هو
has_default=0
for uri in "${uris[@]}"; do
  case "$uri" in
    http://archive.ubuntu.com/* | https://archive.ubuntu.com/*) has_default=1 ;;
  esac
done
if [ "$has_default" -eq 0 ]; then
  uris+=("$ARCHIVE_DEFAULT")
fi

printf '%s\n' "${uris[@]}" > "$list_file"

# استبدالُ كلِّ مرآةٍ بمرجع mirror+file واحدٍ يشير إلى القائمة
for src in "$@"; do
  [ -f "$src" ] || continue
  sed -E -i "s#${URI_RE}#mirror+file:${list_file}#g" "$src"
done

echo "مرايا apt بالترتيب: ${uris[*]}"
