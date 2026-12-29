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
    simulateOffline: false,
  };

  var outbox =
    window.NivaranOutbox && typeof indexedDB !== "undefined"
      ? window.NivaranOutbox.createOutbox({
          getAuthHeaders: function () {
            return authHeaders();
          },
        })
      : null;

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

  function modeTag(isLive) {
    return el(
      "span",
      isLive ? "tag tag-live" : "tag tag-example",
      isLive ? "● Live server" : "Example, not live"
    );
  }

  function rawFold(data, label) {
    var fold = el("details", "raw-fold");
    fold.appendChild(el("summary", null, label || "Raw answer"));
    fold.appendChild(el("pre", "raw-pre", JSON.stringify(data, null, 2)));
    return fold;
  }

  async function apiJson(path, options) {
    var opts = options || {};
    opts.headers = opts.headers || authHeaders();
    var resp = await fetch(API + path, opts);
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

  function makeNote(text, tone) {
    var box = el("div", "result-box" + (tone === "alert" ? " is-alert" : tone === "ok" ? " is-ok" : " is-example"));
    box.appendChild(el("p", "result-headline", text));
    return box;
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
      officerSummary.textContent =
        (state.officer.display_name || state.officer.username || "Officer") + " (" + role + ")";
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
        // Always clear local session even if server is away.
      }
    }
    if (outbox) {
      try {
        await outbox.clear();
      } catch (_err) {
        // Best-effort local wipe.
      }
    }
    state.token = "";
    state.officer = null;
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(OFFICER_KEY);
    authMessage.textContent = "Signed out (session and offline outbox cleared).";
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
      clockShift.textContent = "▲ Shifted +" + Math.round(hours * 10) / 10 + " h";
      clockShift.className = "tag tag-example";
    } else {
      clockShift.textContent = "● Real time";
      clockShift.className = "tag tag-live";
    }
  }

  async function refreshClock() {
    if (!state.token) return;
    try {
      var data = await apiJson("/api/extensions/clock");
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

  /* --------------------------------------------------- Tab 2: Security log */
  function renderSecurityView(host, entries, isLive, filterId) {
    clear(host);
    host.appendChild(modeTag(isLive));
    if (!entries.length) {
      var empty = makeNote(
        filterId
          ? "No blocked attack entries recorded for " + filterId + "."
          : "No blocked attack entries recorded yet. File a complaint containing injection text to see it logged here.",
        "ok"
      );
      host.appendChild(empty);
      host.appendChild(rawFold(entries));
      return;
    }

    var stack = el("div", "card-stack");
    entries.forEach(function (entry) {
      var card = el("article", "item-card is-alert");
      var head = el("div", "item-head");
      head.appendChild(
        el(
          "h3",
          "item-title",
          "! " + (entry.grievance_id || "—") + " · " + (entry.source_title || entry.source || "Input")
        )
      );
      head.appendChild(
        el(
          "span",
          entry.complaint_kept ? "tag tag-live" : "tag tag-warn",
          entry.complaint_kept ? "✓ Complaint kept" : "Checked"
        )
      );
      card.appendChild(head);
      card.appendChild(el("p", "item-meta", "Logged: " + fmtTime(entry.at) + " · Words of the person are never printed here."));

      var list = el("ul", "result-list");
      (entry.found || []).forEach(function (f) {
        list.appendChild(el("li", null, "[" + f.rule + "] Asked: " + f.asked + " — Blocked: " + f.blocked));
      });
      card.appendChild(list);
      stack.appendChild(card);
    });
    host.appendChild(stack);
    host.appendChild(rawFold(entries));
  }

  function buildTab2(section) {
    var ex = EXAMPLES[2];
    var controls = el("div", "controls-inline");
    var field = el("div", "field");
    var label = el("label", null, "Case ID (optional)");
    label.setAttribute("for", "sec-gid");
    var input = el("input");
    input.id = "sec-gid";
    input.type = "text";
    input.placeholder = "e.g. GRV-2026-0002";
    field.appendChild(label);
    field.appendChild(input);
    controls.appendChild(field);

    var liveBtn = el("button", "btn btn-primary", "Load live security log");
    liveBtn.type = "button";
    var exBtn = el("button", "btn btn-outline", "Preview example");
    exBtn.type = "button";
    controls.appendChild(liveBtn);
    controls.appendChild(exBtn);
    section.appendChild(controls);

    var resultHost = el("div");
    resultHost.setAttribute("aria-live", "polite");
    resultHost.appendChild(el("p", "empty-hint", "Sign in and click \"Load live security log\", or preview the example."));
    section.appendChild(resultHost);

    var badge = document.getElementById("badge-2");
    liveBtn.addEventListener("click", async function () {
      var gid = input.value.trim();
      var qs = gid ? "?grievance_id=" + encodeURIComponent(gid) : "";
      try {
        var entries = await apiJson("/api/extensions/security/log" + qs);
        if (badge) badge.replaceWith(Object.assign(modeTag(true), { id: "badge-2" }));
        renderSecurityView(resultHost, Array.isArray(entries) ? entries : [], true, gid);
      } catch (err) {
        clear(resultHost);
        resultHost.appendChild(makeNote("Could not load live security log: " + err.message, "alert"));
      }
    });

    exBtn.addEventListener("click", function () {
      if (badge) badge.replaceWith(Object.assign(modeTag(false), { id: "badge-2" }));
      renderSecurityView(
        resultHost,
        [
          {
            at: new Date().toISOString(),
            grievance_id: ex.raw.grievance_id,
            source: "complaint",
            source_title: "Complaint",
            complaint_kept: true,
            found: [
              {
                rule: "ASKS_FOR_ACCESS",
                asked: "The text asks for the rights of an officer or administrator.",
                blocked: "Nobody got a right. Rights come only from the login.",
              },
            ],
          },
        ],
        false,
        ""
      );
    });
  }

  /* ------------------------------------------ Tab 3: Tasks & hand-off loops */
  var STATUS_MARK = {
    ready: "→ READY",
    working: "● WORKING",
    waiting: "◷ WAITING",
    done: "✓ DONE",
    stopped: "■ STOPPED",
  };

  function renderTaskPlan(host, plan, isLive, onReload) {
    clear(host);
    host.appendChild(modeTag(isLive));
    host.appendChild(
      el(
        "p",
        "result-headline",
        (plan.grievance_id || "Case") +
          " · Plan: " +
          (plan.state || "—") +
          " · Can resolve now: " +
          (plan.can_be_resolved ? "YES" : "NO")
      )
    );

    var flow = el("div", "task-flow");
    (plan.tasks || []).forEach(function (task, idx) {
      var wrap = el("div", "task-node-wrap");
      if (idx > 0) wrap.appendChild(el("span", "task-arrow", "→"));

      var st = String(task.status || "waiting").toLowerCase();
      var box = el("div", "task-box status-" + st);
      var head = el("div", "item-head");
      head.appendChild(el("strong", null, task.title || task.task_id));
      head.appendChild(
        el(
          "span",
          st === "stopped" ? "tag tag-warn" : st === "done" ? "tag tag-live" : "tag tag-neutral",
          STATUS_MARK[st] || st.toUpperCase()
        )
      );
      box.appendChild(head);
      box.appendChild(
        el("p", "item-meta", "Desk: " + (task.department || task.department_id || "—") + " · ID: " + task.task_id)
      );
      var waits = Array.isArray(task.waits_for) && task.waits_for.length ? task.waits_for.join(", ") : "none";
      box.appendChild(el("p", "item-meta", "Waits for: " + waits));

      if (Array.isArray(task.transfers) && task.transfers.length) {
        var tlist = el("ul", "result-list");
        task.transfers.forEach(function (tr) {
          var fromName = (tr.from && (tr.from.department || tr.from.department_id)) || tr.from || "—";
          var toName = (tr.to && (tr.to.department || tr.to.department_id)) || tr.to || "—";
          tlist.appendChild(el("li", null, "Transfer: " + fromName + " → " + toName + " (" + (tr.reason || "") + ")"));
        });
        box.appendChild(tlist);
      }

      if (task.stopped) {
        var stopBanner = el("div", "item-card is-alert");
        stopBanner.appendChild(
          el(
            "p",
            "item-title",
            "■ Loop stopped — Owner: " + (task.stopped.responsible_title || task.stopped.responsible || "Senior officer")
          )
        );
        stopBanner.appendChild(el("p", "item-meta", task.stopped.reason || "Returned without progress."));
        box.appendChild(stopBanner);
      }

      if (isLive && st !== "done" && st !== "stopped") {
        var trRow = el("div", "task-transfer-row");
        var deptIn = el("input");
        deptIn.type = "text";
        deptIn.placeholder = "To dept (e.g. D001)";
        deptIn.setAttribute("aria-label", "Target department for " + task.task_id);
        var reasonIn = el("input");
        reasonIn.type = "text";
        reasonIn.placeholder = "Reason";
        reasonIn.setAttribute("aria-label", "Transfer reason for " + task.task_id);
        var trBtn = el("button", "btn btn-outline", "Transfer");
        trBtn.type = "button";
        trBtn.addEventListener("click", async function () {
          try {
            await apiJson(
              "/api/extensions/tasks/" +
                encodeURIComponent(plan.grievance_id) +
                "/" +
                encodeURIComponent(task.task_id) +
                "/transfer",
              {
                method: "POST",
                body: JSON.stringify({
                  department_id: deptIn.value.trim(),
                  reason: reasonIn.value.trim() || "Hand-off test",
                }),
              }
            );
            await onReload(plan.grievance_id);
          } catch (err) {
            box.appendChild(el("p", "item-meta", "Transfer refused: " + err.message));
          }
        });
        trRow.appendChild(deptIn);
        trRow.appendChild(reasonIn);
        trRow.appendChild(trBtn);
        box.appendChild(trRow);
      }

      wrap.appendChild(box);
      flow.appendChild(wrap);
    });
    host.appendChild(flow);
    host.appendChild(rawFold(plan));
  }

  function buildTab3(section) {
    var ex = EXAMPLES[3];
    var controls = el("div", "controls-inline");
    var field = el("div", "field");
    var label = el("label", null, "Case ID");
    label.setAttribute("for", "task-gid");
    var input = el("input");
    input.id = "task-gid";
    input.type = "text";
    input.placeholder = "e.g. GRV-2026-0003";
    field.appendChild(label);
    field.appendChild(input);
    controls.appendChild(field);

    var loadBtn = el("button", "btn btn-primary", "Load case tasks");
    loadBtn.type = "button";
    var listBtn = el("button", "btn btn-outline", "List open desk tasks");
    listBtn.type = "button";
    var exBtn = el("button", "btn btn-outline", "Preview example");
    exBtn.type = "button";
    controls.appendChild(loadBtn);
    controls.appendChild(listBtn);
    controls.appendChild(exBtn);
    section.appendChild(controls);

    var resultHost = el("div");
    resultHost.setAttribute("aria-live", "polite");
    resultHost.appendChild(el("p", "empty-hint", "Load open tasks, enter a case ID, or preview the example flow."));
    section.appendChild(resultHost);

    async function loadCase(gid) {
      var badge = document.getElementById("badge-3");
      try {
        var plan = await apiJson("/api/extensions/tasks/" + encodeURIComponent(gid));
        if (badge) badge.replaceWith(Object.assign(modeTag(true), { id: "badge-3" }));
        renderTaskPlan(resultHost, plan, true, loadCase);
      } catch (err) {
        clear(resultHost);
        resultHost.appendChild(makeNote("Could not load tasks for " + gid + ": " + err.message, "alert"));
      }
    }

    loadBtn.addEventListener("click", function () {
      var gid = input.value.trim();
      if (!gid) {
        clear(resultHost);
        resultHost.appendChild(makeNote("Enter a case ID first, or click \"List open desk tasks\".", "example"));
        return;
      }
      loadCase(gid);
    });

    listBtn.addEventListener("click", async function () {
      var badge = document.getElementById("badge-3");
      try {
        var rows = await apiJson("/api/extensions/tasks");
        if (badge) badge.replaceWith(Object.assign(modeTag(true), { id: "badge-3" }));
        clear(resultHost);
        resultHost.appendChild(modeTag(true));
        if (!Array.isArray(rows) || !rows.length) {
          resultHost.appendChild(makeNote("No open linked tasks for this officer.", "ok"));
          resultHost.appendChild(rawFold(rows));
          return;
        }
        var stack = el("div", "card-stack");
        rows.forEach(function (t) {
          var card = el("div", "item-card");
          var head = el("div", "item-head");
          head.appendChild(el("strong", null, (t.grievance_id || "") + " · " + (t.title || t.task_id)));
          var openBtn = el("button", "btn btn-outline", "Open plan");
          openBtn.type = "button";
          openBtn.addEventListener("click", function () {
            input.value = t.grievance_id;
            loadCase(t.grievance_id);
          });
          head.appendChild(openBtn);
          card.appendChild(head);
          card.appendChild(el("p", "item-meta", "Status: " + (t.status || "—") + " · Desk: " + (t.department || t.department_id || "—")));
          stack.appendChild(card);
        });
        resultHost.appendChild(stack);
        resultHost.appendChild(rawFold(rows));
      } catch (err) {
        clear(resultHost);
        resultHost.appendChild(makeNote("Could not list tasks: " + err.message, "alert"));
      }
    });

    exBtn.addEventListener("click", function () {
      var badge = document.getElementById("badge-3");
      if (badge) badge.replaceWith(Object.assign(modeTag(false), { id: "badge-3" }));
      renderTaskPlan(
        resultHost,
        {
          grievance_id: ex.raw.grievance_id,
          state: "confirmed",
          can_be_resolved: false,
          tasks: [
            { task_id: "pipe", title: "Repair burst pipe", status: "ready", department: "Water Supply", waits_for: [] },
            {
              task_id: "light",
              title: "Inspect streetlight",
              status: "stopped",
              department: "Electricity",
              waits_for: [],
              transfers: [
                { from: "Electricity", to: "Public Works", reason: "Pole base damage" },
                { from: "Public Works", to: "Electricity", reason: "Still looks electrical" },
              ],
              stopped: {
                responsible_title: "Senior officer",
                reason: "Returned to Electricity without progress.",
              },
            },
            { task_id: "road", title: "Rebuild road", status: "waiting", department: "Public Works", waits_for: ["pipe"] },
          ],
        },
        false,
        loadCase
      );
    });
  }

  /* ------------------------------------ Tab 4: Photo proof (3-column pairs) */
  function renderPhotoPairs(host, pairs, isLive) {
    clear(host);
    host.appendChild(modeTag(isLive));
    pairs.forEach(function (pair) {
      var block = el("article", "pair-block");
      var head = el("div", "item-head");
      head.appendChild(el("h3", "item-title", pair.label || "Photo pair"));
      var v = String(pair.verdict || "needs_review");
      head.appendChild(
        el(
          "span",
          v === "plausible" ? "tag tag-live" : v === "more_evidence" ? "tag tag-example" : "tag tag-warn",
          v === "plausible" ? "✓ PLAUSIBLE" : v === "more_evidence" ? "? MORE EVIDENCE" : "! NEEDS REVIEW"
        )
      );
      block.appendChild(head);

      var grid = el("div", "cols-3");
      [
        { key: "matched", title: "✓ Matched", cls: "col-matched" },
        { key: "suspicious", title: "! Suspicious", cls: "col-suspicious" },
        { key: "uncertain", title: "? Uncertain", cls: "col-uncertain" },
      ].forEach(function (col) {
        var c = el("div", "col-card " + col.cls);
        c.appendChild(el("h4", null, col.title));
        var items = Array.isArray(pair[col.key]) ? pair[col.key] : [];
        if (!items.length) {
          c.appendChild(el("p", "empty-hint", "None noted."));
        } else {
          var ul = el("ul", "result-list");
          items.forEach(function (txt) {
            ul.appendChild(el("li", null, txt));
          });
          c.appendChild(ul);
        }
        grid.appendChild(c);
      });
      block.appendChild(grid);
      host.appendChild(block);
    });
    host.appendChild(rawFold(pairs));
  }

  function buildTab4(section) {
    var ex = EXAMPLES[4];
    var controls = el("div", "controls-inline");
    var runBtn = el("button", "btn btn-primary", "Check photo proof (live or example)");
    runBtn.type = "button";
    controls.appendChild(runBtn);
    section.appendChild(controls);

    var resultHost = el("div");
    resultHost.setAttribute("aria-live", "polite");
    resultHost.appendChild(
      el("p", "empty-hint", "Shows two photo pairs side by side in three columns: Matched, Suspicious, Uncertain.")
    );
    section.appendChild(resultHost);

    runBtn.addEventListener("click", async function () {
      var badge = document.getElementById("badge-4");
      try {
        var live = await apiJson("/api/extensions/evidence");
        var pairs = Array.isArray(live) ? live : live.pairs || [];
        if (badge) badge.replaceWith(Object.assign(modeTag(true), { id: "badge-4" }));
        renderPhotoPairs(resultHost, pairs, true);
      } catch (_err) {
        if (badge) badge.replaceWith(Object.assign(modeTag(false), { id: "badge-4" }));
        renderPhotoPairs(resultHost, ex.raw.pairs, false);
      }
    });
  }

  /* ------------------------------------- Tab 5: Real outbox + live silence */
  function buildTab5(section) {
    /* Part A: Standalone IndexedDB outbox demo */
    var obBox = el("div", "sub-box");
    obBox.appendChild(el("h3", null, "Part A — Device offline outbox (IndexedDB)"));
    var obControls = el("div", "controls-inline");
    var msgField = el("div", "field");
    var msgLabel = el("label", null, "Test message");
    msgLabel.setAttribute("for", "ob-text");
    var msgInput = el("input");
    msgInput.id = "ob-text";
    msgInput.type = "text";
    msgInput.value = "Leak near station road";
    msgField.appendChild(msgLabel);
    msgField.appendChild(msgInput);
    obControls.appendChild(msgField);

    var offlineLabel = el("label", "check-label");
    var offlineCheck = el("input");
    offlineCheck.type = "checkbox";
    offlineCheck.checked = state.simulateOffline;
    offlineCheck.addEventListener("change", function () {
      state.simulateOffline = offlineCheck.checked;
    });
    offlineLabel.appendChild(offlineCheck);
    offlineLabel.appendChild(document.createTextNode("Simulate offline"));
    obControls.appendChild(offlineLabel);

    var queueBtn = el("button", "btn btn-primary", "Queue complaint");
    queueBtn.type = "button";
    var flushBtn = el("button", "btn btn-outline", "Send queued now");
    flushBtn.type = "button";
    var wipeBtn = el("button", "btn btn-danger-outline", "Clear outbox (logout)");
    wipeBtn.type = "button";
    obControls.appendChild(queueBtn);
    obControls.appendChild(flushBtn);
    obControls.appendChild(wipeBtn);
    obBox.appendChild(obControls);

    var obStatus = el("p", "status-note");
    obStatus.setAttribute("role", "status");
    obBox.appendChild(obStatus);
    var obListHost = el("div");
    obBox.appendChild(obListHost);
    section.appendChild(obBox);

    var demoServerSeen = {};
    async function renderOutbox() {
      clear(obListHost);
      if (!outbox) {
        obListHost.appendChild(el("p", "empty-hint", "IndexedDB not available in this browser."));
        return;
      }
      var rows = await outbox.list();
      if (!rows.length) {
        obListHost.appendChild(el("p", "empty-hint", "Outbox empty. Private text is removed after delivery."));
        return;
      }
      var ul = el("ul", "result-list");
      rows.forEach(function (r) {
        ul.appendChild(
          el(
            "li",
            null,
            "[" + r.message_id + "] \"" + (r.body.text || "") + "\" · attempts: " + r.attempts + (r.last_error ? " (" + r.last_error + ")" : "")
          )
        );
      });
      obListHost.appendChild(ul);
    }

    queueBtn.addEventListener("click", async function () {
      if (!outbox) return;
      var msgId = "console-msg-" + Date.now();
      await outbox.enqueue({
        message_id: msgId,
        url: "/api/chat",
        body: { text: msgInput.value.trim() || "Civic issue" },
      });
      obStatus.textContent = "Queued locally with message_id " + msgId + " (persists across reload).";
      await renderOutbox();
    });

    flushBtn.addEventListener("click", async function () {
      if (!outbox) return;
      var res = await outbox.flush(async function (item) {
        if (!demoServerSeen[item.message_id]) {
          demoServerSeen[item.message_id] = "GRV-OUTBOX-" + (Object.keys(demoServerSeen).length + 1);
        }
        if (offlineCheck.checked) {
          throw new Error("Offline simulated — kept in outbox with same ID");
        }
        return { grievance_id: demoServerSeen[item.message_id], repeated: false };
      });
      if (res.failed) {
        obStatus.textContent = "Send paused: " + res.failed.error + " (same ID kept for retry).";
      } else {
        var ids = res.sent.map(function (s) { return s.response.grievance_id; }).join(", ");
        obStatus.textContent = res.sent.length
          ? "Sent " + res.sent.length + " item(s) -> " + ids + ". Deleted from device."
          : "Nothing waiting in outbox.";
      }
      await renderOutbox();
    });

    wipeBtn.addEventListener("click", async function () {
      if (!outbox) return;
      await outbox.clear();
      obStatus.textContent = "Outbox wiped (private text deleted).";
      await renderOutbox();
    });

    /* Part B: Live silence list from backend */
    var silBox = el("div", "sub-box");
    silBox.appendChild(el("h3", null, "Part B — Silent citizens waiting for reply"));
    var silControls = el("div", "controls-inline");
    var loadSilBtn = el("button", "btn btn-primary", "Load live silence list");
    loadSilBtn.type = "button";
    var exSilBtn = el("button", "btn btn-outline", "Preview example");
    exSilBtn.type = "button";
    silControls.appendChild(loadSilBtn);
    silControls.appendChild(exSilBtn);
    silBox.appendChild(silControls);

    var silHost = el("div");
    silHost.setAttribute("aria-live", "polite");
    silHost.appendChild(el("p", "empty-hint", "Load live silent cases from /api/extensions/silence."));
    silBox.appendChild(silHost);
    section.appendChild(silBox);

    function renderSilence(data, isLive) {
      clear(silHost);
      silHost.appendChild(modeTag(isLive));
      var sum = data.summary || {};
      var kpis = el("div", "kpi-row");
      [
        ["Waiting", sum.waiting_count || 0, ""],
        ["Reminded", sum.reminded_count || 0, ""],
        ["Flagged for person", sum.flagged_for_person_count || 0, sum.flagged_for_person_count ? "is-alert" : ""],
        ["Auto-closed", 0, "is-ok"],
      ].forEach(function (pair) {
        var k = el("div", "kpi " + pair[2]);
        k.appendChild(el("strong", null, String(pair[1])));
        k.appendChild(el("span", null, pair[0]));
        kpis.appendChild(k);
      });
      silHost.appendChild(kpis);

      var items = Array.isArray(data.items) ? data.items : [];
      if (!items.length) {
        silHost.appendChild(makeNote("No cases are waiting for a silent citizen right now.", "ok"));
      } else {
        var stack = el("div", "card-stack");
        items.forEach(function (it) {
          var card = el("article", "item-card" + (it.escalated_for_person ? " is-alert" : it.stopped ? " is-warn" : ""));
          var head = el("div", "item-head");
          head.appendChild(el("h3", "item-title", (it.grievance_id || "—") + " · waiting for: " + it.question));
          head.appendChild(
            el(
              "span",
              it.escalated_for_person ? "tag tag-warn" : "tag tag-neutral",
              it.escalated_for_person ? "! NEEDS PERSON" : it.stopped ? "■ STOPPED (2/2)" : "◷ REMINDERS " + it.reminders_sent + "/2"
            )
          );
          card.appendChild(head);
          card.appendChild(
            el(
              "p",
              "item-meta",
              "Case status: " + (it.case_status || "open") +
                " · Waiting: " + it.waiting_hours + " h · Language: " + it.language +
                " · Auto-closed: NO"
            )
          );
          if (Array.isArray(it.reminders) && it.reminders.length) {
            var ul = el("ul", "result-list");
            it.reminders.forEach(function (r) {
              ul.appendChild(el("li", null, "Reminder " + r.number + " (" + r.after_hours + " h, in-app, " + r.language + "): " + r.text));
            });
            card.appendChild(ul);
          }
          stack.appendChild(card);
        });
        silHost.appendChild(stack);
      }
      silHost.appendChild(rawFold(data));
    }

    loadSilBtn.addEventListener("click", async function () {
      var badge = document.getElementById("badge-5");
      try {
        var data = await apiJson("/api/extensions/silence");
        if (badge) badge.replaceWith(Object.assign(modeTag(true), { id: "badge-5" }));
        renderSilence(data, true);
      } catch (err) {
        clear(silHost);
        silHost.appendChild(makeNote("Could not load silence list: " + err.message, "alert"));
      }
    });

    exSilBtn.addEventListener("click", function () {
      var badge = document.getElementById("badge-5");
      if (badge) badge.replaceWith(Object.assign(modeTag(false), { id: "badge-5" }));
      renderSilence(
        {
          summary: { waiting_count: 1, reminded_count: 1, flagged_for_person_count: 0, auto_closed_count: 0 },
          items: [
            {
              grievance_id: "GRV-EX-0005",
              case_status: "Resolved",
              question: "fixed",
              language: "en",
              waiting_hours: 720,
              reminders_sent: 2,
              stopped: true,
              escalated_for_person: false,
              auto_closed: false,
              reminders: EXAMPLES[5].raw.silence.reminders_sent.map(function (r) {
                return { number: r.number, after_hours: r.after_hours, language: "en", text: "In-app check: is it really fixed?" };
              }),
            },
          ],
        },
        false
      );
    });

    renderOutbox();
  }

  /* ------------------------------ Tab 6: Hotspots (one leak vs returning) */
  function renderHotspots(host, data, isLive) {
    clear(host);
    host.appendChild(modeTag(isLive));
    var grid = el("div", "split-2");

    var single = data.single_incident || {};
    var c1 = el("article", "item-card");
    c1.appendChild(el("span", "tag tag-neutral", "● Single incident"));
    c1.appendChild(el("h3", "item-title", (single.locality || "Area A") + " — One active leak"));
    c1.appendChild(
      el("p", "item-meta", (single.reports || 0) + " reports within " + (single.span_days || 0) + " days -> grouped, NOT a recurring hotspot.")
    );
    grid.appendChild(c1);

    var rec = data.recurring_hotspot || {};
    var c2 = el("article", "item-card is-alert");
    c2.appendChild(el("span", "tag tag-warn", "! Recurring hotspot"));
    c2.appendChild(el("h3", "item-title", (rec.locality || "Area B") + " — Returning leaks"));
    c2.appendChild(el("p", "item-meta", "Span: " + (rec.span_months || "several") + " months · Cases: " + ((rec.case_ids || []).join(", ") || "—")));
    c2.appendChild(el("p", "item-meta", "Possible cause (unverified): " + (rec.possible_root_cause || "—")));
    c2.appendChild(el("p", "item-meta", "Suggested review: " + (rec.proposed_action || "Preventive inspection")));
    grid.appendChild(c2);

    host.appendChild(grid);
    host.appendChild(rawFold(data));
  }

  function buildTab6(section) {
    var ex = EXAMPLES[6];
    var controls = el("div", "controls-inline");
    var runBtn = el("button", "btn btn-primary", "Compare leaks (live or example)");
    runBtn.type = "button";
    controls.appendChild(runBtn);
    section.appendChild(controls);

    var resultHost = el("div");
    resultHost.setAttribute("aria-live", "polite");
    resultHost.appendChild(el("p", "empty-hint", "Compares one leak reported several times against separate leaks returning months apart."));
    section.appendChild(resultHost);

    runBtn.addEventListener("click", async function () {
      var badge = document.getElementById("badge-6");
      try {
        var live = await apiJson("/api/extensions/hotspots");
        if (badge) badge.replaceWith(Object.assign(modeTag(true), { id: "badge-6" }));
        renderHotspots(resultHost, live, true);
      } catch (_err) {
        if (badge) badge.replaceWith(Object.assign(modeTag(false), { id: "badge-6" }));
        renderHotspots(resultHost, ex.raw, false);
      }
    });
  }

  /* ------------------------------------------ Tab 7: Escalation timeline */
  function renderTimeline(host, tl, isLive) {
    clear(host);
    host.appendChild(modeTag(isLive));
    var head = el("div", "item-card" + (tl.needs_person ? " is-alert" : " is-warn"));
    head.appendChild(
      el(
        "p",
        "item-title",
        (tl.grievance_id || "—") +
          " · Level " + tl.level + " (" + ((tl.owner && tl.owner.title) || "—") + ")" +
          (tl.needs_person ? " · ! NEEDS A PERSON" : "")
      )
    );
    head.appendChild(
      el(
        "p",
        "item-meta",
        "Status: " + (tl.status || "—") +
          " · Age: " + (tl.age_hours !== undefined ? tl.age_hours + " h" : "—") +
          " · First deadline kept: " + fmtTime(tl.original_due_at) +
          " · Current deadline: " + fmtTime(tl.due_at)
      )
    );
    host.appendChild(head);

    var ol = el("ol", "timeline");
    (tl.items || []).forEach(function (item) {
      var li = el("li", "timeline-item kind-" + (item.kind || "decision"));
      var title = String(item.kind || "event").toUpperCase();
      if (item.kind === "escalation") {
        var fromTitle = (item.from && (item.from.title || item.from)) || "—";
        var toTitle = (item.owner && (item.owner.title || item.owner)) || "—";
        title = "▲ ESCALATION (" + (item.trigger || "") + "): " + fromTitle + " → " + toTitle;
      } else if (item.kind === "needs_person") {
        title = "! NEEDS A PERSON";
      } else if (item.kind === "filed") {
        title = "● FILED";
      }
      li.appendChild(el("p", "item-title", title));
      li.appendChild(el("p", "item-meta", fmtTime(item.at)));
      if (item.reason) li.appendChild(el("p", "item-meta", item.reason));
      if (item.text) li.appendChild(el("p", "item-meta", item.text));
      if (item.old_due_at && item.due_at) {
        li.appendChild(el("p", "item-meta", "Deadline: " + fmtTime(item.old_due_at) + " → " + fmtTime(item.due_at)));
      } else if (item.due_at && item.kind === "filed") {
        li.appendChild(el("p", "item-meta", "First deadline: " + fmtTime(item.due_at)));
      }
      ol.appendChild(li);
    });
    host.appendChild(ol);
    host.appendChild(rawFold(tl));
  }

  function buildTab7(section) {
    var ex = EXAMPLES[7];
    var controls = el("div", "controls-inline");
    var field = el("div", "field");
    var label = el("label", null, "Case ID");
    label.setAttribute("for", "esc-gid");
    var input = el("input");
    input.id = "esc-gid";
    input.type = "text";
    input.placeholder = "e.g. GRV-2026-0004";
    field.appendChild(label);
    field.appendChild(input);
    controls.appendChild(field);

    var loadBtn = el("button", "btn btn-primary", "Load timeline");
    loadBtn.type = "button";
    var listBtn = el("button", "btn btn-outline", "List escalated cases");
    listBtn.type = "button";
    var exBtn = el("button", "btn btn-outline", "Preview example");
    exBtn.type = "button";
    controls.appendChild(loadBtn);
    controls.appendChild(listBtn);
    controls.appendChild(exBtn);
    section.appendChild(controls);

    var resultHost = el("div");
    resultHost.setAttribute("aria-live", "polite");
    resultHost.appendChild(el("p", "empty-hint", "List open escalated cases, enter a case ID, or preview the example timeline."));
    section.appendChild(resultHost);

    async function loadOne(gid) {
      var badge = document.getElementById("badge-7");
      try {
        var tl = await apiJson("/api/extensions/escalation/" + encodeURIComponent(gid) + "/timeline");
        if (badge) badge.replaceWith(Object.assign(modeTag(true), { id: "badge-7" }));
        renderTimeline(resultHost, tl, true);
      } catch (err) {
        clear(resultHost);
        resultHost.appendChild(makeNote("Could not load timeline for " + gid + ": " + err.message, "alert"));
      }
    }

    loadBtn.addEventListener("click", function () {
      var gid = input.value.trim();
      if (!gid) {
        clear(resultHost);
        resultHost.appendChild(makeNote("Enter a case ID first, or click \"List escalated cases\".", "example"));
        return;
      }
      loadOne(gid);
    });

    listBtn.addEventListener("click", async function () {
      var badge = document.getElementById("badge-7");
      try {
        var rows = await apiJson("/api/extensions/escalation");
        if (badge) badge.replaceWith(Object.assign(modeTag(true), { id: "badge-7" }));
        clear(resultHost);
        resultHost.appendChild(modeTag(true));
        if (!Array.isArray(rows) || !rows.length) {
          resultHost.appendChild(makeNote("No open escalated cases right now.", "ok"));
          resultHost.appendChild(rawFold(rows));
          return;
        }
        var stack = el("div", "card-stack");
        rows.forEach(function (r) {
          var card = el("div", "item-card" + (r.needs_person ? " is-alert" : " is-warn"));
          var head = el("div", "item-head");
          head.appendChild(
            el("strong", null, r.grievance_id + " · Level " + r.level + " (" + ((r.owner && r.owner.title) || "—") + ")")
          );
          var btn = el("button", "btn btn-outline", "View timeline");
          btn.type = "button";
          btn.addEventListener("click", function () {
            input.value = r.grievance_id;
            loadOne(r.grievance_id);
          });
          head.appendChild(btn);
          card.appendChild(head);
          card.appendChild(
            el("p", "item-meta", "Status: " + r.status + " · Due: " + fmtTime(r.due_at) + (r.needs_person ? " · ! Needs a person" : ""))
          );
          stack.appendChild(card);
        });
        resultHost.appendChild(stack);
        resultHost.appendChild(rawFold(rows));
      } catch (err) {
        clear(resultHost);
        resultHost.appendChild(makeNote("Could not list escalated cases: " + err.message, "alert"));
      }
    });

    exBtn.addEventListener("click", function () {
      var badge = document.getElementById("badge-7");
      if (badge) badge.replaceWith(Object.assign(modeTag(false), { id: "badge-7" }));
      renderTimeline(resultHost, ex.raw, false);
    });
  }

  /* ------------------------------------------------------------------- tabs */
  var BUILDERS = {
    2: buildTab2,
    3: buildTab3,
    4: buildTab4,
    5: buildTab5,
    6: buildTab6,
    7: buildTab7,
  };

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
    var badge = modeTag(false);
    badge.id = "badge-" + extId;
    head.appendChild(badge);
    section.appendChild(head);

    BUILDERS[extId](section);
    return section;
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
