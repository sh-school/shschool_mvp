// التقرير الشهري: حفظٌ تلقائيّ لكلّ سطر، وتأكيدٌ قبل استبدال ما أُدخل.
(function () {
  "use strict";
  var fill = document.getElementById("mr-fill");
  // نافذةُ التأكيد يملكها base.js عبر data-confirm: تُضاف حين يُطلب الاستبدالُ وحدَه.
  if (fill) {
    fill.elements.overwrite.addEventListener("change", function () {
      if (this.checked) {
        fill.setAttribute("data-confirm", "سيُستبدل ما أُدخل في كل السطور. متابعة؟");
      } else {
        fill.removeAttribute("data-confirm");
      }
    });
  }
  var sheet = document.getElementById("mr-sheet");
  var status = document.getElementById("mr-status");
  if (!sheet) return;
  var token = document.querySelector("[name=csrfmiddlewaretoken]").value;
  var queues = {};

  function send(row) {
    var body = new FormData();
    body.append("student", row.dataset.student);
    body.append("academic", row.querySelector("[name=academic]").value);
    body.append("behavior", row.querySelector("[name=behavior]").value);
    row.querySelectorAll("[name=notes]:checked").forEach(function (box) {
      body.append("notes", box.value);
    });
    status.textContent = "جارٍ الحفظ…";
    return fetch(sheet.dataset.saveUrl, {
      method: "POST",
      body: body,
      headers: { "X-CSRFToken": token },
      credentials: "same-origin",
    }).then(function (response) {
      if (!response.ok) throw new Error("save");
      status.textContent = "حُفظ.";
    }).catch(function () {
      status.textContent = "تعذّر الحفظ — أعد تحميل الصفحة (ربما أُغلقت الدورة).";
    });
  }

  // طلباتُ الطالب الواحد بالتسلسل كي لا يسبق القديمُ الجديد.
  sheet.addEventListener("change", function (event) {
    var row = event.target.closest("tr[data-student]");
    if (!row) return;
    var id = row.dataset.student;
    queues[id] = (queues[id] || Promise.resolve()).then(function () { return send(row); });
  });
})();
