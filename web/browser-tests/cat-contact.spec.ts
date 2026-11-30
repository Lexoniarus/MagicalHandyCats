import { test, expect, type Page } from "@playwright/test";
import type {
  CatView,
  CommandReply,
  JsonObject,
} from "../src/bridge/contracts";

interface ObservedRequest {
  name: string;
  requestId: string;
  args: JsonObject;
}

interface NativeWorkerProbe {
  sent: ObservedRequest[];
  latest: CatView | null;
  holding: boolean;
  heldReply: { name: string; ok: boolean; saved: boolean } | null;
  holdNext(name: string): void;
  release(): void;
}

declare global {
  interface Window {
    __catNativeWorkerProbe: NativeWorkerProbe;
  }
}

/** Observe the actual wire and optionally delay one real, already saved reply. */
async function observeWorker(page: Page, initialHold = ""): Promise<void> {
  await page.addInitScript(
    ({ initialHold }) => {
      const OriginalWorker = window.Worker;
      const names = new Map<string, string>();
      let holdName = initialHold;
      let held: { worker: Worker; reply: CommandReply } | null = null;
      const probe: NativeWorkerProbe = {
        sent: [],
        latest: null,
        holding: false,
        heldReply: null,
        holdNext(name) {
          if (held || holdName)
            throw new Error("A worker reply is already armed");
          holdName = name;
        },
        release() {
          if (!held) throw new Error("No real worker reply is being held");
          const current = held;
          held = null;
          probe.holding = false;
          current.worker.dispatchEvent(
            new MessageEvent("message", { data: current.reply }),
          );
        },
      };
      window.__catNativeWorkerProbe = probe;
      class ObservedWorker extends OriginalWorker {
        constructor(url: string | URL, options?: WorkerOptions) {
          super(url, options);
          // This precedes the application's onmessage listener. All gameplay,
          // saving and response generation still run in the original worker.
          this.addEventListener(
            "message",
            (event: MessageEvent<CommandReply>) => {
              const reply = event.data;
              if (reply?.protocol !== "cat-room/v1") return;
              const name = names.get(reply.requestId) ?? "";
              if (holdName && name === holdName) {
                holdName = "";
                held = { worker: this, reply };
                probe.holding = true;
                probe.heldReply = {
                  name,
                  ok: reply.ok,
                  saved: reply.saved === true,
                };
                event.stopImmediatePropagation();
                return;
              }
              if (reply.snapshot) probe.latest = reply.snapshot;
            },
          );
        }

        override postMessage(
          message: unknown,
          options?: Transferable[] | StructuredSerializeOptions,
        ): void {
          const request = message as ObservedRequest & { protocol?: string };
          if (request?.protocol === "cat-room/v1") {
            names.set(request.requestId, request.name);
            probe.sent.push({
              name: request.name,
              requestId: request.requestId,
              args: request.args,
            });
          }
          if (Array.isArray(options)) super.postMessage(message, options);
          else super.postMessage(message, options);
        }
      }
      window.Worker = ObservedWorker;
    },
    { initialHold },
  );
}

