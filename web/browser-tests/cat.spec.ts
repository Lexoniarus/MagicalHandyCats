import { test, expect, type Page } from "@playwright/test";

async function ready(page: Page) {
  await page.goto("./");
  await expect
    .poll(async () => {
      const failure = page.locator(".boot-error");
      if (await failure.count())
        throw new Error((await failure.textContent()) || "Startup failed");
      return page
        .locator(".pet-state")
        .textContent()
        .catch(() => "");
    })
    .toMatch(/Pochi ist wach|Pochi schläft|Pochi ist unterwegs/);
  await expect(page.locator('canvas[aria-label="Katzenzimmer"]')).toBeVisible();
}

async function startGame(page: Page, title: string) {
  await page.getByRole("button", { name: title, exact: true }).click();
  await page
    .getByRole("button", { name: "Spielen starten", exact: true })
    .click();
}

async function seededSave(page: Page, name: string) {
  await page.goto("../fixtures/blank.html");
  await page.evaluate(async (fixture) => {
    const response = await fetch(`${fixture}.sqlite3`);
    if (!response.ok) throw new Error("The isolated CI save is missing");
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
    await new Promise<void>((resolve, reject) => {
      const transaction = database.transaction("FILE_DATA", "readwrite");
      transaction.objectStore("FILE_DATA").put(
        {
          timestamp: new Date(),
          mode: 0o100666,
          contents,
        },
        "/mhc-save/state.sqlite3",
      );
      transaction.oncomplete = () => resolve();
      transaction.onerror = () => reject(transaction.error);
    });
    database.close();
  }, name);
  await ready(page);
}

test("care refusal explains the real need without opening a game", async ({
  page,
}, info) => {
  await seededSave(page, "refusal");
  await page.getByRole("button", { name: "Spielen", exact: true }).click();
  await page
    .getByRole("button", { name: "Spielen starten", exact: true })
    .click();
  await expect(page.locator(".game-panel")).toBeHidden();
  await expect(page.locator(".bubble-text")).toContainText(/gepflegt/);
  await expect(page.locator(".speech-bubble")).toBeVisible();
  await page.screenshot({ path: info.outputPath("care-refusal-at-pet.png") });
});

test("a cold paused game permits visible care and resumes its original board", async ({
  page,
}, info) => {
  await seededSave(page, "care-pause");
  const game = page.locator(".game-panel");
  await expect(game.locator(".game-care-pause")).toBeVisible();
  await expect(
    game.getByRole("button", { name: "Partie fortsetzen" }),
  ).toBeDisabled();
  await page.reload();
  await expect(game.locator(".game-care-pause")).toBeVisible();
  await game.getByRole("button", { name: "Pochi versorgen" }).click();
  await page.getByRole("button", { name: "Bürsten", exact: true }).click();
  const canvas = page.locator('canvas[aria-label="Katzenzimmer"]');
  await expect(canvas).toHaveAttribute("data-cat-clip", "chilling");
  await expect(game).toBeHidden();
  await page.screenshot({
    path: info.outputPath("visible-care-during-game-pause.png"),
  });
  await expect(game.locator(".game-care-pause")).toBeVisible();
  await expect(
    game.getByRole("button", { name: "Partie fortsetzen" }),
  ).toBeEnabled();
  await game.getByRole("button", { name: "Partie fortsetzen" }).click();
  await expect(game.locator(".game-care-pause")).toHaveCount(0);
  await expect(
    game.getByRole("button", { name: "Rot", exact: true }),
  ).toBeEnabled();
  await expect(game.locator(".mm-guess")).toHaveCount(0);
  await page.screenshot({
    path: info.outputPath("game-resumed-after-real-care.png"),
  });
});

test("real worker loads seven needs and every phone/tablet room stays contained", async ({
  page,
}, info) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await ready(page);
  for (const [width, height] of [
    [320, 640],
    [360, 640],
    [390, 844],
    [412, 915],
    [507, 1024],
    [768, 1024],
    [1024, 768],
  ]) {
    await page.setViewportSize({ width: width!, height: height! });
    await page.getByRole("button", { name: "Status", exact: true }).click();
    await expect(page.getByText("Wasser", { exact: true })).toBeVisible();
    await expect(page.locator(".need")).toHaveCount(7);
    await page.screenshot({
      path: info.outputPath(`status-${width}x${height}.png`),
    });
    const meterBounds = await page
      .locator(".need meter")
      .evaluateAll((nodes) =>
        nodes.map((node) => node.getBoundingClientRect().bottom),
      );
    const panelBottom = await page
      .locator(".cat-dialog")
      .evaluate((node) => node.getBoundingClientRect().bottom);
    for (const bottom of meterBounds)
      expect(bottom).toBeLessThanOrEqual(panelBottom);
    await page.getByRole("button", { name: "Schließen", exact: true }).click();
    const overflow = await page.evaluate(() => ({
      x: document.documentElement.scrollWidth - innerWidth,
      y: document.documentElement.scrollHeight - innerHeight,
    }));
    expect(overflow.x).toBeLessThanOrEqual(1);
    expect(overflow.y).toBeLessThanOrEqual(1);
    await page.screenshot({
      path: info.outputPath(`room-${width}x${height}.png`),
    });
  }
  expect(errors).toEqual([]);
});

