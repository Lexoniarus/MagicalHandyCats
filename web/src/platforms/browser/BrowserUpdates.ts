/** Application updates are separate from the simulation and its save writer. */
export interface BuildIdentity {
  sourceCommit: string | null;
  packageId: string | null;
}

export interface UpdateState {
  phase:
    | "idle"
    | "checking"
    | "downloading"
    | "current"
    | "ready"
    | "preparing"
    | "applying"
    | "blocked"
    | "error";
  running: BuildIdentity;
  available: BuildIdentity | null;
  message: string;
  canRestart: boolean;
}

type Listener = (state: UpdateState) => void;
const protocol = "mhc-update/v1";

function bounded<T>(
  operation: Promise<T>,
  milliseconds: number,
  reason: string,
): Promise<T> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(reason)), milliseconds);
    operation.then(
      (value) => {
        clearTimeout(timer);
        resolve(value);
      },
      (error) => {
        clearTimeout(timer);
        reject(error);
      },
    );
  });
}

function identity(value: unknown): BuildIdentity | null {
  if (!value || typeof value !== "object") return null;
  const row = value as Record<string, unknown>;
  if (
    typeof row.packageId !== "string" ||
    !/^[a-f0-9]{64}$/.test(row.packageId)
  )
    return null;
  return {
    packageId: row.packageId,
    sourceCommit:
      typeof row.sourceCommit === "string" &&
      /^[a-f0-9]{40}$/.test(row.sourceCommit)
        ? row.sourceCommit
        : null,
  };
}

function message(
  worker: ServiceWorker,
  request: object,
  timeout = 6000,
): Promise<Record<string, unknown>> {
  return new Promise((resolve, reject) => {
    const channel = new MessageChannel();
    const timer = setTimeout(() => {
      channel.port1.close();
      reject(
        new Error(
          "Das Spielfenster antwortet nicht. Bitte andere Fenster schließen und erneut versuchen.",
        ),
      );
    }, timeout);
    channel.port1.onmessage = (event) => {
      clearTimeout(timer);
      channel.port1.close();
      const reply: unknown = event.data;
      if (
        !reply ||
        typeof reply !== "object" ||
        (reply as Record<string, unknown>).protocol !== protocol
      ) {
        reject(
          new Error(
            "Dieses Fenster unterstützt den sicheren Neustart noch nicht.",
          ),
        );
        return;
      }
      resolve(reply as Record<string, unknown>);
    };
    try {
      worker.postMessage(request, [channel.port2]);
    } catch (error) {
      clearTimeout(timer);
      channel.port1.close();
      reject(error);
    }
  });
}

export class BrowserUpdates {
  private state: UpdateState = {
    phase: "idle",
    running: { sourceCommit: null, packageId: null },
    available: null,
    message: "Hier kannst du nach einer neuen Version suchen.",
    canRestart: false,
  };
  private readonly listeners = new Set<Listener>();
  private registration: ServiceWorkerRegistration | null = null;
  private shutdown: (() => Promise<void>) | null = null;
  private shutdownTask: Promise<void> | null = null;
  private stopped = false;
  private runtimeRequested = false;
  private checking: Promise<void> | null = null;
  private applying: Promise<void> | null = null;
  private preparedTarget: string | null = null;
  private probed: { token: string; target: string } | null = null;
  private observed = new WeakSet<ServiceWorker>();
  private navigating = false;
  private readonly migrationSource: string | null;
  private readonly documentSource: string | null;

  constructor(
    private readonly root = new URL(import.meta.env.BASE_URL, document.baseURI),
  ) {
    const marker = document.querySelector<HTMLMetaElement>(
      'meta[name="mhc-upgrade"]',
    )?.content;
    this.migrationSource =
      marker && /^[a-f0-9]{40}$/.test(marker) ? marker : null;
    const documentSource = document.querySelector<HTMLMetaElement>(
      'meta[name="mhc-build-source"]',
    )?.content;
    this.documentSource =
      documentSource && /^[a-f0-9]{40}$/.test(documentSource)
        ? documentSource
        : null;
  }

  get current(): UpdateState {
    return this.copy();
  }

  subscribe(listener: Listener): () => void {
    this.listeners.add(listener);
    listener(this.copy());
    return () => this.listeners.delete(listener);
  }

