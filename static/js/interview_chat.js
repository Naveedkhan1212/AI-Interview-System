// The interview chat: sends answers without reloading the page and shows the interviewer's reply.
// Text is always added with textContent (never innerHTML), so nothing typed can run as code.
(function () {
  var root = document.getElementById("chatRoot");
  if (!root) return;
  var log = document.getElementById("chatLog");
  var typing = document.getElementById("typing");
  var errorBox = document.getElementById("chatError");
  var form = document.getElementById("chatForm");
  var box = document.getElementById("answerBox");
  var retryBox = document.getElementById("retryBox");
  var retryForm = document.getElementById("retryForm");
  var beginForm = document.getElementById("beginForm");

  function csrf() { return root.querySelector("[name=csrfmiddlewaretoken]").value; }
  function scrollDown() { log.scrollTop = log.scrollHeight; }
  scrollDown();

  function addBubble(role, text) {
    var empty = document.getElementById("chatEmpty");
    if (empty) empty.remove();
    var row = document.createElement("div");
    row.className = "chat-msg " + (role === "CANDIDATE" ? "from-me" : "from-ai");
    var bubble = document.createElement("div");
    bubble.className = "bubble";
    bubble.textContent = text;
    row.appendChild(bubble);
    log.insertBefore(row, typing);
    scrollDown();
    return row;
  }
  function showTyping(on) { typing.classList.toggle("d-none", !on); scrollDown(); }
  function showError(text) { errorBox.textContent = text; errorBox.classList.remove("d-none"); }
  function clearError() { errorBox.classList.add("d-none"); }

  function updateProgress(data) {
    document.getElementById("progressDone").textContent = data.done;
    document.getElementById("progressTotal").textContent = data.total;
    document.getElementById("progressBar").style.width = (data.total ? Math.round(100 * data.done / data.total) : 0) + "%";
  }

  function post(url, body) {
    return fetch(url, {
      method: "POST", credentials: "same-origin", body: body || new FormData(),
      headers: { "X-Requested-With": "XMLHttpRequest", "X-CSRFToken": csrf(), "Accept": "application/json" }
    }).then(function (r) { return r.json(); });
  }

  // After the server answered: show new messages, or the right error state.
  function handleReply(data, optimisticRow, typedText) {
    showTyping(false);
    if (data.ok) {
      data.messages.forEach(function (m) { addBubble(m.role, m.content); });
      updateProgress(data);
      if (data.status === "COMPLETED" || (data.messages.length === 0 && data.status !== "IN_PROGRESS")) { window.location.reload(); return; }
      if (retryBox) retryBox.classList.add("d-none");
      if (form) { form.classList.remove("d-none"); box.disabled = false; box.focus(); }
    } else if (data.pending) {
      showError(data.error);
      if (retryBox) retryBox.classList.remove("d-none");
      if (form) form.classList.add("d-none");
    } else {
      showError(data.error);                       // for example: answer too long
      if (optimisticRow) optimisticRow.remove();
      if (form) { box.value = typedText || ""; box.disabled = false; box.focus(); }
    }
  }
  function networkProblem() {
    showTyping(false);
    showError("The connection was interrupted. Your answer may be saved. Please reload the page.");
  }

  if (form) {
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var text = box.value.trim();
      if (!text) return;
      clearError();
      var row = addBubble("CANDIDATE", text);
      box.value = ""; box.disabled = true;
      showTyping(true);
      var body = new FormData(); body.append("answer", text);
      post(root.dataset.answerUrl, body).then(function (d) { handleReply(d, row, text); }).catch(networkProblem);
    });
    box.addEventListener("keydown", function (event) {
      if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); form.requestSubmit(); }
    });
    box.focus();
  }

  if (retryForm) {
    retryForm.addEventListener("submit", function (event) {
      event.preventDefault();
      clearError(); retryBox.classList.add("d-none"); showTyping(true);
      post(root.dataset.respondUrl).then(function (d) {
        if (d.ok && d.messages.length === 0) { window.location.reload(); return; }
        handleReply(d, null, "");
      }).catch(networkProblem);
    });
  }

  if (beginForm) {
    beginForm.addEventListener("submit", function (event) {
      event.preventDefault();
      clearError();
      document.getElementById("beginButton").disabled = true;
      showTyping(true);
      post(root.dataset.beginUrl).then(function (d) {
        if (d.ok) { window.location.reload(); return; }
        showTyping(false); showError(d.error);
        document.getElementById("beginButton").disabled = false;
      }).catch(networkProblem);
    });
  }
})();
