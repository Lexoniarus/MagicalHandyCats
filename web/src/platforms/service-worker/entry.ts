import { ApplicationCache } from "./application-cache.ts";
import { browserEnvironment } from "./browser-environment.ts";
import type { WorkerConfiguration } from "./ports.ts";
import { installUpdateProtocol } from "./update-coordinator.ts";

declare const __MHC_WORKER_CONFIG__: WorkerConfiguration;

const environment = browserEnvironment(
  globalThis as unknown as ServiceWorkerGlobalScope,
  __MHC_WORKER_CONFIG__,
);
new ApplicationCache(environment).install();
installUpdateProtocol(environment);