  attachShutdown(shutdown: () => Promise<void>): void {
    this.shutdown = shutdown;
  }

  private copy(): UpdateState {
    return {
      ...this.state,
      running: { ...this.state.running },
      available: this.state.available ? { ...this.state.available } : null,
    };
  }

  private publish(change: Partial<UpdateState>): void {
    this.state = { ...this.state, ...change };
    this.state.canRestart =
      !!this.state.available &&
      ["ready", "blocked", "error"].includes(this.state.phase);
    for (const listener of this.listeners) listener(this.copy());
  }

  async initialize(): Promise<boolean> {
    try {
      return await this.initializeUpdates();
    } catch (error) {
      this.fail(error);
      throw error;
    }
  }

  private async initializeUpdates(): Promise<boolean> {
    if (!("serviceWorker" in navigator) || !navigator.locks)
      throw new Error("Diese Umgebung unterstützt keine sicheren App-Updates.");
    navigator.serviceWorker.addEventListener("message", (event) => {
      void this.receive(event);
    });
    navigator.serviceWorker.addEventListener("controllerchange", () => {
      void this.controllerChanged();
    });
    let source = this.documentSource;
    if (!source) {
      const response = await fetch(new URL("build.json", this.root), {
        cache: "no-store",
        signal: AbortSignal.timeout(10000),
      });
      if (!response.ok)
        throw new Error("Die Versionskennung konnte nicht gelesen werden.");
      const build: unknown = await response.json();
      source =
        build &&
        typeof build === "object" &&
        "sourceCommit" in build &&
        typeof build.sourceCommit === "string" &&
        /^[a-f0-9]{40}$/.test(build.sourceCommit)
          ? build.sourceCommit
          : null;
    }
    this.publish({
      running: {
        sourceCommit: this.migrationSource || source,
        packageId: null,
      },
    });
    // Reuse an existing registration. Normal startup/foreground never calls update().
    const existing = await navigator.serviceWorker.getRegistration(
      this.root.href,
    );
    this.registration =
      existing?.scope === this.root.href
        ? existing
        : await bounded(
            navigator.serviceWorker.register(new URL("sw.js", this.root), {
              scope: this.root.href,
            }),
            15000,
            "Die App-Einrichtung antwortet nicht. Bitte die Verbindung prüfen und erneut versuchen.",
          );
    this.registration.addEventListener("updatefound", () =>
      this.observeInstalling(),
    );
    this.observeInstalling();
    if (!navigator.serviceWorker.controller && !this.migrationSource) {
      this.publish({
        phase: "downloading",
        message:
          "Die vollständige App wird für den sicheren Offline-Start geladen und geprüft …",
      });
      await this.waitForInstallation();
      if (!(await this.waitForController())) {
        this.navigate();
        return false;
      }
      const active = await this.workerIdentity(
        navigator.serviceWorker.controller,
      );
      if (!active || this.differs(active, this.state.running)) {
        this.navigate();
        return false;
      }
      this.publish({
        phase: "idle",
        message: "Die App ist vollständig geprüft. Das Zimmer wird geöffnet.",
      });
    }
    const active = await this.refreshActive();
    if (
      !this.migrationSource &&
      this.documentSource &&
      navigator.serviceWorker.controller
    ) {
      if (!active) {
        // A new document must never run Python against an unidentifiable legacy
        // controller. The migration entry can stage the full new cache safely.
        this.navigating = true;
        location.replace(new URL("upgrade.html", this.root).href);
        return false;
      }
      if (this.differs(active, this.state.running)) {
        this.navigate();
        return false;
      }
    }
    await this.refreshWaiting();
    if (this.migrationSource) {
      await this.migrateLegacyInstallation();
      return false;
    }
    return !this.navigating;
  }

  private waitForController(): Promise<boolean> {
    if (navigator.serviceWorker.controller) return Promise.resolve(true);
    return new Promise((resolve) => {
      const finish = () => {
        clearTimeout(timer);
        navigator.serviceWorker.removeEventListener(
          "controllerchange",
          changed,
        );
        resolve(!!navigator.serviceWorker.controller);
      };
      const changed = () => {
        if (navigator.serviceWorker.controller) finish();
      };
      const timer = setTimeout(finish, 10000);
      navigator.serviceWorker.addEventListener("controllerchange", changed);
      changed();
    });
  }

