import assert from "node:assert/strict";

import test from "node:test";

import { GAME_CONTROLS } from "../.test-build/src/games/GameCopy.js";

import * as model from "../.test-build/src/ui/model.js";

import { VisibleReceipts } from "../.test-build/src/ui/VisibleReceipts.js";

import { GameDraft } from "../.test-build/src/games/GameDraft.js";

test("portrait containment preserves the whole room on phone and iPad", () => {
  for (const [width, height] of [
    [320, 480],

    [390, 684],

    [768, 864],

    [1024, 608],

    [320, 250],
  ]) {
    const fit = model.containRoom(width, height);

    assert.ok(fit.width <= width && fit.height <= height);

    assert.ok(Math.abs(fit.width / fit.height - 180 / 320) < 1e-10);

    assert.ok(Math.abs(fit.x * 2 + fit.width - width) < 1e-8);

    assert.ok(Math.abs(fit.y * 2 + fit.height - height) < 1e-8);
  }
});

test("floor picking rejects wall corners and keeps depth independent of elevation", () => {
  assert.equal(model.floorPoint(0, 188), null);

  assert.equal(model.floorPoint(179, 189), null);

  assert.equal(model.floorPoint(80, 187), null);

  assert.equal(model.floorPoint(80, 321), null);

  assert.deepEqual(model.floorPoint(84, 238), { x: 84, depth: 50 });

  assert.deepEqual(model.projectPoint(84, 50, 20), [84, 218]);

  assert.deepEqual(model.floorPoint(0, 211), { x: 0, depth: 23 });
});

test("seven independent column inputs fit320px without42 tiny cell targets", () => {
  const width = 308;

  for (let column = 0; column < 7; column++) {
    assert.equal(model.columnAt(column * 44 + 22, width), column);
  }

  assert.equal(model.columnAt(-0.1, width), null);

  assert.equal(model.columnAt(width, width), null);

  assert.equal(model.columnAt(307.99, width), 6);
});

test("concealed and malformed cards always resolve to the same back", () => {
  assert.equal(model.cardAsset(null), "cards.card_back");

  assert.equal(model.cardAsset(undefined), "cards.card_back");

  assert.equal(
    model.cardAsset({ rank: "A", suit: "hearts" }),

    "cards.card_hearts_A",
  );

  assert.equal(
    model.cardAsset({ rank: "2", suit: "clubs" }),

    "cards.card_clubs_02",
  );

  assert.equal(
    model.cardAsset({ rank: "A", suit: "../../secret" }),

    "cards.card_back",
  );

  assert.equal(model.cardLabel(null), "Verdeckte Karte");

  assert.equal(model.cardLabel({ rank: "09", suit: "spades" }), "9 Pik");
});

test("bounded text pages preserve all words and avoid empty leading pages", () => {
  const text = "Pochi erzählt dir eine längere Geschichte. ".repeat(25).trim();

  const pages = model.textPages(text, 160);

  assert.equal(pages.join(" "), text);

  assert.ok(pages.every((page) => page.length > 0 && page.length <= 160));

  assert.deepEqual(model.textPages(""), [""]);
});

test("history pagination retains the last attempts and clamps stale page indexes", () => {
  const attempts = Array.from({ length: 10 }, (_, i) => i + 1);

  assert.deepEqual(model.pageItems(attempts, 4, 2), [9, 10]);

  assert.deepEqual(model.pageItems(attempts, 99, 2), [9, 10]);

  assert.deepEqual(model.pageItems(attempts, -1, 2), [1, 2]);
});

test("backend elapsed time alone cannot acknowledge an unseen inspection", () => {
  const receipts = new VisibleReceipts();

  assert.equal(receipts.sample("inspection1", false, 1000, 9000, 0), false);

  assert.equal(receipts.sample("inspection1", true, 1000, 9000, 5000), false);

  assert.equal(receipts.sample("inspection1", true, 1000, 9000, 5999), false);

  assert.equal(receipts.sample("inspection1", true, 1000, 9000, 6000), true);

  assert.equal(receipts.sample("inspection1", true, 1000, 9000, 7000), false);

  receipts.complete("inspection1", true);

  assert.equal(receipts.sample("inspection1", true, 1000, 9000, 9000), false);
});

