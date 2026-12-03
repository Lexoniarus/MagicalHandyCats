import type { CommandReply } from "./contracts.ts";
import type { StartupProgress } from "./StartupState.ts";
import type { WorkerRequest } from "../platforms/browser/WorkerRequest.ts";

export interface WorkerChannel {
  send(request: WorkerRequest): void;
  subscribe(
    message: (data: unknown) => void,
    failure: (error: Error) => void,
  ): () => void;
  close(): void;
}

export interface WorkerObserver {
  reply(value: CommandReply): void;
  progress(value: StartupProgress): void;
  failed(error: Error): void;
}

interface PendingRequest {
  resolve(value: CommandReply): void;
  reject(error: Error): void;
  cancelDeadline(): void;
}

/** Correlate transport replies; gameplay and save reconciliation belong to the client. */
export class WorkerTransport {
  private readonly pending = new Map<string, PendingRequest>();
  private readonly reconcilable = new Set<string>();
  private readonly unsubscribe: () => void;
  private closed = false;

  constructor(
    private readonly channel: WorkerChannel,
    private readonly observer: WorkerObserver,
  ) {
    this.unsubscribe = channel.subscribe(this.receive, this.fail);
  }

  request(
    request: WorkerRequest,
    timeout?: number,
    timeoutError?: () => Error,
  ): Promise<CommandReply> {
    if (this.closed)
      return Promise.reject(new Error("Die Sitzung ist beendet."));
    return new Promise((resolve, reject) => {
      const deadline =
        timeout === undefined
          ? undefined
          : setTimeout(() => {
              this.pending.delete(request.requestId);
              this.retainLateReply(request.requestId);
              const error =
                timeoutError?.() ?? new Error("Die Sitzung antwortet nicht.");
              this.observer.failed(error);
              reject(error);
            }, timeout);
      this.pending.set(request.requestId, {
        resolve,
        reject,
        cancelDeadline: () => clearTimeout(deadline),
      });
      try {
        this.channel.send(request);
      } catch (reason) {
        this.fail(reason instanceof Error ? reason : new Error(String(reason)));
      }
    });
  }

  close(): void {
    if (this.closed) return;
    this.closed = true;
    this.unsubscribe();
    this.rejectPending(new Error("Die Sitzung ist beendet."));
    this.reconcilable.clear();
    this.channel.close();
  }

  private receive = (data: unknown): void => {
    if (this.closed || !data || typeof data !== "object") return;
    const row = data as Record<string, unknown>;
    if (row.protocol === "cat-startup/v1" && typeof row.phase === "string") {
      this.observer.progress(data as StartupProgress);
      return;
    }
    if (row.protocol !== "cat-room/v1" || typeof row.requestId !== "string")
      return;
    const reply = data as CommandReply;
    const pending = this.pending.get(reply.requestId);
    if (!pending && !this.reconcilable.has(reply.requestId)) return;
    this.reconcilable.delete(reply.requestId);
    this.observer.reply(reply);
    if (!pending) return;
    pending.cancelDeadline();
    this.pending.delete(reply.requestId);
    pending.resolve(reply);
  };

  private fail = (error: Error): void => {
    if (this.closed) return;
    for (const requestId of this.pending.keys())
      this.retainLateReply(requestId);
    this.rejectPending(error);
    this.observer.failed(error);
  };

  private retainLateReply(requestId: string): void {
    this.reconcilable.add(requestId);
    if (this.reconcilable.size > 256)
      this.reconcilable.delete(this.reconcilable.values().next().value!);
  }

  private rejectPending(error: Error): void {
    for (const request of this.pending.values()) {
      request.cancelDeadline();
      request.reject(error);
    }
    this.pending.clear();
  }
}
