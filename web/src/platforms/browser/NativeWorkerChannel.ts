import type { WorkerChannel } from "../../bridge/WorkerTransport.ts";
import type { WorkerRequest } from "./WorkerRequest.ts";

/** The native worker boundary is the only owner of browser event properties. */
export class NativeWorkerChannel implements WorkerChannel {
  constructor(private readonly worker: Worker) {}

  send(request: WorkerRequest): void {
    this.worker.postMessage(request);
  }

  subscribe(
    message: (data: unknown) => void,
    failure: (error: Error) => void,
  ): () => void {
    this.worker.onmessage = (event) => message(event.data);
    const failed = () =>
      failure(new Error("Die Sitzung wurde unterbrochen. Bitte neu laden."));
    this.worker.onerror = failed;
    this.worker.onmessageerror = failed;
    return () => {
      this.worker.onmessage = null;
      this.worker.onerror = null;
      this.worker.onmessageerror = null;
    };
  }

  close(): void {
    this.worker.terminate();
  }
}
