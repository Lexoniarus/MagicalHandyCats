/** Detached JSON helpers; no domain state or reward calculation lives here. */
export type Data = Record<string, unknown>;

export function record(value: unknown): Data {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Data)
    : {};
}

export function values(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}

export function numeric(value: unknown, fallback = 0): number {
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}

export function wording(value: unknown, fallback = ""): string {
  return typeof value === "string" ? value : fallback;
}

export function pageItems<T>(
  items: readonly T[],
  page: number,
  size: number,
): T[] {
  const last = Math.max(0, Math.ceil(items.length / size) - 1);
  const bounded = Math.max(0, Math.min(last, page));
  return items.slice(bounded * size, (bounded + 1) * size);
}

/** Text pages preserve every word while avoiding fixed-height scrolling panels. */
export function textPages(text: string, limit = 330): string[] {
  const words = text.trim().split(/\s+/).filter(Boolean);
  const pages: string[] = [];
  let line = "";
  for (const word of words) {
    if (line && line.length + word.length + 1 > limit) {
      pages.push(line);
      line = word;
    } else line += `${line ? " " : ""}${word}`;
  }
  if (line) pages.push(line);
  return pages.length ? pages : [""];
}

export function containRoom(
  width: number,
  height: number,
): {
  scale: number;
  x: number;
  y: number;
  width: number;
  height: number;
} {
  const scale = Math.max(0, Math.min(width / 180, height / 320));
  return {
    scale,
    x: (width - 180 * scale) / 2,
    y: (height - 320 * scale) / 2,
    width: 180 * scale,
    height: 320 * scale,
  };
}

export function projectPoint(
  x: number,
  depth: number,
  elevation = 0,
): [number, number] {
  return [x, 188 + depth - elevation];
}

export function floorPoint(
  x: number,
  y: number,
): { x: number; depth: number } | null {
  const depth = y - 188;
  if (
    depth < 0 ||
    depth > 132 ||
    x < Math.max(0, 22 - depth) ||
    x > Math.min(180, 158 + depth)
  )
    return null;
  return { x, depth };
}

export function columnAt(x: number, width: number): number | null {
  if (x < 0 || x >= width || width <= 0) return null;
  return Math.min(6, Math.floor((x * 7) / width));
}

export const GAME_LABELS: Record<string, string> = {
  rock_paper_scissors: "Schere · Stein · Papier",
  tic_tac_toe: "Tic-Tac-Toe",
  blackjack: "Blackjack",
  connect_four: "Vier gewinnt",
  mastermind: "Mastermind",
  quiz: "Quiz",
};

export const COLOR_LABELS: Record<string, string> = {
  red: "Rot",
  yellow: "Gelb",
  blue: "Blau",
  green: "Grün",
  purple: "Violett",
  white: "Weiß",
};

export function cardAsset(card: unknown): string {
  if (card === null || card === undefined) return "cards.card_back";
  const value = record(card);
  const suit = wording(value.suit);
  const raw = wording(value.rank);
  const rank = /^\d$/.test(raw) ? raw.padStart(2, "0") : raw;
  if (
    !["clubs", "diamonds", "hearts", "spades"].includes(suit) ||
    ![
      "A",
      "02",
      "03",
      "04",
      "05",
      "06",
      "07",
      "08",
      "09",
      "10",
      "J",
      "Q",
      "K",
    ].includes(rank)
  ) {
    return "cards.card_back";
  }
  return `cards.card_${suit}_${rank}`;
}

export function cardLabel(card: unknown): string {
  if (!card) return "Verdeckte Karte";
  const value = record(card);
  const suits: Record<string, string> = {
    clubs: "Kreuz",
    diamonds: "Karo",
    hearts: "Herz",
    spades: "Pik",
  };
  return `${wording(value.rank).replace(/^0/, "")} ${suits[wording(value.suit)] ?? ""}`.trim();
}

