import { CatRoomClient } from "./bridge/CatRoomClient.ts";
import { AssetCatalog } from "./room/AssetCatalog.ts";
import { CatFrontend } from "./ui/CatFrontend.ts";
import { BrowserUpdates } from "./platforms/browser/BrowserUpdates.ts";
import { UpdateControls } from "./ui/UpdateControls.ts";
import { StartupCoordinator } from "./startup/StartupCoordinator.ts";
import { StartupView } from "./startup/StartupView.ts";
import "./styles.css";

function composeApplication(): StartupCoordinator<AssetCatalog, CatRoomClient> {
  const host = document.querySelector<HTMLElement>("#app");
  if (!host) throw new Error("Missing application host");
  const updates = new BrowserUpdates();
  const controls = new UpdateControls(updates, true);
  host.before(controls.element);
  document.body.classList.add("has-update-controls");
  const measureUpdates = () =>
    document.documentElement.style.setProperty(
      "--update-controls-height",
      `${controls.element.getBoundingClientRect().height}px`,
    );
  new ResizeObserver(measureUpdates).observe(controls.element);
  measureUpdates();
  return new StartupCoordinator(
    updates,
    new StartupView(host),
    {
      async loadAssets() {
        const assets = await AssetCatalog.load();
        assets.configureChrome(controls.element);
        return assets;
      },
      createSession: () => new CatRoomClient(),
      createFrontend(client, assets) {
        const frontend = new CatFrontend(host, client, assets, updates);
        frontend.observeInput(controls.element);
        return frontend;
      },
    },
    Boolean(document.querySelector('meta[name="mhc-upgrade"]')),
  );
}

void composeApplication().start();