  /** A handoff fences new starters until the target controller has taken over. */
  async runRuntimeStart(start: () => Promise<void>): Promise<boolean> {
    this.runtimeRequested = true;
    // Let an activation finish, then offer a writer-free cleanup window before
    // starting Python. The second shared gate still checks the actual controller.
    await navigator.locks.request(
      `mhc:update:${this.root.pathname}`,
      { mode: "shared" },
      async () => undefined,
    );
    await this.prune();
    return navigator.locks.request(
      `mhc:update:${this.root.pathname}`,
      { mode: "shared" },
      async () => {
        const active = await this.workerIdentity(
          navigator.serviceWorker.controller,
        );
        if (active && this.differs(active, this.state.running)) {
          this.navigate();
          return false;
        }
        if (this.stopped || this.navigating) return false;
        await start();
        return true;
      },
    );
  }

  check(): Promise<void> {
    if (this.applying) return this.applying;
    if (this.checking) return this.checking;
    this.checking = this.checkNow().finally(() => {
      this.checking = null;
    });
    return this.checking;
  }

  private async checkNow(): Promise<void> {
    try {
      if (!this.registration)
        throw new Error("Die Update-Prüfung ist noch nicht bereit.");
      this.publish({ phase: "checking", message: "Suche nach Updates …" });
      await this.downloadUnderGate();
      if (!this.registration.waiting && !this.state.available)
        this.publish({
          phase: "current",
          message: "Pochi ist auf dem aktuellen Stand.",
        });
    } catch (error) {
      this.fail(error);
    }
  }

  private async downloadUnderGate(): Promise<void> {
    await navigator.locks.request(
      `mhc:update:${this.root.pathname}`,
      { mode: "shared" },
      async () => {
        await bounded(
          this.registration!.update(),
          15000,
          "Die Update-Prüfung antwortet nicht. Die bisherige Version bleibt erhalten.",
        );
        this.observeInstalling();
        await this.waitForInstallation();
        await this.refreshWaiting();
      },
    );
  }

  private async prune(): Promise<void> {
    const controller = navigator.serviceWorker.controller;
    if (!controller || !this.state.running.packageId) return;
    try {
      await message(
        controller,
        { type: "mhc-update-prune", token: crypto.randomUUID() },
        7000,
      );
    } catch {
      // Cleanup is optional; failure may never prevent loading the saved game.
    }
  }

  private observeInstalling(): void {
    const worker = this.registration?.installing;
    if (!worker || this.observed.has(worker)) return;
    this.observed.add(worker);
    if (this.registration?.active)
      this.publish({
        phase: "downloading",
        message: "Update wird vollständig heruntergeladen und geprüft …",
      });
    worker.addEventListener("statechange", () => {
      if (worker.state === "installed") void this.refreshWaiting();
      if (worker.state === "activated") void this.refreshActive();
      if (worker.state === "redundant")
        this.fail(
          new Error(
            "Das Update konnte nicht vollständig geprüft werden. Die bisherige Version bleibt erhalten.",
          ),
        );
    });
  }

  private waitForInstallation(): Promise<void> {
    const worker = this.registration?.installing;
    if (!worker || ["installed", "activated"].includes(worker.state))
      return Promise.resolve();
    return new Promise((resolve, reject) => {
      const timer = setTimeout(
        () =>
          finish(
            new Error(
              "Der Download dauert zu lange. Bitte später erneut prüfen.",
            ),
          ),
        120000,
      );
      const changed = () => {
        if (["installed", "activated"].includes(worker.state)) finish();
        else if (worker.state === "redundant")
          finish(new Error("Das Update wurde nicht vollständig installiert."));
      };
      const finish = (error?: Error) => {
        clearTimeout(timer);
        worker.removeEventListener("statechange", changed);
        if (error) reject(error);
        else resolve();
      };
      worker.addEventListener("statechange", changed);
      changed();
    });
  }