test("hidden and replaced presentations discard local display evidence", () => {
  const receipts = new VisibleReceipts();

  receipts.sample("old", true, 1000, 1000, 0);

  receipts.reset();

  assert.equal(receipts.sample("old", true, 1000, 10000, 10000), false);

  receipts.retain(new Set(["new"]));

  assert.equal(receipts.sample("new", true, 600, 1000, 11000), false);

  assert.equal(receipts.sample("new", true, 600, 1000, 11600), true);

  receipts.complete("new", false);

  assert.equal(receipts.sample("new", true, 600, 1000, 11700), false);

  assert.equal(receipts.sample("new", true, 600, 1000, 12100), true);
});

test("reopening the same game with a new episode discards old unsubmitted input", () => {
  const draft = new GameDraft();

  assert.equal(draft.enter("mastermind", "first"), true);

  draft.selected = ["red", "green", null, "white"];

  draft.selectedColor = "purple";

  draft.activeSlot = 3;

  draft.pages.set("history", 2);

  draft.guessCount = 5;

  assert.equal(draft.enter("mastermind", "first"), false);

  assert.deepEqual(draft.selected, ["red", "green", null, "white"]);

  assert.equal(draft.enter("mastermind", "second"), true);

  assert.deepEqual(draft.selected, [null, null, null, null]);

  assert.equal(draft.pages.size, 0);

  assert.equal(draft.activeSlot, 0);

  assert.equal(draft.selectedColor, null);

  assert.equal(draft.guessCount, 0);

  draft.selected[0] = "blue";

  draft.close();

  assert.deepEqual(draft.selected, [null, null, null, null]);

  assert.equal(draft.enter("mastermind", "second"), true);
});

test("live ticks preserve settings and static menu controls", () => {
  const before = {
    revision: 4,

    settings: { auto_walk: true, zodiac_sign: "aries" },

    pet: { lived_seconds: 100, energy: 72.2, sleeping: false },

    room: { x: 84, depth: 50 },
  };

  const tick = structuredClone(before);

  tick.revision++;

  tick.pet.lived_seconds += 0.25;

  tick.pet.energy -= 0.01;

  tick.room.x += 1;

  for (const panel of ["settings", "care", "cat", "more", "play"])
    assert.equal(
      model.panelViewSignature(panel, before),

      model.panelViewSignature(panel, tick),
    );

  tick.settings.auto_walk = false;

  assert.notEqual(
    model.panelViewSignature("settings", before),

    model.panelViewSignature("settings", tick),
  );
});

test("status and wishes refresh at displayed values rather than live subpoints", () => {
  const before = {
    pet: {
      energy: 72.2,

      wishes: [{ instance_id: 1, pinned: false, remaining_seconds: 119.9 }],
    },
  };

  const tick = structuredClone(before);

  tick.pet.energy = 72.19;

  tick.pet.wishes[0].remaining_seconds = 119.65;

  for (const panel of ["status", "wishes"])
    assert.equal(
      model.panelViewSignature(panel, before),

      model.panelViewSignature(panel, tick),
    );

  tick.pet.energy = 71.49;

  tick.pet.wishes[0].pinned = true;

  for (const panel of ["status", "wishes"])
    assert.notEqual(
      model.panelViewSignature(panel, before),

      model.panelViewSignature(panel, tick),
    );
});

test("social machine statuses have German player-facing copy", () => {
  assert.equal(model.socialStatusLabel("idle"), "");

  assert.equal(
    model.socialStatusLabel("ready"),

    "Bereit für eine neue Geschichte.",
  );

  assert.equal(
    model.socialStatusLabel("new_internal_state"),

    "Gerade sind keine neuen Inhalte verfügbar.",
  );

  assert.equal(
    model.socialStatusLabel("Pochi hat etwas vorbereitet."),

    "Pochi hat etwas vorbereitet.",
  );
});

test("physical play requires the actual Attack pose and matching engaged unit", () => {
  const view = {
    room: { activity: "physical_play", moving: false, episode_id: "play1" },

    presentation: {
      physical_play: { id: "play1:1", episode_id: "play1", unit: 1 },
    },
  };

  assert.equal(model.physicalPlayIsShown(view, "attack"), true);

  assert.equal(model.physicalPlayIsShown(view, "idle"), false);

  view.room.moving = true;

  assert.equal(model.physicalPlayIsShown(view, "attack"), false);

  view.room.moving = false;

  view.presentation.physical_play.episode_id = "old";

  assert.equal(model.physicalPlayIsShown(view, "attack"), false);
});