async function seededSave(page: Page, name: string): Promise<void> {
  await page.goto("../fixtures/blank.html");
  await page.evaluate(async (fixture) => {
    const response = await fetch(`${fixture}.sqlite3`);
    if (!response.ok) throw new Error(`Missing isolated CI save: ${fixture}`);
    const contents = new Uint8Array(await response.arrayBuffer());
    const database = await new Promise<IDBDatabase>((resolve, reject) => {
      const request = indexedDB.open("/mhc-save", 21);
      request.onupgradeneeded = () => {
        const store = request.result.createObjectStore("FILE_DATA");
        store.createIndex("timestamp", "timestamp", { unique: false });
      };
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
  }, name);
  await page.goto("./");
  await expect(page.locator('canvas[aria-label="Katzenzimmer"]')).toBeVisible();
  await expect(page.locator(".pet-state")).toHaveText("Pochi ist wach");
}

async function commandCount(page: Page, name: string): Promise<number> {
  return page.evaluate(
    (name) =>
      window.__catNativeWorkerProbe.sent.filter(
        (request) => request.name === name,
      ).length,
    name,
  );
}

async function speechState(page: Page): Promise<{ id: number; text: string }> {
  return page.evaluate(() => {
    const speech = window.__catNativeWorkerProbe.latest?.speech;
    if (!speech)
      throw new Error("The real worker has not published speech state");
    return { id: speech.id, text: speech.text };
  });
}

async function tapActualCat(page: Page): Promise<void> {
  const canvas = page.locator('canvas[aria-label="Katzenzimmer"]');
  await expect(canvas).toHaveAttribute("data-moving", "false");
  const room = await page.evaluate(() => {
    const view = window.__catNativeWorkerProbe.latest;
    if (!view || view.presentation.clip !== "idle" || view.room.moving)
      throw new Error(
        "The isolated contact fixture must show a supported idle cat",
      );
    return {
      x: view.room.x,
      depth: view.room.depth,
      elevation: view.room.elevation,
    };
  });
  const bounds = await canvas.boundingBox();
  if (!bounds) throw new Error("The actual room canvas has no pointer bounds");
  const scale = Math.min(bounds.width / 180, bounds.height / 320);
  const left = bounds.x + (bounds.width - 180 * scale) / 2;
  const top = bounds.y + (bounds.height - 320 * scale) / 2;
  // Idle chest pixel (32,50) is opaque in all six unchanged native cells.
  await page.touchscreen.tap(
    left + room.x * scale,
    top + (188 + room.depth - room.elevation - 14 * 0.7) * scale,
  );
}

async function expectNewSpeech(
  page: Page,
  before: { id: number; text: string },
) {
  await expect
    .poll(async () => {
      const after = await speechState(page);
      return (
        after.id > before.id &&
        Boolean(after.text.trim()) &&
        after.text !== before.text
      );
    })
    .toBe(true);
  const speech = page.locator(".speech-bubble");
  await expect(speech).toBeVisible();
  await expect(speech.locator(".bubble-text")).not.toHaveText(before.text);
  await expect(speech.locator(".bubble-text")).toHaveText(/\S/);
}

test("a real tap changes worker speech and Plaudern starts a conversation", async ({
  page,
}, info) => {
  await observeWorker(page);
  await seededSave(page, "contact-idle");
  const before = await speechState(page);
  expect(before.text).toBe("");
  const contacts = await commandCount(page, "contact");
  await tapActualCat(page);
  await expect.poll(() => commandCount(page, "contact")).toBe(contacts + 1);
  await expect(page.locator(".cat-dialog")).toBeHidden();
  await expectNewSpeech(page, before);
  await page.screenshot({
    path: info.outputPath("pochi-direct-body-contact.png"),
  });

  const clickReply = await speechState(page);
  const talks = await commandCount(page, "care");
  await page.getByRole("button", { name: "Plaudern", exact: true }).click();
  await expect.poll(() => commandCount(page, "care")).toBe(talks + 1);
  expect(
    await page.evaluate(
      () =>
        window.__catNativeWorkerProbe.sent
          .filter((request) => request.name === "care")
          .at(-1)?.args,
    ),
  ).toEqual({ action: "talk" });
  await expect(page.locator(".cat-dialog")).toBeHidden();
  await expectNewSpeech(page, clickReply);
  await page.screenshot({
    path: info.outputPath("pochi-direct-conversation.png"),
  });

  await page.getByRole("button", { name: "Pflegen", exact: true }).click();
  await page.getByRole("button", { name: "Bei Pochi", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Mit Pochi reden", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Schließen", exact: true }).click();
  await page.getByRole("button", { name: "Mehr", exact: true }).click();
  await page
    .getByRole("button", { name: "Witze und Wissen", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Kurzer Witz", exact: true }),
  ).toBeVisible();
});

test("a tap replaces an active incidental care request rather than reusing its bubble", async ({
  page,
}, info) => {
  // Deliver the first real tick after textures are ready, so a slow browser
  // cannot expire the request during boot and accidentally test quiet idle.
  await observeWorker(page, "tick");
  await seededSave(page, "contact-incidental");
  await expect
    .poll(() => page.evaluate(() => window.__catNativeWorkerProbe.holding))
    .toBe(true);
  await page.evaluate(() => window.__catNativeWorkerProbe.release());
  await expect(page.locator(".speech-bubble .bubble-text")).toHaveText(
    "Erzähl mir etwas. Ich höre sogar mit beiden Ohren zu.",
  );
  const before = await speechState(page);
  expect(before.text).toContain("Erzähl mir etwas");
  const contacts = await commandCount(page, "contact");
  await tapActualCat(page);
  await expect.poll(() => commandCount(page, "contact")).toBe(contacts + 1);
  await expectNewSpeech(page, before);
  await expect(page.locator(".cat-dialog")).toBeHidden();
  await page.screenshot({
    path: info.outputPath("pochi-contact-interrupts-request.png"),
  });
});

test("one Beenden click survives a pending real game-action reply", async ({
  page,
}, info) => {
  await observeWorker(page);
  await seededSave(page, "contact-idle");
  await page.getByRole("button", { name: "Spielen", exact: true }).click();
  const selection = page.locator(".cat-dialog");
  await selection
    .getByRole("button", { name: "Schere · Stein · Papier", exact: true })
    .click();
  await selection
    .getByRole("button", { name: "Spielen starten", exact: true })
    .click();
  const game = page.locator(".game-panel");
  await expect(game).toBeVisible();
  await expect(
    game.getByRole("button", { name: "Stein", exact: true }),
  ).toBeEnabled();
  const closes = await commandCount(page, "game_close");
  const actions = await commandCount(page, "game_action");
  await page.evaluate(() =>
    window.__catNativeWorkerProbe.holdNext("game_action"),
  );
  await game.getByRole("button", { name: "Stein", exact: true }).click();
  await expect
    .poll(() => page.evaluate(() => window.__catNativeWorkerProbe.holding))
    .toBe(true);
  expect(
    await page.evaluate(() => window.__catNativeWorkerProbe.heldReply),
  ).toEqual({ name: "game_action", ok: true, saved: true });
  // One real user click while the previous command is still pending. No force,
  // retry-click or synthetic game state can disguise a silently discarded intent.
  await game.getByRole("button", { name: "Beenden", exact: true }).click();
  expect(await commandCount(page, "game_close")).toBe(closes);
  await page.evaluate(() => window.__catNativeWorkerProbe.release());
  await expect.poll(() => commandCount(page, "game_close")).toBe(closes + 1);
  await expect(game).toBeHidden();
  await expect
    .poll(() => page.evaluate(() => window.__catNativeWorkerProbe.latest?.game))
    .toBeNull();
  expect(await commandCount(page, "game_action")).toBe(actions + 1);
  await page.screenshot({
    path: info.outputPath("game-close-survives-pending-reply.png"),
  });
});
