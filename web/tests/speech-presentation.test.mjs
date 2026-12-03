import assert from "node:assert/strict";
import test from "node:test";
import {
  bubblePosition,
  SpeechEvidence,
  SpeechPagesEvidence,
  speechEmote,
} from "../.test-build/src/ui/SpeechPresentation.js";

test("authored original emotes outrank the six semantic expression fallbacks", () => {
  assert.equal(speechEmote("heart", "firm"), "heart");
  assert.equal(speechEmote("", "positive"), "faceHappy");
  assert.equal(speechEmote("", "questioning"), "question");
  assert.equal(speechEmote("", "worried"), "cloud");
  assert.equal(speechEmote("", "downcast"), "faceSad");
  assert.equal(speechEmote("", "firm"), "anger");
  assert.equal(speechEmote("", "neutral"), "");
  assert.equal(speechEmote("", "unsupported"), "");
});

test("the bubble follows rendered head bounds and stays inside phone and split view", () => {
  for (const width of [320, 507, 768]) {
    const pet = { x: width - 90, y: 240, width: 45, height: 42 };
    const p = bubblePosition(
      pet,
      { width: 252, height: 100 },
      { width, height: 480 },
    );
    assert.equal(p.y, 130);
    assert.ok(p.x >= 8 && p.x + 252 <= width - 8);
    assert.ok(p.tailX >= 10 && p.tailX <= 242);
  }
});

test("a high pet uses available side space without covering its own bounds", () => {
  const p = bubblePosition(
    { x: 30, y: 12, width: 45, height: 40 },
    { width: 200, height: 100 },
    { width: 507, height: 480 },
  );
  assert.equal(p.side, "right");
  assert.equal(p.x, 85);
  assert.ok(p.y >= 8);
});

test("speech receipts require a visible paint and cannot confirm another or hidden cue", () => {
  const receipts = new SpeechEvidence();
  assert.equal(receipts.sample(1, true, 1000), false);
  assert.equal(receipts.sample(1, true, 1249), false);
  assert.equal(receipts.sample(1, true, 1250), true);
  assert.equal(receipts.sample(1, true, 1500), false);
  receipts.complete(1, true);
  assert.equal(receipts.sample(1, true, 1600), false);
  assert.equal(receipts.sample(2, true, 1700), false);
  assert.equal(receipts.sample(2, false, 1800), false);
  assert.equal(receipts.sample(2, true, 1900), false);
  assert.equal(receipts.sample(2, true, 2150), true);
  receipts.complete(2, false);
  assert.equal(receipts.sample(2, true, 2200), true);
});

test("rapid page changes cannot confirm text on skipped or hidden pages", () => {
  const pages = new SpeechPagesEvidence();
  assert.equal(pages.sample(1, 0, 3, true, 0), false);
  assert.equal(pages.has(1, 0), false);
  assert.equal(pages.sample(1, 2, 3, true, 1), false);
  assert.equal(pages.sample(1, 2, 3, true, 251), false);
  assert.equal(pages.has(1, 2), true);
  assert.equal(pages.has(1, 0), false);
  assert.equal(pages.sample(1, 0, 3, true, 300), false);
  assert.equal(pages.sample(1, 0, 3, true, 550), false);
  assert.equal(pages.sample(1, 1, 3, true, 600), false);
  assert.equal(pages.sample(1, 1, 3, false, 700), false);
  assert.equal(pages.sample(1, 1, 3, true, 900), false);
  assert.equal(pages.sample(1, 1, 3, true, 1150), true);
  assert.equal(pages.sample(2, 0, 1, true, 1200), false);
  assert.equal(pages.has(2, 0), false);
});