test("a second tab cannot own the save and keyboard focus remains in menus", async ({
  page,
  context,
}) => {
  await ready(page);
  await page.getByRole("button", { name: "Status", exact: true }).click();
  const dialog = page.locator(".cat-dialog");
  for (let step = 0; step < 12; step++) {
    await page.keyboard.press("Tab");
    expect(
      await dialog.evaluate((node) => node.contains(document.activeElement)),
    ).toBe(true);
  }
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(
    page.getByRole("button", { name: "Status", exact: true }),
  ).toBeFocused();
  const other = await context.newPage();
  await other.goto("./");
  await expect(other.locator(".boot-error")).toContainText(
    /anderen Fenster|anderen Tab/,
  );
  await other.close();
  await page.getByRole("button", { name: "Status", exact: true }).click();
  await expect(page.locator(".need")).toHaveCount(7);
});

test("native CatUI menus retain their controls and distinct panel frames", async ({
  page,
}, info) => {
  await ready(page);
  await page.getByRole("button", { name: "Pflegen", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Bürsten", exact: true }),
  ).toBeVisible();
  await page.screenshot({ path: info.outputPath("catui-care-menu.png") });
  await page.getByRole("button", { name: "Schließen", exact: true }).click();
  await page.getByRole("button", { name: "Spielen", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Spielen starten", exact: true }),
  ).toBeVisible();
  await page.screenshot({ path: info.outputPath("catui-play-menu.png") });
  await page.getByRole("button", { name: "Schließen", exact: true }).click();
  await page.getByRole("button", { name: "Mehr", exact: true }).click();
  await page
    .getByRole("button", { name: "Einstellungen", exact: true })
    .click();
  await expect(page.locator(".cat-dialog")).toHaveAttribute(
    "data-theme",
    "blue",
  );
  await page.screenshot({ path: info.outputPath("catui-settings-menu.png") });
});

test("actual food contact and both occupied tree variants render at safe supports", async ({
  page,
}, info) => {
  await ready(page);
  const canvas = page.locator('canvas[aria-label="Katzenzimmer"]');
  await page.getByRole("button", { name: "Pflegen", exact: true }).click();
  await page
    .getByRole("button", { name: "Futter auswählen", exact: true })
    .click();
  const wet = page.locator(".food-choice").filter({ hasText: "Nassfutter" });
  await wet
    .getByRole("button", { name: "Direkt füttern", exact: true })
    .click();
  await expect(canvas).toHaveAttribute("data-cat-clip", "happy");
  await expect(canvas).toHaveAttribute("data-moving", "false");
  const floorTop = await canvas.evaluate((node) => {
    const bounds = node.getBoundingClientRect();
    const scale = Math.min(bounds.width / 180, bounds.height / 320);
    return bounds.y + (bounds.height - 320 * scale) / 2 + 188 * scale;
  });
  const overlayBottoms = await page
    .locator(".room-overlays > *:not(.pet-bubble)")
    .evaluateAll((nodes) =>
      nodes
        .map((node) => node.getBoundingClientRect())
        .filter((bounds) => bounds.height > 0)
        .map((bounds) => bounds.bottom),
    );
  for (const bottom of overlayBottoms)
    expect(bottom).toBeLessThanOrEqual(floorTop);
  await page.screenshot({ path: info.outputPath("food-paw-rim-contact.png") });

  async function treeMenu() {
    await page.getByRole("button", { name: "Spielen", exact: true }).click();
    await page
      .getByRole("button", { name: "Katzenbaum & Ebenen", exact: true })
      .click();
  }
  async function topSupport() {
    let top = page.getByRole("button", {
      name: "Oberer Chillplatz",
      exact: true,
    });
    if (!(await top.count())) {
      await page.getByRole("button", { name: "Weiter", exact: true }).click();
      top = page.getByRole("button", {
        name: "Oberer Chillplatz",
        exact: true,
      });
    }
    await page.evaluate(() => {
      const state = window as unknown as {
        motionEvidence: string[];
        captureMotion: boolean;
      };
      state.motionEvidence = [];
      state.captureMotion = true;
      const observe = () => {
        const canvas = document.querySelector<HTMLCanvasElement>(
          'canvas[aria-label="Katzenzimmer"]',
        );
        const sample = `${canvas?.dataset.motionPhase}:${canvas?.dataset.catFrame}`;
        if (state.motionEvidence.at(-1) !== sample)
          state.motionEvidence.push(sample);
        if (state.captureMotion) requestAnimationFrame(observe);
      };
      requestAnimationFrame(observe);
    });
    await top.click();
    await expect(canvas).toHaveAttribute("data-motion-phase", "flight");
    await expect(canvas).toHaveAttribute("data-cat-clip", "jump");
    await page.screenshot({
      path: info.outputPath(`tree-motion-sample-${Date.now()}.png`),
    });
    await expect(canvas).toHaveAttribute("data-support-id", "tree_top");
    await expect(canvas).toHaveAttribute("data-moving", "false");
    await expect(canvas).toHaveAttribute("data-cat-clip", "chilling");
    const samples = await page.evaluate(() => {
      const state = window as unknown as {
        motionEvidence: string[];
        captureMotion: boolean;
      };
      state.captureMotion = false;
      return state.motionEvidence;
    });
    expect(samples.some((sample) => sample.startsWith("flight:"))).toBe(true);
    expect(samples.some((sample) => sample.startsWith("landing:"))).toBe(true);
    await info.attach(`jump-phases-${Date.now()}`, {
      body: JSON.stringify(samples),
      contentType: "application/json",
    });
  }
  // Wait for the accepted feeding reaction, then use the actual navigation owner.
  await expect(canvas).not.toHaveAttribute("data-cat-clip", "happy");
  await expect(page.locator(".activity-cue")).toBeHidden();
  await treeMenu();
  await topSupport();
  await page.screenshot({ path: info.outputPath("perch-top-contact.png") });
  await treeMenu();
  await page.getByRole("button", { name: "Treppenbaum", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Treppenbaum", exact: true }),
  ).toHaveClass(/chosen/);
  await topSupport();
  await page.screenshot({ path: info.outputPath("stairs-top-contact.png") });
});

test("Mastermind retains every submitted attempt after a cold reload", async ({
  page,
}, info) => {
  test.setTimeout(240000);
  await ready(page);
  await page.getByRole("button", { name: "Spielen", exact: true }).click();
  await startGame(page, "Mastermind");
  const game = page.locator(".game-panel");
  const red = game.getByRole("button", { name: "Rot", exact: true });
  // Repeating a known incorrect guess reaches the full history without reading secrets.
  let complete = false;
  for (let attempt = 1; attempt <= 10; attempt++) {
    await expect(red).toBeEnabled();
    for (let slot = 0; slot < 4; slot++) await red.click();
    await game.getByRole("button", { name: "Prüfen", exact: true }).click();
    await expect(game.locator(".game-state")).not.toHaveText(
      `Versuch ${attempt} von 10`,
    );
    await expect(game.locator(".game-state")).not.toHaveText(
      "Die Katze prüft …",
    );
    if (
      (await game.locator(".game-state").textContent()) === "Code geknackt!"
    ) {
      // A four-red secret is valid; begin another owner episode rather than peeking.
      if (attempt === 1) {
        await game
          .getByRole("button", { name: "Nächste Runde", exact: true })
          .click();
        attempt = 0;
        continue;
      }
    }
    if (attempt === 10) complete = true;
  }
  expect(complete).toBe(true);
  await page.reload();
  await expect(game).toBeVisible();
  await expect(game.locator(".mm-guess")).toHaveCount(2);
  await expect(game.locator(".mm-guess").last()).toContainText("10.");
  await page.screenshot({
    path: info.outputPath("mastermind-ten-attempts-restored.png"),
  });
  for (let history = 0; history < 4; history++) {
    await game.getByRole("button", { name: "Zurück", exact: true }).click();
  }
  await expect(game.locator(".mm-guess").first()).toContainText("1.");
});

test("six actual game owners open and RPS survives a cold page reload", async ({
  page,
}, info) => {
  // Six actual owners plus a cold Pyodide reload exceeded the 120 s suite
  // default in CI (120.6 s); keep this cumulative scenario explicitly bounded.
  test.setTimeout(180_000);
  await ready(page);
  for (const title of [
    "Tic-Tac-Toe",
    "Vier gewinnt",
    "Blackjack",
    "Mastermind",
    "Quiz",
    "Schere · Stein · Papier",
  ]) {
    await page.getByRole("button", { name: "Spielen", exact: true }).click();
    const selection = page.locator(".cat-dialog");
    await selection.getByRole("button", { name: title, exact: true }).click();
    await selection
      .getByRole("button", { name: "Spielen starten", exact: true })
      .click();
    const game = page.locator(".game-panel");
    await expect(game).toBeVisible();
    await expect(game.locator("h2")).toHaveText(title);
    await expect(
      game.getByText("Die Katze macht sich bereit …", { exact: true }),
    ).toBeHidden();
    if (title === "Tic-Tac-Toe")
      await expect(
        game.getByRole("button", { name: "Feld 1: leer", exact: true }),
      ).toBeEnabled();
    if (title === "Vier gewinnt")
      await expect(
        game.getByRole("button", { name: "Stein in Spalte 1", exact: true }),
      ).toBeEnabled();
    if (title === "Blackjack")
      await expect(game.locator(".bj-card").first()).toBeVisible();
    if (title === "Mastermind")
      await expect(
        game.getByRole("button", { name: "Rot", exact: true }),
      ).toBeEnabled();
    if (title === "Quiz")
      await expect(game.locator(".quiz-answers button").first()).toBeEnabled();
    if (title === "Schere · Stein · Papier") {
      await game.getByRole("button", { name: "Stein", exact: true }).click();
      await expect(
        game.getByRole("button", { name: "Stein", exact: true }),
      ).toBeDisabled();
      await page.reload();
      await expect(page.locator(".pet-state")).not.toHaveText("Wird geladen …");
      await expect(game).toBeVisible();
      await expect(game.locator("h2")).toHaveText(title);
    }
    await page.screenshot({
      path: info.outputPath(`game-${title.replaceAll(/[^a-z]/gi, "")}.png`),
    });
    await game.getByRole("button", { name: "Beenden", exact: true }).click();
    await expect(game).toBeHidden();
    if (await page.locator(".cat-dialog").isVisible()) {
      await page
        .getByRole("button", { name: "Schließen", exact: true })
        .click();
    }
  }
});

test("installed cache reopens the actual game without network access", async ({
  page,
  context,
}) => {
  await ready(page);
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  await page.reload();
  await expect(page.locator(".pet-state")).toContainText("Pochi");
  await context.setOffline(true);
  await page.reload();
  await expect(page.locator(".pet-state")).toHaveText(
    /Pochi ist wach|Pochi schläft|Pochi ist unterwegs/,
  );
  await page.getByRole("button", { name: "Status", exact: true }).click();
  await expect(page.locator(".need")).toHaveCount(7);
});

test("covering physical play cancels unconfirmed units and releases room care", async ({
  page,
}, info) => {
  await ready(page);
  const status = page.getByRole("button", { name: "Status", exact: true });
  const close = page.getByRole("button", { name: "Schließen", exact: true });
  const fun = page.getByRole("meter", { name: "Spaß", exact: true });
  await status.click();
  const initialFun = await fun.evaluate(
    (node) => (node as HTMLMeterElement).value,
  );
  await close.click();
  await page.getByRole("button", { name: "Spielen", exact: true }).click();
  await page.getByRole("button", { name: "Spielmaus", exact: true }).click();
  await page
    .getByRole("button", { name: "Mit der Maus spielen", exact: true })
    .click();
  const canvas = page.locator('canvas[aria-label="Katzenzimmer"]');
  await expect(canvas).toHaveAttribute("data-cat-clip", "attack");
  await page.screenshot({ path: info.outputPath("physical-mouse-play.png") });
  await status.click();
  // Deliberately cover one complete five-second unit: hidden play earns nothing.
  await page.waitForTimeout(5500);
  const coveredFun = await fun.evaluate(
    (node) => (node as HTMLMeterElement).value,
  );
  expect(coveredFun).toBeLessThanOrEqual(initialFun);
  await close.click();
  await expect(page.locator(".activity-cue")).toBeHidden();
  await status.click();
  const completedFun = await fun.evaluate(
    (node) => (node as HTMLMeterElement).value,
  );
  expect(completedFun).toBeLessThanOrEqual(initialFun);
  await close.click();
  await page.getByRole("button", { name: "Pflegen", exact: true }).click();
  await expect(page.locator(".cat-dialog")).toBeVisible();
});