test("physical play visibility follows the owner-projected unit limit", () => {
  const view = {
    room: { activity: "physical_play", moving: false, episode_id: "play1" },

    presentation: {
      physical_play: {
        id: "play1:3",

        episode_id: "play1",

        unit: 3,

        maximum_units: 3,
      },
    },
  };

  assert.equal(model.physicalPlayIsShown(view, "attack"), true);

  view.presentation.physical_play.maximum_units = 2;

  assert.equal(model.physicalPlayIsShown(view, "attack"), false);

  view.presentation.physical_play.unit = 1.5;

  assert.equal(model.physicalPlayIsShown(view, "attack"), false);
});

test("each physical play unit needs five continuous visible seconds plus owner time", () => {
  const receipts = new VisibleReceipts();

  assert.equal(receipts.sample("play1:1", true, 5000, 9000, 1000), false);

  assert.equal(receipts.sample("play1:1", true, 5000, 9000, 5999), false);

  receipts.reset(); // A modal or hidden document interrupts visible evidence.

  assert.equal(receipts.sample("play1:1", true, 5000, 14000, 6000), false);

  assert.equal(receipts.sample("play1:1", true, 5000, 14000, 11000), true);

  receipts.complete("play1:1", true);

  assert.equal(receipts.sample("play1:1", true, 5000, 14000, 12000), false);

  assert.equal(receipts.sample("play1:2", true, 5000, 0, 12000), false);

  assert.equal(receipts.sample("play1:2", true, 5000, 4999, 17000), false);

  assert.equal(receipts.sample("play1:2", true, 5000, 5000, 17250), true);
});

test("a refused or moving grooming episode never paints a brush", () => {
  const view = {
    room: { activity: "groom", phase: "active", accepted: true, moving: false },
  };

  assert.equal(model.groomingIsShown(view, "chilling"), true);

  assert.equal(model.groomingIsShown(view, "idle"), false);

  view.room.accepted = false;

  assert.equal(model.groomingIsShown(view, "chilling"), false);

  view.room.accepted = true;

  view.room.phase = "approach";

  assert.equal(model.groomingIsShown(view, "chilling"), false);

  view.room.phase = "active";

  view.room.moving = true;

  assert.equal(model.groomingIsShown(view, "chilling"), false);
});

test("book identity and blocked-route copy never use food or machine labels", () => {
  assert.equal(model.itemDisplayName("horoscope_book"), "Horoskopbuch");

  assert.equal(model.itemMarkerText("horoscope_book"), "Buch");

  assert.equal(model.itemMarkerText("water"), "Wasser");

  assert.equal(model.itemMarkerText("unknown"), "Gegenstand");

  assert.equal(model.itemDisplayName("unknown"), "Gegenstand");

  const blocked = model.roomActivityLabel({
    phase: "blocked",

    blocked_reason: "route_blocked",

    moving: false,
  });

  assert.match(blocked, /Weg.*blockiert/);

  assert.doesNotMatch(blocked, /route_blocked|beschÃ¤ftigt/);

  assert.equal(model.roomActivityLabel({ moving: true }), "Unterwegs …");
});

test("food refill requests the projected capacity and a full bowl is unavailable", () => {
  assert.equal(model.foodRefillCapacity({ capacity: 6, food: ["a", "b"] }), 6);

  assert.equal(
    model.foodRefillCapacity({ capacity: 3, food: ["a", "b", "c"] }),

    0,
  );

  assert.equal(
    model.foodRefillCapacity({ capacity: 3, food: ["a", "b", "c", "d"] }),

    0,
  );

  assert.equal(model.foodRefillCapacity({ food: [] }), 4);
});

test("sleeping pauses all game inputs without discarding the same episode draft", () => {
  assert.equal(model.gameActionsDisabled({ busy: false }, true), true);

  assert.equal(model.gameActionsDisabled({ busy: false }, false), false);

  assert.equal(model.gameActionsDisabled({ preparing: true }, false), true);

  const draft = new GameDraft();

  draft.enter("mastermind", "saved-game");

  draft.selected = ["red", "green", null, null];

  draft.pages.set("history", 3);

  for (const sleeping of [true, false]) {
    assert.equal(draft.enter("mastermind", "saved-game"), false);

    assert.equal(model.gameActionsDisabled({}, sleeping), sleeping);

    assert.deepEqual(draft.selected, ["red", "green", null, null]);

    assert.equal(draft.pages.get("history"), 3);
  }
});

