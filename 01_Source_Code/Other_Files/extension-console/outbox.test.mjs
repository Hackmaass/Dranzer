import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { createOutbox } = require("./outbox.js");

/* Minimal in-memory IndexedDB fake shared across simulated tabs/reopens. */
function makeSharedIndexedDB() {
  const dbs = new Map();

  function clone(v) {
    return v === undefined ? undefined : JSON.parse(JSON.stringify(v));
  }

  function makeReq(run) {
    const req = { result: undefined, error: null, onsuccess: null, onerror: null };
    queueMicrotask(() => {
      try {
        req.result = run();
        if (req.onsuccess) req.onsuccess({ target: req });
      } catch (err) {
        req.error = err;
        if (req.onerror) req.onerror({ target: req });
      }
    });
    return req;
  }

  function ensureDb(name) {
    if (!dbs.has(name)) dbs.set(name, new Map());
    return dbs.get(name);
  }

  return {
    open(name) {
      const req = { result: null, error: null, onupgradeneeded: null, onsuccess: null, onerror: null };
      queueMicrotask(() => {
        const stores = ensureDb(name);
        const db = {
          objectStoreNames: { contains: (s) => stores.has(s) },
          createObjectStore(s, opts) {
            stores.set(s, { keyPath: opts.keyPath, rows: new Map() });
          },
          close() {},
          transaction(names) {
            const tx = { oncomplete: null, onerror: null, onabort: null };
            const list = Array.isArray(names) ? names : [names];
            let pending = 0;
            let done = false;
            const finish = () => {
              queueMicrotask(() => {
                if (!done && pending === 0 && tx.oncomplete) {
                  done = true;
                  tx.oncomplete();
                }
              });
            };
            tx.objectStore = (s) => {
              if (!list.includes(s)) throw new Error("Store not in tx: " + s);
              const meta = stores.get(s);
              const wrap = (fn) => {
                pending += 1;
                const r = { result: undefined, error: null, onsuccess: null, onerror: null };
                queueMicrotask(() => {
                  try {
                    r.result = fn();
                    if (r.onsuccess) r.onsuccess({ target: r });
                  } catch (err) {
                    r.error = err;
                    if (r.onerror) r.onerror({ target: r });
                  } finally {
                    pending -= 1;
                    finish();
                  }
                });
                return r;
              };
              return {
                get: (k) => wrap(() => clone(meta.rows.get(k))),
                getAll: () => wrap(() => Array.from(meta.rows.values(), clone)),
                put: (v) => wrap(() => { meta.rows.set(v[meta.keyPath], clone(v)); return v[meta.keyPath]; }),
                delete: (k) => wrap(() => { meta.rows.delete(k); }),
                clear: () => wrap(() => { meta.rows.clear(); }),
              };
            };
            queueMicrotask(finish);
            return tx;
          },
        };
        req.result = db;
        if (req.onupgradeneeded) req.onupgradeneeded({ target: req });
        if (req.onsuccess) req.onsuccess({ target: req });
      });
      return req;
    },
  };
}

/* Mock idempotent server matching Takrarsathi's contract: same message_id -> one case, one number. */
function makeServer({ dropFirstResponse = false } = {}) {
  const byMessageId = new Map();
  let calls = 0;
  let dropped = false;
  return {
    get cases() { return byMessageId.size; },
    get calls() { return calls; },
    async send(item) {
      calls += 1;
      if (!byMessageId.has(item.message_id)) {
        const num = "GRV-2026-" + String(byMessageId.size + 1).padStart(4, "0");
        byMessageId.set(item.message_id, { grievance_id: num, message_id: item.message_id });
      }
      const saved = byMessageId.get(item.message_id);
      if (dropFirstResponse && !dropped) {
        dropped = true;
        throw new Error("Connection lost after server saved");
      }
      return saved;
    },
  };
}

// 1. Response lost after server saved -> retry with same ID -> 1 case, 1 number, then deleted.
{
  const idb = makeSharedIndexedDB();
  const server = makeServer({ dropFirstResponse: true });
  const box = createOutbox({ indexedDB: idb, tabId: "tab-a" });
  await box.enqueue({ message_id: "msg-lost-1", url: "/api/chat", body: { text: "Pipe burst" } });

  const first = await box.flush((it) => server.send(it));
  assert.equal(first.sent.length, 0);
  assert.equal(first.failed.message_id, "msg-lost-1");
  assert.equal(server.cases, 1);

  const pending = await box.list();
  assert.equal(pending.length, 1);
  assert.equal(pending[0].message_id, "msg-lost-1");
  assert.equal(pending[0].attempts, 1);

  const second = await box.flush((it) => server.send(it));
  assert.equal(second.sent.length, 1);
  assert.equal(second.sent[0].response.grievance_id, "GRV-2026-0001");
  assert.equal(server.cases, 1);
  assert.equal(server.calls, 2);
  assert.equal((await box.list()).length, 0, "private text must be deleted after sending");
  await box.close();
}

