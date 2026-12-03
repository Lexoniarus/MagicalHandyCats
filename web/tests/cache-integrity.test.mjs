import test from "node:test";
import assert from "node:assert/strict";
import { createHash, webcrypto } from "node:crypto";
import { ApplicationCache } from "../.test-build/src/platforms/service-worker/application-cache.js";

function fixture({ network = "old", status = 200 } = {}) {
  const handlers = new Map();
  const entries = new Map();
  const requests = [];
  let deleted = 0;
  const seal = {
    size: 3,
    sha256: createHash("sha256").update("old").digest("hex"),
  };
  const environment = {
    root: new URL("https://example.test/Cat/"),
    configuration: {
      cacheName: `mhc-app-${"a".repeat(64)}`,
      identity: { packageId: "a".repeat(64), sourceCommit: "a".repeat(40) },
      files: { "index.html": seal },
    },
    caches: {
      async open() {
        return {
          async put(url, response) {
            entries.set(url, response.clone());
          },
          async match(url) {
            return entries.get(url)?.clone();
          },
        };
      },
      async delete() {
        deleted++;
        entries.clear();
        return true;
      },
    },
    async fetch(url, options) {
      requests.push({ url, options });
      return new Response(network, { status });
    },
    cryptography: webcrypto,
    onInstall(listener) {
      handlers.set("install", listener);
    },
    onFetch(listener) {
      handlers.set("fetch", listener);
    },
  };
  new ApplicationCache(environment).install();
  return {
    entries,
    requests,
    get deleted() {
      return deleted;
    },
    async install() {
      let completed;
      handlers.get("install")({
        waitUntil(promise) {
          completed = promise;
        },
      });
      await completed;
    },
    async fetch(url = "https://example.test/Cat/", method = "GET") {
      let response;
      handlers.get("fetch")({
        request: new Request(url, { method }),
        respondWith(promise) {
          response = promise;
        },
      });
      return response;
    },
  };
}

test("worker installation writes its own scope marker only after sealed files", async () => {
  const f = fixture();
  await f.install();
  assert.equal(await (await f.fetch()).text(), "old");
  assert.equal(f.requests.length, 1);
  assert.equal(f.requests[0].options.cache, "no-store");
  const marker = f.entries.get("https://example.test/Cat/__mhc_cache_owner__");
  assert.deepEqual(await marker.json(), {
    product: "magical-handy-cats",
    scope: "https://example.test/Cat/",
    packageId: "a".repeat(64),
  });
});

test("failed seal installation deletes the partial cache and never commits owner", async () => {
  const f = fixture({ network: "new" });
  await assert.rejects(f.install(), /Paketprüfung/);
  assert.equal(f.deleted, 1);
  assert.equal(f.entries.size, 0);
});

test("evicted sealed entries recover; unrelated requests and writes are untouched", async () => {
  const f = fixture();
  assert.equal(await (await f.fetch()).text(), "old");
  assert.equal(await (await f.fetch()).text(), "old");
  assert.equal(f.requests.length, 1);
  for (const [url, method] of [
    ["https://example.test/Other/", "GET"],
    ["https://example.test/Cat/unknown.png", "GET"],
    ["https://other.test/Cat/", "GET"],
    ["https://example.test/Cat/", "POST"],
  ])
    assert.equal(await f.fetch(url, method), undefined);
  assert.equal(f.requests.length, 1);
});
