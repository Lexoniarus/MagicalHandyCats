import { fetchVerified } from "./cache-integrity.ts";
import {
  inScope,
  type FetchEventPort,
  type WorkerEnvironment,
} from "./ports.ts";

/** Owns installation, sealed recovery fetches and the cache ownership marker. */
export class ApplicationCache {
  constructor(private readonly environment: WorkerEnvironment) {}

  install(): void {
    this.environment.onInstall((event) => event.waitUntil(this.populate()));
    this.environment.onFetch(this.receive);
  }

  private async populate(): Promise<void> {
    const { caches, configuration, root } = this.environment;
    const cache = await caches.open(configuration.cacheName);
    try {
      for (const [path, seal] of Object.entries(configuration.files)) {
        const url = new URL(path, root).href;
        const response = await fetchVerified(
          url,
          seal,
          this.environment.fetch,
          this.environment.cryptography,
        );
        await cache.put(url, response);
      }
      await cache.put(
        new URL("__mhc_cache_owner__", root).href,
        new Response(
          JSON.stringify({
            product: "magical-handy-cats",
            scope: root.href,
            packageId: configuration.identity.packageId,
          }),
          { headers: { "Content-Type": "application/json" } },
        ),
      );
    } catch (error) {
      await caches.delete(configuration.cacheName);
      throw error;
    }
  }

  private async response(path: string): Promise<Response> {
    const { caches, configuration, root } = this.environment;
    const cache = await caches.open(configuration.cacheName);
    const address = new URL(path, root).href;
    const cached = await cache.match(address);
    if (cached) return cached;
    const response = await fetchVerified(
      address,
      configuration.files[path],
      this.environment.fetch,
      this.environment.cryptography,
    );
    await cache.put(address, response.clone());
    return response;
  }

  private readonly receive = (event: FetchEventPort): void => {
    if (event.request.method !== "GET") return;
    const url = new URL(event.request.url);
    const { root, configuration } = this.environment;
    if (!inScope(url, root)) return;
    const path = url.pathname.slice(root.pathname.length) || "index.html";
    if (!Object.hasOwn(configuration.files, path)) return;
    event.respondWith(this.response(path));
  };
}