// 2. Two tabs flushing at the same time -> one send in flight, one case, one number.
{
  const idb = makeSharedIndexedDB();
  const server = makeServer();
  let held = false;
  const locks = {
    async request(_name, _opts, cb) {
      if (held) return cb(null);
      held = true;
      try { return await cb({ name: _name }); } finally { held = false; }
    },
  };
  const tab1 = createOutbox({ indexedDB: idb, locks, tabId: "tab-1" });
  const tab2 = createOutbox({ indexedDB: idb, locks, tabId: "tab-2" });
  await tab1.enqueue({ message_id: "msg-race-1", url: "/api/chat", body: { text: "No water" } });

  const [r1, r2] = await Promise.all([
    tab1.flush(async (it) => { await new Promise((r) => setTimeout(r, 20)); return server.send(it); }),
    tab2.flush((it) => server.send(it)),
  ]);
  assert.equal(server.cases, 1);
  assert.equal(server.calls, 1);
  assert.equal(r1.sent.length + r2.sent.length, 1);
  assert.equal(r1.waiting || r2.waiting, true);
  assert.equal((await tab1.list()).length, 0);
  await tab1.close();
  await tab2.close();
}

// 3. Page closed and reopened -> item persists with exact same message_id, FIFO order preserved.
{
  const idb = makeSharedIndexedDB();
  const server = makeServer();
  const order = [];
  const beforeClose = createOutbox({ indexedDB: idb, tabId: "tab-old" });
  await beforeClose.enqueue({ message_id: "msg-first", url: "/api/chat", body: { text: "First" } });
  await beforeClose.enqueue({ message_id: "msg-second", url: "/api/chat", body: { text: "Second" } });
  await beforeClose.close();

  const afterReopen = createOutbox({ indexedDB: idb, tabId: "tab-new" });
  const flushed = await afterReopen.flush((it) => { order.push(it.message_id); return server.send(it); });
  assert.deepEqual(order, ["msg-first", "msg-second"]);
  assert.equal(flushed.sent.length, 2);
  assert.equal(server.cases, 2);
  assert.equal((await afterReopen.list()).length, 0);
  await afterReopen.close();
}

// 4. Two tabs WITHOUT Web Locks rely on the IndexedDB lease -> still 1 send, 1 case.
{
  const idb = makeSharedIndexedDB();
  const server = makeServer();
  const tab1 = createOutbox({ indexedDB: idb, locks: null, tabId: "nolock-1", leaseMs: 10000 });
  const tab2 = createOutbox({ indexedDB: idb, locks: null, tabId: "nolock-2", leaseMs: 10000 });
  await tab1.enqueue({ message_id: "msg-lease-1", url: "/api/chat", body: { text: "Broken drain" } });

  const [r1, r2] = await Promise.all([
    tab1.flush(async (it) => { await new Promise((r) => setTimeout(r, 20)); return server.send(it); }),
    tab2.flush((it) => server.send(it)),
  ]);
  assert.equal(server.cases, 1);
  assert.equal(server.calls, 1);
  assert.equal(r1.sent.length + r2.sent.length, 1);
  assert.equal(r1.waiting || r2.waiting, true);
  assert.equal((await tab1.list()).length, 0);
  await tab1.close();
  await tab2.close();
}

// 5. Logout clears private text completely.
{
  const idb = makeSharedIndexedDB();
  const box = createOutbox({ indexedDB: idb });
  await box.enqueue({ message_id: "msg-priv-1", url: "/api/chat", body: { text: "Private safety note" } });
  assert.equal((await box.list()).length, 1);
  await box.clear();
  assert.equal((await box.list()).length, 0);
  await box.close();
}

// 6. A report that the server refuses for good does not stop the ones behind it. A pause or a lost login keeps it.
{
  const box = createOutbox({ indexedDB: makeSharedIndexedDB(), locks: null });
  await box.enqueue({ message_id: "msg-bad", body: { text: "x" } });
  await box.enqueue({ message_id: "msg-good", body: { text: "Leak" } });
  const fail = (status) => Object.assign(new Error("HTTP " + status), { status });
  const paused = await box.flush(async () => { throw fail(429); });
  assert.equal(paused.failed.message_id, "msg-bad");
  const result = await box.flush(async (it) => { if (it.message_id === "msg-bad") throw fail(422); return { ok: true }; });
  assert.deepEqual(result.sent.map((s) => s.message_id), ["msg-good"]);
  assert.deepEqual(result.refused.map((s) => s.message_id), ["msg-bad"]);
  assert.deepEqual((await box.list()).map((r) => [r.message_id, r.refused]), [["msg-bad", true]]);
  await box.close();
}

console.log("outbox: all 6 offline checks passed");
