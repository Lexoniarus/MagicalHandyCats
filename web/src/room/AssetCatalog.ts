import { record, values, wording, type Data } from "../ui/model";

export interface RuntimeAsset {
  url: string;
  width: number;
  height: number;
  anchor?: [number, number];
}
export interface RuntimeManifest {
  version: number;
  assets: Record<string, RuntimeAsset>;
  clips: Record<string, Data>;
  room: Data;
  scene: { width: number; height: number; floorTop: number };
  games: Record<string, Data>;
  care: Data;
}

/** Only published relative runtime files are exposed to the application. */
export class AssetCatalog {
  private constructor(
    readonly manifest: RuntimeManifest,
    readonly root: string,
  ) {}

  static async load(
    root = `${import.meta.env.BASE_URL}runtime-assets/`,
  ): Promise<AssetCatalog> {
    const response = await fetch(`${root}manifest.json`);
    if (!response.ok)
      throw new Error("Die Katzengrafiken konnten nicht geladen werden.");
    const data = (await response.json()) as RuntimeManifest;
    if (data.version !== 1 || !data.assets || !data.room || !data.clips) {
      throw new Error("Das Grafikpaket passt nicht zu dieser Version.");
    }
    return new AssetCatalog(data, root);
  }

  has(key: string): boolean {
    return Boolean(this.manifest.assets[key]);
  }

  url(key: string): string {
    const asset = this.manifest.assets[key];
    if (!asset) throw new Error(`Missing runtime asset: ${key}`);
    return new URL(asset.url, new URL(this.root, document.baseURI)).href;
  }

  image(key: string, label = "", className = ""): HTMLImageElement {
    const image = document.createElement("img");
    image.src = this.url(key);
    image.alt = label;
    image.className = className;
    image.draggable = false;
    return image;
  }

  gameKey(game: string, part: string): string {
    const entry = this.manifest.games[game] ?? {};
    const parts = record(entry.assets);
    const direct = wording(entry[part]) || wording(parts[part]);
    if (direct && this.has(direct)) return direct;
    const prefixes =
      game === "quiz"
        ? ["quiz-"]
        : game === "rock_paper_scissors"
          ? ["rps-"]
          : [""];
    const candidates = [
      `games.${game}.${part}`,
      ...prefixes.map((p) => `games.${game}.${p}${part}`),
    ];
    const found = candidates.find((key) => this.has(key));
    if (!found) throw new Error(`Missing ${game} illustration: ${part}`);
    return found;
  }

  gameImage(
    game: string,
    part: string,
    label = "",
    className = "",
  ): HTMLImageElement {
    return this.image(this.gameKey(game, part), label, className);
  }

  configureChrome(host: HTMLElement): void {
    const find = (names: string[]): string | undefined =>
      names.find((key) => this.has(key));
    for (const [variable, choices] of [
      [
        "--cat-pill",
        [
          "ui.secondary_button",
          "ui.button-blue",
          "ui.pill-blue",
          "ui.secondary",
          "ui.button",
        ],
      ],
      ["--cat-main-pill", ["ui.button"]],
      [
        "--cat-pill-pink",
        ["ui.active_button", "ui.button-pink", "ui.pill-pink", "ui.selected"],
      ],
      ["--cat-frame", ["ui.dialog", "ui.frame", "ui.frame-center"]],
      ["--cat-status", ["ui.status", "ui.status-strip"]],
      ["--cat-wish", ["ui.wish", "ui.wish-strip"]],
    ] as [string, string[]][]) {
      const key = find(choices);
      if (key) host.style.setProperty(variable, `url("${this.url(key)}")`);
    }
  }

  objects(): Data[] {
    return values(this.manifest.room.objects).map(record);
  }
}
