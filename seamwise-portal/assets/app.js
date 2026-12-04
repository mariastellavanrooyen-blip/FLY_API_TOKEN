// Seamwise portal: install-as-app support.
(function () {
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(function () {});
  var deferred = null;
  var buttons = function () { return document.querySelectorAll('.install-app'); };
  var standalone = window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone;
  var ios = /iphone|ipad|ipod/i.test(navigator.userAgent);
  function show() { if (!standalone) buttons().forEach(function (b) { b.hidden = false; }); }
  window.addEventListener('beforeinstallprompt', function (e) { e.preventDefault(); deferred = e; show(); });
  window.addEventListener('appinstalled', function () { buttons().forEach(function (b) { b.hidden = true; }); });
  document.addEventListener('DOMContentLoaded', function () {
    if (ios && !standalone) show(); // Safari has no install prompt: show how to do it by hand
    buttons().forEach(function (b) {
      b.addEventListener('click', function () {
        if (deferred) { deferred.prompt(); deferred.userChoice.then(function () { deferred = null; }); return; }
        alert('To install on iPhone or iPad: tap the Share button in Safari, then "Add to Home Screen".');
      });
    });
  });
})();

// CRM pipeline: drag a deal card to another column (desktop). On phones, deals move from the deal page.
document.addEventListener('DOMContentLoaded', function () {
  var board = document.querySelector('.board[data-move]');
  if (!board) return;
  var dragId = null;
  board.addEventListener('dragstart', function (e) {
    var card = e.target.closest && e.target.closest('.deal');
    if (!card) return;
    dragId = card.getAttribute('data-id');
    e.dataTransfer.effectAllowed = 'move';
    e.dataTransfer.setData('text/plain', dragId);
    document.body.classList.add('dragging');
  });
  document.addEventListener('dragend', function () {
    document.body.classList.remove('dragging');
    document.querySelectorAll('.drop').forEach(function (z) { z.classList.remove('drop'); });
  });
  document.querySelectorAll('.col[data-stage], .zone[data-stage]').forEach(function (zone) {
    zone.addEventListener('dragover', function (e) { if (dragId) { e.preventDefault(); zone.classList.add('drop'); } });
    zone.addEventListener('dragleave', function () { zone.classList.remove('drop'); });
    zone.addEventListener('drop', function (e) {
      e.preventDefault();
      var id = dragId, stage = zone.getAttribute('data-stage');
      dragId = null;
      document.body.classList.remove('dragging');
      if (!id) return;
      var reason = '';
      if (stage === 'lost') { reason = window.prompt('Why was it lost? (optional)', ''); if (reason === null) return location.reload(); }
      var f = new FormData();
      f.append('_csrf', board.getAttribute('data-csrf'));
      f.append('action', 'move'); f.append('id', id); f.append('stage', stage); f.append('lost_reason', reason); f.append('js', '1');
      fetch(board.getAttribute('data-move'), { method: 'POST', body: f, credentials: 'same-origin' })
        .then(function () { location.reload(); }, function () { alert('Could not move the deal. Check your connection and try again.'); });
    });
  });
});