test("restored semantic feedback seeds quietly and only new IDs notify", () => {
  const notices = new model.ResultNotices();

  assert.equal(notices.shouldNotify("saved-event"), false);

  assert.equal(notices.shouldNotify("saved-event"), false);

  assert.equal(notices.shouldNotify("new-event"), true);

  assert.equal(notices.shouldNotify("new-event"), false);

  assert.equal(notices.shouldNotify("saved-event"), false);

  const fresh = new model.ResultNotices();

  assert.equal(fresh.shouldNotify(""), false);

  assert.equal(fresh.shouldNotify("first-real-event"), true);
});

test("uncertain operations offer durable reload rather than mutation retry", () => {
  assert.equal(model.durabilityRecovery("uncertain"), "saved");

  assert.equal(model.durabilityRecovery("python_save_pending"), "retry");

  assert.equal(model.durabilityRecovery("browser_flush_pending"), "retry");

  assert.equal(model.durabilityRecovery("loading"), null);

  assert.equal(model.durabilityRecovery("ready"), null);
});

test("paused game controls survive ordinary need decay but refresh at admission boundaries", () => {
  const game = {
    id: "mastermind",

    episode_id: "original",

    care_pause: true,

    busy: false,
  };

  const reason = {
    need: "hygiene",

    value: 50,

    release_at: 70,

    text: "Pochi möchte zuerst gepflegt werden.",
  };

  const before = { ready: false, reasons: [reason] };

  const decayed = { ready: false, reasons: [{ ...reason, value: 49.9997 }] };

  const signature = model.gameViewSignature(game, false, before);

  assert.equal(model.gameViewSignature(game, false, decayed), signature);

  assert.notEqual(
    model.gameViewSignature(game, false, { ready: true, reasons: [] }),

    signature,
  );

  assert.notEqual(
    model.gameViewSignature(game, false, {
      ready: false,

      reasons: [
        {
          ...reason,

          need: "energy",

          text: "Pochi braucht zuerst ein Nickerchen.",
        },
      ],
    }),

    signature,
  );

  assert.notEqual(
    model.gameViewSignature({ ...game, care_pause: false }, false, before),

    signature,
  );

  assert.notEqual(model.gameViewSignature(game, true, before), signature);
});

test("German game controls retain UTF-8 player-facing labels without mojibake", () => {
  assert.deepEqual(Object.values(GAME_CONTROLS), [
    "Prüfen",
    "Zurück",
    "Zuhören",
    "Nächste Runde",
  ]);

  assert.doesNotMatch(
    Object.values(GAME_CONTROLS).join(" "),
    /\uFFFD|\u00c3[\u0080-\u00bf]|\u00e2\u20ac/u,
  );
});

test("toy chase and paw receipts use actual projected play phases rather than stationary station identity", () => {
  const cue = {
    id: "unit1",
    episode_id: "toy-episode",
    kind: "toy",
    unit: 1,
    maximum_units: 2,
  };
  const view = {
    room: { moving: true, episode_id: "route-leg" },
    presentation: {
      physical_play: cue,
      toy: { instance_id: "mouse1", phase: "chase" },
    },
  };
  assert.equal(model.physicalPlayIsShown(view, "running"), true);
  assert.equal(model.physicalPlayIsShown(view, "attack"), false);
  view.presentation.toy.phase = "paw";
  view.room.moving = false;
  assert.equal(model.physicalPlayIsShown(view, "attack"), true);
  view.presentation.toy.phase = "return";
  assert.equal(model.physicalPlayIsShown(view, "attack"), false);
});

test("presentation receipt rejects transport and domain failures", () => {
  for (const reply of [
    undefined,
    {},
    { ok: false },
    { ok: true, result: false },
    { ok: true, result: { accepted: false } },
  ])
    assert.equal(model.commandSucceeded(reply), false);
  assert.equal(model.commandSucceeded({ ok: true, result: true }), true);
  assert.equal(
    model.commandSucceeded({ ok: true, result: { accepted: true } }),
    true,
  );
});
