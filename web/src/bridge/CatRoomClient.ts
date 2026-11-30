import type { CatView, CommandReply, JsonObject } from "./contracts";
import { WriterLease } from "../platforms/browser/WriterLease";

/** One transport and lifecycle owner; no domain progression is calculated here. */
export class CatRoomClient {
  private worker: Worker | null = null;
  private listeners = new Set<(view: CatView) => void>();
  private pending = new Map<
    string,
    { resolve: (reply: CommandReply) => void; reject: (reason: Error) => void }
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
  get latest(): CatView | null {
    return this.view;
  }
  subscribe(listener: (view: CatView) => void): () => void {
    this.listeners.add(listener);
    if (this.view) listener(this.view);
    return () => this.listeners.delete(listener);
  }
  async start(): Promise<void> {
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
    this.worker = new Worker(
      new URL("../platforms/browser/python.worker.ts", import.meta.url),
      { type: "module", name: "MagicalHandyCats" },
    );
    this.worker.onmessage = (event: MessageEvent<CommandReply>) => {
      const reply = event.data;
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
        this.pending.delete(reply.requestId);
        request.resolve(reply);
      }
    };
    this.worker.onerror = () => {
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
      for (const request of this.pending.values())
        request.reject(
          new Error("Die Sitzung wurde unterbrochen. Bitte neu laden."),
        );
      this.pending.clear();
    };
    const initialized = await this.send("initialize", {
      root: new URL(import.meta.env.BASE_URL, document.baseURI).href,
    });
    if (!initialized.ok)
      throw new Error(initialized.error || "Start fehlgeschlagen.");
    if (this.savedPending) {
      const recovered = await this.send("reconcile", {
        key: `${this.savedPending.installationId}:${this.savedPending.requestId}`,
      });
      if (recovered.ok && recovered.saved) {
        localStorage.removeItem("mhc:pending");
        this.savedPending = null;
      }
    }
    document.addEventListener("visibilitychange", () => {
      void this.command(document.hidden ? "suspend" : "resume").catch(
        () => undefined,
      );
    });
    this.timer = setInterval(() => {
      if (this.ticking || this.blocked || document.hidden) return;
      this.ticking = true;
      void this.command("tick")
        .catch(() => undefined)
        .finally(() => {
          this.ticking = false;
        });
    }, 250);
    window.addEventListener("pagehide", () => {
      if (this.timer) clearInterval(this.timer);
      void this.command("suspend").catch(() => undefined);
    });
    window.addEventListener("pageshow", (event) => {
      if (event.persisted) location.reload();
    });
    if ("serviceWorker" in navigator) {
      void navigator.serviceWorker.register(
        new URL("sw.js", new URL(import.meta.env.BASE_URL, document.baseURI)),
        { scope: "./" },
      );
    }
  }
  command(name: string, args: JsonObject = {}): Promise<CommandReply> {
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
  private send(name: string, args: JsonObject): Promise<CommandReply> {
    const requestId = crypto.randomUUID();
    return new Promise((resolve, reject) => {
      if (!this.worker) {
        reject(new Error("Die Sitzung ist noch nicht bereit."));
        return;
      }
      this.pending.set(requestId, { resolve, reject });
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
