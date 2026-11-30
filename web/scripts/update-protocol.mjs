/** The waiting worker owns the all-window handoff; pages own durable shutdown. */
export function installUpdateProtocol() {
  const protocol = "mhc-update/v1";
  const scopeLock = `mhc:update:${ROOT.pathname}`;
  let activated;
  const activation = new Promise((resolve) => {
    activated = resolve;
  });
  let applying = false;
  const ownerURL = new URL("__mhc_cache_owner__", ROOT).href;
  const packageId = (value) =>
    typeof value === "string" && /^[a-f0-9]{64}$/.test(value);

  const windows = async () =>
    (
      await self.clients.matchAll({
        type: "window",
        includeUncontrolled: true,
      })
    ).filter((client) => {
      const url = new URL(client.url);
      return (
        url.origin === ROOT.origin && url.pathname.startsWith(ROOT.pathname)
      );
    });

  const ask = (client, type, token, timeout) =>
    new Promise((resolve) => {
      const channel = new MessageChannel();
      const timer = setTimeout(() => {
        channel.port1.close();
        resolve({
          ok: false,
          error:
            "Ein Spielfenster antwortet nicht. Bitte schließen und erneut versuchen.",
        });
      }, timeout);
      channel.port1.onmessage = (event) => {
        clearTimeout(timer);
        channel.port1.close();
        const reply = event.data;
        resolve(
          reply?.protocol === protocol &&
            reply.token === token &&
            reply.targetPackageId === META.packageId
            ? reply
            : {
                ok: false,
                error:
                  "Ein älteres Spielfenster unterstützt den sicheren Neustart nicht. Bitte schließen.",
              },
        );
      };
      try {
        client.postMessage(
          { type, protocol, token, targetPackageId: META.packageId },
          [channel.port2],
        );
      } catch {
        clearTimeout(timer);
        channel.port1.close();
        resolve({
          ok: false,
          error: "Ein Spielfenster wurde unterbrochen. Bitte erneut versuchen.",
        });
      }
    });

  const handoff = async (token) => {
    if (!(await targetStillWaiting()))
      return {
        ok: false,
        error: "Das bereitstehende Update wurde ersetzt. Bitte erneut prüfen.",
      };
    const original = await windows();
    // Probe everyone before any window is asked to stop its running session.
    const probes = await Promise.all(
      original.map((client) => ask(client, "mhc-update-probe", token, 5000)),
    );
    const unknown = probes.find((reply) => !reply.ok);
    if (unknown) return unknown;
    const prepared = await Promise.all(
      original.map((client) => ask(client, "mhc-update-prepare", token, 30000)),
    );
    const refused = prepared.find((reply) => !reply.ok);
    if (refused) return refused;
    const known = new Set(original.map((client) => client.id));
    // The writer fence also covers old starters which do not know the scope gate.
    return self.navigator.locks.request(
      "mhc:writer",
      { ifAvailable: true },
      async (writer) => {
        if (!writer)
          return {
            ok: false,
            error:
              "Ein anderes Fenster verwendet noch den Spielstand. Bitte schließen.",
          };
        if ((await windows()).some((client) => !known.has(client.id))) {
          return {
            ok: false,
            error:
              "Ein neues Spielfenster wurde geöffnet. Bitte den Neustart erneut bestätigen.",
          };
        }
        if (!(await targetStillWaiting())) {
          return {
            ok: false,
            error:
              "Das bereitstehende Update wurde ersetzt. Bitte erneut prüfen.",
          };
        }
        const previous = probes
          .map((reply) => reply.running?.packageId)
          .find((id) => packageId(id) && id !== META.packageId);
        if (previous) {
          const cache = await caches.open(CACHE);
          await cache.put(
            ownerURL,
            new Response(
              JSON.stringify({
                product: "magical-handy-cats",
                scope: ROOT.href,
                packageId: META.packageId,
                previousId: previous,
              }),
              { headers: { "Content-Type": "application/json" } },
            ),
          );
        }
        // Downloads use the shared scope gate. Recheck after the final awaited
        // operation as native browser checks can also replace a waiting worker.
        if (!(await targetStillWaiting())) {
          return {
            ok: false,
            error:
              "Das bereitstehende Update wurde ersetzt. Bitte erneut prüfen.",
          };
        }
        await self.skipWaiting();
        await activation;
        return { ok: true };
      },
    );
  };

  const targetStillWaiting = async () => {
    if (self.registration.installing || !self.registration.waiting)
      return false;
    const worker = self.registration.waiting;
    return new Promise((resolve) => {
      const channel = new MessageChannel();
      const timer = setTimeout(() => {
        channel.port1.close();
        resolve(false);
      }, 2000);
      channel.port1.onmessage = (event) => {
        clearTimeout(timer);
        channel.port1.close();
        resolve(
          event.data?.protocol === protocol &&
            event.data.identity?.packageId === META.packageId &&
            self.registration.waiting === worker &&
            !self.registration.installing,
        );
      };
      try {
        worker.postMessage({ type: "mhc-update-status" }, [channel.port2]);
      } catch {
        clearTimeout(timer);
        channel.port1.close();
        resolve(false);
      }
    });
  };

  const prune = async (token) => {
    if (applying || self.registration.installing || self.registration.waiting)
      return { ok: true, skipped: true };
    return self.navigator.locks.request(
      scopeLock,
      { ifAvailable: true },
      async (gate) => {
        if (!gate) return { ok: true, skipped: true };
        const original = await windows();
        const proof = await Promise.all(
          original.map((client) =>
            ask(client, "mhc-update-cache-proof", token, 5000),
          ),
        );
        if (
          proof.some(
            (reply) => !reply.ok || reply.running?.packageId !== META.packageId,
          )
        )
          return { ok: true, skipped: true };
        const known = new Set(original.map((client) => client.id));
        return self.navigator.locks.request(
          "mhc:writer",
          { ifAvailable: true },
          async (writer) => {
            const stable = async () =>
              !self.registration.installing &&
              !self.registration.waiting &&
              !(await windows()).some((client) => !known.has(client.id));
            if (!writer || !(await stable()))
              return { ok: true, skipped: true };
            const owned = [];
            for (const name of await caches.keys()) {
              if (!/^mhc-app-[a-f0-9]{64}$/.test(name)) continue;
              const cache = await caches.open(name);
              const marker = await cache.match(ownerURL);
              if (!marker) continue;
              let owner;
              try {
                owner = await marker.json();
              } catch {
                continue;
              }
              if (
                owner.product !== "magical-handy-cats" ||
                owner.scope !== ROOT.href ||
                name !== `mhc-app-${owner.packageId}`
              )
                continue;
              // Same-ID caches can contain another scope: never prune mixed caches.
              if (
                (await cache.keys()).some((request) => {
                  const url = new URL(request.url);
                  return (
                    url.origin !== ROOT.origin ||
                    !url.pathname.startsWith(ROOT.pathname)
                  );
                })
              )
                continue;
              owned.push({ name, owner });
            }
            const current = owned.find((entry) => entry.name === CACHE);
            if (!current) return { ok: true, skipped: true };
            const previous =
              owned.find(
                (entry) => entry.owner.packageId === current.owner.previousId,
              ) || owned.filter((entry) => entry.name !== CACHE).at(-1);
            const keep = new Set([CACHE, previous?.name]);
            let deleted = 0;
            for (const entry of owned) {
              if (keep.has(entry.name)) continue;
              if (!(await stable()))
                return { ok: true, skipped: true, deleted };
              if (await caches.delete(entry.name)) deleted++;
            }
            return { ok: true, deleted };
          },
        );
      },
    );
  };

  const notifyFailure = async (result, token) => {
    if (result.ok) return;
    for (const client of await windows()) {
      client.postMessage({
        type: "mhc-update-aborted",
        protocol,
        token,
        targetPackageId: META.packageId,
        error: result.error,
      });
    }
  };

  self.addEventListener("message", (event) => {
    const data = event.data;
    const port = event.ports[0];
    if (!port || !data || typeof data !== "object") return;
    if (data.type === "mhc-update-status") {
      port.postMessage({ ok: true, protocol, identity: META });
      return;
    }
    if (!["mhc-update-apply", "mhc-update-prune"].includes(data.type)) return;
    const source = event.source;
    if (!source || !("url" in source)) return;
    const url = new URL(source.url);
    if (url.origin !== ROOT.origin || !url.pathname.startsWith(ROOT.pathname))
      return;
    const reply = (result) =>
      port.postMessage({
        ...result,
        protocol,
        token: data.token,
        targetPackageId: META.packageId,
      });
    if (data.type === "mhc-update-prune") {
      if (typeof data.token !== "string" || !self.navigator.locks) return;
      event.waitUntil(
        prune(data.token)
          .then(reply)
          .catch(() => reply({ ok: true, skipped: true })),
      );
      return;
    }
    if (
      data.targetPackageId !== META.packageId ||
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
    if (applying || !self.navigator.locks) {
      reply({
        ok: false,
        error:
          "Ein sicherer Neustart ist gerade nicht möglich. Bitte alle Spielfenster schließen.",
      });
      return;
    }
    applying = true;
    event.waitUntil(
      (async () => {
        try {
          const result = await self.navigator.locks.request(
            scopeLock,
            { ifAvailable: true },
            (lock) =>
              lock
                ? handoff(data.token)
                : {
                    ok: false,
                    error:
                      "Ein Spielfenster startet gerade. Bitte kurz warten und erneut versuchen.",
                  },
          );
          await notifyFailure(result, data.token);
          reply(result);
        } catch (error) {
          const result = {
            ok: false,
            error:
              error instanceof Error
                ? error.message
                : "Der Neustart wurde abgebrochen.",
          };
          await notifyFailure(result, data.token);
          reply(result);
        } finally {
          applying = false;
        }
      })(),
    );
  });

  self.addEventListener("activate", (event) =>
    event.waitUntil(
      (async () => {
        // Keep immutable previous caches: an uncooperative legacy document may still
        // hold old asset URLs. Their presence must never turn into mixed new bytes.
        await self.clients.claim();
        for (const client of await windows()) {
          client.postMessage({
            type: "mhc-update-activated",
            protocol,
            identity: META,
          });
        }
        activated();
      })(),
    ),
  );
}
