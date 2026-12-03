import type { CatView, CommandReply } from "../../bridge/contracts.ts";
import type { WorkerRequest } from "./WorkerRequest.ts";
export type { WorkerRequest } from "./WorkerRequest.ts";
export interface QueuePorts {
  dispatch(request: WorkerRequest): Promise<CommandReply>;
  flush(): Promise<void>;
  releaseNetwork(): void;
}

/** Serialize commands and retain an applied reply across a failed browser flush. */
export class DurableCommandQueue {
  private chain = Promise.resolve();
  private phase:
    "python_save_pending" | "browser_flush_pending" | "uncertain" | null = null;
  private pending: CommandReply | null = null;
  private current: CatView | undefined;
  constructor(private ports: QueuePorts) {}
  execute(request: WorkerRequest): Promise<CommandReply> {
    const next = this.chain.then(() => this.run(request));
    this.chain = next.then(
      () => undefined,
      () => undefined,
    );
    return next;
  }
  private async run(request: WorkerRequest): Promise<CommandReply> {
    try {
      if (this.phase === "browser_flush_pending") {
        if (request.name !== "retry_save")
          return this.failure(
            request,
            "Bitte zuerst die ausstehende Speicherung wiederholen.",
          );
        await this.ports.flush();
        const retained = this.pending!;
        this.phase = null;
        this.pending = null;
        this.ports.releaseNetwork();
        return this.saved({
          ...retained,
          requestId: request.requestId,
          reconciledRequestId:
            retained.reconciledRequestId || retained.requestId,
        });
      }
      if (this.phase && request.name !== "retry_save")
        return this.failure(
          request,
          "Bitte zuerst den gespeicherten Stand prüfen und sichern.",
        );
      const previousId =
        this.pending?.reconciledRequestId || this.pending?.requestId;
      let reply = await this.ports.dispatch(request);
      if (previousId && request.name === "retry_save") {
        reply = { ...reply, reconciledRequestId: previousId };
      }
      this.current = reply.snapshot || this.current;
      if (
        reply.outcome === "persistence_pending" ||
        reply.outcome === "uncertain"
      ) {
        this.phase =
          reply.outcome === "uncertain" ? "uncertain" : "python_save_pending";
        this.pending = reply;
        return this.withPhase(reply);
      }
      this.pending = reply;
      this.phase = "browser_flush_pending";
      await this.ports.flush();
      this.phase = null;
      this.pending = null;
      this.ports.releaseNetwork();
      return this.saved(reply);
    } catch (error) {
      if (!this.phase && this.current) this.phase = "uncertain";
      return this.failure(
        request,
        error instanceof Error ? error.message : String(error),
      );
    }
  }
  private withPhase(reply: CommandReply): CommandReply {
    if (reply.snapshot) {
      this.current = {
        ...reply.snapshot,
        durability: {
          phase: this.phase || "ready",
          error: reply.error || null,
          pendingRequestId: this.pending?.requestId || reply.requestId,
        },
      };
      return { ...reply, snapshot: this.current };
    }
    return reply;
  }
  private saved(reply: CommandReply): CommandReply {
    if (reply.snapshot)
      this.current = {
        ...reply.snapshot,
        durability: { phase: "ready", error: null, pendingRequestId: null },
      };
    return { ...reply, snapshot: this.current, saved: true };
  }
  private failure(request: WorkerRequest, error: string): CommandReply {
    if (this.current)
      this.current = {
        ...this.current,
        durability: {
          phase: this.phase || "load_failed",
          error,
          pendingRequestId: this.pending?.requestId || request.requestId,
        },
      };
    return {
      protocol: "cat-room/v1",
      requestId: request.requestId,
      ok: false,
      outcome: this.phase ? "persistence_pending" : "rejected",
      saved: false,
      snapshot: this.current,
      error,
    };
  }
}
