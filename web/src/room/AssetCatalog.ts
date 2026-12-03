import { record, values, wording, type Data } from "../ui/model.ts";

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
  playbackProfiles?: Record<string, Data>;
  toyCarry?: Data;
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
    for (const name of [
      "square",
      "paw",
      "arrow_back",
      "arrow_next",
      "cat_play",
      "speech_body",
      "speech_tail",
      "history_frame",
      ...["cream", "blue"].flatMap((color) =>
        [
          "top_left",
          "top_middle",
          "top_right",
          "left",
          "right",
          "bottom",
          "bottom_left",
          "bottom_middle",
          "bottom_right",
          "fill",
        ].map((part) => `ear_${color}_${part}`),
      ),
    ]) {
      const key = `ui.${name}`;
      if (this.has(key))
        host.style.setProperty(
          `--cat-${name.replaceAll("_", "-")}`,
          `url("${this.url(key)}")`,
        );
    }
  }

  emote(name: string, className = "speech-emote"): HTMLImageElement | null {
    const key = `emotes.${name}`;
    return this.has(key) ? this.image(key, "Pochis Reaktion", className) : null;
  }

  objects(): Data[] {
    return values(this.manifest.room.objects).map(record);
  }
}
