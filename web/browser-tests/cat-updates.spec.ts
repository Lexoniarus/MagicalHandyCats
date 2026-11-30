import { test, expect, type BrowserContext, type Page } from "@playwright/test";
import { updateWorkerBootstrap } from "./update-worker-fixture";

type Identity = { sourceCommit: string; packageId: string };
type Fixtures = Record<"A" | "B" | "legacy", Identity>;
type Fault = "none" | "lost-probe" | "stale-probe" | "hold-prepare";

test.setTimeout(240_000);

/** Instrument transport and actual IDB writes, never the game endpoint/results. */
async function instrumentation(
  context: BrowserContext,
  holdInitialize = false,
): Promise<void> {
  await context.addInitScript(
    (options) => {
      const bootstrap = options.bootstrap;
      const state = window as typeof window & {
        updateFixtureFault: string;
        updateFixtureRelease: (() => void)[];
        updateFixtureWorkers: Worker[];
        updateFixtureHoldInitialize: boolean;
        updateFixtureInitializeRelease: (() => void)[];
        updateFixtureWorkerControllers: string[];
      };
      state.updateFixtureFault = "none";
      state.updateFixtureRelease = [];
      state.updateFixtureWorkers = [];
      state.updateFixtureHoldInitialize = options.hold;
      state.updateFixtureInitializeRelease = [];
      state.updateFixtureWorkerControllers = [];
      navigator.serviceWorker.addEventListener("message", (event) => {
        const data = event.data;
        if (!data?.type?.startsWith("mhc-update-")) return;
        console.debug("update-fixture-event", data.type, data.token ?? "");
        const port = event.ports[0];
        if (data.type === "mhc-update-probe" && port) {
          if (state.updateFixtureFault === "lost-probe") {
            event.stopImmediatePropagation();
          } else if (state.updateFixtureFault === "stale-probe") {
            event.stopImmediatePropagation();
            port.postMessage({
              ok: true,
              protocol: "mhc-update/v1",
              token: "stale-operation-token",
              targetPackageId: data.targetPackageId,
            });
          }
        }
        if (
          data.type === "mhc-update-prepare" &&
          port &&
          state.updateFixtureFault === "hold-prepare"
        ) {
          const send = port.postMessage.bind(port);
          port.postMessage = (reply: unknown) => {
            state.updateFixtureRelease.push(() => send(reply));
          };
        }
      });
      const NativeWorker = window.Worker;
      window.Worker = class extends NativeWorker {
        private initializeId: string | null = null;

        constructor(url: string | URL, options?: WorkerOptions) {
          const original = new URL(url, location.href).href;
          const controller =
            navigator.serviceWorker.controller?.scriptURL ?? "";
          const source = bootstrap.replace(
            "__FIXTURE_WORKER_URL__",
            JSON.stringify(original),
          );
          super(
            URL.createObjectURL(
              new Blob([source], { type: "text/javascript" }),
            ),
            options,
          );
          this.addEventListener("message", (event: MessageEvent) => {
            const reply = event.data;
            if (
              state.updateFixtureHoldInitialize &&
              reply?.protocol === "cat-room/v1" &&
              reply.requestId === this.initializeId &&
              reply.ok &&
              reply.saved &&
              reply.snapshot?.durability.phase === "ready"
            ) {
              // Hold the real post-flush reply; no snapshot or endpoint is fabricated.
              event.stopImmediatePropagation();
              state.updateFixtureInitializeRelease.push(() => {
                this.dispatchEvent(
                  new MessageEvent("message", { data: reply }),
                );
              });
            }
          });
          state.updateFixtureWorkers.push(this);
          state.updateFixtureWorkerControllers.push(controller);
        }

        override postMessage(
          message: unknown,
          transferOrOptions: Transferable[] | StructuredSerializeOptions = [],
        ): void {
          if (
            message &&
            typeof message === "object" &&
            "name" in message &&
            message.name === "initialize" &&
            "requestId" in message
          )
            this.initializeId = String(message.requestId);
          if (Array.isArray(transferOrOptions))
            super.postMessage(message, transferOrOptions);
          else super.postMessage(message, transferOrOptions);
        }
      };
    },
    { hold: holdInitialize, bootstrap: updateWorkerBootstrap },
  );
}

