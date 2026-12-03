import assert from "node:assert/strict";
import test from "node:test";
import { UpdateControls } from "../.test-build/src/ui/UpdateControls.js";

class Node {
  children = [];
  attributes = new Map();
  listeners = new Map();
  dataset = {};
  classList = { add() {} };
  hidden = false;
  disabled = false;
  textContent = "";
  constructor(tag) {
    this.tagName = tag;
  }
  append(...nodes) {
    this.children.push(...nodes);
  }
  setAttribute(name, value) {
    this.attributes.set(name, value);
  }
  addEventListener(name, listener) {
    this.listeners.set(name, listener);
  }
  remove() {
    this.removed = true;
  }
  click() {
    if (!this.disabled && !this.hidden) this.listeners.get("click")?.();
  }
}
globalThis.document = { createElement: (tag) => new Node(tag) };

const sourceA = "a".repeat(40);
const sourceB = "b".repeat(40);
const packageA = "1".repeat(64);
const packageB = "2".repeat(64);
function source() {
  const calls = [];
  let listener;
  const state = {
    phase: "idle",
    running: { sourceCommit: sourceA, packageId: packageA },
    available: null,
    message: "Hier kannst du nach einer neuen Version suchen.",
    canRestart: false,
  };
  const updates = {
    subscribe(fn) {
      listener = fn;
      fn(state);
      return () => calls.push("unsubscribe");
    },
    async check() {
      calls.push("check");
    },
    async apply() {
      calls.push("apply");
    },
    async restartCurrent() {
      calls.push("restartCurrent");
    },
  };
  return {
    updates,
    calls,
    state,
    emit(change) {
      Object.assign(state, change);
      listener(state);
    },
  };
}
function all(root) {
  return [root, ...root.children.flatMap(all)];
}
function button(root, label) {
  return all(root).find(
    (node) => node.tagName === "button" && node.textContent === label,
  );
}

test("update checks stay explicit and existing controls survive owner state changes", () => {
  const fake = source();
  const controls = new UpdateControls(fake.updates, true);
  const toggle = all(controls.element).find(
    (node) => node.className === "update-summary",
  );
  const check = button(controls.element, "Nach Updates suchen");
  assert.deepEqual(fake.calls, []);
  assert.equal(toggle.attributes.get("aria-expanded"), "false");
  toggle.click();
  assert.equal(toggle.attributes.get("aria-expanded"), "true");
  fake.emit({ phase: "checking", message: "Suche nach Updates …" });
  assert.equal(button(controls.element, "Nach Updates suchen"), check);
  assert.equal(check.disabled, true);
  assert.deepEqual(fake.calls, []);
  fake.emit({ phase: "current", message: "Aktuell" });
  check.click();
  assert.deepEqual(fake.calls, ["check"]);
  assert.equal(toggle.attributes.get("aria-expanded"), "true");
  controls.destroy();
  assert.equal(controls.element.removed, true);
  assert.deepEqual(fake.calls, ["check", "unsubscribe"]);
});

test("available updates never masquerade as the running source or package", () => {
  const fake = source();
  const controls = new UpdateControls(fake.updates);
  const restart = button(controls.element, "Jetzt neu starten");
  assert.equal(restart.hidden, true);
  fake.emit({
    phase: "ready",
    available: { sourceCommit: sourceB, packageId: packageB },
    canRestart: true,
    message: "Update bereit",
  });
  assert.equal(controls.element.dataset.sourceCommit, sourceA);
  assert.equal(controls.element.dataset.packageId, packageA);
  assert.ok(
    all(controls.element).some((node) => node.textContent.includes(sourceB)),
  );
  assert.ok(
    all(controls.element).some((node) => node.textContent.includes(packageB)),
  );
  assert.equal(restart.disabled, false);
  restart.click();
  assert.deepEqual(fake.calls, ["apply"]);
  fake.emit({
    phase: "preparing",
    canRestart: false,
    message: "Spielstand sichern",
  });
  assert.equal(restart.disabled, true);
  assert.equal(controls.element.dataset.sourceCommit, sourceA);
  assert.equal(button(controls.element, "Nach Updates suchen").disabled, true);
});

test("save or peer failure preserves the old version and delegates safe recovery", () => {
  const fake = source();
  const controls = new UpdateControls(fake.updates);
  const reopen = button(controls.element, "Diese Version neu öffnen");
  assert.equal(reopen.hidden, true);
  fake.emit({
    phase: "error",
    message: "Speichern fehlgeschlagen. Das Zimmer bleibt geöffnet.",
    available: { sourceCommit: sourceB, packageId: packageB },
    canRestart: true,
  });
  assert.equal(controls.element.dataset.sourceCommit, sourceA);
  assert.equal(controls.element.dataset.packageId, packageA);
  assert.ok(
    all(controls.element).some(
      (node) =>
        node.attributes.get("role") === "status" &&
        node.textContent.includes("Speichern fehlgeschlagen"),
    ),
  );
  assert.equal(reopen.hidden, false);
  reopen.click();
  assert.deepEqual(fake.calls, ["restartCurrent"]);
});
