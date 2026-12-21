// While the AI scores the answers, ask the server for progress every 4 seconds, then reload when it is done.
(function () {
  var box = document.getElementById("evalBox");
  if (!box) return;
  var url = box.dataset.statusUrl;
  function check() {
    fetch(url, { credentials: "same-origin", headers: { "Accept": "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (data.status !== "RUNNING" && data.status !== "PENDING") { window.location.reload(); return; }
        document.getElementById("evalDone").textContent = data.done;
        document.getElementById("evalBar").style.width = (data.total ? Math.round(100 * data.done / data.total) : 0) + "%";
        setTimeout(check, 4000);
      })
      .catch(function () { setTimeout(check, 8000); });
  }
  setTimeout(check, 4000);
})();
