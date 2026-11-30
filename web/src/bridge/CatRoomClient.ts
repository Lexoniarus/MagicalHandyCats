import type { CatView, CommandReply, JsonObject } from "./contracts";
import { WriterLease } from "../platforms/browser/WriterLease";
import {
  STARTUP_MESSAGES,
  type StartupProgress,
  type StartupState,
} from "./StartupState";

export interface CatClientPlatform {
  createWorker(): Worker;
  runtimeRoot(): string;
  startupTimeoutMilliseconds: number;
}

const browserPlatform: CatClientPlatform = {
  createWorker: () =>
    new Worker(
      new URL("../platforms/browser/python.worker.ts", import.meta.url),
      { type: "module", name: "MagicalHandyCats" },
    ),
  runtimeRoot: () => new URL(import.meta.env.BASE_URL, document.baseURI).href,
  startupTimeoutMilliseconds: 120_000,
};

/** One transport and lifecycle owner; no domain progression is calculated here. */
export class CatRoomClient {
  private worker: Worker | null = null;
  private listeners = new Set<(view: CatView) => void>();
  private pending = new Map<
    string,
    {
      resolve: (reply: CommandReply) => void;
      reject: (reason: Error) => void;
      cancelTimeout?: () => void;
    }
  >();
  private readonly lease = new WriterLease();
  private installId = "";
  private epoch = crypto.randomUUID();
  private timer: ReturnType<typeof setInterval> | null = null;
  private ticking = false;
  private blocked = false;
  private view: CatView | null = null;
  private chain: Promise<unknown> = Promise.resolve();
  private savedPending: { requestId: string; installationId: string } | null =
    null;
  private startPromise: Promise<void> | null = null;
  private shutdownPromise: Promise<void> | null = null;
  private stopping = false;
  private stopped = false;
  private lifecycle = new AbortController();
  private startupListeners = new Set<(state: StartupState) => void>();
  private startup: StartupState = {
    phase: "starting",
    message: STARTUP_MESSAGES.starting,
  };
  private initializationRequestId: string | null = null;
  private initialized = false;
  private runtimeStarted = false;

  constructor(private platform: CatClientPlatform = browserPlatform) {}

