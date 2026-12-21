// While the AI writes the questions, ask the server for progress every 3 seconds.
(function () {
  var box = document.getElementById("prepareBox");
  if (!box) return;
  var url = box.dataset.statusUrl;
  function check() {
    fetch(url, { credentials: "same-origin", headers: { "Accept": "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (data.status !== "PREPARING") { window.location.reload(); return; }
        document.getElementById("prepareDone").textContent = data.done;
        document.getElementById("prepareBar").style.width = Math.round(100 * data.done / data.planned) + "%";
        setTimeout(check, 3000);
      })
      .catch(function () { setTimeout(check, 6000); });
  }
  setTimeout(check, 3000);
})();