  private async workerIdentity(
    worker: ServiceWorker | null | undefined,
  ): Promise<BuildIdentity | null> {
    if (!worker) return null;
    try {
      const reply = await message(worker, { type: "mhc-update-status" }, 2000);
      return reply.ok ? identity(reply.identity) : null;
    } catch {
      return null;
    }
  }

  private differs(left: BuildIdentity, right: BuildIdentity): boolean {
    return !!(
      (left.sourceCommit &&
        right.sourceCommit &&
        left.sourceCommit !== right.sourceCommit) ||
      (left.packageId && right.packageId && left.packageId !== right.packageId)
    );
  }

  private async refreshActive(): Promise<BuildIdentity | null> {
    const active = await this.workerIdentity(
      navigator.serviceWorker.controller || this.registration?.active,
    );
    if (active && !this.differs(active, this.state.running))
      this.publish({
        running: { ...this.state.running, packageId: active.packageId },
      });
    return active;
  }

  private async refreshWaiting(): Promise<void> {
    const worker = this.registration?.waiting;
    if (!worker) return;
    const available = await this.workerIdentity(worker);
    if (!available) return;
    if (
      !this.differs(available, this.state.running) &&
      this.state.running.packageId
    )
      return;
    this.publish({
      phase: "ready",
      available,
      message:
        "Update bereit. Beim Neustart werden zuerst alle Spielstände gesichert.",
    });
  }

  apply(): Promise<void> {
    if (this.applying) return this.applying;
    this.applying = this.applyNow().finally(() => {
      this.applying = null;
    });
    return this.applying;
  }

  private async applyNow(): Promise<void> {
    try {
      const worker = this.registration?.waiting;
      const target = this.state.available?.packageId;
      if (!worker || !target)
        throw new Error(
          "Es steht noch kein vollständig geprüftes Update bereit.",
        );
      this.publish({
        phase: "preparing",
        message: "Geöffnete Spielfenster und Speicherung werden geprüft …",
      });
      const token = crypto.randomUUID();
      const reply = await message(
        worker,
        { type: "mhc-update-apply", token, targetPackageId: target },
        60000,
      );
      if (!reply.ok) {
        this.publish({
          phase: "blocked",
          message:
            typeof reply.error === "string"
              ? reply.error
              : "Bitte andere Spielfenster schließen und den Neustart erneut versuchen.",
        });
        return;
      }
      await this.controllerChanged();
    } catch (error) {
      this.fail(error);
    }
  }

  private async quiesce(): Promise<void> {
    if (this.stopped) return;
    if (this.shutdownTask) return this.shutdownTask;
    if (!this.shutdown && this.runtimeRequested)
      throw new Error(
        "Dieses Spielfenster kann noch nicht sicher beendet werden.",
      );
    this.shutdownTask = (async () => {
      if (this.shutdown) await this.shutdown();
      this.stopped = true;
    })();
    try {
      await this.shutdownTask;
    } finally {
      this.shutdownTask = null;
    }
  }

