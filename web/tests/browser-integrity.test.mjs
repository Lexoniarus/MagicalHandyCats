import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { fetchVerified } from "../.test-build/src/platforms/service-worker/cache-integrity.js";
const sealed = {
  size: 3,
  sha256: createHash("sha256").update("old").digest("hex"),
};

test("an evicted cache entry accepts only the original sealed network bytes", async () => {
  assert.equal(
    await (
      await fetchVerified(
        "https://example.invalid/file",
        sealed,
        async () => new Response("old"),
      )
    ).text(),
    "old",
  );
  await assert.rejects(
    fetchVerified(
      "https://example.invalid/file",
      sealed,
      async () => new Response("new"),
    ),
    /Paketprüfung/,
  );
  await assert.rejects(
    fetchVerified(
      "https://example.invalid/file",
      sealed,
      async () => new Response("old", { status: 404 }),
    ),
    /Unvollständiges/,
  );
});

import { WriterLease } from "../.test-build/src/platforms/browser/WriterLease.js";
test("browsers without lifetime locks fail before any expiring writer lease is created", async () => {
  const original = Object.getOwnPropertyDescriptor(globalThis, "navigator");
  Object.defineProperty(globalThis, "navigator", {
    value: {},
    configurable: true,
  });
  try {
    await assert.rejects(
      new WriterLease().acquire(),
      /sichere Spielstandsperre/,
    );
  } finally {
    if (original) Object.defineProperty(globalThis, "navigator", original);
    else delete globalThis.navigator;
  }
});

test("a writer keeps its browser lock while a delayed flush could still run", async () => {
  const original = Object.getOwnPropertyDescriptor(globalThis, "navigator");
  let occupied = false;
  Object.defineProperty(globalThis, "navigator", {
    value: {
      locks: {
        request: async (_name, _options, callback) => {
          if (occupied) return callback(null);
          occupied = true;
          try {
            return await callback({ name: "mhc:writer" });
          } finally {
            occupied = false;
          }
        },
      },
    },
    configurable: true,
  });
  try {
    const first = new WriterLease();
    await first.acquire();
    await first.assertHeld();
    await assert.rejects(new WriterLease().acquire(), /anderen Fenster/);
    assert.equal(occupied, true);
  } finally {
    if (original) Object.defineProperty(globalThis, "navigator", original);
    else delete globalThis.navigator;
  }
});

test("explicit writer release waits for the browser lock callback to exit", async () => {
  const original = Object.getOwnPropertyDescriptor(globalThis, "navigator");
  let occupied = false;
  let finishRelease;
  Object.defineProperty(globalThis, "navigator", {
    value: {
      locks: {
        request: async (_name, _options, callback) => {
          if (occupied) return callback(null);
          occupied = true;
          try {
            await callback({ name: "mhc:writer" });
            await new Promise((resolve) => {
              finishRelease = resolve;
            });
          } finally {
            occupied = false;
          }
        },
      },
    },
    configurable: true,
  });
  try {
    const first = new WriterLease();
    await first.acquire();
    let released = false;
    const done = first.release().then(() => {
      released = true;
    });
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(first.held, false);
    assert.equal(occupied, true);
    assert.equal(released, false);
    await assert.rejects(first.assertHeld(), /nicht mehr gesperrt/);
    await assert.rejects(new WriterLease().acquire(), /anderen Fenster/);
    finishRelease();
    await done;
    assert.equal(occupied, false);
    assert.equal(released, true);
    await first.release();
  } finally {
    if (original) Object.defineProperty(globalThis, "navigator", original);
    else delete globalThis.navigator;
  }
});

import { toBackendRequest } from "../.test-build/src/platforms/browser/WorkerRequest.js";
test("worker initialization strips browser-only inputs from the Python snapshot request", () => {
  const request = {
    protocol: "cat-room/v1",
    requestId: "boot",
    installationId: "installation",
    epoch: "worker",
    name: "initialize",
    args: { root: "https://example.invalid/MagicalHandyCats/" },
  };
  assert.deepEqual(toBackendRequest(request), {
    ...request,
    name: "snapshot",
    args: {},
  });
  assert.equal(request.name, "initialize");
  assert.equal(
    toBackendRequest({ ...request, name: "settings" }).args,
    request.args,
  );
});