/** Panel refresh keys deliberately omit live clocks and subpoint need decay. */
export function panelViewSignature(
  panel: string,
  value: unknown,
  selectedItem = "",
): string {
  const view = record(value),
    pet = record(view.pet),
    room = record(view.room);
  const objects = values(view.objects)
    .map(record)
    .map((item) => ({
      instance_id: item.instance_id,
      definition_id: item.definition_id,
      revision: item.revision,
      state: item.state,
      interaction_id: item.interaction_id,
    }));
  const moodlets = values(pet.moodlets)
    .map(record)
    .map((m) => ({
      id: m.instance_id,
      label: m.label,
      title: m.title,
      text: m.text,
      description: m.description,
      level: m.level,
      points: m.mood_points,
      paused: m.decay_paused,
      minutes: Math.ceil(numeric(m.remaining_stage_seconds) / 60),
    }));
  let data: unknown = null;
  switch (panel) {
    case "settings":
      data = view.settings;
      break;
    case "status":
      data = {
        needs: [
          "satiety",
          "energy",
          "fun",
          "social",
          "affection",
          "hygiene",
          "hydration",
          "mood",
          "friendship",
        ].map((k) => Math.round(numeric(pet[k]))),
        moodlets,
      };
      break;
    case "moodlets":
      data = moodlets;
      break;
    case "wishes":
      data = values(pet.wishes)
        .map(record)
        .map((w) => ({
          id: w.instance_id,
          title: w.title,
          text: w.text,
          description: w.description,
          detail: w.detail,
          pinned: w.pinned,
          restriction: w.restriction_text,
          game: w.game,
          minutes: Math.ceil(numeric(w.remaining_seconds) / 60),
        }));
      break;
    case "food":
      data = {
        food: record(view.bowls).food,
        capacity: record(view.bowls).capacity,
        catalog: view.catalog,
      };
      break;
    case "water":
      data = {
        water: record(view.bowls).water,
        capacity: record(view.bowls).capacity,
        hydration: Math.round(numeric(pet.hydration)),
      };
      break;
    case "bed":
    case "play":
      data = { sleeping: pet.sleeping };
      break;
    case "tree":
      data = {
        variant: room.variant,
        support: room.support_id,
        supports: room.supports,
      };
      break;
    case "items":
      data = objects;
      break;
    case "item":
      data = objects.find((item) => item.instance_id === selectedItem);
      break;
    case "speech":
      data = view.speech;
      break;
    case "social":
      data = {
        social: view.social,
        speaking: Boolean(record(view.speech).active),
      };
      break;
    case "horoscope":
      data = {
        history: view.horoscope,
        sign: record(view.settings).zodiac_sign,
        speaking: Boolean(record(view.speech).active),
      };
      break;
    case "forecast":
      data = view.forecast;
      break;
    case "result":
      data = view.last_result;
      break;
    case "absence":
      data = { absence: view.absence, bowls: view.bowls };
      break;
  }
  return JSON.stringify([panel, data]);
}

export function socialStatusLabel(value: unknown): string {
  const source = wording(value);
  const known: Record<string, string> = {
    idle: "",
    ready: "Bereit für eine neue Geschichte.",
    waiting: "Pochi wartet auf neue Inhalte …",
    loading: "Neue Inhalte werden geladen …",
    disabled: "Online-Inhalte sind ausgeschaltet.",
    unavailable: "Gerade sind keine neuen Inhalte verfügbar.",
    error: "Neue Inhalte konnten gerade nicht geladen werden.",
    offline: "Offline sind gerade keine neuen Online-Inhalte verfügbar.",
    consent_required: "Online-Inhalte kannst du in den Einstellungen erlauben.",
    rate_limited: "Neue Inhalte sind später wieder verfügbar.",
    empty: "Gerade ist nichts Neues da.",
  };
  if (Object.hasOwn(known, source)) return known[source] ?? "";
  return /^[a-z_]+$/.test(source)
    ? "Gerade sind keine neuen Inhalte verfügbar."
    : source;
}