  private async receive(event: MessageEvent): Promise<void> {
    const data: unknown = event.data;
    if (!data || typeof data !== "object") return;
    const row = data as Record<string, unknown>;
    if (row.protocol !== protocol) return;
    if (row.type === "mhc-update-activated") {
      await this.controllerChanged();
      return;
    }
    if (row.type === "mhc-update-aborted") {
      if (
        row.targetPackageId === this.preparedTarget ||
        row.token === this.probed?.token
      ) {
        this.publish({
          phase: "blocked",
          message: `${typeof row.error === "string" ? row.error : "Der Neustart wurde angehalten."}${this.stopped ? " Dieses Fenster ist sicher angehalten. Du kannst den Neustart erneut versuchen oder den gespeicherten Stand öffnen." : ""}`,
        });
      }
      return;
    }
    if (
      ![
        "mhc-update-probe",
        "mhc-update-prepare",
        "mhc-update-cache-proof",
      ].includes(String(row.type))
    )
      return;
    const port = event.ports[0];
    if (
      !port ||
      typeof row.token !== "string" ||
      typeof row.targetPackageId !== "string"
    )
      return;
    const reply = (ok: boolean, error?: string) =>
      port.postMessage({
        ok,
        error,
        protocol,
        token: row.token,
        targetPackageId: row.targetPackageId,
        running: { ...this.state.running },
      });
    if (row.type === "mhc-update-cache-proof") {
      reply(this.state.running.packageId === row.targetPackageId);
      return;
    }
    if (row.type === "mhc-update-probe") {
      const waiting = await this.workerIdentity(this.registration?.waiting);
      if (waiting?.packageId !== row.targetPackageId) {
        reply(
          false,
          "Das bereitstehende Update hat sich geändert. Bitte erneut prüfen.",
        );
        return;
      }
      this.probed = { token: row.token, target: row.targetPackageId };
      reply(
        !this.runtimeRequested || !!this.shutdown,
        "Dieses Spielfenster startet noch. Bitte kurz warten und erneut versuchen.",
      );
      return;
    }
    if (
      this.probed?.token !== row.token ||
      this.probed.target !== row.targetPackageId
    ) {
      reply(
        false,
        "Die Neustart-Freigabe ist nicht mehr gültig. Bitte erneut versuchen.",
      );
      return;
    }
    try {
      this.publish({
        phase: "preparing",
        message: "Pochis Spielstand wird vor dem Update gesichert …",
      });
      await this.quiesce();
      this.preparedTarget = row.targetPackageId;
      this.publish({
        phase: "applying",
        message: "Spielstand gesichert. Die neue Version wird geöffnet …",
      });
      reply(true);
    } catch (error) {
      const detail =
        error instanceof Error
          ? error.message
          : "Die Speicherung ist nicht bestätigt.";
      this.publish({
        phase: "blocked",
        message: `Neustart angehalten: ${detail}`,
      });
      reply(false, `Ein Spielstand konnte nicht gesichert werden: ${detail}`);
    }
  }

  private async controllerChanged(): Promise<void> {
    const active = await this.workerIdentity(
      navigator.serviceWorker.controller,
    );
    if (!active) return;
    if (
      this.preparedTarget === active.packageId ||
      (this.migrationSource && active.sourceCommit === this.migrationSource)
    ) {
      this.navigate();
      return;
    }
    if (this.differs(active, this.state.running)) {
      try {
        await this.quiesce();
        this.navigate();
      } catch (error) {
        this.fail(error);
      }
    } else await this.refreshActive();
  }

  private navigate(): void {
    if (this.navigating) return;
    this.navigating = true;
    if (this.migrationSource) location.replace(this.root.href);
    else location.reload();
  }

  async restartCurrent(): Promise<void> {
    try {
      await this.quiesce();
      this.navigate();
    } catch (error) {
      this.fail(error);
    }
  }

  private async migrateLegacyInstallation(): Promise<void> {
    const initial = await this.workerIdentity(
      navigator.serviceWorker.controller || this.registration?.active,
    );
    if (initial) {
      // A migrated installation already has its manual update owner. Opening an
      // old migration link must not turn later updates back into automatic ones.
      this.navigate();
      return;
    }
    this.publish({
      phase: "checking",
      message: "Die erste Update-Einrichtung wird automatisch vorbereitet …",
    });
    // This explicit migration entry is the sole one-time automatic network check.
    await this.downloadUnderGate();
    for (;;) {
      const active = await this.workerIdentity(
        navigator.serviceWorker.controller || this.registration?.active,
      );
      if (active?.sourceCommit === this.migrationSource) {
        this.navigate();
        return;
      }
      await this.refreshWaiting();
      if (this.state.available?.sourceCommit !== this.migrationSource)
        throw new Error(
          "Die neue Version steht noch nicht vollständig bereit. Bitte später erneut öffnen.",
        );
      await this.apply();
      if (this.navigating) return;
      this.publish({
        phase: "blocked",
        message: `${this.state.message} Dieses Einrichtungsfenster offen lassen; sobald die alten Fenster geschlossen sind, geht es automatisch weiter.`,
      });
      // Retry only the local handoff of the already verified worker, not downloads.
      await new Promise<void>((resolve) => setTimeout(resolve, 2500));
    }
  }

  private fail(error: unknown): void {
    this.publish({
      phase: "error",
      message:
        error instanceof Error
          ? error.message
          : "Das Update ist gerade nicht verfügbar. Die bisherige Version bleibt erhalten.",
    });
  }
}
