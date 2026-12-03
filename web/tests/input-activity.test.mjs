import assert from "node:assert/strict";
import test from "node:test";
import { InputActivity } from "../.test-build/src/ui/InputActivity.js";

test("Tab, vertical navigation, typing and committed menu input count as real activity", () => {
  for (const event of [
    { type: "keydown", key: "Tab" },
    { type: "keydown", key: "ArrowUp" },
    { type: "keydown", key: "ArrowDown" },
    { type: "keydown", key: "a" },
    { type: "keydown", key: "ÃŸ" },
    { type: "keydown", key: "Dead" },
    { type: "input" },
    { type: "change" },
    { type: "compositionupdate" },
  ])
    assert.equal(
      new InputActivity().sample({ ...event, isTrusted: true }, 0),
      true,
    );
});

test("polling, untrusted events and isolated modifiers never postpone a nap", () => {
  const activity = new InputActivity();
  for (const type of [
    "tick",
    "snapshot",
    "speech_ack",
    "visibilitychange",
    "resize",
  ])
    assert.equal(activity.sample({ type, isTrusted: true }, 0), false);
  assert.equal(
    activity.sample({ type: "keydown", key: "a", isTrusted: false }, 0),
    false,
  );
  for (const key of ["Shift", "Control", "Alt", "Meta", "AltGraph", "Fn"])
    assert.equal(
      activity.sample({ type: "keydown", key, isTrusted: true }, 0),
      false,
    );
  assert.equal(
    activity.sample({ type: "keydown", key: "Tab", isTrusted: true }, 0),
    true,
  );
});

test("held keys and mixed pointer events coalesce to one notice per second", () => {
  const activity = new InputActivity();
  const key = { type: "keydown", key: "ArrowDown", isTrusted: true };
  assert.equal(activity.sample(key, 0), true);
  for (let now = 10; now < 1000; now += 10)
    assert.equal(activity.sample(key, now), false);
  assert.equal(
    activity.sample({ type: "pointerdown", isTrusted: true }, 999),
    false,
  );
  assert.equal(activity.sample(key, 1000), true);
  assert.equal(
    activity.sample({ type: "input", isTrusted: true }, 1500),
    false,
  );
  assert.equal(
    activity.sample({ type: "keyup", key: "ArrowDown", isTrusted: true }, 2000),
    true,
  );
});

test("a held drag counts while passive pointer hovering does not", () => {
  const activity = new InputActivity();
  assert.equal(
    activity.sample({ type: "pointermove", buttons: 0, isTrusted: true }, 0),
    false,
  );
  assert.equal(
    activity.sample({ type: "pointermove", buttons: 1, isTrusted: true }, 0),
    true,
  );
  assert.equal(
    activity.sample({ type: "pointermove", buttons: 1, isTrusted: true }, 1000),
    true,
  );
  assert.equal(
    activity.sample({ type: "pointermove", buttons: 0, isTrusted: true }, 2000),
    false,
  );
});
