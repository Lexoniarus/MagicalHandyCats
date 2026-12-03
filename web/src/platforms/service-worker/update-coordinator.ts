import {
  inScope,
  packageIdentity,
  record,
  UPDATE_PROTOCOL,
  type UpdateMessageEvent,
  type UpdateResult,
  type WorkerEnvironment,
} from "./ports.ts";
import { CachePruner } from "./cache-pruner.ts";
import { ScopedWindows } from "./scoped-windows.ts";

/** Owns one all-window, durably stopped activation handoff. */
export class UpdateCoordinator {
  private readonly windows: ScopedWindows;
  private readonly pruner: CachePruner;
  private readonly activation: Promise<void>;
  private activated: () => void = () => {};
  private applying = false;

  constructor(private readonly environment: WorkerEnvironment) {
    this.windows = new ScopedWindows(environment);
    this.pruner = new CachePruner(environment, this.windows);
    this.activation = new Promise((resolve) => {
      this.activated = resolve;
    });
  }

  install(): void {
    this.environment.onMessage(this.receive);
    this.environment.onActivate((event) => event.waitUntil(this.activate()));
  }

  private async activate(): Promise<void> {
    await this.environment.clients.claim();
    for (const client of await this.windows.list()) {
      client.postMessage({
        type: "mhc-update-activated",
        protocol: UPDATE_PROTOCOL,
        identity: this.environment.configuration.identity,
      });
    }
    this.activated();
  }

  private replaced(): UpdateResult {
    return {
      ok: false,
      error: "Das bereitstehende Update wurde ersetzt. Bitte erneut prüfen.",
    };
  }

  private async handoff(token: string): Promise<UpdateResult> {
    const environment = this.environment;
    if (!(await this.windows.targetStillWaiting())) return this.replaced();
    const original = await this.windows.list();
    // Probe everyone before any window stops its running session.
    const probes = await Promise.all(
      original.map((client) =>
        this.windows.ask(client, "mhc-update-probe", token, 5000),
      ),
    );
    const unknown = probes.find((reply) => !reply.ok);
    if (unknown) return unknown;
    const prepared = await Promise.all(
      original.map((client) =>
        this.windows.ask(client, "mhc-update-prepare", token, 30000),
      ),
    );
    const refused = prepared.find((reply) => !reply.ok);
    if (refused) return refused;
    const known = new Set(original.map((client) => client.id));
    const locks = environment.locks;
    if (!locks)
      return {
        ok: false,
        error: "Ein sicherer Neustart ist gerade nicht möglich.",
      };
    return locks.request(
      "mhc:writer",
      { ifAvailable: true },
      async (writer) => {
        if (!writer)
          return {
            ok: false,
            error:
              "Ein anderes Fenster verwendet noch den Spielstand. Bitte schließen.",
          };
        if (
          (await this.windows.list()).some((client) => !known.has(client.id))
        ) {
          return {
            ok: false,
            error:
              "Ein neues Spielfenster wurde geöffnet. Bitte den Neustart erneut bestätigen.",
          };
        }
        if (!(await this.windows.targetStillWaiting())) return this.replaced();
        const previous = probes
          .map((reply) => reply.running?.packageId)
          .find(
            (id) =>
              packageIdentity(id) &&
              id !== environment.configuration.identity.packageId,
          );
        if (previous) {
          const cache = await environment.caches.open(
            environment.configuration.cacheName,
          );
          await cache.put(
            new URL("__mhc_cache_owner__", environment.root).href,
            new Response(
              JSON.stringify({
                product: "magical-handy-cats",
                scope: environment.root.href,
                packageId: environment.configuration.identity.packageId,
                previousId: previous,
              }),
              { headers: { "Content-Type": "application/json" } },
            ),
          );
        }
        // A replacement may arrive during the final awaited ownership write.
        if (!(await this.windows.targetStillWaiting())) return this.replaced();
        await environment.skipWaiting();
        await this.activation;
        return { ok: true };
      },
    );
  }

  private async notifyFailure(
    result: UpdateResult,
    token: string,
  ): Promise<void> {
    if (result.ok) return;
    for (const client of await this.windows.list()) {
      client.postMessage({
        type: "mhc-update-aborted",
        protocol: UPDATE_PROTOCOL,
        token,
        targetPackageId: this.environment.configuration.identity.packageId,
        error: result.error,
      });
    }
  }

  private async apply(token: string): Promise<UpdateResult> {
    const environment = this.environment;
    try {
      const locks = environment.locks;
      if (!locks)
        throw new Error("Ein sicherer Neustart ist gerade nicht möglich.");
      const result = await locks.request(
        `mhc:update:${environment.root.pathname}`,
        { ifAvailable: true },
        (lock): Promise<UpdateResult> | UpdateResult =>
          lock
            ? this.handoff(token)
            : {
                ok: false,
                error:
                  "Ein Spielfenster startet gerade. Bitte kurz warten und erneut versuchen.",
              },
      );
      await this.notifyFailure(result, token);
      return result;
    } catch (error) {
      const result = {
        ok: false,
        error:
          error instanceof Error
            ? error.message
            : "Der Neustart wurde abgebrochen.",
      };
      await this.notifyFailure(result, token);
      return result;
    } finally {
      this.applying = false;
    }
  }

  private readonly receive = (event: UpdateMessageEvent): void => {
    const data = record(event.data);
    const port = event.ports[0];
    if (!port || !data) return;
    const identity = this.environment.configuration.identity;
    if (data.type === "mhc-update-status") {
      port.postMessage({ ok: true, protocol: UPDATE_PROTOCOL, identity });
      return;
    }
    if (data.type !== "mhc-update-apply" && data.type !== "mhc-update-prune")
      return;
    if (
      !event.source ||
      !inScope(new URL(event.source.url), this.environment.root)
    )
      return;
    const reply = (result: UpdateResult): void =>
      port.postMessage({
        ...result,
        protocol: UPDATE_PROTOCOL,
        token: data.token,
        targetPackageId: identity.packageId,
      });
    if (data.type === "mhc-update-prune") {
      if (typeof data.token !== "string" || !this.environment.locks) return;
      event.waitUntil(
        this.pruner
          .prune(data.token, this.applying)
          .then(reply)
          .catch(() => reply({ ok: true, skipped: true })),
      );
      return;
    }
    if (
      data.targetPackageId !== identity.packageId ||
      typeof data.token !== "string" ||
      !/^[a-zA-Z0-9-]{16,80}$/.test(data.token)
    ) {
      reply({
        ok: false,
        error:
          "Das bereitstehende Update hat sich geändert. Bitte erneut prüfen.",
      });
      return;
    }
    if (this.applying || !this.environment.locks) {
      reply({
        ok: false,
        error:
          "Ein sicherer Neustart ist gerade nicht möglich. Bitte alle Spielfenster schließen.",
      });
      return;
    }
    this.applying = true;
    event.waitUntil(this.apply(data.token).then(reply));
  };
}

export function installUpdateProtocol(
  environment: WorkerEnvironment,
): UpdateCoordinator {
  const coordinator = new UpdateCoordinator(environment);
  coordinator.install();
  return coordinator;
}
