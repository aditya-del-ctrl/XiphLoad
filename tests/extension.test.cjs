const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const source = fs.readFileSync(path.join(__dirname, "../browser_extension/service-worker.js"), "utf8");

function fixture({ enabled = true, pauseFails, cancelFails, response } = {}) {
  const actions = [];
  const requests = [];
  let onCreated;
  const unused = { addListener() {} };
  const chrome = {
    storage: { local: { get: async () => ({ enabled }) } },
    runtime: { onInstalled: unused, onMessage: unused },
    contextMenus: { onClicked: unused },
    action: { setBadgeBackgroundColor() {}, setBadgeText() {} },
    downloads: {
      onCreated: { addListener(fn) { onCreated = fn; } },
      async pause() { actions.push("pause"); if (pauseFails) throw Error(); },
      async cancel() { actions.push("cancel"); if (cancelFails) throw Error(); },
      async resume() { actions.push("resume"); },
      async erase() { actions.push("erase"); },
    },
  };
  async function fetch(url, opts) {
    const body = JSON.parse(opts.body);
    requests.push(body);
    if (response === "offline") throw Error();
    return { ok: true, json: async () => response || { status: "accepted", url: body.url } };
  }
  vm.runInNewContext(source, { chrome, fetch, URL, AbortSignal, setTimeout() {} });
  return { actions, requests, onCreated };
}

const item = { id: 12, state: "in_progress", url: "https://example.org/file", filename: "C:\\Users\\test\\file.zip" };

test("only an accepted request cancels the browser download", async () => {
  const f = fixture();
  await f.onCreated(item);
  assert.deepEqual(f.actions, ["pause", "cancel", "erase"]);
  assert.deepEqual(f.requests, [{ url: item.url, filename: "file.zip" }]);
});

test("offline, mismatched and malformed responses resume the browser download", async () => {
  for (const response of ["offline", { status: "accepted", url: "wrong" }, {}]) {
    const f = fixture({ response });
    await f.onCreated(item);
    assert.deepEqual(f.actions, ["pause", "resume"]);
  }
});

test("leave completed, private, paused, non-HTTP and disabled downloads alone", async () => {
  const f = fixture();
  for (const patch of [{ state: "complete" }, { incognito: true }, { paused: true }, { url: "blob:test" }]) {
    await f.onCreated({ ...item, ...patch });
  }
  assert.deepEqual(f.actions, []);
  const disabled = fixture({ enabled: false });
  await disabled.onCreated(item);
  assert.deepEqual(disabled.actions, []);
});

test("pause failure prevents duplicate sends, cancel failure attempts recovery", async () => {
  const f = fixture({ pauseFails: true });
  await f.onCreated(item);
  assert.equal(f.requests.length, 0);
  const g = fixture({ cancelFails: true });
  await g.onCreated(item);
  assert.deepEqual(g.actions, ["pause", "cancel", "resume"]);
});
