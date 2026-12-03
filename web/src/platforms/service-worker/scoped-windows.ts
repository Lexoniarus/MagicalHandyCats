import {
  inScope,
  record,
  UPDATE_PROTOCOL,
  type WindowPort,
  type WindowReply,
  type WorkerEnvironment,
} from "./ports.ts";

/** Owns scoped enumeration and correlated, bounded window exchanges. */
export class ScopedWindows {
  constructor(private readonly environment: WorkerEnvironment) {}

  async list(): Promise<readonly WindowPort[]> {
    return (await this.environment.clients.matchAll()).filter((client) =>
      inScope(new URL(client.url), this.environment.root),
    );
  }

  ask(
    client: WindowPort,
    type: string,
    token: string,
    timeout: number,
  ): Promise<WindowReply> {
    const environment = this.environment;
    return new Promise((resolve) => {
      const channel = environment.createChannel();
      const timer = environment.schedule(() => {
        channel.port1.close();
        resolve({
          ok: false,
          error:
            "Ein Spielfenster antwortet nicht. Bitte schließen und erneut versuchen.",
        });
      }, timeout);
      channel.port1.onmessage = (event: MessageEvent<unknown>) => {
        environment.cancel(timer);
        channel.port1.close();
        const reply = record(event.data);
        if (
          reply?.protocol !== UPDATE_PROTOCOL ||
          reply.token !== token ||
          reply.targetPackageId !==
            environment.configuration.identity.packageId ||
          typeof reply.ok !== "boolean"
        ) {
          resolve({
            ok: false,
            error:
              "Ein älteres Spielfenster unterstützt den sicheren Neustart nicht. Bitte schließen.",
          });
          return;
        }
        const running = record(reply.running);
        resolve({
          ok: reply.ok,
          ...(typeof reply.error === "string" ? { error: reply.error } : {}),
          ...(typeof running?.packageId === "string"
            ? { running: { packageId: running.packageId } }
            : {}),
        });
      };
      try {
        client.postMessage(
          {
            type,
            protocol: UPDATE_PROTOCOL,
            token,
            targetPackageId: environment.configuration.identity.packageId,
          },
          [channel.port2],
        );
      } catch {
        environment.cancel(timer);
        channel.port1.close();
        resolve({
          ok: false,
          error: "Ein Spielfenster wurde unterbrochen. Bitte erneut versuchen.",
        });
      }
    });
  }

  async targetStillWaiting(): Promise<boolean> {
    const environment = this.environment;
    if (
      environment.registration.installing ||
      !environment.registration.waiting
    )
      return false;
    const worker = environment.registration.waiting;
    return new Promise((resolve) => {
      const channel = environment.createChannel();
      const timer = environment.schedule(() => {
        channel.port1.close();
        resolve(false);
      }, 2000);
      channel.port1.onmessage = (event: MessageEvent<unknown>) => {
        environment.cancel(timer);
        channel.port1.close();
        const data = record(event.data);
        const identity = record(data?.identity);
        resolve(
          data?.protocol === UPDATE_PROTOCOL &&
            identity?.packageId ===
              environment.configuration.identity.packageId &&
            environment.registration.waiting === worker &&
            !environment.registration.installing,
        );
      };
      try {
        worker.postMessage({ type: "mhc-update-status" }, [channel.port2]);
      } catch {
        environment.cancel(timer);
        channel.port1.close();
        resolve(false);
      }
    });
  }
}
