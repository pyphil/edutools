/* Sends invitations, reminders and the final date batch by batch, so that no request runs into the timeout of the web server */
(function () {
  'use strict';

  var box = document.getElementById('mail-run');
  if (!box || !window.fetch) { return; }

  var progress = box.querySelector('.progress');
  var bar = progress.querySelector('.progress-bar');
  var statusBox = document.getElementById('mail-status');
  var stateData = document.getElementById('mail-run-state');
  var continueForm = document.getElementById('mail-continue');
  var RESULT_KEY = 'terminfinder-mails:' + box.dataset.page;

  // Give up if the mail service keeps failing or asks for a very long pause
  var MAX_FAILED_IN_A_ROW = 3;
  var MAX_WAITS_IN_A_ROW = 5;
  var MAX_WAIT_SECONDS = 300;

  var running = false;

  function mails(number) { return number === 1 ? 'Eine E-Mail' : number + ' E-Mails'; }

  function show(text, variant, failed) {
    box.hidden = false;
    statusBox.className = 'alert mb-0 alert-' + variant;
    statusBox.textContent = text;
    if (failed && failed.length) {
      var list = document.createElement('ul');
      list.className = 'mb-0 mt-2';
      failed.forEach(function (name) {
        var item = document.createElement('li');
        item.textContent = name;
        list.appendChild(item);
      });
      statusBox.appendChild(list);
    }
  }

  function setProgress(handled, all) {
    var percent = all ? Math.round(100 * handled / all) : 100;
    progress.hidden = false;
    bar.style.width = percent + '%';
    progress.setAttribute('aria-valuenow', percent);
  }

  function pause(seconds) {
    return new Promise(function (resolve) { setTimeout(resolve, seconds * 1000); });
  }

  function sendBatch(form, after) {
    var data = new FormData(form);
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

  // Returns {text, variant, failed}. `result` is the first batch if the server has already sent it.
  async function run(form, result) {
    var after = 0, sent = 0, failed = [], failedInARow = 0, waitsInARow = 0;

    function stopped(reason) {
      return {
        text: reason + ' ' + mails(sent) + (sent === 1 ? ' wurde' : ' wurden') + ' verschickt, der Rest ist noch offen ' +
          'und kann auf dieser Seite nachgeschickt werden.',
        variant: 'danger',
        failed: failed
      };
    }

    for (;;) {
      if (!result) {
        try {
          result = await sendBatch(form, after);
        } catch (error) {
          return stopped('Der Versand wurde unterbrochen.');
        }
      }
      if (result.error) { return stopped(result.error); }

      after = result.after;
      sent += result.sent;
      failed = failed.concat(result.failed);
      setProgress(sent + failed.length, sent + failed.length + result.remaining);
      if (!result.remaining) { break; }

      failedInARow = result.sent ? 0 : failedInARow + result.failed.length;
      if (failedInARow >= MAX_FAILED_IN_A_ROW) {
        return stopped('Der Mailserver nimmt gerade keine E-Mails an.');
      }

      if (result.wait) {
        waitsInARow = result.sent ? 1 : waitsInARow + 1;
        if (result.wait > MAX_WAIT_SECONDS || waitsInARow > MAX_WAITS_IN_A_ROW) {
          return stopped('Der Maildienst bremst den Versand gerade aus, bitte später noch einmal versuchen.');
        }
        show(mails(sent) + ' verschickt. Der Maildienst verlangt eine Pause, es geht in ' + result.wait +
          ' Sekunden automatisch weiter. Bitte diese Seite geöffnet lassen.', 'info');
        await pause(result.wait);
      } else {
        waitsInARow = 0;
        show(mails(sent) + ' verschickt, ' + result.remaining + ' noch offen. Bitte diese Seite geöffnet lassen.', 'info');
      }
      result = null;
    }

    if (failed.length) {
      return { text: mails(sent) + ' verschickt, ' + failed.length + ' nicht verschickt:', variant: 'warning', failed: failed };
    }
    return sent ? { text: mails(sent) + ' verschickt.', variant: 'success' }
      : { text: 'Es sind keine E-Mails mehr offen.', variant: 'info' };
  }

  function start(form, firstResult) {
    if (running) { return; }
    running = true;
    // nothing else on the page may interrupt or repeat the run
    document.querySelectorAll('form[data-mails] button, form[data-sending] button').forEach(function (button) {
      button.disabled = true;
    });
    if (continueForm) { continueForm.hidden = true; }
    if (!firstResult) {
      setProgress(0, 1);
      show('Die E-Mails werden verschickt. Bitte diese Seite geöffnet lassen.', 'info');
    }
    box.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    run(form, firstResult).then(function (summary) {
      running = false;
      // load the page again, so that it shows who has got a mail
      sessionStorage.setItem(RESULT_KEY, JSON.stringify(summary));
      location.replace(box.dataset.page);
    });
  }

  document.querySelectorAll('form[data-mails]').forEach(function (form) {
    form.addEventListener('submit', function (event) {
      event.preventDefault();
      start(form);
    });
  });

  // These forms save something first. The server sends the first batch, the next page continues.
  document.querySelectorAll('form[data-sending]').forEach(function (form) {
    form.addEventListener('submit', function () {
      var button = form.querySelector('button:not([type="button"])');
      var notify = form.querySelector('[name="notify"]');
      button.disabled = true;
      button.innerHTML = '<span class="spinner-border spinner-border-sm me-2" aria-hidden="true"></span>' +
        (notify && !notify.checked ? 'Wird gespeichert …' : 'E-Mails werden verschickt …');
    });
  });

  window.addEventListener('beforeunload', function (event) {
    if (running) { event.preventDefault(); }
  });

  if (stateData && continueForm) {
    sessionStorage.removeItem(RESULT_KEY);
    start(continueForm, JSON.parse(stateData.textContent));
  } else {
    var summary = JSON.parse(sessionStorage.getItem(RESULT_KEY) || 'null');
    sessionStorage.removeItem(RESULT_KEY);
    if (summary) { show(summary.text, summary.variant, summary.failed); }
  }
})();
