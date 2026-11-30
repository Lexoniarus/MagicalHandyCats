import { CatRoomClient } from "./bridge/CatRoomClient";
import { AssetCatalog } from "./room/AssetCatalog";
import { CatFrontend } from "./ui/CatFrontend";
import { button, element, paragraph } from "./ui/dom";
import "./styles.css";

async function start(): Promise<void> {
  const host = document.querySelector<HTMLElement>("#app");
  if (!host) throw new Error("Missing application host");
  host.replaceChildren(
    paragraph("Pochi richtet ihr Zimmer ein …", "boot-message"),
  );
  try {
    const assets = await AssetCatalog.load();
    const client = new CatRoomClient();
    const frontend = new CatFrontend(host, client, assets);
    await frontend.initialize();
    await client.start();
  } catch (error) {
    const panel = element("section", "boot-error");
    panel.append(
      element("h1", "", "Pochi braucht noch einen Moment"),
      paragraph(
        error instanceof Error
          ? error.message
          : "Das Zimmer konnte nicht gestartet werden.",
      ),
      button("Erneut versuchen", () => location.reload()),
    );
    host.replaceChildren(panel);
  }
}

void start();
