/* Standalone offline outbox for Takrarsathi complaints.
 * Zero imports: copy this single file into the citizen app as-is.
 * Keeps unsent complaints in IndexedDB with their original message_id,
 * sends them in order when online, prevents two tabs racing, and wipes
 * private text after sending or on logout.
 */
(function (root, factory) {
  "use strict";
  var api = factory();
  if (typeof module === "object" && module && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.TakrarsathiOutbox = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  var DEFAULT_DB = "takrarsathi-outbox";
  var STORE = "items";
  var META = "meta";
  var DEFAULT_LEASE_MS = 15000;
  var LOCK_NAME = "takrarsathi-outbox-flush";

  function makeId() {
    if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
      return crypto.randomUUID();
    }
    return "msg-" + Date.now() + "-" + Math.random().toString(16).slice(2);
  }

  function reqPromise(req) {
    return new Promise(function (resolve, reject) {
      req.onsuccess = function () { resolve(req.result); };
      req.onerror = function () { reject(req.error || new Error("IndexedDB error")); };
    });
  }

  function txDone(tx) {
    return new Promise(function (resolve, reject) {
      tx.oncomplete = function () { resolve(); };
      tx.onerror = function () { reject(tx.error || new Error("IndexedDB transaction failed")); };
      tx.onabort = function () { reject(tx.error || new Error("IndexedDB transaction aborted")); };
    });
  }

  function openDb(idbFactory, dbName) {
    return new Promise(function (resolve, reject) {
      var req = idbFactory.open(dbName, 1);
      req.onupgradeneeded = function () {
        var db = req.result;
        if (!db.objectStoreNames.contains(STORE)) {
          db.createObjectStore(STORE, { keyPath: "message_id" });
        }
        if (!db.objectStoreNames.contains(META)) {
          db.createObjectStore(META, { keyPath: "key" });
        }
      };
      req.onsuccess = function () { resolve(req.result); };
      req.onerror = function () { reject(req.error || new Error("Cannot open IndexedDB")); };
    });
  }

  function createOutbox(options) {
    var opts = options || {};
    var idbFactory = opts.indexedDB || (typeof indexedDB !== "undefined" ? indexedDB : null);
    if (!idbFactory) {
      throw new Error("IndexedDB is required for TakrarsathiOutbox");
    }
    var dbName = opts.dbName || DEFAULT_DB;
    var leaseMs = typeof opts.leaseMs === "number" ? opts.leaseMs : DEFAULT_LEASE_MS;
    var nowFn = opts.now || function () { return Date.now(); };
    var locks = opts.locks !== undefined ? opts.locks : (typeof navigator !== "undefined" ? navigator.locks : null);
    var fetchFn = opts.fetch || (typeof fetch !== "undefined" ? fetch.bind(globalThis) : null);
    var getHeaders = opts.getAuthHeaders || function () { return {}; };
    var tabId = opts.tabId || makeId();
    var dbPromise = null;
    var onlineHandler = null;

    function db() {
      if (!dbPromise) dbPromise = openDb(idbFactory, dbName);
      return dbPromise;
    }

    function sortItems(rows) {
      return rows.slice().sort(function (a, b) {
        if (a.seq !== b.seq) return a.seq - b.seq;
        return a.created_at - b.created_at;
      });
    }

    async function enqueue(input) {
      var item = input || {};
      var body = item.body && typeof item.body === "object" ? Object.assign({}, item.body) : {};
      var messageId = item.message_id || body.message_id || makeId();
      if (body.message_id === undefined) body.message_id = messageId;

      var database = await db();
      return new Promise(function (resolve, reject) {
        var tx = database.transaction([STORE, META], "readwrite");
        var store = tx.objectStore(STORE);
        var meta = tx.objectStore(META);
        var saved = null;

        tx.oncomplete = function () { resolve(saved); };
        tx.onerror = function () { reject(tx.error || new Error("IndexedDB enqueue failed")); };
        tx.onabort = function () { reject(tx.error || new Error("IndexedDB enqueue aborted")); };

        var existingReq = store.get(messageId);
        existingReq.onerror = function () { reject(existingReq.error || new Error("IndexedDB read failed")); };
        existingReq.onsuccess = function () {
          if (existingReq.result) {
            saved = existingReq.result;
            return;
          }
          var counterReq = meta.get("seq");
          counterReq.onerror = function () { reject(counterReq.error || new Error("IndexedDB counter failed")); };
          counterReq.onsuccess = function () {
            var nextSeq = counterReq.result ? counterReq.result.value + 1 : 1;
            meta.put({ key: "seq", value: nextSeq });
            saved = {
              message_id: messageId,
              url: item.url || "/api/chat",
              method: item.method || "POST",
              body: body,
              owner_scope: item.owner_scope || "",
              seq: nextSeq,
              created_at: nowFn(),
              attempts: 0,
              last_error: null,
              sending_by: null,
              lease_until: 0,
            };
            store.put(saved);
          };
        };
      });
    }

    async function list() {
      var database = await db();
      var tx = database.transaction(STORE, "readonly");
      var rows = await reqPromise(tx.objectStore(STORE).getAll());
      await txDone(tx);
      return sortItems(rows || []);
    }

    async function remove(messageId) {
      var database = await db();
      var tx = database.transaction(STORE, "readwrite");
      await reqPromise(tx.objectStore(STORE).delete(messageId));
      await txDone(tx);
    }

    async function clear() {
      var database = await db();
      var tx = database.transaction([STORE, META], "readwrite");
      await reqPromise(tx.objectStore(STORE).clear());
      await reqPromise(tx.objectStore(META).clear());
      await txDone(tx);
    }

    async function claimNext() {
      var database = await db();
      return new Promise(function (resolve, reject) {
        var tx = database.transaction(STORE, "readwrite");
        var store = tx.objectStore(STORE);
        var outcome = { item: null, blocked: false };

        tx.oncomplete = function () { resolve(outcome); };
        tx.onerror = function () { reject(tx.error || new Error("IndexedDB claim failed")); };
        tx.onabort = function () { reject(tx.error || new Error("IndexedDB claim aborted")); };

        var allReq = store.getAll();
        allReq.onerror = function () { reject(allReq.error || new Error("IndexedDB getAll failed")); };
        allReq.onsuccess = function () {
          // A report that the server refused for good stays on the device, but the ones behind it go on.
          var rows = sortItems(allReq.result || []).filter(function (row) { return !row.refused; });
          if (!rows.length) return;
          var head = rows[0];
          var t = nowFn();
          if (head.sending_by && head.sending_by !== tabId && head.lease_until > t) {
            outcome.blocked = true;
            return;
          }
          head.sending_by = tabId;
          head.lease_until = t + leaseMs;
          outcome.item = head;
          store.put(head);
        };
      });
    }

    async function releaseWithError(messageId, errMessage, refused) {
      var database = await db();
      return new Promise(function (resolve, reject) {
        var tx = database.transaction(STORE, "readwrite");
        var store = tx.objectStore(STORE);

        tx.oncomplete = function () { resolve(); };
        tx.onerror = function () { reject(tx.error || new Error("IndexedDB release failed")); };
        tx.onabort = function () { reject(tx.error || new Error("IndexedDB release aborted")); };

        var getReq = store.get(messageId);
        getReq.onerror = function () { reject(getReq.error || new Error("IndexedDB read failed")); };
        getReq.onsuccess = function () {
          var row = getReq.result;
          if (row) {
            row.attempts = (row.attempts || 0) + 1;
            row.last_error = String(errMessage || "Network error");
            row.sending_by = null;
            row.lease_until = 0;
            row.refused = Boolean(refused);
            store.put(row);
          }
        };
      });
    }

    async function defaultSend(item) {
      if (!fetchFn) throw new Error("fetch is not available");
      var headers = Object.assign({ "Content-Type": "application/json" }, await getHeaders());
      headers["Idempotency-Key"] = item.message_id;
      var resp = await fetchFn(item.url, {
        method: item.method,
        headers: headers,
        body: JSON.stringify(item.body),
      });
      var text = await resp.text();
      var data = null;
      try { data = text ? JSON.parse(text) : null; } catch (_err) { data = { raw_text: text }; }
      if (!resp.ok) {
        var err = new Error((data && data.detail) || ("HTTP " + resp.status));
        err.status = resp.status;
        err.permanent = resp.status >= 400 && resp.status < 500 && resp.status !== 408 && resp.status !== 429;
        throw err;
      }
      return data;
    }

    async function flushUnlocked(sendFn) {
      var sender = sendFn || defaultSend;
      var results = { sent: [], refused: [], failed: null, waiting: false };
      while (true) {
        var next = await claimNext();
        if (next.blocked) {
          results.waiting = true;
          break;
        }
        if (!next.item) break;
        var item = next.item;
        try {
          var response = await sender(item);
          // Delete immediately after confirmed delivery so private text leaves the device.
          await remove(item.message_id);
          results.sent.push({ message_id: item.message_id, response: response });
        } catch (err) {
          // Only what is wrong with the report itself. After a new login (401) or a pause (429) the same report can go.
          var refused = Boolean(err) && [400, 413, 422].indexOf(err.status) !== -1;
          await releaseWithError(item.message_id, err && err.message ? err.message : err, refused);
          if (refused) {
            results.refused.push({ message_id: item.message_id, error: String(err.message) });
            continue;
          }
          results.failed = {
            message_id: item.message_id,
            error: err && err.message ? String(err.message) : String(err),
            permanent: Boolean(err && err.permanent),
          };
          break;
        }
      }
      return results;
    }

    async function flush(sendFn) {
      if (locks && typeof locks.request === "function") {
        return locks.request(LOCK_NAME, { ifAvailable: true }, async function (lock) {
          if (!lock) return { sent: [], refused: [], failed: null, waiting: true };
          return flushUnlocked(sendFn);
        });
      }
      return flushUnlocked(sendFn);
    }

    function attachOnlineListener(sendFn) {
      if (typeof window === "undefined" || onlineHandler) return;
      onlineHandler = function () { flush(sendFn); };
      window.addEventListener("online", onlineHandler);
    }

    function detachOnlineListener() {
      if (typeof window !== "undefined" && onlineHandler) {
        window.removeEventListener("online", onlineHandler);
        onlineHandler = null;
      }
    }

    async function close() {
      detachOnlineListener();
      if (dbPromise) {
        var database = await dbPromise;
        database.close();
        dbPromise = null;
      }
    }

    return {
      enqueue: enqueue,
      list: list,
      remove: remove,
      clear: clear,
      flush: flush,
      attachOnlineListener: attachOnlineListener,
      detachOnlineListener: detachOnlineListener,
      close: close,
      tabId: tabId,
    };
  }

  return { createOutbox: createOutbox, DB_NAME: DEFAULT_DB, STORE_NAME: STORE };
});
