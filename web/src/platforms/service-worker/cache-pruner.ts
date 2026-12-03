import {
  inScope,
  record,
  type UpdateResult,
  type WorkerEnvironment,
} from "./ports.ts";
import { ScopedWindows } from "./scoped-windows.ts";

interface CacheOwner {
  readonly packageId: string;
  readonly previousId?: string;
}

/** Deletes only proven own-scope caches under both startup and writer fences. */
export class CachePruner {
  constructor(
    private readonly environment: WorkerEnvironment,
    private readonly windows: ScopedWindows,
  ) {}

  private async owned(): Promise<
    readonly { name: string; owner: CacheOwner }[]
  > {
    const { caches, root } = this.environment;
    const ownerURL = new URL("__mhc_cache_owner__", root).href;
    const owned: { name: string; owner: CacheOwner }[] = [];
    for (const name of await caches.keys()) {
      if (!/^mhc-app-[a-f0-9]{64}$/.test(name)) continue;
      const cache = await caches.open(name);
      const marker = await cache.match(ownerURL);
      if (!marker) continue;
      let owner: Record<string, unknown> | null;
      try {
        owner = record(await marker.json());
      } catch {
        continue;
      }
      if (
        !owner ||
        owner.product !== "magical-handy-cats" ||
        owner.scope !== root.href ||
        typeof owner.packageId !== "string" ||
        name !== `mhc-app-${owner.packageId}`
      )
        continue;
      // Same-ID caches can contain another scope. Never prune mixed caches.
      if (
        (await cache.keys()).some(
          (request) => !inScope(new URL(request.url), root),
        )
      )
        continue;
      owned.push({
        name,
        owner: {
          packageId: owner.packageId,
          ...(typeof owner.previousId === "string"
            ? { previousId: owner.previousId }
            : {}),
        },
      });
    }
    return owned;
  }

  async prune(token: string, applying: boolean): Promise<UpdateResult> {
    const environment = this.environment;
    const locks = environment.locks;
    if (
      applying ||
      environment.registration.installing ||
      environment.registration.waiting ||
      !locks
    )
      return { ok: true, skipped: true };
    return locks.request(
      `mhc:update:${environment.root.pathname}`,
      { ifAvailable: true },
      async (gate) => {
        if (!gate) return { ok: true, skipped: true };
        const original = await this.windows.list();
        const proof = await Promise.all(
          original.map((client) =>
            this.windows.ask(client, "mhc-update-cache-proof", token, 5000),
          ),
        );
        if (
          proof.some(
            (reply) =>
              !reply.ok ||
              reply.running?.packageId !==
                environment.configuration.identity.packageId,
          )
        )
          return { ok: true, skipped: true };
        const known = new Set(original.map((client) => client.id));
        return locks.request(
          "mhc:writer",
          { ifAvailable: true },
          async (writer) => {
            const stable = async (): Promise<boolean> =>
              !environment.registration.installing &&
              !environment.registration.waiting &&
              !(await this.windows.list()).some(
                (client) => !known.has(client.id),
              );
            if (!writer || !(await stable()))
              return { ok: true, skipped: true };
            const owned = await this.owned();
            const current = owned.find(
              (entry) => entry.name === environment.configuration.cacheName,
            );
            if (!current) return { ok: true, skipped: true };
            const previous =
              owned.find(
                (entry) => entry.owner.packageId === current.owner.previousId,
              ) ||
              owned
                .filter(
                  (entry) => entry.name !== environment.configuration.cacheName,
                )
                .at(-1);
            const keep = new Set([
              environment.configuration.cacheName,
              previous?.name,
            ]);
            let deleted = 0;
            for (const entry of owned) {
              if (keep.has(entry.name)) continue;
              if (!(await stable()))
                return { ok: true, skipped: true, deleted };
              if (await environment.caches.delete(entry.name)) deleted++;
            }
            return { ok: true, deleted };
          },
        );
      },
    );
  }
}