async function configure(
  page: Page,
  caseId: string,
  version: string,
): Promise<Fixtures> {
  const response = await page.request.post(
    `/__update_fixture__/${caseId}/control`,
    {
      data: { version },
    },
  );
  expect(response.ok()).toBe(true);
  return (await response.json()).identities as Fixtures;
}

function application(caseId: string): string {
  return `/__update_fixture__/${caseId}/app/`;
}

async function seed(page: Page): Promise<void> {
  await page.goto("/fixtures/blank.html");
  await page.evaluate(async () => {
    const response = await fetch("/fixtures/contact-idle.sqlite3");
    if (!response.ok) throw new Error("The actual healthy CI save is missing");
    const contents = new Uint8Array(await response.arrayBuffer());
    const db = await new Promise<IDBDatabase>((resolve, reject) => {
      const request = indexedDB.open("/mhc-save", 21);
      request.onupgradeneeded = () => {
        const store = request.result.createObjectStore("FILE_DATA");
        store.createIndex("timestamp", "timestamp", { unique: false });
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction("FILE_DATA", "readwrite");
      tx.objectStore("FILE_DATA").put(
        { timestamp: new Date(), mode: 0o100666, contents },
        "/mhc-save/state.sqlite3",
      );
      tx.oncomplete = () => resolve();
      tx.onerror = tx.onabort = () => reject(tx.error);
    });
    db.close();
  });
}

async function roomReady(page: Page): Promise<void> {
  await expect(page.locator('canvas[aria-label="Katzenzimmer"]')).toBeVisible();
  await expect(page.locator(".pet-state")).toHaveText(/Pochi ist /);
}

async function expandedUpdates(page: Page) {
  const shell = page.locator(".update-shell");
  await expect(shell).toBeVisible();
  const toggle = shell.locator(".update-summary");
  if ((await toggle.getAttribute("aria-expanded")) === "false")
    await toggle.click();
  return shell;
}

async function currentIdentity(page: Page, expected: Identity): Promise<void> {
  const shell = page.locator(".update-shell");
  await expect(shell).toHaveAttribute(
    "data-source-commit",
    expected.sourceCommit,
  );
  await expect(shell).toHaveAttribute("data-package-id", expected.packageId);
}

async function installed(page: Page): Promise<void> {
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  await expect
    .poll(() => page.evaluate(() => !!navigator.serviceWorker.controller))
    .toBe(true);
}

async function writerCount(page: Page): Promise<number> {
  return page.evaluate(
    async () =>
      (await navigator.locks.query()).held?.filter(
        (lock) => lock.name === "mhc:writer",
      ).length ?? 0,
  );
}

async function setFault(page: Page, fault: Fault): Promise<void> {
  await page.evaluate((value) => {
    (window as unknown as { updateFixtureFault: string }).updateFixtureFault =
      value;
  }, fault);
}

async function readyCandidate(
  page: Page,
  caseId: string,
  identities: Fixtures,
) {
  await configure(page, caseId, "B");
  const shell = await expandedUpdates(page);
  await shell.locator(".update-check").click();
  await expect(shell).toHaveAttribute("data-phase", "ready");
  await expect(shell.locator(".update-identity").last()).toContainText(
    identities.B.packageId,
  );
  await currentIdentity(page, identities.A);
  return shell;
}

async function winningRoom(pages: Page[]): Promise<Page> {
  let owner: Page | undefined;
  await expect
    .poll(async () => {
      const live: Page[] = [];
      for (const page of pages)
        if (await page.locator('canvas[aria-label="Katzenzimmer"]').isVisible())
          live.push(page);
      if (live.length === 1) owner = live[0];
      return live.length;
    })
    .toBe(1);
  return owner!;
}

test("one startup status owns the screen until the real initialized save reply arrives", async ({
  page,
  context,
}, info) => {
  await instrumentation(context, true);
  const caseId = `startup-barrier-${info.project.name}`;
  await configure(page, caseId, "B");
  await seed(page);
  await page.goto(application(caseId));
  await expect
    .poll(() =>
      page.evaluate(
        () =>
          (window as unknown as { updateFixtureInitializeRelease: unknown[] })
            .updateFixtureInitializeRelease.length,
      ),
    )
    .toBe(1);
  expect(
    await page.evaluate(
      () =>
        (window as unknown as { updateFixtureWorkerControllers: string[] })
          .updateFixtureWorkerControllers,
    ),
  ).toEqual([`${page.url()}sw.js`]);
  await expect(page.locator(".boot-progress")).toHaveCount(1);
  await expect(page.locator(".boot-progress")).toHaveAttribute(
    "role",
    "status",
  );
  await expect(page.locator(".main-dock")).toHaveCount(0);
  await expect(page.locator('canvas[aria-label="Katzenzimmer"]')).toHaveCount(
    0,
  );
  await expect(page.locator(".boot-error")).toHaveCount(0);
  await expect(page.locator(".update-shell")).toBeVisible();
  await page.screenshot({
    path: info.outputPath("one-startup-status-before-ready.png"),
  });
  await page.evaluate(() => {
    const state = window as unknown as {
      updateFixtureHoldInitialize: boolean;
      updateFixtureInitializeRelease: (() => void)[];
    };
    state.updateFixtureHoldInitialize = false;
    for (const deliver of state.updateFixtureInitializeRelease.splice(0))
      deliver();
  });
  await roomReady(page);
  await expect(page.locator(".boot-progress")).toHaveCount(0);
  await expect(page.locator(".main-dock")).toBeVisible();
  await page.screenshot({
    path: info.outputPath("room-revealed-after-real-ready.png"),
  });
});

test("a startup worker error shows one recoverable error without phantom action controls", async ({
  page,
  context,
}, info) => {
  await instrumentation(context, true);
  const caseId = `startup-error-${info.project.name}`;
  await configure(page, caseId, "B");
  await seed(page);
  await page.goto(application(caseId));
  await expect
    .poll(() =>
      page.evaluate(
        () =>
          (window as unknown as { updateFixtureInitializeRelease: unknown[] })
            .updateFixtureInitializeRelease.length,
      ),
    )
    .toBe(1);
  await page.evaluate(() => {
    for (const worker of (
      window as unknown as { updateFixtureWorkers: Worker[] }
    ).updateFixtureWorkers)
      worker.dispatchEvent(
        new ErrorEvent("error", { message: "CI startup worker failure" }),
      );
  });
  await expect(page.locator(".boot-error")).toHaveCount(1);
  await expect(page.locator(".boot-progress")).toHaveCount(0);
  await expect(page.locator(".main-dock")).toHaveCount(0);
  await expect(page.locator('canvas[aria-label="Katzenzimmer"]')).toHaveCount(
    0,
  );
  await expect(page.locator(".boot-error button")).toBeEnabled();
  await expect(page.locator(".update-shell")).toBeVisible();
  await page.screenshot({
    path: info.outputPath("single-startup-error-and-updater.png"),
  });
});

test("sealed A stays stable until every tab prepares; B preserves the real game and opens offline", async ({
  page,
  context,
}, info) => {
  await instrumentation(context);
  const caseId = `cooperative-${info.project.name}`;
  const identities = await configure(page, caseId, "A");
  await seed(page);
  await page.goto(application(caseId));
  await roomReady(page);
  await installed(page);
  await currentIdentity(page, identities.A);
  await page.getByRole("button", { name: "Spielen", exact: true }).click();
  await page.getByRole("button", { name: "Tic-Tac-Toe", exact: true }).click();
  await page
    .getByRole("button", { name: "Spielen starten", exact: true })
    .click();
  const game = page.locator(".game-panel");
  await expect(game.locator(".ttt-cell").first()).toBeEnabled();
  await game.locator(".ttt-cell").first().click();
  await expect(game.locator(".ttt-cell:enabled").first()).toBeVisible();
  const board = await game
    .locator(".ttt-cell")
    .evaluateAll((cells) =>
      cells.map((cell) => cell.getAttribute("aria-label")),
    );
  expect(board.some((cell) => /: [XO]$/.test(cell ?? ""))).toBe(true);
  const events: string[][] = [[], []];
  page.on("console", (message) => {
    if (message.text().startsWith("update-fixture-event"))
      events[0]!.push(message.text());
  });
  const second = await context.newPage();
  second.on("console", (message) => {
    if (message.text().startsWith("update-fixture-event"))
      events[1]!.push(message.text());
  });
  await second.goto(application(caseId));
  await expect(second.locator(".boot-error")).toContainText("anderen Fenster");
  await currentIdentity(second, identities.A);
  expect(await writerCount(page)).toBe(1);
  await setFault(second, "hold-prepare");
  const shell = await readyCandidate(page, caseId, identities);
  // No automatic update/reload while the mature A client is still running.
  await expect(game).toBeVisible();
  await expect(shell.locator(".update-restart")).toBeEnabled();
  await page.screenshot({ path: info.outputPath("version-A-ready-for-B.png") });
  await shell.locator(".update-restart").click();
  await expect
    .poll(() =>
      second.evaluate(
        () =>
          (window as unknown as { updateFixtureRelease: unknown[] })
            .updateFixtureRelease.length,
      ),
    )
    .toBe(1);
  await currentIdentity(page, identities.A);
  await currentIdentity(second, identities.A);
  await expect.poll(() => writerCount(page)).toBe(0);
  expect(
    await page.evaluate(
      async () => !!(await navigator.serviceWorker.getRegistration())?.waiting,
    ),
  ).toBe(true);
  await second.evaluate(() => {
    const state = window as unknown as { updateFixtureRelease: (() => void)[] };
    for (const send of state.updateFixtureRelease.splice(0)) send();
  });
  await currentIdentity(page, identities.B);
  await currentIdentity(second, identities.B);
  const owner = await winningRoom([page, second]);
  expect(await writerCount(owner)).toBe(1);
  await expect(owner.locator(".game-panel")).toBeVisible();
  expect(
    await owner
      .locator(".ttt-cell")
      .evaluateAll((cells) =>
        cells.map((cell) => cell.getAttribute("aria-label")),
      ),
  ).toEqual(board);
  for (const observed of events) {
    expect(observed.some((event) => event.includes("mhc-update-probe"))).toBe(
      true,
    );
    expect(observed.some((event) => event.includes("mhc-update-prepare"))).toBe(
      true,
    );
  }
  await info.attach("all-window-handoff", {
    body: JSON.stringify(events),
    contentType: "application/json",
  });
  await owner.screenshot({
    path: info.outputPath("version-B-restored-game.png"),
  });
  await (owner === page ? second : page).close();
  await context.setOffline(true);
  await owner.reload();
  await roomReady(owner);
  await currentIdentity(owner, identities.B);
  expect(
    await owner
      .locator(".ttt-cell")
      .evaluateAll((cells) =>
        cells.map((cell) => cell.getAttribute("aria-label")),
      ),
  ).toEqual(board);
  expect(await writerCount(owner)).toBe(1);
});

for (const fault of ["lost-probe", "stale-probe"] as const) {
  test(`${fault} from another window blocks activation without stopping A's writer`, async ({
    page,
    context,
  }, info) => {
    await instrumentation(context);
    const caseId = `${fault}-${info.project.name}`;
    const identities = await configure(page, caseId, "A");
    await seed(page);
    await page.goto(application(caseId));
    await roomReady(page);
    await installed(page);
    const second = await context.newPage();
    await second.goto(application(caseId));
    await expect(second.locator(".boot-error")).toBeVisible();
    await setFault(second, fault);
    const shell = await readyCandidate(page, caseId, identities);
    await shell.locator(".update-restart").click();
    await expect(shell).toHaveAttribute("data-phase", "blocked");
    await currentIdentity(page, identities.A);
    await roomReady(page);
    expect(await writerCount(page)).toBe(1);
    await page.screenshot({ path: info.outputPath(`${fault}-blocked.png`) });
  });
}

test("an unknown scoped client prevents hot activation until it closes", async ({
  page,
  context,
}, info) => {
  const caseId = `unknown-${info.project.name}`;
  const identities = await configure(page, caseId, "A");
  await seed(page);
  await page.goto(application(caseId));
  await roomReady(page);
  await installed(page);
  const unknown = await context.newPage();
  await unknown.goto(`${application(caseId)}uncooperative.html`);
  await expect
    .poll(() => unknown.evaluate(() => !!navigator.serviceWorker.controller))
    .toBe(true);
  const shell = await readyCandidate(page, caseId, identities);
  await shell.locator(".update-restart").click();
  await expect(shell).toHaveAttribute("data-phase", "blocked");
  await roomReady(page);
  await currentIdentity(page, identities.A);
  expect(await writerCount(page)).toBe(1);
  await unknown.close();
  await shell.locator(".update-restart").click();
  await currentIdentity(page, identities.B);
  await roomReady(page);
  expect(await writerCount(page)).toBe(1);
});

test("a real IDB flush failure refuses activation and retains the original writer", async ({
  page,
  context,
}, info) => {
  await instrumentation(context);
  const caseId = `flush-failure-${info.project.name}`;
  const identities = await configure(page, caseId, "A");
  await seed(page);
  await page.goto(application(caseId));
  await roomReady(page);
  await installed(page);
  const second = await context.newPage();
  await second.goto(application(caseId));
  await expect(second.locator(".boot-error")).toBeVisible();
  const shell = await readyCandidate(page, caseId, identities);
  await page.evaluate(() => {
    for (const worker of (
      window as unknown as { updateFixtureWorkers: Worker[] }
    ).updateFixtureWorkers)
      worker.postMessage({ type: "ci-update-flush-fault", fail: true });
  });
  await shell.locator(".update-restart").click();
  await expect(shell).toHaveAttribute("data-phase", "blocked");
  await expect(shell.locator(".update-message")).toContainText(
    /sicher|Speicher/i,
  );
  await currentIdentity(page, identities.A);
  await currentIdentity(second, identities.A);
  expect(await writerCount(page)).toBe(1);
  expect(
    await page.evaluate(
      async () => !!(await navigator.serviceWorker.getRegistration())?.waiting,
    ),
  ).toBe(true);
  await page.screenshot({
    path: info.outputPath("flush-failure-kept-A-writer.png"),
  });
  await page.evaluate(() => {
    for (const worker of (
      window as unknown as { updateFixtureWorkers: Worker[] }
    ).updateFixtureWorkers)
      worker.postMessage({ type: "ci-update-flush-fault", fail: false });
  });
  await page
    .getByRole("button", { name: "Erneut sichern", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Erneut sichern", exact: true }),
  ).toBeHidden();
  expect(await writerCount(page)).toBe(1);
  await shell.locator(".update-restart").click();
  await currentIdentity(page, identities.B);
  await currentIdentity(second, identities.B);
  const owner = await winningRoom([page, second]);
  expect(await writerCount(owner)).toBe(1);
  await owner.screenshot({
    path: info.outputPath("B-after-confirmed-flush-retry.png"),
  });
});

test("a new scoped client after probing invalidates the all-window ACK roster", async ({
  page,
  context,
}, info) => {
  await instrumentation(context);
  const caseId = `late-client-${info.project.name}`;
  const identities = await configure(page, caseId, "A");
  await seed(page);
  await page.goto(application(caseId));
  await roomReady(page);
  await installed(page);
  const second = await context.newPage();
  await second.goto(application(caseId));
  await expect(second.locator(".boot-error")).toBeVisible();
  await setFault(second, "hold-prepare");
  const shell = await readyCandidate(page, caseId, identities);
  await shell.locator(".update-restart").click();
  await expect
    .poll(() =>
      second.evaluate(
        () =>
          (window as unknown as { updateFixtureRelease: unknown[] })
            .updateFixtureRelease.length,
      ),
    )
    .toBe(1);
  const late = await context.newPage();
  await late.goto(`${application(caseId)}uncooperative.html`);
  await second.evaluate(() => {
    const state = window as unknown as { updateFixtureRelease: (() => void)[] };
    for (const send of state.updateFixtureRelease.splice(0)) send();
  });
  await expect(shell).toHaveAttribute("data-phase", "blocked");
  await expect(second.locator(".update-shell")).toHaveAttribute(
    "data-phase",
    "blocked",
  );
  await currentIdentity(page, identities.A);
  await currentIdentity(second, identities.A);
  await expect(shell.locator(".update-message")).toContainText(
    "neues Spielfenster",
  );
  await page.screenshot({
    path: info.outputPath("changed-window-roster-blocked.png"),
  });
  await late.close();
  await setFault(second, "none");
  await shell.locator(".update-restart").click();
  await currentIdentity(page, identities.B);
  await currentIdentity(second, identities.B);
  const owner = await winningRoom([page, second]);
  expect(await writerCount(owner)).toBe(1);
});

test("corrupt B fails its sealed installation while A and its durable save remain usable", async ({
  page,
}, info) => {
  const caseId = `corrupt-${info.project.name}`;
  const identities = await configure(page, caseId, "A");
  await seed(page);
  await page.goto(application(caseId));
  await roomReady(page);
  await installed(page);
  await configure(page, caseId, "corrupt-B");
  const shell = await expandedUpdates(page);
  await shell.locator(".update-check").click();
  await expect(shell).toHaveAttribute("data-phase", "error");
  await currentIdentity(page, identities.A);
  await roomReady(page);
  expect(
    await page.evaluate(
      async () => !!(await navigator.serviceWorker.getRegistration())?.waiting,
    ),
  ).toBe(false);
  await page.reload();
  await roomReady(page);
  await currentIdentity(page, identities.A);
  expect(await writerCount(page)).toBe(1);
  await page.screenshot({
    path: info.outputPath("corrupt-B-left-A-usable.png"),
  });
});

test("actual legacy 108 migrates automatically through the upgrade entry after its old writer closes", async ({
  page,
  context,
}, info) => {
  const caseId = `legacy-${info.project.name}`;
  const identities = await configure(page, caseId, "legacy");
  await seed(page);
  await page.goto(application(caseId));
  await roomReady(page);
  await installed(page);
  await page.getByRole("button", { name: "Mehr", exact: true }).click();
  await page
    .getByRole("button", { name: "Einstellungen", exact: true })
    .click();
  await page.locator('select[data-focus="zodiac"]').selectOption("leo");
  await page.getByRole("button", { name: "Schließen", exact: true }).click();
  await configure(page, caseId, "B");
  const upgrade = await context.newPage();
  await upgrade.goto(`${application(caseId)}upgrade.html`);
  const shell = upgrade.locator(".update-shell");
  await expect(shell).toHaveAttribute("data-phase", "blocked");
  // Legacy cannot quiesce/ACK. The automatic migration must preserve its writer.
  await roomReady(page);
  expect(await writerCount(page)).toBe(1);
  await upgrade.screenshot({
    path: info.outputPath("legacy-writer-blocks-hot-upgrade.png"),
  });
  await page.close();
  await currentIdentity(upgrade, identities.B);
  await roomReady(upgrade);
  expect(await writerCount(upgrade)).toBe(1);
  await upgrade.getByRole("button", { name: "Mehr", exact: true }).click();
  await upgrade
    .getByRole("button", { name: "Einstellungen", exact: true })
    .click();
  await expect(upgrade.locator('select[data-focus="zodiac"]')).toHaveValue(
    "leo",
  );
  await upgrade.screenshot({
    path: info.outputPath("legacy-save-adopted-by-B.png"),
  });
});