/** Only a currently drawn, engaged play episode can produce display evidence. */
export function physicalPlayIsShown(
  value: unknown,
  renderedClip: string,
): boolean {
  const view = record(value);
  const room = record(view.room);
  const cue = record(record(view.presentation).physical_play);
  const unit = numeric(cue.unit);
  const maximum = numeric(cue.maximum_units, 2);
  const toy = record(record(view.presentation).toy);
  const toyShown =
    cue.kind === "toy" &&
    Boolean(wording(toy.instance_id)) &&
    ((toy.phase === "chase" &&
      renderedClip === "running" &&
      room.moving === true) ||
      (["paw", "autoplay"].includes(wording(toy.phase)) &&
        renderedClip === "attack" &&
        room.moving === false));
  return (
    (cue.kind === "toy"
      ? toyShown
      : renderedClip === "attack" &&
        room.activity === "physical_play" &&
        room.moving === false) &&
    Boolean(wording(cue.id)) &&
    (cue.kind === "toy"
      ? Boolean(wording(cue.episode_id))
      : cue.episode_id === room.episode_id) &&
    Number.isInteger(unit) &&
    Number.isInteger(maximum) &&
    unit >= 1 &&
    unit <= maximum
  );
}

export function groomingIsShown(value: unknown, renderedClip: string): boolean {
  const room = record(record(value).room);
  return (
    renderedClip === "chilling" &&
    room.activity === "groom" &&
    room.phase === "active" &&
    room.accepted === true &&
    room.moving === false
  );
}

export function itemDisplayName(
  definition: unknown,
  fallback = "Gegenstand",
): string {
  const names: Record<string, string> = {
    dry_food: "Trockenfutter",
    wet_food: "Nassfutter",
    cat_treat: "Katzenleckerli",
    horoscope_book: "Horoskopbuch",
    water: "Wasser",
    toy_mouse: "Spielmaus",
    cardboard_box: "Karton",
    cat_box: "Karton",
  };
  return names[wording(definition)] ?? fallback;
}

export function itemMarkerText(definition: unknown): string {
  return definition === "horoscope_book" ? "Buch" : itemDisplayName(definition);
}

/** Request a fill up to the owner-projected limit; Python caps actual additions. */
export function foodRefillCapacity(value: unknown): number {
  const bowls = record(value);
  const capacity = Math.max(1, Math.floor(numeric(bowls.capacity, 4)));
  return values(bowls.food).length >= capacity ? 0 : capacity;
}

export function roomActivityLabel(value: unknown): string {
  const room = record(value);
  if (room.phase === "blocked")
    return "Der Weg ist gerade blockiert. Bitte brich die Aktion ab und wähle danach einen freien Platz.";
  return room.moving ? "Unterwegs …" : "Pochi beschäftigt sich.";
}

export function gameActionsDisabled(
  value: unknown,
  sleeping: boolean,
): boolean {
  const game = record(value);
  return sleeping || Boolean(game.busy || game.preparing);
}

/** Paused controls only change when visible admission or game state changes. */
export function gameViewSignature(
  value: unknown,
  sleeping: boolean,
  admission: unknown,
): string {
  const readiness = record(admission);
  return JSON.stringify([
    value,
    sleeping,
    {
      ready: readiness.ready,
      reasons: values(readiness.reasons).map((value) => {
        const reason = record(value);
        return { need: reason.need, text: reason.text };
      }),
    },
  ]);
}

/** A cold restored result stays readable without becoming a new toast. */
export class ResultNotices {
  private initialized = false;
  private seen = new Set<string>();
  shouldNotify(id: string): boolean {
    const initial = !this.initialized;
    this.initialized = true;
    if (!id || this.seen.has(id)) return false;
    this.seen.add(id);
    return !initial;
  }
}

export function durabilityRecovery(
  phase: string,
): "saved" | "retry" | "reload" | null {
  if (phase === "uncertain") return "saved";
  if (["python_save_pending", "browser_flush_pending"].includes(phase))
    return "retry";
  return ["ready", "loading"].includes(phase) ? null : "reload";
}

/** A transport reply is not a successful domain receipt merely by existing. */
export function commandSucceeded(value: unknown): boolean {
  const reply = record(value);
  return (
    reply.ok === true &&
    reply.result !== false &&
    record(reply.result).accepted !== false
  );
}
