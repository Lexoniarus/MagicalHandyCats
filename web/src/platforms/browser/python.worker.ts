/// <reference lib="webworker" />
import {
  DurableCommandQueue,
  type WorkerRequest,
} from "./DurableCommandQueue.ts";
import { PyodideRuntime } from "./PyodideRuntime.ts";
import type { StartupProgress } from "../../bridge/StartupState.ts";

const runtime = new PyodideRuntime((phase) =>
  self.postMessage({
    protocol: "cat-startup/v1",
    phase,
  } satisfies StartupProgress),
);
const commands = new DurableCommandQueue({
  dispatch: (request) => runtime.dispatch(request),
  flush: () => runtime.flush(),
  releaseNetwork: () => runtime.afterFlush(),
});
self.onmessage = (event: MessageEvent<WorkerRequest>) => {
  void commands.execute(event.data).then((reply) => self.postMessage(reply));
};
