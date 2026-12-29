/* Nivaran Extension Demo Console — plain JS, no build step, no outside files.
 * Security rule: NEVER use innerHTML. Every server string goes through textContent.
 */
(function () {
  "use strict";

  var API = "";
  var TOKEN_KEY = "nivaran_ext_console_token";
  var OFFICER_KEY = "nivaran_ext_console_officer";
  var EXT_IDS = [2, 3, 4, 5, 6, 7];
  var EXAMPLES = window.NIVARAN_EXAMPLES || {};

  var state = {
    token: sessionStorage.getItem(TOKEN_KEY) || "",
    officer: readOfficer(),
    activeExt: 2,
    results: {},
  };

  function readOfficer() {
    try {
      var raw = sessionStorage.getItem(OFFICER_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch (_err) {
      return null;
    }
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function fmtTime(iso) {
    if (!iso) return "—";
    var date = new Date(iso);
    if (Number.isNaN(date.getTime())) return String(iso);
    return date.toLocaleString("en-IN", {
      day: "numeric",
      month: "short",
      hour: "numeric",
      minute: "2-digit",
      hour12: true,
    });
  }

  function authHeaders() {
    var headers = { "Content-Type": "application/json" };
    if (state.token) headers.Authorization = "Bearer " + state.token;
    return headers;
  }

  async function apiJson(path, options) {
    var resp = await fetch(API + path, options || {});
    var text = await resp.text();
    var data = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch (_err) {
      data = { raw_text: text };
    }
    if (!resp.ok) {
      var msg =
        (data && typeof data.detail === "string" && data.detail) ||
        "Request failed (HTTP " + resp.status + ")";
      var err = new Error(msg);
      err.status = resp.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  /* ---------------------------------------------------------------- session */
  var loginForm = document.getElementById("login-form");
  var signedInBar = document.getElementById("signed-in-bar");
  var officerSummary = document.getElementById("officer-summary");
  var authMessage = document.getElementById("auth-message");
  var logoutBtn = document.getElementById("logout-btn");

  function renderSession() {
    var signedIn = Boolean(state.token && state.officer);
    loginForm.hidden = signedIn;
    signedInBar.hidden = !signedIn;
    if (signedIn) {
      var role = state.officer.role_title || state.officer.role || "officer";
      officerSummary.textContent = (state.officer.display_name || state.officer.username || "Officer") + " (" + role + ")";
    }
    setClockButtonsEnabled(signedIn);
  }

  loginForm.addEventListener("submit", async function (event) {
    event.preventDefault();
    var username = document.getElementById("username").value.trim();
    var password = document.getElementById("password").value;
    authMessage.textContent = "Signing in...";
    try {
      var data = await apiJson("/api/auth/officer/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username: username, password: password }),
      });
      state.token = data.access_token;
      state.officer = data.officer || { username: username };
      sessionStorage.setItem(TOKEN_KEY, state.token);
      sessionStorage.setItem(OFFICER_KEY, JSON.stringify(state.officer));
      document.getElementById("password").value = "";
      authMessage.textContent = "Signed in.";
      renderSession();
      await refreshClock();
    } catch (err) {
      authMessage.textContent = err.message;
    }
  });

  logoutBtn.addEventListener("click", async function () {
    if (state.token) {
      try {
        await fetch(API + "/api/auth/officer/logout", {
          method: "POST",
          headers: authHeaders(),
        });
      } catch (_err) {
        // Always clear local session even if the server cannot be reached.
      }
    }
    state.token = "";
    state.officer = null;
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(OFFICER_KEY);
    authMessage.textContent = "Signed out.";
    clockNow.textContent = "Sign in to read live clock";
    clockShift.textContent = "Not loaded";
    clockShift.className = "tag tag-neutral";
    clockMessage.textContent = "";
    renderSession();
  });

  /* ------------------------------------------------------------------ clock */
  var clockNow = document.getElementById("clock-now");
  var clockShift = document.getElementById("clock-shift");
  var clockMessage = document.getElementById("clock-message");
  var clockButtons = [
    document.getElementById("clock-refresh"),
    document.getElementById("clock-plus-1h"),
    document.getElementById("clock-plus-1d"),
    document.getElementById("clock-reset"),
  ];

  function setClockButtonsEnabled(enabled) {
    clockButtons.forEach(function (btn) {
      btn.disabled = !enabled;
    });
  }

  function showClock(data) {
    clockNow.textContent = fmtTime(data.now);
    var hours = Number(data.shifted_hours || 0);
    if (hours > 0) {
      clockShift.textContent = "Shifted +" + (Math.round(hours * 10) / 10) + " h";
      clockShift.className = "tag tag-example";
    } else {
      clockShift.textContent = "Real time";
      clockShift.className = "tag tag-live";
    }
  }

  async function refreshClock() {
    if (!state.token) return;
    try {
      var data = await apiJson("/api/extensions/clock", { headers: authHeaders() });
      showClock(data);
      clockMessage.textContent = "";
    } catch (err) {
      if (err.status === 401) {
        authMessage.textContent = "Session expired. Please sign in again.";
      }
      clockMessage.textContent = err.message;
    }
  }

  async function moveClock(body, label) {
    if (!state.token) return;
    clockMessage.textContent = "Moving clock (" + label + ")...";
    setClockButtonsEnabled(false);
    try {
      var data = await apiJson("/api/extensions/clock", {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify(body),
      });
      showClock(data);
      var count = Array.isArray(data.escalated_ids) ? data.escalated_ids.length : 0;
      clockMessage.textContent = label + " done. Escalated cases from this check: " + count + ".";
    } catch (err) {
      clockMessage.textContent = err.message;
    } finally {
      setClockButtonsEnabled(Boolean(state.token));
    }
  }

  document.getElementById("clock-refresh").addEventListener("click", refreshClock);
  document.getElementById("clock-plus-1h").addEventListener("click", function () {
    moveClock({ advance_hours: 1 }, "+1 hour");
  });
  document.getElementById("clock-plus-1d").addEventListener("click", function () {
    moveClock({ advance_hours: 24 }, "+1 day");
  });
  document.getElementById("clock-reset").addEventListener("click", function () {
    moveClock({ reset: true }, "Reset clock");
  });

  /* ------------------------------------------------------------------- tabs */
  var panelsHost = document.getElementById("panels");
  var tabButtons = Array.prototype.slice.call(document.querySelectorAll(".tab"));

  function buildPanel(extId) {
    var ex = EXAMPLES[extId];
    var section = el("section", "panel");
    section.id = "panel-" + extId;
    section.setAttribute("role", "tabpanel");
    section.setAttribute("aria-labelledby", "tab-" + extId);
    section.hidden = extId !== state.activeExt;

    var head = el("div", "panel-head");
    var titleWrap = el("div");
    titleWrap.appendChild(el("h2", null, ex.title));
    titleWrap.appendChild(el("p", "panel-desc", ex.description));
    head.appendChild(titleWrap);
    head.appendChild(el("span", "tag tag-example", "Example, not live"));
    section.appendChild(head);

    var actionRow = el("div", "action-row");
    var runBtn = el("button", "btn btn-primary", ex.buttonLabel);
    runBtn.type = "button";
    runBtn.addEventListener("click", function () {
      state.results[extId] = ex;
      renderResult(resultHost, ex);
    });
    actionRow.appendChild(runBtn);
    section.appendChild(actionRow);

    var resultHost = el("div");
    resultHost.setAttribute("aria-live", "polite");
    if (state.results[extId]) {
      renderResult(resultHost, state.results[extId]);
    } else {
      resultHost.appendChild(el("p", "empty-hint", "Click the button above to preview this check."));
    }
    section.appendChild(resultHost);

    return section;
  }

  function renderResult(host, res) {
    clear(host);
    var box = el("div", "result-box is-example");
    if (res.tone === "alert") box.classList.add("is-alert");
    if (res.tone === "ok") box.classList.add("is-ok");

    var badge = el("span", "tag tag-example", "Example, not live");
    box.appendChild(badge);
    box.appendChild(el("p", "result-headline", res.headline));

    var list = el("ul", "result-list");
    res.points.forEach(function (pt) {
      list.appendChild(el("li", null, pt));
    });
    box.appendChild(list);

    var fold = el("details", "raw-fold");
    fold.appendChild(el("summary", null, "Raw answer"));
    fold.appendChild(el("pre", "raw-pre", JSON.stringify(res.raw, null, 2)));
    box.appendChild(fold);

    host.appendChild(box);
  }

  function selectTab(extId, focus) {
    state.activeExt = extId;
    tabButtons.forEach(function (btn) {
      var id = Number(btn.getAttribute("data-ext"));
      var selected = id === extId;
      btn.setAttribute("aria-selected", selected ? "true" : "false");
      btn.setAttribute("tabindex", selected ? "0" : "-1");
      if (selected && focus) btn.focus();
      var panel = document.getElementById("panel-" + id);
      if (panel) panel.hidden = !selected;
    });
  }

  tabButtons.forEach(function (btn, idx) {
    btn.addEventListener("click", function () {
      selectTab(Number(btn.getAttribute("data-ext")), false);
    });
    btn.addEventListener("keydown", function (event) {
      var next = null;
      if (event.key === "ArrowRight") next = (idx + 1) % tabButtons.length;
      if (event.key === "ArrowLeft") next = (idx - 1 + tabButtons.length) % tabButtons.length;
      if (event.key === "Home") next = 0;
      if (event.key === "End") next = tabButtons.length - 1;
      if (next !== null) {
        event.preventDefault();
        selectTab(Number(tabButtons[next].getAttribute("data-ext")), true);
      }
    });
  });

  EXT_IDS.forEach(function (id) {
    panelsHost.appendChild(buildPanel(id));
  });

  renderSession();
  if (state.token) refreshClock();
})();
