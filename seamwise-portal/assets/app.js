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
