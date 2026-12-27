/* Sends the reminders batch by batch, so that no request runs into the timeout of the web server */
(function () {
  'use strict';

  var form = document.getElementById('mail-form');
  var button = document.getElementById('reminder-send');
  if (!form || !button || !window.fetch) { return; }

  var progress = document.getElementById('reminder-progress');
  var bar = progress.querySelector('.progress-bar');
  var statusBox = document.getElementById('reminder-status');
  var resetForm = document.getElementById('reminder-reset');

  // Give up if the mail service keeps failing or asks for a very long pause
  var MAX_FAILED_IN_A_ROW = 3;
  var MAX_WAITS_IN_A_ROW = 5;
  var MAX_WAIT_SECONDS = 300;

  var running = false;

  function show(text, variant, failed) {
    statusBox.hidden = false;
    statusBox.className = 'alert mt-3 mb-0 alert-' + variant;
    statusBox.textContent = text;
    if (failed && failed.length) {
      var list = document.createElement('ul');
      list.className = 'mb-0 mt-2';
      failed.forEach(function (label) {
        var item = document.createElement('li');
        item.textContent = label;
        list.appendChild(item);
      });
      statusBox.appendChild(list);
    }
  }

  function setProgress(handled, all) {
    var percent = all ? Math.round(100 * handled / all) : 100;
    progress.hidden = false;
    bar.style.width = percent + '%';
    bar.parentNode.setAttribute('aria-valuenow', percent);
  }

  function setCounts(result) {
    document.getElementById('reminder-done').textContent = result.done;
    document.getElementById('reminder-total').textContent = result.total;
    document.getElementById('reminder-pending').textContent = result.pending;
    form.dataset.pending = result.pending;
    resetForm.hidden = !result.done;
  }

  function pause(seconds) {
    return new Promise(function (resolve) { setTimeout(resolve, seconds * 1000); });
  }

  function sendBatch(data, after) {
    data.set('after', after);
    return fetch(form.action, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Accept': 'application/json' },
      body: data
    }).then(function (response) {
      var type = response.headers.get('Content-Type') || '';
      // e.g. the login page after the session has expired
      if (type.indexOf('application/json') === -1) { throw new Error('HTTP ' + response.status); }
      return response.json();
    });
  }

  async function run(data) {
    var after = 0, sent = 0, failed = [], failedInARow = 0, waitsInARow = 0;

    function stop(reason) {
      show(reason + ' Bisher wurden ' + sent + ' Erinnerungen verschickt. ' +
        'Mit einem erneuten Klick geht es bei den offenen Terminen weiter.', 'danger', failed);
    }

    for (;;) {
      var result;
      try {
        result = await sendBatch(data, after);
      } catch (error) {
        stop('Der Versand wurde unterbrochen. Bitte die Seite neu laden.');
        return;
      }
      if (result.error) {
        if (result.pending !== undefined) { setCounts(result); }
        stop(result.error);
        return;
      }

      after = result.after;
      sent += result.sent;
      failed = failed.concat(result.failed);
      setCounts(result);
      setProgress(sent + failed.length, sent + failed.length + result.remaining);

      failedInARow = result.sent ? 0 : failedInARow + result.failed.length;
      if (failedInARow >= MAX_FAILED_IN_A_ROW && result.remaining) {
        stop('Der Mailserver nimmt gerade keine E-Mails an.');
        return;
      }

      if (!result.remaining) { break; }

      if (result.wait) {
        waitsInARow = result.sent ? 1 : waitsInARow + 1;
        if (result.wait > MAX_WAIT_SECONDS || waitsInARow > MAX_WAITS_IN_A_ROW) {
          stop('Der Maildienst bremst den Versand gerade aus. Bitte später noch einmal versuchen.');
          return;
        }
        show(sent + ' Erinnerungen verschickt. Der Maildienst verlangt eine Pause, ' +
          'es geht in ' + result.wait + ' Sekunden automatisch weiter.', 'info');
        await pause(result.wait);
      } else {
        waitsInARow = 0;
        show(sent + ' Erinnerungen verschickt, ' + result.remaining + ' folgen noch. ' +
          'Bitte diese Seite geöffnet lassen.', 'info');
      }
    }

    if (failed.length) {
      show(sent + ' Erinnerungen verschickt, ' + failed.length + ' fehlgeschlagen. ' +
        'Diese Termine bleiben offen:', 'warning', failed);
    } else {
      show(sent + ' Erinnerungen verschickt.', 'success');
    }
  }

  form.addEventListener('submit', function (event) {
    if (event.submitter !== button) { return; }
    event.preventDefault();
    if (running) { return; }

    running = true;
    var data = new FormData(form);
    data.set('send_reminder', '1');
    button.disabled = true;
    setProgress(0, 1);
    show('Die Erinnerungen werden verschickt. Bitte diese Seite geöffnet lassen.', 'info');
    statusBox.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    run(data).finally(function () {
      running = false;
      button.disabled = form.dataset.pending === '0';
    });
  });

  window.addEventListener('beforeunload', function (event) {
    if (running) { event.preventDefault(); }
  });
})();
