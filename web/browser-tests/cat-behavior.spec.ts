import { test, expect, type Page } from "@playwright/test";
import type {
  CatView,
  JsonObject,
  CommandReply,
  JsonValue,
} from "../src/bridge/contracts.ts";

// Preserve continuous portrait pixels for independent jump and box-arc review.
test.use({ video: { mode: "on", size: { width: 540, height: 720 } } });

interface WireRequest {
  name: string;
  args: JsonObject;
  requestId: string;
  observedAt?: number;
}
interface GameProbe {
  sent: WireRequest[];
  latest: CatView | null;
  pointer: number | null;
  completed: {
    name: string;
    args: JsonObject;
    result?: JsonValue;
    saved: boolean;
    ok: boolean;
  }[];
  inspections: {
    id: string;
    instance_id: string;
    seenAt: number;
    duration: number;
  }[];
}
declare global {
  interface Window {
    __catBehaviorProbe: GameProbe;
  }
}

/** Passive observation of the named Python worker; no fake replies or state. */
async function observeGame(page: Page): Promise<void> {
  await page.addInitScript(() => {
    const NativeWorker = window.Worker;
    const probe: GameProbe = {
      sent: [],
      latest: null,
      pointer: null,
      completed: [],
      inspections: [],
    };
    window.__catBehaviorProbe = probe;
    document.addEventListener(
      "pointerdown",
      (event) => {
        probe.pointer = event.pointerId;
      },
      true,
    );
    class GameWorker extends NativeWorker {
      private game: boolean;
      constructor(url: string | URL, options?: WorkerOptions) {
        super(url, options);
        this.game = options?.name === "MagicalHandyCats";
        if (this.game)
          this.addEventListener(
            "message",
            (event: MessageEvent<CommandReply>) => {
              if (event.data?.protocol !== "cat-room/v1") return;
              if (event.data.snapshot) {
                probe.latest = event.data.snapshot;
                const inspection = probe.latest.presentation.inspection;
                if (
                  inspection &&
                  typeof inspection.id === "string" &&
                  typeof inspection.instance_id === "string" &&
                  !probe.inspections.some((item) => item.id === inspection.id)
                )
                  probe.inspections.push({
                    id: inspection.id,
                    instance_id: inspection.instance_id,
                    seenAt: performance.now(),
                    duration: Number(inspection.duration),
                  });
              }
              const request = probe.sent.find(
                (item) => item.requestId === event.data.requestId,
              );
              if (request)
                probe.completed.push({
                  name: request.name,
                  args: request.args,
                  result: event.data.result,
                  saved: event.data.saved === true,
                  ok: event.data.ok,
                });
            },
          );
      }
      override postMessage(
        message: unknown,
        options?: Transferable[] | StructuredSerializeOptions,
      ): void {
        const request = message as WireRequest & { protocol?: string };
        if (this.game && request?.protocol === "cat-room/v1")
          probe.sent.push({ ...request, observedAt: performance.now() });
        if (Array.isArray(options)) super.postMessage(message, options);
        else super.postMessage(message, options);
      }
    }
    window.Worker = GameWorker;
  });
}

