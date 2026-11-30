import { CatRoomClient } from "./bridge/CatRoomClient";
import { AssetCatalog } from "./room/AssetCatalog";
import { CatFrontend } from "./ui/CatFrontend";
import { BrowserUpdates } from "./platforms/browser/BrowserUpdates";
import { UpdateControls } from "./ui/UpdateControls";
import { startupDeadline } from "./ui/StartupDeadline";
import { button, element, paragraph } from "./ui/dom";
import "./styles.css";

async function start(): Promise<void> {
  const host = document.querySelector<HTMLElement>("#app");
  if (!host) throw new Error("Missing application host");
  const migration = Boolean(document.querySelector('meta[name="mhc-upgrade"]'));
  const updates = new BrowserUpdates();
  const updateControls = new UpdateControls(updates, true);
  host.before(updateControls.element);
  document.body.classList.add("has-update-controls");
  const measureUpdates = () => {
    document.documentElement.style.setProperty(
      "--update-controls-height",
      `${updateControls.element.getBoundingClientRect().height}px`,
    );
  };
  new ResizeObserver(measureUpdates).observe(updateControls.element);
  measureUpdates();
  const boot = element("section", "boot-progress");
  boot.setAttribute("role", "status");
  boot.setAttribute("aria-live", "polite");
  const progress = paragraph("App-Version wird ermittelt …");
  boot.append(
    element(
      "h1",
      "",
      migration
        ? "Pochis Update wird eingerichtet"
        : "Pochis Zimmer wird vorbereitet",
    ),
    progress,
  );
  host.inert = false;
  host.classList.add("runtime-starting");
  host.replaceChildren(boot);
  let client: CatRoomClient | null = null;
  updates.subscribe((state) => {
    if (!client) progress.textContent = state.message;
  });
  let frontend: CatFrontend | null = null;
  let runtimeQuiesced = false;
  let unsubscribeStartup: (() => void) | undefined;
  try {
    // The migration entry never opens the runtime under an older controller.
    if (!(await updates.initialize())) return;
    if (migration) return;
    progress.textContent = "Katzengrafiken werden geladen …";
    const assets = await startupDeadline("assets", AssetCatalog.load());
    assets.configureChrome(updateControls.element);
    client = new CatRoomClient();
    unsubscribeStartup = client.subscribeStartup((state) => {
      progress.textContent = state.message;
      boot.dataset.phase = state.phase;
    });
    updates.attachShutdown(async () => {
      await client!.shutdownForUpdate();
      runtimeQuiesced = true;
      frontend?.destroy();
      frontend = null;
      host.inert = true;
      host.replaceChildren(
        paragraph(
          "Dein Spielstand ist gesichert. Dieses Zimmer ist für den Neustart angehalten. Die Updateanzeige bleibt erreichbar.",
          "boot-message",
        ),
      );
    });
    progress.textContent =
      "Spielstand und Katzensitzung werden sicher geladen …";
    if (!(await updates.runRuntimeStart(() => client!.start()))) return;
    unsubscribeStartup();
    progress.textContent = "Das Katzenzimmer wird gezeichnet …";
    frontend = new CatFrontend(host, client, assets, updates);
    frontend.observeInput(updateControls.element);
    host.append(boot);
    await startupDeadline("renderer", frontend.initialize());
    if (runtimeQuiesced) return;
    boot.remove();
    host.classList.remove("runtime-starting");
    host.removeAttribute("aria-busy");
    host.inert = false;
  } catch (error) {
    unsubscribeStartup?.();
    if (runtimeQuiesced) return;
    frontend?.destroy();
    frontend = null;
    if (!client) updates.attachShutdown(async () => undefined);
    const panel = element("section", "boot-error");
    panel.append(
      element("h1", "", "Pochi braucht noch einen Moment"),
      paragraph(
        error instanceof Error
          ? error.message
          : "Das Zimmer konnte nicht gestartet werden.",
      ),
      paragraph("App-Version und Updates bleiben oben erreichbar."),
      button("Erneut versuchen", () => {
        if (client && !client.started) client.reloadAfterStartupFailure();
        else void updates.restartCurrent().catch(() => undefined);
      }),
    );
    if (client?.pendingStartupRecovery)
      panel.append(
        paragraph(
          "Der letzte Vorgang konnte nicht sicher zugeordnet werden. Er wird nicht automatisch wiederholt. Du kannst den bestätigten Spielstand öffnen.",
        ),
        button("Gespeicherten Spielstand öffnen", () => client!.reloadSaved()),
      );
    host.replaceChildren(panel);
    host.classList.remove("runtime-starting");
    host.removeAttribute("aria-busy");
    host.inert = false;
  }
}

void start();
