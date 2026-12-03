import type { WorkerConfiguration, WorkerEnvironment } from "./ports.ts";

/** The sole native service-worker adapter; tests supply the same narrow ports. */
export function browserEnvironment(
  worker: ServiceWorkerGlobalScope,
  configuration: WorkerConfiguration,
): WorkerEnvironment {
  return {
    root: new URL("./", worker.location.href),
    configuration,
    caches: worker.caches,
    clients: {
      matchAll: () =>
        worker.clients.matchAll({ type: "window", includeUncontrolled: true }),
      claim: () => worker.clients.claim(),
    },
    registration: worker.registration,
    locks: worker.navigator.locks,
    createChannel: () => new MessageChannel(),
    schedule: (callback, delay) => worker.setTimeout(callback, delay),
    cancel: (timer) => worker.clearTimeout(timer),
    skipWaiting: () => worker.skipWaiting(),
    fetch: worker.fetch.bind(worker),
    cryptography: worker.crypto,
    onMessage: (listener) =>
      worker.addEventListener("message", (event) =>
        listener({
          data: event.data,
          ports: event.ports,
          source:
            event.source && "url" in event.source
              ? { url: event.source.url }
              : null,
          waitUntil: (promise) => event.waitUntil(promise),
        }),
      ),
    onActivate: (listener) => worker.addEventListener("activate", listener),
    onInstall: (listener) => worker.addEventListener("install", listener),
    onFetch: (listener) => worker.addEventListener("fetch", listener),
  };
}
