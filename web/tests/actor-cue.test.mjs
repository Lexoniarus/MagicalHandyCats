import assert from "node:assert/strict";
import test from "node:test";
import { ActorCue } from "../.test-build/src/ui/ActorCue.js";
const emote = {
  id: "reaction-1",
  actor_id: "cat-a",
  generation: "boot-a",
  kind: "emote",
  text: "",
  emote: "heart",
  elapsed: 0,
  duration: 2,
  requires_ack: false,
};
const view = (cue) => ({
  actor_id: "cat-a",
  speech: {
    id: 1,
    text: "",
    emote: "",
    accent: "",
    active: false,
    story: false,
  },
  presentation: { generation: "boot-a", expression: "positive", cue },
});
test("persistent mood never invents speech and foreign actor or generation cannot display cue", () => {
  const cue = new ActorCue();
  for (const supplied of [
    null,
    { ...emote, generation: "old" },
    { ...emote, actor_id: "other" },
  ]) {
    cue.update(view(supplied), 100);
    assert.equal(cue.active(100), false);
    assert.deepEqual(cue.receipt(), {});
  }
});
test("bounded emote expires without poll refresh extending its life", () => {
  const cue = new ActorCue();
  cue.update(view(emote), 1000);
  cue.update(view({ ...emote, elapsed: 1 }), 2000);
  assert.equal(cue.active(2999), true);
  assert.equal(cue.active(3000), false);
  cue.update(view({ ...emote, elapsed: 0 }), 4000);
  assert.equal(cue.active(4000), false);
});
test("replacement identity starts fresh bounded lifetime and scoped receipt", () => {
  const cue = new ActorCue();
  cue.update(view(emote), 0);
  cue.update(view({ ...emote, id: "reaction-2" }), 4000);
  assert.equal(cue.active(5000), true);
  assert.deepEqual(cue.receipt(), {
    cue_id: "reaction-2",
    actor_id: "cat-a",
    generation: "boot-a",
  });
});
test("text stays until backend retires it, never local guessed read time", () => {
  const cue = new ActorCue();
  cue.update(
    view({
      ...emote,
      kind: "text",
      text: "Hallo!",
      duration: 1,
      requires_ack: true,
    }),
    0,
  );
  assert.equal(cue.active(60000), true);
  cue.update(view(null), 60000);
  assert.equal(cue.active(60000), false);
});