async function isolatedRoom(
  page: Page,
  fixture = "contact-idle",
): Promise<void> {
  await observeGame(page);
  await page.goto("../fixtures/blank.html");
  await page.evaluate(async (fixture) => {
    const response = await fetch(`${fixture}.sqlite3`);
    if (!response.ok) throw new Error("Missing isolated contact save");
    const contents = new Uint8Array(await response.arrayBuffer());
    const database = await new Promise<IDBDatabase>((resolve, reject) => {
      const request = indexedDB.open("/mhc-save", 21);
      request.onupgradeneeded = () =>
        request.result
          .createObjectStore("FILE_DATA")
          .createIndex("timestamp", "timestamp", { unique: false });
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
    try {
      await new Promise<void>((resolve, reject) => {
        const transaction = database.transaction("FILE_DATA", "readwrite");
        transaction
          .objectStore("FILE_DATA")
          .put(
            { timestamp: new Date(), mode: 0o100666, contents },
            "/mhc-save/state.sqlite3",
          );
        transaction.oncomplete = () => resolve();
        transaction.onerror = () => reject(transaction.error);
      });
    } finally {
      database.close();
    }
  }, fixture);
  await page.goto("./");
  await expect(page.locator(".pet-state")).toHaveText(
    /Pochi ist wach|Pochi ist unterwegs/,
  );
  await expect(page.locator('canvas[aria-label="Katzenzimmer"]')).toBeVisible();
}

async function roomPixel(
  page: Page,
  x: number,
  y: number,
): Promise<{ x: number; y: number }> {
  const bounds = await page
    .locator('canvas[aria-label="Katzenzimmer"]')
    .boundingBox();
  if (!bounds) throw new Error("Missing room bounds");
  const scale = Math.min(bounds.width / 180, bounds.height / 320);
  return {
    x: bounds.x + (bounds.width - 180 * scale) / 2 + x * scale,
    y: bounds.y + (bounds.height - 320 * scale) / 2 + y * scale,
  };
}

test("persistent expression leaves no standalone bubble and visible speech uses CatUI frame", async ({
  page,
}, info) => {
  await isolatedRoom(page);
  await expect(page.locator(".speech-bubble")).toBeHidden();
  await page.getByRole("button", { name: "Plaudern", exact: true }).click();
  const bubble = page.locator(".speech-bubble");
  await expect(bubble).toBeVisible();
  await expect(bubble.locator(".bubble-text")).toHaveText(/\S/);
  const style = await bubble.evaluate((node) => ({
    border: getComputedStyle(node).borderImageSource,
    tail: getComputedStyle(node, "::after").display,
  }));
  expect(style.border).not.toBe("none");
  expect(style.tail).not.toBe("none");
  await page.screenshot({
    path: info.outputPath("actor-bound-catui-text.png"),
  });
});

test("the real singleton mouse drags through one ordered gesture and final target precedes drop", async ({
  page,
}, info) => {
  await isolatedRoom(page);
  const mouse = await page.evaluate(() =>
    window.__catBehaviorProbe.latest?.objects.find(
      (item) => item.definition_id === "toy_mouse",
    ),
  );
  expect(mouse).toBeTruthy();
  const catOrigin = await page.evaluate(() => {
    const room = window.__catBehaviorProbe.latest!.room;
    return { x: room.x, depth: room.depth };
  });
  const position = mouse?.position as JsonObject;
  const origin = await roomPixel(
    page,
    Number(position.x),
    188 + Number(position.depth ?? mouse?.depth) - 6.8,
  );
  await page.mouse.move(origin.x, origin.y);
  await page.mouse.down();
  const first = await roomPixel(page, 65, 295);
  const last = await roomPixel(page, 90, 300);
  await page.mouse.move(first.x, first.y, { steps: 6 });
  await expect
    .poll(() =>
      page.evaluate(() =>
        window.__catBehaviorProbe.sent.some(
          (request) => request.name === "object_drag_start",
        ),
      ),
    )
    .toBe(true);
  await expect
    .poll(() =>
      page.evaluate((origin) => {
        const view = window.__catBehaviorProbe.latest;
        return Boolean(
          view?.room.moving &&
          view.presentation.toy?.phase === "chase" &&
          Math.hypot(view.room.x - origin.x, view.room.depth - origin.depth) >
            1,
        );
      }, catOrigin),
    )
    .toBe(true);
  await page.mouse.move(last.x, last.y, { steps: 8 });
  await expect(page.locator("canvas")).toHaveAttribute(
    "data-cat-clip",
    "running",
  );
  await page.screenshot({ path: info.outputPath("real-mouse-chase-drag.png") });
  await page.mouse.up();
  await expect
    .poll(() =>
      page.evaluate(() =>
        window.__catBehaviorProbe.sent.some(
          (request) => request.name === "object_drag_drop",
        ),
      ),
    )
    .toBe(true);
  const gesture = await page.evaluate(() =>
    window.__catBehaviorProbe.sent.filter((request) =>
      request.name.startsWith("object_drag_"),
    ),
  );
  expect(gesture[0]?.name).toBe("object_drag_start");
  expect(gesture.at(-1)?.name).toBe("object_drag_drop");
  const before = gesture.at(-2)!;
  const drop = gesture.at(-1)!;
  expect(before.name).toBe("object_drag_move");
  expect(before.args.x).toBe(drop.args.x);
  expect(before.args.depth).toBe(drop.args.depth);
  expect(new Set(gesture.map((request) => request.args.gesture_id)).size).toBe(
    1,
  );
  const identities = await page.evaluate(() =>
    window.__catBehaviorProbe.latest?.objects
      .filter((item) => item.definition_id === "toy_mouse")
      .map((item) => item.instance_id),
  );
  expect(identities).toEqual([mouse?.instance_id]);
  await info.attach("ordered-real-mouse-gesture", {
    body: JSON.stringify(gesture),
    contentType: "application/json",
  });
});

test("native pointer-capture loss cancels the real mouse gesture without a drop", async ({
  page,
}, info) => {
  await isolatedRoom(page);
  const mouse = await page.evaluate(() =>
    window.__catBehaviorProbe.latest!.objects.find(
      (item) => item.definition_id === "toy_mouse",
    )!,
  );
  const position = mouse.position as JsonObject;
  const origin = await roomPixel(
    page,
    Number(position.x),
    188 + Number(position.depth) - 6.8,
  );
  const target = await roomPixel(page, 65, 295);
  await page.mouse.move(origin.x, origin.y);
  await page.mouse.down();
  await page.mouse.move(target.x, target.y, { steps: 6 });
  await expect
    .poll(() =>
      page.evaluate(() =>
        window.__catBehaviorProbe.sent.some(
          (request) => request.name === "object_drag_start",
        ),
      ),
    )
    .toBe(true);
  await page.evaluate(() => {
    const id = window.__catBehaviorProbe.pointer;
    if (id === null || !document.documentElement.hasPointerCapture(id))
      throw new Error("Actual gesture has no native pointer capture");
    document.documentElement.releasePointerCapture(id);
  });
  await page.mouse.up();
  await expect
    .poll(() =>
      page.evaluate(() =>
        window.__catBehaviorProbe.sent.some(
          (request) => request.name === "object_drag_cancel",
        ),
      ),
    )
    .toBe(true);
  expect(
    await page.evaluate(() =>
      window.__catBehaviorProbe.sent.some(
        (request) => request.name === "object_drag_drop",
      ),
    ),
  ).toBe(false);
  await expect
    .poll(() =>
      page.evaluate(() => {
        const reply = window.__catBehaviorProbe.completed.find(
          (item) => item.name === "object_drag_cancel",
        );
        if (reply && !reply.ok)
          throw new Error(
            `Native cancellation rejected: ${JSON.stringify(reply)}`,
          );
        return reply ? { ok: reply.ok, saved: reply.saved } : null;
      }),
    )
    .toEqual({ ok: true, saved: true });
  const cancelled = await page.evaluate(() =>
    window.__catBehaviorProbe.sent.filter(
      (item) => item.name === "object_drag_cancel",
    ),
  );
  expect(cancelled).toHaveLength(1);
  expect(Object.keys(cancelled[0]!.args)).toEqual(["gesture_id"]);
  await info.attach("saved-native-pointer-cancellation", {
    body: JSON.stringify(
      await page.evaluate(() =>
        window.__catBehaviorProbe.completed.filter(
          (item) => item.name === "object_drag_cancel",
        ),
      ),
    ),
    contentType: "application/json",
  });
  await expect
    .poll(() =>
      page.evaluate(
        () =>
          window.__catBehaviorProbe.latest!.objects.find(
            (item) => item.definition_id === "toy_mouse",
          )?.state,
      ),
    )
    .toBe("resting");
  const ids = await page.evaluate(() =>
    window.__catBehaviorProbe
      .latest!.objects.filter((item) => item.definition_id === "toy_mouse")
      .map((item) => item.instance_id),
  );
  expect(ids).toEqual([mouse.instance_id]);
});

test("a complete admitted tree jump paints each landing cell before support completion", async ({
  page,
}, info) => {
  await isolatedRoom(page);
  await page.getByRole("button", { name: "Spielen", exact: true }).click();
  await page
    .getByRole("button", { name: "Katzenbaum & Ebenen", exact: true })
    .click();
  let top = page.getByRole("button", {
    name: "Oberer Chillplatz",
    exact: true,
  });
  if (!(await top.count())) {
    await page.getByRole("button", { name: "Weiter", exact: true }).click();
    top = page.getByRole("button", { name: "Oberer Chillplatz", exact: true });
  }
  await page.evaluate(() => {
    const evidence: { time: number; phase: string; frame: string }[] = [];
    const state = window as unknown as {
      __jumpEvidence: typeof evidence;
      __captureJump: boolean;
    };
    state.__jumpEvidence = evidence;
    state.__captureJump = true;
    const frame = (): void => {
      const canvas = document.querySelector<HTMLCanvasElement>(
        'canvas[aria-label="Katzenzimmer"]',
      );
      if (canvas)
        evidence.push({
          time: performance.now(),
          phase: canvas.dataset.motionPhase ?? "",
          frame: canvas.dataset.catFrame ?? "",
        });
      if (state.__captureJump) requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
  });
  await top.click();
  const canvas = page.locator('canvas[aria-label="Katzenzimmer"]');
  await expect(canvas).toHaveAttribute("data-support-id", "tree_top");
  await expect(canvas).toHaveAttribute("data-moving", "false");
  const evidence = await page.evaluate(() => {
    const state = window as unknown as {
      __jumpEvidence: { time: number; phase: string; frame: string }[];
      __captureJump: boolean;
    };
    state.__captureJump = false;
    return state.__jumpEvidence;
  });
  expect(evidence.some((entry) => entry.phase === "flight")).toBe(true);
  for (const cell of ["6", "7", "8", "9"])
    expect(
      evidence.some(
        (entry) => entry.phase === "landing" && entry.frame === cell,
      ),
      `landing source cell ${cell}`,
    ).toBe(true);
  await page.screenshot({
    path: info.outputPath("complete-timeline-tree-contact.png"),
  });
  await info.attach("complete-admitted-jump-timeline", {
    body: JSON.stringify(evidence),
    contentType: "application/json",
  });
});

test("one real box runs entry, all three play modes and exit without cloning actor or box", async ({
  page,
}, info) => {
  await isolatedRoom(page, "activity-box");
  const canvas = page.locator('canvas[aria-label="Katzenzimmer"]');
  await page.evaluate(() => {
    const state = window as unknown as {
      boxRimEvidence: { recipe: string; phase: string; front: boolean }[];
      captureBoxRim: boolean;
    };
    state.boxRimEvidence = [];
    state.captureBoxRim = true;
    const sample = (): void => {
      const canvas = document.querySelector<HTMLCanvasElement>(
        'canvas[aria-label="Katzenzimmer"]',
      );
      if (canvas?.dataset.boxMotionRecipe) {
        const current = {
          recipe: canvas.dataset.boxMotionRecipe,
          phase: canvas.dataset.motionPhase ?? "",
          front: canvas.dataset.boxFrontVisible === "true",
        };
        if (
          JSON.stringify(state.boxRimEvidence.at(-1)) !==
          JSON.stringify(current)
        )
          state.boxRimEvidence.push(current);
      }
      if (state.captureBoxRim) requestAnimationFrame(sample);
    };
    requestAnimationFrame(sample);
  });

  await page.waitForFunction(() => {
    const canvas = document.querySelector<HTMLCanvasElement>("canvas");
    return (
      canvas?.dataset.boxMotionRecipe === "box_enter" &&
      canvas.dataset.boxFrontVisible === "true" &&
      canvas.dataset.motionPhase === "flight"
    );
  });
  await page.screenshot({
    path: info.outputPath("real-box-enter-jump-front-rim.png"),
  });
  const snapshots: { profile: string; occupied: boolean; box: string }[] = [];
  for (const profile of ["box_reveal", "box_1", "box_2", "box_3", "box_hide"]) {
    await page.waitForFunction(
      (wanted) =>
        window.__catBehaviorProbe.latest?.presentation.profile === wanted,
      profile,
    );
    const snapshot = await page.evaluate(
      () => window.__catBehaviorProbe.latest!,
    );
    const boxes = snapshot.objects.filter(
      (item) => item.definition_id === "cat_box",
    );
    expect(boxes).toHaveLength(1);
    expect(snapshot.presentation.box?.instance_id).toBe(boxes[0]?.instance_id);
    expect(snapshot.presentation.box?.occupied).toBe(true);
    snapshots.push({
      profile,
      occupied: true,
      box: String(boxes[0]?.instance_id),
    });
    await page.screenshot({ path: info.outputPath(`real-${profile}.png`) });
  }
  await page.waitForFunction(() => {
    const canvas = document.querySelector<HTMLCanvasElement>("canvas");
    return (
      canvas?.dataset.boxMotionRecipe === "box_exit" &&
      canvas.dataset.boxFrontVisible === "true" &&
      canvas.dataset.motionPhase === "flight"
    );
  });
  await page.screenshot({
    path: info.outputPath("real-box-exit-jump-front-rim.png"),
  });
  await expect
    .poll(() =>
      page.evaluate(
        () => window.__catBehaviorProbe.latest?.presentation.box?.occupied,
      ),
    )
    .toBe(false);
  await expect(canvas).toHaveAttribute("data-moving", "false");
  await expect(canvas).toHaveAttribute("data-box-front-visible", "false");
  const rimEvidence = await page.evaluate(() => {
    const state = window as unknown as {
      boxRimEvidence: { recipe: string; phase: string; front: boolean }[];
      captureBoxRim: boolean;
    };
    state.captureBoxRim = false;
    return state.boxRimEvidence;
  });
  for (const [recipe, phase, front] of [
    ["box_enter", "prepare", false],
    ["box_enter", "flight", false],
    ["box_enter", "flight", true],
    ["box_enter", "landing", true],
    ["box_exit", "prepare", true],
    ["box_exit", "flight", true],
    ["box_exit", "flight", false],
    ["box_exit", "landing", false],
  ] as const)
    expect(
      rimEvidence.some(
        (entry) =>
          entry.recipe === recipe &&
          entry.phase === phase &&
          entry.front === front,
      ),
      `${recipe} ${phase} front=${front}`,
    ).toBe(true);
  await info.attach("same-instance-box-rim-ownership", {
    body: JSON.stringify(rimEvidence),
    contentType: "application/json",
  });
  expect(new Set(snapshots.map((snapshot) => snapshot.box)).size).toBe(1);
  await page.screenshot({ path: info.outputPath("real-box-safe-exit.png") });
  await info.attach("same-instance-box-episode", {
    body: JSON.stringify(snapshots),
    contentType: "application/json",
  });
});

test("pending return carries the same mouse visibly under the chin and places it at home", async ({
  page,
}, info) => {
  await isolatedRoom(page, "activity-carry");
  await expect
    .poll(() =>
      page.evaluate(() => {
        const view = window.__catBehaviorProbe.latest;
        return (
          view?.presentation.toy?.phase === "return" &&
          view.objects.some(
            (item) =>
              item.definition_id === "toy_mouse" && item.state === "pet_held",
          ) &&
          view.room.moving
        );
      }),
    )
    .toBe(true);
  const identity = await page.evaluate(
    () => window.__catBehaviorProbe.latest?.presentation.toy?.instance_id,
  );
  await page.screenshot({
    path: info.outputPath("measured-real-mouse-carry.png"),
  });
  await expect
    .poll(() =>
      page.evaluate(() => {
        const view = window.__catBehaviorProbe.latest;
        const mouse = view?.objects.find(
          (item) => item.definition_id === "toy_mouse",
        );
        return (
          view?.presentation.toy?.phase === "idle" && mouse?.state === "resting"
        );
      }),
    )
    .toBe(true);
  const mouse = await page.evaluate(() =>
    window.__catBehaviorProbe.latest?.objects.find(
      (item) => item.definition_id === "toy_mouse",
    ),
  );
  expect(mouse?.instance_id).toBe(identity);
  expect(Number((mouse?.position as JsonObject).x)).toBeCloseTo(23.4, 6);
  expect(Number((mouse?.position as JsonObject).depth)).toBeCloseTo(125.2, 6);
  await page.screenshot({
    path: info.outputPath("same-mouse-home-after-carry.png"),
  });
});

test("accepted petting shows a bounded heart and following text in the same CatUI frame", async ({
  page,
}, info) => {
  await isolatedRoom(page, "contact-petting");
  await page.getByRole("button", { name: "Pflegen", exact: true }).click();
  await page.getByRole("button", { name: "Streicheln", exact: true }).click();
  const bubble = page.locator(".speech-bubble");
  await expect(bubble).toBeVisible();
  await expect(bubble).toHaveClass(/emote-only/);
  const heart = await page.evaluate(
    () => window.__catBehaviorProbe.latest?.presentation.cue,
  );
  expect(heart?.kind).toBe("emote");
  expect(heart?.emote).toBe("heart");
  const frame = await bubble.evaluate((node) => ({
    border: getComputedStyle(node).borderImageSource,
    width: getComputedStyle(node).borderTopWidth,
    tail: getComputedStyle(node, "::after").display,
  }));
  expect(frame.border).not.toBe("none");
  expect(frame.width).not.toBe("0px");
  expect(frame.tail).not.toBe("none");
  await page.screenshot({
    path: info.outputPath("bounded-heart-catui-frame.png"),
  });
  await expect(bubble).not.toHaveClass(/emote-only/);
  await expect(bubble.locator(".bubble-text")).toHaveText(/\S/);
  const textFrame = await bubble.evaluate(
    (node) => getComputedStyle(node).borderImageSource,
  );
  expect(textFrame).toBe(frame.border);
  await expect
    .poll(() =>
      page.evaluate(() =>
        window.__catBehaviorProbe.sent.some(
          (request) =>
            request.name === "speech_ack" &&
            typeof request.args.generation === "string" &&
            typeof request.args.actor_id === "string",
        ),
      ),
    )
    .toBe(true);
  const staleHeartAck = await page.evaluate(
    (id) =>
      window.__catBehaviorProbe.sent.some(
        (request) =>
          request.name === "speech_ack" && request.args.cue_id === id,
      ),
    heart?.id,
  );
  expect(staleHeartAck).toBe(false);
  await page.screenshot({
    path: info.outputPath("same-catui-frame-after-heart.png"),
  });
});

test("menu mouse play visibly inspects, completes both saved non-consuming units and returns the same mouse", async ({
  page,
}, info) => {
  await isolatedRoom(page);
  const before = await page.evaluate(() => {
    const view = window.__catBehaviorProbe.latest!;
    return {
      mouse: view.objects.find((item) => item.definition_id === "toy_mouse")
        ?.instance_id,
      satiety: view.pet.satiety,
      hydration: view.pet.hydration,
      food: JSON.stringify(view.bowls.food),
      water: JSON.stringify(view.bowls.water),
    };
  });
  expect(before.mouse).toBeTruthy();
  await page.getByRole("button", { name: "Spielen", exact: true }).click();
  await page.getByRole("button", { name: "Spielmaus", exact: true }).click();
  await page
    .getByRole("button", { name: "Mit der Maus spielen", exact: true })
    .click();
  const canvas = page.locator('canvas[aria-label="Katzenzimmer"]');
  await expect(canvas).toHaveAttribute("data-cat-clip", "chilling");
  await expect(canvas).toHaveAttribute("data-held-mouse-mode", "floor");
  await expect(canvas).toHaveAttribute(
    "data-held-mouse-instance",
    String(before.mouse),
  );
  await page.screenshot({
    path: info.outputPath("real-solo-mouse-visible-investigation.png"),
  });
  await expect
    .poll(() =>
      page.evaluate(() =>
        window.__catBehaviorProbe.completed.some(
          (reply) =>
            reply.name === "item_inspected" &&
            reply.ok &&
            reply.saved &&
            reply.result === true,
        ),
      ),
    )
    .toBe(true);
  const inspection = await page.evaluate(() => {
    const probe = window.__catBehaviorProbe;
    const receipt = probe.sent.find(
      (request) => request.name === "item_inspected",
    );
    const seen = probe.inspections.find(
      (item) => item.id === receipt?.args.inspection_id,
    );
    if (!receipt || !seen || receipt.observedAt === undefined)
      throw new Error("Missing actual inspection visibility evidence");
    return {
      instance: seen.instance_id,
      shownMs: receipt.observedAt - seen.seenAt,
      requiredMs: seen.duration * 1000,
    };
  });
  expect(inspection.instance).toBe(before.mouse);
  expect(inspection.shownMs).toBeGreaterThanOrEqual(inspection.requiredMs);
  await expect(canvas).toHaveAttribute("data-cat-clip", "attack");
  await expect(canvas).toHaveAttribute("data-held-mouse-mode", "paw");
  await expect(canvas).toHaveAttribute(
    "data-held-mouse-instance",
    String(before.mouse),
  );
  await page.screenshot({
    path: info.outputPath("real-solo-mouse-under-intact-paws.png"),
  });
  await expect
    .poll(() =>
      page.evaluate(() =>
        window.__catBehaviorProbe.completed
          .filter(
            (reply) =>
              reply.name === "play_unit_complete" &&
              reply.ok &&
              reply.saved &&
              typeof reply.result === "object" &&
              reply.result !== null &&
              !Array.isArray(reply.result) &&
              reply.result.outcome === "played",
          )
          .map((reply) => reply.args.unit),
      ),
    )
    .toEqual([1, 2]);
  await expect
    .poll(() =>
      page.evaluate(() => {
        const view = window.__catBehaviorProbe.latest;
        const mouse = view?.objects.find(
          (item) => item.definition_id === "toy_mouse",
        );
        return (
          view?.presentation.toy?.phase === "idle" &&
          mouse?.state === "resting" &&
          Number((mouse.position as JsonObject)?.x) === 23.4 &&
          Number((mouse.position as JsonObject)?.depth) === 125.2
        );
      }),
    )
    .toBe(true);
  const after = await page.evaluate(() => window.__catBehaviorProbe.latest!);
  const mice = after.objects.filter(
    (item) => item.definition_id === "toy_mouse",
  );
  expect(mice).toHaveLength(1);
  expect(mice[0]?.instance_id).toBe(before.mouse);
  expect(after.pet.satiety).toBeLessThanOrEqual(before.satiety);
  expect(after.pet.hydration).toBeLessThanOrEqual(before.hydration);
  expect(JSON.stringify(after.bowls.food)).toBe(before.food);
  expect(JSON.stringify(after.bowls.water)).toBe(before.water);
  await page.screenshot({
    path: info.outputPath("same-solo-mouse-home-after-both-units.png"),
  });
  await info.attach("real-solo-mouse-qualified-results", {
    body: JSON.stringify(
      await page.evaluate(() => ({
        inspections: window.__catBehaviorProbe.inspections,
        results: window.__catBehaviorProbe.completed.filter((reply) =>
          ["item_inspected", "play_unit_complete"].includes(reply.name),
        ),
      })),
    ),
    contentType: "application/json",
  });
});
