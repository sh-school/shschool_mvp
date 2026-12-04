/**
 * استمارةُ المتابعة الوزارية: حقلُ المادة للتوجيه التربويّ وحدَه، وصفوفُ التوصيات، ومسوّدةٌ محلّيّةٌ
 * تلقائيّة (data-draft-key) تُسقط إن كان المحفوظُ أحدثَ منها وتُمسح بعد حفظٍ ناجح (data-draft-clear).
 * بلا شيفرةٍ مضمَّنة (CSP): كلُّ شيءٍ بسمات data-*. والتحقّقُ نفسُه في الخادم.
 */
(function () {
  'use strict';

  function forget(key) {
    try { window.localStorage.removeItem(key); } catch (e) { /* لا تخزين */ }
  }

  var clearer = document.querySelector('[data-draft-clear]');
  var toClear = clearer ? (clearer.getAttribute('data-draft-clear') || '').trim() : '';
  if (toClear) {
    toClear.split(/\s+/).forEach(forget);
    // لئلّا يمسح تحديثُ الصفحة مسوّدةً كُتبت بعد الحفظ.
    window.history.replaceState(window.history.state, '', window.location.pathname);
  }

  var form = document.querySelector('[data-minfu-form]');
  if (!form) return;

  var key = form.getAttribute('data-draft-key');
  var version = form.getAttribute('data-draft-version');
  var list = form.querySelector('[data-minfu-recs]');
  var removed = form.querySelector('[data-minfu-removed]');
  var template = form.querySelector('[data-minfu-template]');
  var entity = form.querySelector('[data-minfu-entity]');
  var subject = form.querySelector('[data-minfu-subject]');
  var ROW = ['rec_id', 'rec_text', 'rec_assignee', 'rec_due'];
  var SKIP = /^(csrfmiddlewaretoken|attachments|removed_id|rec_id|rec_text|rec_assignee|rec_due)$/;

  // معرّفٌ ثابتٌ للصفّ الجديد فتبقى إعادةُ الإرسال متساويةَ الأثر.
  function newId() {
    return window.crypto && window.crypto.randomUUID ? window.crypto.randomUUID() : '';
  }

  function field(row, name) {
    return row.querySelector('[name="' + name + '"]');
  }

  function addRow(values) {
    var row = template.content.firstElementChild.cloneNode(true);
    ROW.forEach(function (name, index) { field(row, name).value = values[index] || ''; });
    if (!field(row, 'rec_id').value) field(row, 'rec_id').value = newId();
    list.appendChild(row);
    return row;
  }

  function addRemoved(id) {
    var input = document.createElement('input');
    input.type = 'hidden';
    input.name = 'removed_id';
    input.value = id;
    removed.appendChild(input);
  }

  function showSubject() {
    var wanted = entity.value === entity.getAttribute('data-supervision');
    var select = subject.querySelector('select');
    subject.hidden = !wanted;
    select.required = wanted;
    if (!wanted) select.value = '';
  }

  function snapshot() {
    var fields = {};
    Array.prototype.forEach.call(form.elements, function (el) {
      if (!el.name || SKIP.test(el.name) || el.type === 'submit' || el.type === 'file') return;
      fields[el.name] = el.value;
    });
    var recs = Array.prototype.map.call(list.children, function (row) {
      return ROW.map(function (name) { return field(row, name).value; });
    });
    var gone = Array.prototype.map.call(removed.children, function (el) { return el.value; });
    return { v: version, fields: fields, recs: recs, removed: gone };
  }

  function save() {
    try { window.localStorage.setItem(key, JSON.stringify(snapshot())); } catch (e) { /* لا تخزين */ }
  }

  function restore() {
    var draft = null;
    try { draft = JSON.parse(window.localStorage.getItem(key) || 'null'); } catch (e) { draft = null; }
    if (!draft) return;
    if (draft.v !== version) { forget(key); return; }
    Object.keys(draft.fields || {}).forEach(function (name) {
      var el = form.querySelector('[name="' + name + '"]');
      if (el) el.value = draft.fields[name];
    });
    list.textContent = '';
    (draft.recs || []).forEach(addRow);
    removed.textContent = '';
    (draft.removed || []).forEach(addRemoved);
    if (window.showToast) window.showToast('استُعيدت مسودة غير محفوظة من هذا الجهاز.', 'info');
  }

  restore();
  showSubject();
  Array.prototype.forEach.call(list.querySelectorAll('[name="rec_id"]'), function (el) {
    if (!el.value) el.value = newId();
  });

  form.addEventListener('input', save);
  form.addEventListener('change', function (event) {
    if (event.target === entity) showSubject();
    save();
  });
  form.addEventListener('click', function (event) {
    if (event.target.closest('[data-minfu-add]')) {
      addRow([]).querySelector('textarea').focus();
      save();
      return;
    }
    var remove = event.target.closest('[data-minfu-remove]');
    if (remove) {
      var row = remove.closest('li');
      var id = field(row, 'rec_id').value;
      if (id) addRemoved(id);
      row.remove();
      save();
    }
  });
  // Enter في حقلٍ مفرد لا يُرسل الاستمارة؛ الحفظُ بنقر الزرّ.
  form.addEventListener('keydown', function (event) {
    if (event.key === 'Enter' && event.target.tagName === 'INPUT') event.preventDefault();
  });
})();