  subscribeStartup(listener: (state: StartupState) => void): () => void {
    this.startupListeners.add(listener);
    listener({ ...this.startup });
    return () => this.startupListeners.delete(listener);
  }
  private reportStartup(state: StartupState): void {
    this.startup = state;
    for (const listener of this.startupListeners) listener({ ...state });
  }
  get latest(): CatView | null {
    return this.view;
  }
  get started(): boolean {
    return this.runtimeStarted;
  }
  get pendingStartupRecovery(): boolean {
    return !this.runtimeStarted && this.savedPending !== null;
  }
  reloadAfterStartupFailure(): void {
    if (this.runtimeStarted || this.stopped)
      throw new Error(
        "Die laufende Sitzung muss zuerst sicher angehalten werden.",
      );
    // This explicit retry destroys the document-lifetime fence. Preserve the
    // reconciliation journal; never translate it into an automatic update ACK.
    location.reload();
  }
  subscribe(listener: (view: CatView) => void): () => void {
    this.listeners.add(listener);
    if (this.view) listener(this.view);
    return () => this.listeners.delete(listener);
  }
  start(): Promise<void> {
    if (this.stopping || this.stopped)
      return Promise.reject(
        new Error("Die Sitzung wird für das Update angehalten."),
      );
    this.startPromise ??= this.startRuntime().catch((error) => {
      this.reportStartup({
        phase: "error",
        message:
          error instanceof Error ? error.message : STARTUP_MESSAGES.error,
      });
      throw error;
    });
    return this.startPromise;
  }
  private async startRuntime(): Promise<void> {
    await this.lease.acquire();
    this.installId =
      localStorage.getItem("mhc:installation") || crypto.randomUUID();
    localStorage.setItem("mhc:installation", this.installId);
    try {
      this.savedPending = JSON.parse(
        localStorage.getItem("mhc:pending") || "null",
      );
    } catch {
      throw new Error("Der letzte Vorgang konnte nicht gelesen werden.");
    }
    this.worker = this.platform.createWorker();
    this.worker.onmessage = (
      event: MessageEvent<CommandReply | StartupProgress>,
    ) => {
      const reply = event.data;
      if (reply.protocol === "cat-startup/v1") {
        if (!this.initialized && reply.phase in STARTUP_MESSAGES)
          this.reportStartup({
            phase: reply.phase,
            message: STARTUP_MESSAGES[reply.phase],
          });
        return;
      }
      if (reply.protocol !== "cat-room/v1") return;
      if (
        [reply.requestId, reply.reconciledRequestId].includes(
          this.initializationRequestId || "",
        ) &&
        reply.ok &&
        reply.saved &&
        reply.snapshot?.durability.phase === "ready"
      )
        this.initialized = true;
      if (reply.snapshot) this.publish(reply.snapshot);
      this.blocked =
        reply.outcome === "persistence_pending" ||
        reply.outcome === "uncertain";
      if (
        reply.saved &&
        (reply.ok || reply.outcome === "rejected") &&
        [reply.requestId, reply.reconciledRequestId].includes(
          this.savedPending?.requestId || "",
        )
      ) {
        localStorage.removeItem("mhc:pending");
        this.savedPending = null;
      }
      const request = this.pending.get(reply.requestId);
      if (request) {
        request.cancelTimeout?.();
        this.pending.delete(reply.requestId);
        request.resolve(reply);
      }
    };
    const workerFailed = (): void => {
      this.blocked = true;
      if (this.view)
        this.publish({
          ...this.view,
          durability: {
            phase: "load_failed",
            error: "Die Sitzung wurde unterbrochen. Bitte neu laden.",
            pendingRequestId: this.savedPending?.requestId || null,
          },
        });
      for (const request of this.pending.values()) {
        request.cancelTimeout?.();
        request.reject(
          new Error("Die Sitzung wurde unterbrochen. Bitte neu laden."),
        );
      }
      this.pending.clear();
    };
    this.worker.onerror = workerFailed;
    this.worker.onmessageerror = workerFailed;
    const initialized = await this.send(
      "initialize",
      {
        root: this.platform.runtimeRoot(),
      },
      this.platform.startupTimeoutMilliseconds,
    );
    if (
      !initialized.ok ||
      !initialized.saved ||
      initialized.snapshot?.durability.phase !== "ready"
    )
      throw new Error(initialized.error || "Start fehlgeschlagen.");
    if (this.savedPending) {
      this.reportStartup({
        phase: "reconciling",
        message: STARTUP_MESSAGES.reconciling,
      });
      const recovered = await this.send(
        "reconcile",
        {
          key: `${this.savedPending.installationId}:${this.savedPending.requestId}`,
        },
        this.platform.startupTimeoutMilliseconds,
      );
      if (
        recovered.ok &&
        recovered.saved &&
        recovered.snapshot?.durability.phase === "ready"
      ) {
        localStorage.removeItem("mhc:pending");
        this.savedPending = null;
      } else
        throw new Error(
          recovered.error ||
            "Der letzte Vorgang ist noch ungeklärt. Du kannst den bestätigten Spielstand öffnen, ohne die Aktion zu wiederholen.",
        );
    }
    this.runtimeStarted = true;
    document.addEventListener(
      "visibilitychange",
      () => {
        if (this.stopping || this.stopped) return;
        void this.command(document.hidden ? "suspend" : "resume").catch(
          () => undefined,
        );
      },
      { signal: this.lifecycle.signal },
    );
    this.startPolling();
    window.addEventListener(
      "pagehide",
      () => {
        this.stopPolling();
        if (this.stopping || this.stopped) return;
        void this.command("suspend").catch(() => undefined);
      },
      { signal: this.lifecycle.signal },
    );
    this.reportStartup({ phase: "ready", message: STARTUP_MESSAGES.ready });
    window.addEventListener(
      "pageshow",
      (event) => {
        if (event.persisted) location.reload();
      },
      { signal: this.lifecycle.signal },
    );
  }
  private startPolling(): void {
    if (
      this.timer ||
      this.stopping ||
      this.stopped ||
      !this.worker ||
      !this.runtimeStarted
    )
      return;
    this.timer = setInterval(() => {
      if (this.ticking || this.blocked || document.hidden || this.stopping)
        return;
      this.ticking = true;
      void this.command("tick")
        .catch(() => undefined)
        .finally(() => {
          this.ticking = false;
        });
    }, 250);
  }
  private stopPolling(): void {
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
  }
  command(name: string, args: JsonObject = {}): Promise<CommandReply> {
    if (this.stopping || this.stopped)
      return Promise.reject(
        new Error("Die Sitzung ist für das Update angehalten."),
      );
    return this.enqueue(name, args);
  }
  private enqueue(name: string, args: JsonObject = {}): Promise<CommandReply> {
    const run = async (): Promise<CommandReply> => {
      await this.lease.assertHeld();
      if (
        this.blocked &&
        !["retry_save", "snapshot", "resume"].includes(name)
      ) {
        throw new Error(
          "Bitte zuerst die ausstehende Speicherung wiederholen.",
        );
      }
      const reply = await this.send(name, args);
      if (!reply.ok)
        throw new Error(
          reply.error || "Die Aktion konnte nicht abgeschlossen werden.",
        );
      return reply;
    };
    const next = this.chain.then(run, run);
    this.chain = next.catch(() => undefined);
    return next;
  }
  shutdownForUpdate(): Promise<void> {
    if (this.stopped) return Promise.resolve();
    if (this.shutdownPromise) return this.shutdownPromise;
    this.stopping = true;
    this.stopPolling();
    const shutdown = async (): Promise<void> => {
      if (this.startPromise) {
        try {
          await this.startPromise;
        } catch (error) {
          if (this.worker && !this.initialized) throw error;
        }
      }
      // Every action admitted before the gate must finish or retain its
      // uncertain result before the final saved suspension can be requested.
      await this.chain;
      if (this.worker) {
        if (
          this.blocked ||
          this.savedPending ||
          !this.view ||
          this.view.durability.phase !== "ready"
        )
          throw new Error(
            "Bitte zuerst die ausstehende Speicherung abschließen.",
          );
        const reply = await this.enqueue("suspend");
        if (!reply.saved || reply.snapshot?.durability.phase !== "ready")
          throw new Error(
            "Der Spielstand konnte nicht bestätigt gesichert werden.",
          );
        this.worker.terminate();
        this.worker = null;
        this.runtimeStarted = false;
      }
      this.lifecycle.abort();
      await this.lease.release();
      this.stopped = true;
    };
    this.shutdownPromise = shutdown().catch((error) => {
      this.stopping = false;
      this.shutdownPromise = null;
      this.startPolling();
      throw error;
    });
    return this.shutdownPromise;
  }
  async retry(): Promise<void> {
    await this.command("retry_save");
    localStorage.removeItem("mhc:pending");
    this.savedPending = null;
    if (!document.hidden) await this.command("resume");
  }
  reloadSaved(): void {
    // Explicitly adopt the durable checkpoint; never replay an uncertain request.
    localStorage.removeItem("mhc:pending");
    location.reload();
  }
  private publish(view: CatView): void {
    this.view = view;
    for (const listener of this.listeners) listener(view);
  }
  private send(
    name: string,
    args: JsonObject,
    timeoutMilliseconds?: number,
  ): Promise<CommandReply> {
    const requestId = crypto.randomUUID();
    return new Promise((resolve, reject) => {
      if (!this.worker) {
        reject(new Error("Die Sitzung ist noch nicht bereit."));
        return;
      }
      const timeout =
        timeoutMilliseconds === undefined
          ? null
          : setTimeout(() => {
              this.pending.delete(requestId);
              this.blocked = true;
              reject(
                new Error(
                  `Der Start dauert zu lange. Letzter Schritt: ${this.startup.message} Bitte die Verbindung prüfen und erneut starten.`,
                ),
              );
            }, timeoutMilliseconds);
      this.pending.set(requestId, {
        resolve,
        reject,
        cancelTimeout:
          timeout === null ? undefined : () => clearTimeout(timeout),
      });
      if (name === "initialize") this.initializationRequestId = requestId;
      if (
        ![
          "initialize",
          "reconcile",
          "snapshot",
          "forecast",
          "tick",
          "suspend",
          "resume",
          "speech_ack",
          "item_inspected",
          "object_feedback_ack",
          "frontend_activity",
          "retry_save",
        ].includes(name)
      ) {
        this.savedPending = { requestId, installationId: this.installId };
        localStorage.setItem("mhc:pending", JSON.stringify(this.savedPending));
      }
      this.worker.postMessage({
        protocol: "cat-room/v1",
        requestId,
        installationId: this.installId,
        epoch: this.epoch,
        name,
        args,
      });
    });
  }
}
