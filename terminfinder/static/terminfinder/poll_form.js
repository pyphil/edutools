/* Editor for the suggestions of a poll. The list is kept as JSON in the hidden field "options_json". */
(function () {
  var field = document.getElementById('id_options_json');
  var list = document.getElementById('option-list');
  var empty = document.getElementById('option-empty');
  var dateInput = document.getElementById('add-date');
  var weekday = document.getElementById('add-weekday');
  var start = document.getElementById('add-start');
  var end = document.getElementById('add-end');
  var errorBox = document.getElementById('add-error');
  var lessons = Array.from(document.querySelectorAll('.ec-poll-lessons input'));
  var options = [];
  try { options = JSON.parse(field.value || '[]'); } catch (e) { options = []; }
  if (!Array.isArray(options)) { options = []; }

  function formatDate(value, style) {
    var date = new Date(value + 'T00:00');
    return isNaN(date) ? value : date.toLocaleDateString('de-DE', style);
  }

  function timeLabel(option) {
    if (option.kind === 'lesson') { return option.lesson + '. Stunde'; }
    if (option.kind === 'time') { return option.start + (option.end ? '–' + option.end : '') + ' Uhr'; }
    return 'ganztägig';
  }

  function key(option) {
    return [option.date, option.kind, option.lesson || '', option.start || '', option.end || ''].join('|');
  }

  // same order as on the server: whole days, lessons, times
  function sortKey(option) {
    var lesson = option.kind === 'lesson' ? String(option.lesson).padStart(2, '0') : '';
    return [option.date, option.kind, lesson, option.start || '', option.end || ''].join('|');
  }

  function selectedKind() {
    return document.querySelector('input[name="add-kind"]:checked').value;
  }

  function render() {
    options.sort(function (a, b) { return sortKey(a) < sortKey(b) ? -1 : 1; });
    field.value = JSON.stringify(options);
    empty.hidden = options.length > 0;
    list.replaceChildren();
    var day = null, group = null;
    options.forEach(function (option) {
      if (option.date !== day) {
        day = option.date;
        var row = document.createElement('div');
        row.className = 'ec-poll-day';
        var heading = document.createElement('b');
        heading.textContent = formatDate(day, { weekday: 'short', day: '2-digit', month: '2-digit', year: 'numeric' });
        group = document.createElement('div');
        group.className = 'ec-poll-chips';
        row.append(heading, group);
        list.append(row);
      }
      var chip = document.createElement('span');
      chip.className = 'ec-poll-chip';
      chip.append(timeLabel(option));
      var remove = document.createElement('button');
      remove.type = 'button';
      remove.title = 'Entfernen';
      remove.setAttribute('aria-label', formatDate(option.date) + ', ' + timeLabel(option) + ' entfernen');
      remove.innerHTML = '<i class="bi bi-x-lg"></i>';
      remove.addEventListener('click', function () {
        if (option.votes && !confirm('Für diesen Termin gibt es schon ' + option.votes +
            (option.votes === 1 ? ' Zusage' : ' Zusagen') + '. Beim Speichern werden sie gelöscht. Trotzdem entfernen?')) { return; }
        options.splice(options.indexOf(option), 1);
        render();
      });
      chip.append(remove);
      group.append(chip);
    });
  }

  function add() {
    var kind = selectedKind(), date = dateInput.value, added = [];
    errorBox.textContent = '';
    if (!date) { errorBox.textContent = 'Bitte ein Datum wählen.'; dateInput.focus(); return false; }
    if (dateInput.min && date < dateInput.min) { errorBox.textContent = 'Das Datum liegt in der Vergangenheit.'; return false; }
    if (kind === 'lesson') {
      lessons.filter(function (box) { return box.checked; }).forEach(function (box) {
        added.push({ date: date, kind: kind, lesson: Number(box.value) });
      });
      if (!added.length) { errorBox.textContent = 'Bitte mindestens eine Stunde wählen.'; return false; }
    } else if (kind === 'time') {
      if (!start.value) { errorBox.textContent = 'Bitte den Beginn angeben.'; start.focus(); return false; }
      if (end.value && end.value <= start.value) { errorBox.textContent = 'Das Ende muss nach dem Beginn liegen.'; return false; }
      added.push({ date: date, kind: kind, start: start.value, end: end.value });
    } else {
      added.push({ date: date, kind: kind });
    }
    var known = options.map(key);
    var fresh = added.filter(function (option) { return known.indexOf(key(option)) === -1; });
    if (!fresh.length) { errorBox.textContent = 'Diesen Vorschlag gibt es schon.'; return false; }
    options = options.concat(fresh);
    render();
    return true;
  }

  document.querySelectorAll('input[name="add-kind"]').forEach(function (radio) {
    radio.addEventListener('change', function () {
      errorBox.textContent = '';
      document.querySelectorAll('[data-kind]').forEach(function (el) { el.hidden = el.dataset.kind !== selectedKind(); });
    });
  });
  dateInput.addEventListener('input', function () {
    weekday.textContent = dateInput.value ? formatDate(dateInput.value, { weekday: 'long' }) : '';
  });
  document.getElementById('add-button').addEventListener('click', add);
  // Enter inside the editor adds a suggestion instead of submitting the whole form
  document.getElementById('option-add').addEventListener('keydown', function (event) {
    if (event.key === 'Enter' && event.target.matches('input')) { event.preventDefault(); add(); }
  });
  document.getElementById('poll-form').addEventListener('submit', function (event) {
    // the most common slip: date and lesson chosen, but "add" was not clicked
    if (!options.length && !add()) {
      event.preventDefault();
      document.getElementById('option-add').scrollIntoView({ block: 'center' });
    }
  });
  render();
})();
