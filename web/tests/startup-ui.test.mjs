import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { stripTypeScriptTypes } from "node:module";
import { runInNewContext } from "node:vm";
import test from "node:test";
import { startupDeadline } from "../src/ui/StartupDeadline.ts";

const source = readFileSync(new URL("../src/main.ts", import.meta.url), "utf8");
const script = stripTypeScriptTypes(
  source.replace(/^import .+;\r?\n/gm, "").replace("void start();", "start();"),
);
const turn = () => new Promise((resolve) => setImmediate(resolve));
function deferred() {
  let resolve, reject;
  const promise = new Promise((ok, fail) => {
    resolve = ok;
    reject = fail;
  });
  return { promise, resolve, reject };
}
class Node {
  children = [];
  attrs = new Map();
  classes = new Set();
  classList = {
    add: (name) => this.classes.add(name),
    remove: (name) => this.classes.delete(name),
  };
  dataset = {};
  constructor(tag, className = "", text = "") {
    Object.assign(this, { tag, className, textContent: text });
  }
  replaceChildren(...nodes) {
    this.children = [];
    this.append(...nodes);
  }
  append(...nodes) {
    for (const node of nodes) {
      node.parent = this;
      this.children.push(node);
    }
  }
  before(node) {
    node.parent = this.parent;
    this.parent.children.unshift(node);
  }
  setAttribute(name, value) {
    this.attrs.set(name, value);
  }
  removeAttribute(name) {
    this.attrs.delete(name);
  }
  getBoundingClientRect() {
    return { height: 44 };
  }
  remove() {
    if (this.parent)
      this.parent.children = this.parent.children.filter(
        (node) => node !== this,
      );
  }
}
function boot(migration = false, initialSetup = false) {
  const room = new Node("div");
  const body = new Node("body");
  body.append(room);
  const runtime = deferred(),
    renderer = deferred();
  const setup = deferred();
  if (!initialSetup) setup.resolve();
  const calls = [];
  let client;
  let updateOwner;
  let assetLoads = 0;
  const context = {
    document: {
      querySelector: (selector) =>
        selector === "#app" ? room : migration ? {} : null,
      body,
      documentElement: { style: { setProperty() {} } },
    },
    ResizeObserver: class {
      observe() {}
    },
    startupDeadline,
    element: (tag, className, text) => new Node(tag, className, text),
    paragraph: (text, className) => new Node("p", className, text),
    button: (text, click) =>
      Object.assign(new Node("button", "", text), { click }),
    BrowserUpdates: class {
      constructor() {
        updateOwner = this;
      }
      async initialize() {
        await setup.promise;
        return true;
      }
      subscribe(listener) {
        this.listener = listener;
        listener({ message: "Alte Katzen-Tabs bitte schließen." });
      }
      attachShutdown(callback) {
        this.shutdown = callback;
      }
      async runRuntimeStart(start) {
        await start();
        return true;
      }
      async restartCurrent() {
        calls.push("safe-restart");
      }
    },
    UpdateControls: class {
      element = new Node("section", "update-shell");
    },
    AssetCatalog: {
      async load() {
        assetLoads++;
        return { configureChrome() {} };
      },
    },
    CatRoomClient: class {
      started = false;
      constructor() {
        client = this;
      }
      subscribeStartup(listener) {
        this.listener = listener;
        return () => {};
      }
      async start() {
        await runtime.promise;
        this.started = true;
      }
      async shutdownForUpdate() {
        calls.push("saved-shutdown");
      }
      reloadAfterStartupFailure() {
        calls.push("failed-start-reload");
      }
      reloadSaved() {
        calls.push("saved-state-reload");
      }
    },
    CatFrontend: class {
      constructor(host) {
        calls.push("frontend");
        host.replaceChildren(new Node("div", "cat-app"));
      }
      observeInput() {}
      async initialize() {
        await renderer.promise;
      }
      destroy() {
        calls.push("destroy");
      }
    },
  };
  return {
    room,
    body,
    runtime,
    renderer,
    setup,
    calls,
    get client() {
      return client;
    },
    get assetLoads() {
      return assetLoads;
    },
    get updateOwner() {
      return updateOwner;
    },
    finished: runInNewContext(script, context),
  };
}

test("one progress surface precedes durable startup and room reveal is atomic", async () => {
  const game = boot();
  await turn();
  assert.deepEqual(game.calls, []);
  assert.equal(game.room.inert, false);
  assert.equal(game.room.children.length, 1);
  assert.equal(game.room.children[0].className, "boot-progress");
  game.client.listener({
    phase: "flushing-save",
    message: "Spielstand wird gesichert …",
  });
  assert.equal(
    game.room.children[0].children[1].textContent,
    "Spielstand wird gesichert …",
  );
  game.runtime.resolve();
  await turn();
  assert.deepEqual(game.calls, ["frontend"]);
  assert.equal(game.room.inert, false);
  assert.equal(game.room.classes.has("runtime-starting"), true);
  game.renderer.resolve();
  await game.finished;
  assert.equal(game.room.inert, false);
  assert.equal(game.room.classes.has("runtime-starting"), false);
  assert.deepEqual(
    game.room.children.map((node) => node.className),
    ["cat-app"],
  );
  assert.equal(game.body.children[0].className, "update-shell");
});

test("failed startup keeps update recovery visible and retry uses explicit failed-start reload", async () => {
  const game = boot();
  await turn();
  game.runtime.reject(
    new Error("Der Start wartet zu lange auf den Spielstand."),
  );
  await game.finished;
  assert.deepEqual(game.calls, []);
  assert.equal(game.room.children[0].className, "boot-error");
  assert.equal(game.body.children[0].className, "update-shell");
  assert.equal(game.room.inert, false);
  const retry = game.room.children[0].children.find(
    (node) => node.tag === "button",
  );
  retry.click();
  assert.deepEqual(game.calls, ["failed-start-reload"]);
});

test("the legacy upgrade entry never creates assets or a runtime before navigation", async () => {
  const game = boot(true);
  await game.finished;
  assert.equal(game.client, undefined);
  assert.equal(game.assetLoads, 0);
  assert.deepEqual(game.calls, []);
  assert.equal(game.room.children[0].className, "boot-progress");
  assert.equal(
    game.room.children[0].children[1].textContent,
    "Alte Katzen-Tabs bitte schließen.",
  );
  assert.equal(game.body.children[0].className, "update-shell");
});

test("an unresolved startup request offers explicit saved-state recovery without replay", async () => {
  const game = boot();
  await turn();
  game.client.pendingStartupRecovery = true;
  game.runtime.reject(new Error("Der letzte Vorgang ist nicht geklärt."));
  await game.finished;
  assert.deepEqual(game.calls, []);
  const adopt = game.room.children[0].children.find(
    (node) =>
      node.tag === "button" &&
      node.textContent === "Gespeicherten Spielstand öffnen",
  );
  assert.ok(adopt);
  adopt.click();
  assert.deepEqual(game.calls, ["saved-state-reload"]);
});

test("first coherent-cache installation reports its own progress before graphics or runtime", async () => {
  const game = boot(false, true);
  await turn();
  game.updateOwner.listener({
    message: "Erste Einrichtung: das vollständige Spiel wird geladen …",
  });
  assert.equal(
    game.room.children[0].children[1].textContent,
    "Erste Einrichtung: das vollständige Spiel wird geladen …",
  );
  assert.equal(game.assetLoads, 0);
  assert.equal(game.client, undefined);
  game.setup.resolve();
  await turn();
  game.runtime.resolve();
  game.renderer.resolve();
  await game.finished;
  assert.deepEqual(game.calls, ["frontend"]);
});
