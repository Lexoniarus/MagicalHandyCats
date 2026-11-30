import type { CatView, CommandReply, JsonObject } from "../bridge/contracts";
import { CatRoomClient } from "../bridge/CatRoomClient";
import { AssetCatalog } from "../room/AssetCatalog";
import { PortraitRoom } from "../room/PortraitRoom";
import { GamePanel } from "../games/GamePanel";
import { button, element, paragraph } from "./dom";
import {
  GAME_LABELS,
  durabilityRecovery,
  foodRefillCapacity,
  itemDisplayName,
  itemMarkerText,
  numeric,
  pageItems,
  panelViewSignature,
  physicalPlayIsShown,
  record,
  roomActivityLabel,
  ResultNotices,
  socialStatusLabel,
  textPages,
  values,
  wording,
  type Data,
} from "./model";
import { VisibleReceipts } from "./VisibleReceipts";
import { SpeechBubble } from "./SpeechBubble";
import { InputActivity } from "./InputActivity";
import { UpdateControls, type UpdateSource } from "./UpdateControls";

const FOOD_NAMES: Record<string, string> = {
  dry_food: "Trockenfutter",
  wet_food: "Nassfutter",
  cat_treat: "Katzenleckerli",
};
const NEEDS: [string, string][] = [
  ["satiety", "Sättigung"],
  ["energy", "Energie"],
  ["fun", "Spaß"],
  ["social", "Gesellschaft"],
  ["affection", "Zuneigung"],
  ["hygiene", "Hygiene"],
  ["hydration", "Wasser"],
];
const STATIONS: Record<string, string> = {
  food: "food",
  water: "water",
  bed: "bed",
  tree: "tree",
  mouse: "mouse",
};

/** DOM composition root: only navigation, focus and input drafts are local state. */
export class CatFrontend {
  private shell = element("div", "cat-app");
  private header = element("header", "app-header");
  private wish = button(
    "Deine Katze wird geladen …",
    () => this.open("wishes"),
    "cat-chip wish-chip",
  );
  private stage = element("main", "room-stage");
  private dock = element("nav", "main-dock");
  private stateLabel = element("small", "pet-state", "Wird geladen …");
  private speech: SpeechBubble;
  private activity = element("div", "activity-cue");
  private feedbackCue = element("div", "object-feedback-cue");
  private recoveryCue = element("aside", "room-recovery");
  private durability = element(
    "aside",
    "durability",
    "Dein Spielstand wird geladen …",
  );
  private notice = element("div", "notice");
  private dialog = element("section", "cat-dialog");
  private body = element("div", "dialog-body");
  private title = element("h2");
  private back = button("Zurück", () => this.goBack(), "cat-button nav-back");
  private scene: PortraitRoom;
  private game: GamePanel;
  private snapshot: CatView | null = null;
  private panel = "";
  private history: string[] = [];
  private page = 0;
  private textPage = 0;
  private pendingActions = 0;
  private opener: HTMLElement | null = null;
  private chosenItem = "";
  private lastResult: Data = {};
  private panelSignature = "";
  private speechId = -1;
  private acknowledgedSpeech = new Set<number>();
  private seenAbsence = "";
  private resultNotices = new ResultNotices();
  private activitySignature = "";
  private durabilitySignature = "";
  private unsubscribe?: () => void;
  private noticeTimer?: ReturnType<typeof setTimeout>;
  private drag: { cancel(): void } | null = null;
  private visibleReceipts = new VisibleReceipts();
  private nativeBoundary = new AbortController();
  private presentationModal: boolean | null = null;
  private chosenGame = "tic_tac_toe";
  private waitingForCareEpisode: string | null = null;
  private inputActivity = new InputActivity();
  private updateControls?: UpdateControls;
  private sceneInitialized = false;
  private destroyed = false;

  constructor(
    private host: HTMLElement,
    private client: CatRoomClient,
    private assets: AssetCatalog,
    updates?: UpdateSource,
  ) {
    if (updates) this.updateControls = new UpdateControls(updates);
    assets.configureChrome(this.shell);
    const brand = element("div", "app-brand");
    brand.append(element("strong", "", "MagicalHandyCats"), this.stateLabel);
    this.header.append(
      brand,
      button("Status", () => this.open("status"), "cat-chip status-chip"),
    );
    this.dock.setAttribute("aria-label", "Hauptaktionen");
    for (const [label, page, key] of [
      ["Pflegen", "care", "ui.paw"],
      ["Spielen", "play", "room.mouse"],
      ["Plaudern", "social", "ui.speech"],
      ["Mehr", "more", "ui.gear"],
    ]) {
      const action = button(
        "",
        () => {
          if (page === "social") void this.command("care", { action: "talk" });
          else this.open(page ?? "more");
        },
        "dock-action",
      );
      action.append(
        assets.image(key ?? "ui.paw", "", "dock-icon"),
        element("span", "", label),
      );
      this.dock.append(action);
    }
    this.dialog.hidden = true;
    this.dialog.setAttribute("role", "dialog");
    this.dialog.setAttribute("aria-modal", "true");
    this.dialog.setAttribute("aria-label", "Katzenaktionen");
    const dialogHeader = element("header", "panel-header");
    dialogHeader.append(
      this.back,
      this.title,
      button("Schließen", () => this.close()),
    );
    this.dialog.append(dialogHeader, this.body);
    this.speech = new SpeechBubble(this.stage, assets, this.command);
    this.activity.hidden = true;
    this.notice.hidden = true;
    this.notice.setAttribute("role", "status");
    this.durability.setAttribute("role", "status");
    this.feedbackCue.hidden = true;
    this.feedbackCue.setAttribute("aria-live", "polite");
    this.recoveryCue.hidden = true;
    const overlays = element("div", "room-overlays");
    overlays.append(
      this.recoveryCue,
      this.activity,
      this.feedbackCue,
      this.notice,
    );
    this.stage.append(overlays);
    for (const event of ["contextmenu", "dragstart", "selectstart"]) {
      this.stage.addEventListener(event, (event) => event.preventDefault(), {
        signal: this.nativeBoundary.signal,
      });
    }
    this.game = new GamePanel(assets, this.command, () => this.open("care"));
    this.shell.append(
      this.header,
      this.wish,
      this.stage,
      this.dock,
      this.dialog,
      this.game.element,
      this.durability,
    );
    this.host.replaceChildren(this.shell);
    this.scene = new PortraitRoom(this.stage, assets, {
      station: (id) => this.open(STATIONS[id] ?? "play"),
      cat: () => {
        if (!this.panel && this.game.element.hidden)
          void this.command("contact");
      },
      floor: (point) => {
        void this.command("call", point);
      },
      object: (item, pointer) => this.objectPointer(item, pointer),
      error: (message) => this.message(message),
      visible: (view, targetVisible, renderedClip) =>
        this.presentationVisible(view, targetVisible, renderedClip),
      bounds: (bounds) => this.speech.position(bounds),
    });
    this.stage.addEventListener(
      "contextmenu",
      (event) => {
        if (this.scene.petContains(event.clientX, event.clientY)) {
          event.preventDefault();
          this.open("cat");
        }
      },
      { signal: this.nativeBoundary.signal },
    );
    this.observeInput(this.shell);
    document.addEventListener("keydown", this.key);
    document.addEventListener("visibilitychange", this.visibility);
  }

  observeInput(surface: HTMLElement): void {
    for (const type of [
      "pointerdown",
      "pointerup",
      "pointermove",
      "keydown",
      "keyup",
      "input",
      "change",
      "wheel",
      "compositionstart",
      "compositionupdate",
      "compositionend",
    ])
      surface.addEventListener(type, this.userInput, {
        signal: this.nativeBoundary.signal,
        passive: true,
      });
  }

  async initialize(): Promise<void> {
    await this.scene.initialize();
    this.sceneInitialized = true;
    if (this.destroyed) {
      this.scene.destroy();
      return;
    }
    this.unsubscribe = this.client.subscribe((view) => this.update(view));
  }

  private command = async (
    name: string,
    args: Data = {},
  ): Promise<CommandReply | undefined> => {
    const automatic = [
      "object_drag_move",
      "object_drag_drop",
      "object_drag_cancel",
      "item_inspected",
      "object_feedback_ack",
      "play_unit_complete",
      "frontend_activity",
    ];
    // The client serializes requests. Never discard an intentional click while
    // a visible-text receipt or another durable request is being flushed.
    const background = automatic.includes(name) || name === "speech_ack";
    if (!background) {
      this.pendingActions++;
      this.shell.dataset.busy = "true";
    }
    try {
      const reply = await this.client.command(
        name,
        JSON.parse(JSON.stringify(args)) as JsonObject,
      );
      if (!background) this.lastResult = record(reply.result);
      const result = record(reply.result);
      if (result.accepted === false && wording(result.text))
        this.message(wording(result.text));
      return reply;
    } catch (error) {
      this.message(
        error instanceof Error
          ? error.message
          : "Diese Aktion ist gerade nicht möglich.",
      );
      return undefined;
    } finally {
      if (!background) {
        this.pendingActions--;
        this.shell.dataset.busy = String(this.pendingActions > 0);
      }
    }
  };

  private update(view: CatView): void {
    const gameWasOpen = !this.game.element.hidden;
    this.snapshot = view;
    this.scene.update(view);
    this.game.updateSpeech(
      view.speech,
      view.presentation.expression,
      view.presentation.expression_id,
    );
    this.game.update(view.game, view.pet.sleeping, record(view).readiness);
    if (this.waitingForCareEpisode && !view.room.episode_id && !this.panel) {
      this.waitingForCareEpisode = null;
      this.game.returnFromCare();
    }
    this.stateLabel.textContent = view.pet.sleeping
      ? "Pochi schläft"
      : view.room.moving
        ? "Pochi ist unterwegs"
        : "Pochi ist wach";
    const wishes = view.pet.wishes;
    const selected = wishes.find((wish) => wish.pinned) ?? wishes[0];
    this.wish.textContent = selected
      ? this.wishTitle(selected)
      : "Gerade kein neuer Wunsch";
    this.wish.disabled = !wishes.length;
    this.speech.update(
      view.speech,
      view.presentation.expression,
      view.presentation.expression_id,
    );
    const feedback = record(view.presentation.feedback);
    const migration = record(record(view.room).migration);
    const recoveryRequired = migration.phase === "recovery_required";
    if (recoveryRequired && this.recoveryCue.hidden) {
      this.recoveryCue.replaceChildren(
        paragraph(
          "Pochis bisherige Position braucht einen sicheren Bodenplatz. Nur die Position wird angepasst; dein gesamter Fortschritt bleibt erhalten.",
        ),
        button("Pochi sicher auf den Boden setzen", () => {
          void this.command("room_recover", {});
        }),
      );
    }
    this.recoveryCue.hidden = !recoveryRequired;
    this.feedbackCue.textContent = wording(feedback.text);
    this.feedbackCue.hidden = !this.feedbackCue.textContent;
    if (view.speech.id !== this.speechId) {
      this.speechId = view.speech.id;
      if (this.panel === "speech") this.textPage = 0;
    }
    const activitySignature = JSON.stringify([
      view.room.episode_id,
      roomActivityLabel(view.room),
    ]);
    if (activitySignature !== this.activitySignature) {
      this.activitySignature = activitySignature;
      this.activity.replaceChildren();
      this.activity.hidden = !view.room.episode_id;
      if (view.room.episode_id)
        this.activity.append(
          paragraph(roomActivityLabel(view.room)),
          button("Abbrechen", () => {
            void this.command("station_cancel", {
              episode_id: view.room.episode_id,
            });
          }),
        );
    }
    const result = record(view.last_result);
    const eventId = wording(result.event_id);
    if (this.resultNotices.shouldNotify(eventId)) {
      const text = wording(result.text) || wording(result.selected_text);
      if (text && text !== view.speech.text) this.message(text);
    }
    this.renderDurability(view);
    this.syncModal();
    if (gameWasOpen && !view.game && !this.panel) this.restoreFocus();
    const signature = panelViewSignature(this.panel, view, this.chosenItem);
    if (this.panel && signature !== this.panelSignature) {
      this.panelSignature = signature;
      this.renderPanel();
    }
    if (view.absence && Object.keys(view.absence).length) {
      const key = JSON.stringify(view.absence);
      if (key !== this.seenAbsence) {
        this.seenAbsence = key;
        if (!this.panel && !view.game) this.open("absence");
      }
    }
  }

  private renderDurability(view: CatView): void {
    const phase = view.durability.phase;
    this.durability.hidden = phase === "ready";
    if (phase === "ready") return;
    const signature = JSON.stringify(view.durability);
    if (signature === this.durabilitySignature) return;
    this.durabilitySignature = signature;
    const labels: Record<string, string> = {
      loading: "Dein Spielstand wird geladen …",
      python_save_pending: "Die Speicherung steht noch aus.",
      browser_flush_pending: "Der lokale Speicher wird gesichert …",
      uncertain: "Der Sitzungszustand muss geklärt werden.",
      load_failed: "Der Spielstand konnte nicht geladen werden.",
      other_writer: "Dieses Spiel ist bereits in einem anderen Tab geöffnet.",
    };
    this.durability.replaceChildren(
      paragraph(
        view.durability.error ??
          labels[phase] ??
          "Die Sitzung ist nicht bereit.",
      ),
    );
    const recovery = durabilityRecovery(phase);
    if (recovery === "saved") {
      this.durability.append(
        button("Gespeicherten Stand laden", () => this.client.reloadSaved()),
      );
    } else if (recovery === "retry") {
      this.durability.append(
        button("Erneut sichern", () => {
          void this.client
            .retry()
            .catch((error) => this.message(String(error)));
        }),
      );
    } else if (recovery === "reload")
      this.durability.append(button("Neu laden", () => location.reload()));
  }

  private wishTitle(wish: Data): string {
    return (
      wording(wish.title) ||
      wording(wish.text) ||
      wording(wish.description) ||
      "Pochi hat einen Wunsch"
    );
  }

  private open(panel: string, remember = true): void {
    if (
      !this.panel &&
      this.game.element.hidden &&
      document.activeElement instanceof HTMLElement
    )
      this.opener = document.activeElement;
    if (remember && this.panel && this.panel !== panel)
      this.history.push(this.panel);
    this.drag?.cancel();
    this.panel = panel;
    this.page = 0;
    this.textPage = 0;
    this.panelSignature = panelViewSignature(
      panel,
      this.snapshot,
      this.chosenItem,
    );
    this.dialog.hidden = false;
    this.renderPanel();
    this.syncModal();
    this.dialog
      .querySelector<HTMLElement>("button:not(:disabled)")
      ?.focus({ preventScroll: true });
  }

  private close(returnToGame = true): void {
    this.panel = "";
    this.history = [];
    this.dialog.hidden = true;
    if (
      returnToGame &&
      !(this.waitingForCareEpisode && this.snapshot?.room.episode_id)
    )
      this.game.returnFromCare();
    this.syncModal();
    if (this.game.element.hidden) this.restoreFocus();
  }

  private restoreFocus(): void {
    const target =
      this.opener?.isConnected && this.opener.tabIndex >= 0
        ? this.opener
        : this.dock.querySelector("button");
    target?.focus({ preventScroll: true });
  }

  private goBack(): void {
    const previous = this.history.pop();
    if (previous) this.open(previous, false);
    else this.close();
  }

  private syncModal(): void {
    const modal = Boolean(this.panel || !this.game.element.hidden);
    this.header.inert = modal;
    this.wish.inert = modal;
    this.stage.inert = modal;
    this.dock.inert = modal;
    this.scene.setEnabled(
      !modal && this.snapshot?.durability.phase === "ready",
    );
    this.speech.setEnabled(
      !modal && this.snapshot?.durability.phase === "ready",
    );
    if (
      modal !== this.presentationModal &&
      this.snapshot?.durability.phase === "ready"
    ) {
      this.presentationModal = modal;
      void this.command("frontend_activity", {
        kind: modal ? "presentation_pause" : "presentation_resume",
      });
    }
    this.dialog.inert = !this.game.element.hidden;
    if (!this.game.element.hidden) {
      this.panel = "";
      this.dialog.hidden = true;
    }
    if (modal) this.visibleReceipts.reset();
  }

  private presentationVisible(
    view: CatView,
    targetVisible: (id: string) => boolean,
    renderedClip: string,
  ): void {
    if (this.panel || !this.game.element.hidden || document.hidden) {
      this.visibleReceipts.reset();
      return;
    }
    const now = performance.now();
    const inspection = record(view.presentation.inspection);
    const feedback = record(view.presentation.feedback);
    const physicalPlay = record(view.presentation.physical_play);
    const candidates: [Data, boolean, string, Data][] = [
      [
        inspection,
        targetVisible(wording(inspection.instance_id)),
        "item_inspected",
        { instance_id: inspection.instance_id, inspection_id: inspection.id },
      ],
      [
        feedback,
        Boolean(wording(feedback.text) && !this.feedbackCue.hidden),
        "object_feedback_ack",
        { feedback_id: feedback.id },
      ],
      [
        physicalPlay,
        physicalPlayIsShown(view, renderedClip),
        "play_unit_complete",
        { episode_id: physicalPlay.episode_id, unit: physicalPlay.unit },
      ],
    ];
    const current = new Set<string>();
    for (const [cue, visible, command, args] of candidates) {
      const id = wording(cue.id);
      if (!id) continue;
      current.add(id);
      const duration = numeric(cue.duration) * 1000;
      const elapsed =
        command === "item_inspected"
          ? numeric(view.presentation.object_elapsed) - numeric(cue.started_at)
          : numeric(cue.elapsed);
      if (
        !this.visibleReceipts.sample(id, visible, duration, elapsed * 1000, now)
      )
        continue;
      void this.command(command, args).then((reply) => {
        this.visibleReceipts.complete(
          id,
          Boolean(reply && reply.result !== false),
        );
      });
    }
    this.visibleReceipts.retain(current);
  }

  private visibility = (): void => {
    this.visibleReceipts.reset();
    if (!document.hidden) {
      this.presentationModal = null;
      this.syncModal();
    }
  };

  private action(
    label: string,
    name: string,
    args: Data = {},
    stay = false,
  ): HTMLButtonElement {
    return button(label, () => {
      void this.command(name, args).then((reply) => {
        if (reply && !stay && record(reply.result).accepted !== false) {
          const episode = this.snapshot?.room.episode_id;
          if (this.game.caring && episode) {
            this.waitingForCareEpisode = episode;
            this.close(false);
          } else this.close();
        }
      });
    });
  }

  private menu(label: string, panel: string): HTMLButtonElement {
    return button(label, () => this.open(panel), "cat-button menu-link");
  }

  private paginate(count: number, size: number): HTMLElement {
    const max = Math.max(0, Math.ceil(count / size) - 1);
    this.page = Math.min(this.page, max);
    const nav = element("nav", "pager");
    const previous = button(
      "Zurück",
      () => {
        this.page--;
        this.renderPanel();
      },
      "cat-button nav-back",
    );
    const next = button(
      "Weiter",
      () => {
        this.page++;
        this.renderPanel();
      },
      "cat-button nav-next",
    );
    previous.disabled = this.page <= 0;
    next.disabled = this.page >= max;
    nav.hidden = count <= size;
    nav.append(
      previous,
      element("span", "", `${this.page + 1} / ${max + 1}`),
      next,
    );
    return nav;
  }

  private renderPanel(): void {
    const view = this.snapshot;
    if (!view || !this.panel) return;
    const focus =
      document.activeElement instanceof HTMLElement
        ? document.activeElement.dataset.focus
        : undefined;
    this.body.replaceChildren();
    this.body.className = `dialog-body page-${this.panel}`;
    this.dialog.dataset.page = this.panel;
    this.dialog.dataset.theme = [
      "settings",
      "updates",
      "credits",
      "forecast",
    ].includes(this.panel)
      ? "blue"
      : "cream";
    this.back.hidden = !this.history.length;
    const titles: Record<string, string> = {
      status: "Wie geht es Pochi?",
      wishes: "Pochis Wünsche",
      care: "Pflegen",
      cat: "Bei Pochi",
      food: "Futterplatz",
      water: "Wasserplatz",
      bed: "Ruheplatz",
      play: "Gemeinsam spielen",
      tree: "Katzenbaum",
      mouse: "Spielmaus",
      social: "Witze und Wissen",
      more: "Mehr mit Pochi",
      settings: "Einstellungen",
      updates: "App-Version und Updates",
      items: "Gegenstände",
      item: "Gegenstand",
      moodlets: "Was Pochi beschäftigt",
      result: "Letzte Rückmeldung",
      horoscope: "Horoskopbuch",
      speech: "Pochi erzählt",
      forecast: "Ausblick",
      credits: "Mitwirkende",
      absence: "Während du weg warst",
    };
    this.title.textContent = titles[this.panel] ?? "Pochi";
    switch (this.panel) {
      case "status":
        this.statusPanel(view);
        break;
      case "wishes":
        this.wishesPanel(view);
        break;
      case "moodlets":
        this.moodletsPanel(view);
        break;
      case "care":
        this.carePanel();
        break;
      case "cat":
        this.body.append(
          this.action("Aufmerksamkeit", "contact"),
          this.action("Streicheln", "care", { action: "pet" }),
          this.action("Mit Pochi reden", "care", { action: "talk" }),
          this.action("Bürsten", "care", { action: "groom" }),
          this.menu("Wünsche ansehen", "wishes"),
          this.menu("Katzenbaum", "tree"),
        );
        break;
      case "food":
        this.foodPanel(view);
        break;
      case "water":
        this.waterPanel(view);
        break;
      case "bed":
        this.body.append(
          this.action(
            view.pet.sleeping ? "Aufwecken" : "Ins Bett schlafen gehen",
            view.pet.sleeping ? "care" : "station_start",
            view.pet.sleeping
              ? { action: "sleep" }
              : { station_id: "rest_bed", action: "sleep" },
          ),
          this.action("Im Bett ausruhen", "station_start", {
            station_id: "rest_bed",
            action: "chill",
            support_id: "bed",
          }),
        );
        break;
      case "play":
        this.playPanel(view);
        break;
      case "tree":
        this.treePanel(view);
        break;
      case "mouse":
        this.body.append(
          this.action("Mit der Maus spielen", "play_start", {
            station_id: "mouse",
          }),
          this.menu("Minispiele", "play"),
        );
        break;
      case "social":
        this.socialPanel(view);
        break;
      case "more": {
        const entries = [
          this.menu("Witze und Wissen", "social"),
          this.menu("Gegenstände", "items"),
          this.menu("Horoskopbuch", "horoscope"),
          this.action("Ausblick laden", "forecast", { hours: 24 }, true),
          this.menu("Ausblick ansehen", "forecast"),
          this.menu("Einstellungen", "settings"),
          this.menu("Mitwirkende", "credits"),
          this.action("Jetzt speichern", "save", {}, true),
          this.menu("Letzte Rückmeldung", "result"),
        ];
        this.body.append(
          ...pageItems(entries, this.page, 6),
          this.paginate(entries.length, 6),
        );
        break;
      }
      case "settings":
        this.settingsPanel(view);
        break;
      case "updates":
        if (this.updateControls) this.body.append(this.updateControls.element);
        break;
      case "items":
        this.itemsPanel(view);
        break;
      case "item":
        this.itemPanel(view);
        break;
      case "speech":
        this.speechPanel(view);
        break;
      case "horoscope":
        this.horoscopePanel(view);
        break;
      case "forecast":
        this.listText(
          view.forecast.map(
            (value) => wording(value.text) || wording(value.message),
          ),
          "Gerade kein Ausblick verfügbar.",
        );
        break;
      case "credits":
        this.body.append(
          paragraph("Katzen und CatUI: ToffeeCraft."),
          paragraph("Spielkarten: Kenney Playing Cards (CC0)."),
          paragraph(
            "Reaktionsblasen: Kenney Emote Pack (CC0), unverändert aus Aiko.",
          ),
          paragraph("Neue Minispielgrafiken: für MagicalHandyCats erstellt."),
          this.link("ToffeeCraft", "https://toffeecraft.itch.io/"),
          this.link("Kenney", "https://kenney.nl/"),
        );
        break;
      case "absence":
        this.absencePanel(view);
        break;
      case "result": {
        const result = record(view.last_result);
        const pages = textPages(
          wording(result.text) ||
            wording(result.selected_text) ||
            "Gerade keine neue Rückmeldung.",
          320,
        );
        this.textPage = Math.min(this.textPage, pages.length - 1);
        this.body.append(paragraph(pages[this.textPage] ?? ""));
        if (pages.length > 1)
          this.body.append(
            button("Weiterlesen", () => {
              this.textPage = (this.textPage + 1) % pages.length;
              this.renderPanel();
            }),
          );
        break;
      }
    }
    if (focus)
      [...this.body.querySelectorAll<HTMLElement>("[data-focus]")]
        .find((node) => node.dataset.focus === focus)
        ?.focus({ preventScroll: true });
  }

  private statusPanel(view: CatView): void {
    const grid = element("div", "needs-grid");
    for (const [key, label] of NEEDS) {
      const value = numeric(view.pet[key]);
      const entry = element("div", "need");
      const meter = element("meter");
      meter.min = 0;
      meter.max = 100;
      meter.value = value;
      meter.setAttribute("aria-label", label);
      const gauge = element("div", "need-meter");
      gauge.append(meter);
      entry.append(
        element("span", "", label),
        gauge,
        element("strong", "", `${Math.round(value)} / 100`),
      );
      grid.append(entry);
    }
    this.body.append(
      grid,
      paragraph(
        `Stimmung: ${Math.round(view.pet.mood)} · Freundschaft: ${Math.round(view.pet.friendship)}`,
      ),
      this.menu("Wünsche", "wishes"),
      this.menu("Stimmungseinflüsse ansehen", "moodlets"),
    );
    const moodlets = values(view.pet.moodlets);
    if (moodlets.length)
      this.body.append(
        paragraph(
          moodlets
            .slice(0, 2)
            .map((v) => wording(record(v).text) || wording(record(v).label))
            .filter(Boolean)
            .join(" · "),
        ),
      );
  }

  private moodletsPanel(view: CatView): void {
    const moodlets = values(view.pet.moodlets);
    if (!moodlets.length) {
      this.body.append(
        paragraph(
          "Pochis Stimmung wird gerade von nichts Besonderem beeinflusst.",
        ),
      );
      return;
    }
    for (const value of pageItems(moodlets, this.page, 2)) {
      const moodlet = record(value);
      const entry = element("article", "wish-detail");
      entry.append(
        element(
          "h3",
          "",
          wording(moodlet.label) ||
            wording(moodlet.title) ||
            "Stimmungseinfluss",
        ),
      );
      const pages = textPages(
        wording(moodlet.description) || wording(moodlet.text),
        180,
      );
      entry.append(
        paragraph(pages[Math.min(this.textPage, pages.length - 1)] ?? ""),
      );
      if (pages.length > 1)
        entry.append(
          button("Beschreibung weiter", () => {
            this.textPage = (this.textPage + 1) % pages.length;
            this.renderPanel();
          }),
        );
      const points = numeric(moodlet.mood_points);
      entry.append(
        paragraph(
          `Stufe ${numeric(moodlet.level, 1)} · Stimmung ${points >= 0 ? "+" : ""}${points}`,
          "secondary",
        ),
      );
      entry.append(
        paragraph(
          moodlet.decay_paused
            ? "Dieser Einfluss klingt gerade nicht weiter ab."
            : `Noch etwa ${Math.ceil(numeric(moodlet.remaining_stage_seconds) / 60)} Minuten in dieser Stufe.`,
          "secondary",
        ),
      );
      this.body.append(entry);
    }
    this.body.append(this.paginate(moodlets.length, 2));
  }

  private wishesPanel(view: CatView): void {
    if (!view.pet.wishes.length) {
      this.body.append(paragraph("Pochi hat gerade keinen neuen Wunsch."));
      return;
    }
    for (const wish of pageItems(view.pet.wishes, this.page, 2)) {
      const entry = element("article", "wish-detail");
      entry.append(element("h3", "", this.wishTitle(wish)));
      const detail = wording(wish.description) || wording(wish.detail);
      if (detail) entry.append(paragraph(detail));
      if (wish.restriction_text)
        entry.append(paragraph(wording(wish.restriction_text), "secondary"));
      const progress = record(wish.game);
      if (Object.keys(progress).length)
        entry.append(
          paragraph(
            `Runden: ${numeric(progress.completed_rounds)} / ${numeric(progress.required_count)} · Siege: ${numeric(progress.wins)}`,
            "secondary",
          ),
        );
      if (wish.remaining_seconds > 0)
        entry.append(
          paragraph(
            `Noch etwa ${Math.ceil(wish.remaining_seconds / 60)} Minuten`,
            "secondary",
          ),
        );
      const row = element("div", "action-row");
      row.append(
        this.action(
          wish.pinned ? "Lösen" : "Merken",
          "wish_pin",
          { instance_id: wish.instance_id, pinned: !wish.pinned },
          true,
        ),
        this.action(
          "Verwerfen",
          "wish_dismiss",
          { instance_id: wish.instance_id },
          true,
        ),
      );
      entry.append(row);
      this.body.append(entry);
    }
    this.body.append(this.paginate(view.pet.wishes.length, 2));
  }

  private foodPanel(view: CatView): void {
    const stock = values(view.bowls.food);
    this.body.append(
      paragraph(
        `Im Napf: ${stock.length} / ${numeric(view.bowls.capacity, 4)} Portionen`,
      ),
    );
    const foods = view.catalog.filter((item) =>
      Object.hasOwn(
        FOOD_NAMES,
        wording(item.food_id) || wording(item.definition_id),
      ),
    );
    const entries = foods.length
      ? foods
      : Object.keys(FOOD_NAMES).map((food_id) => ({ food_id }));
    for (const entry of pageItems(entries, this.page, 2)) {
      const id = wording(entry.food_id) || wording(entry.definition_id);
      const row = element("article", "food-choice");
      if (this.assets.has(`items.${id}`))
        row.append(this.assets.image(`items.${id}`, "", "item-thumb"));
      const refillCount = foodRefillCapacity(view.bowls);
      const refill = this.action(
        "Napf auffüllen",
        "bowl_stock",
        { food_id: id, count: refillCount },
        true,
      );
      refill.disabled = refillCount === 0;
      row.append(
        element("h3", "", FOOD_NAMES[id] ?? id),
        this.action("Direkt füttern", "station_start", {
          station_id: "food_bowl",
          action: "feed",
          food_id: id,
        }),
        refill,
      );
      this.body.append(row);
    }
    this.body.append(this.paginate(entries.length, 2));
  }

  private waterPanel(view: CatView): void {
    const stock = values(view.bowls.water);
    this.body.append(
      this.assets.image("room.water", "", "station-illustration"),
      paragraph(
        `Wasservorrat: ${stock.length} / ${numeric(view.bowls.capacity, 4)}`,
      ),
      paragraph(`Wasserversorgung: ${Math.round(view.pet.hydration)} / 100`),
      this.action("Wasser auffüllen", "bowl_water", {}, true),
      this.action("Zum Wasser gehen", "station_start", {
        station_id: "water_bowl",
        action: "drink",
      }),
    );
  }

  private playPanel(view: CatView): void {
    if (view.game) {
      this.body.append(
        paragraph("Deine Partie wartet weiter auf dich."),
        button("Zur gespeicherten Partie", () => this.close()),
      );
      return;
    }
    const physical = element("div", "action-row");
    physical.append(
      this.menu("Spielmaus", "mouse"),
      this.menu("Katzenbaum & Ebenen", "tree"),
    );
    this.body.append(physical);
    if (view.pet.sleeping) {
      this.body.append(
        paragraph("Pochi schläft. Wecke sie zuerst bewusst auf."),
        this.action("Aufwecken", "care", { action: "sleep" }),
      );
      return;
    }
    const readiness = record(record(view).readiness);
    const ready = readiness.ready !== false;
    if (!ready) {
      const needs = element("div", "readiness-reasons");
      needs.append(
        paragraph(
          "Pochi braucht erst etwas Pflege, bevor ihr ein Minispiel beginnt.",
        ),
      );
      for (const reason of values(readiness.reasons))
        needs.append(paragraph(wording(record(reason).text)));
      needs.append(this.menu("Pochi versorgen", "care"));
      this.body.append(
        needs,
        paragraph(GAME_LABELS[this.chosenGame] ?? "Spielen", "selected-game"),
        this.gameStartButton(),
      );
      return;
    }
    const grid = element("div", "game-menu");
    for (const [id, label] of Object.entries(GAME_LABELS)) {
      const select = button(
        label,
        () => {
          this.chosenGame = id;
          this.renderPanel();
        },
        "cat-button game-select",
      );
      select.setAttribute("aria-pressed", String(this.chosenGame === id));
      grid.append(select);
    }
    this.body.append(
      grid,
      paragraph(GAME_LABELS[this.chosenGame] ?? "Spielen", "selected-game"),
      this.gameStartButton(),
    );
  }

  private gameStartButton(): HTMLButtonElement {
    const play = button(
      "",
      () => {
        void this.command("game_open", { game_id: this.chosenGame }).then(
          (reply) => {
            if (reply) this.close();
          },
        );
      },
      "cat-play-button",
    );
    play.setAttribute("aria-label", "Spielen starten");
    play.append(this.assets.image("ui.cat_play", "", "cat-play-art"));
    return play;
  }

  private carePanel(): void {
    const grid = element("div", "care-menu");
    for (const [label, page, art] of [
      ["Futter auswählen", "food", "room.food"],
      ["Wasser", "water", "room.water"],
      ["Bett", "bed", "room.bed"],
    ]) {
      const action = this.menu(label ?? "", page ?? "care");
      action.prepend(this.assets.image(art ?? "room.food", "", "care-icon"));
      grid.append(action);
    }
    const pet = this.action("Streicheln", "care", { action: "pet" });
    pet.prepend(this.assets.image("ui.paw", "", "care-icon"));
    const brush = this.action("Bürsten", "care", { action: "groom" });
    brush.prepend(this.assets.image("room.brush", "", "care-icon"));
    const cat = this.menu("Bei Pochi", "cat");
    cat.prepend(this.assets.image("ui.speech", "", "care-icon"));
    grid.append(pet, brush, cat);
    this.body.append(grid);
  }

  private treePanel(view: CatView): void {
    const variantRow = element("div", "action-row");
    for (const [id, label] of [
      ["perch", "Mehrstöckig"],
      ["stairs", "Treppenbaum"],
    ]) {
      const select = this.action(
        label ?? "",
        "room_variant",
        { variant: id },
        true,
      );
      select.classList.toggle("chosen", view.room.variant === id);
      variantRow.append(select);
    }
    this.body.append(
      variantRow,
      this.action("Am Katzenbaum spielen", "play_start", {
        station_id: "play_tree",
      }),
    );
    const supports = view.room.supports.filter(
      (item) =>
        item.id.startsWith("tree_") &&
        !["tree_entry", "tree_step", "tree_play"].includes(item.id),
    );
    const visibleSupports = pageItems(supports, this.page, 3);
    for (const support of visibleSupports) {
      const go = this.action(
        support.label || "Auf eine Ebene gehen",
        "station_start",
        { station_id: "play_tree", action: "chill", support_id: support.id },
      );
      go.disabled = !support.available;
      this.body.append(go);
    }
    if (
      visibleSupports.some(
        (support) => support.unavailable_reason === "native_jump_clearance",
      )
    )
      this.body.append(
        paragraph(
          "Die ausgegrauten Ebenen haben zu wenig Platz für Pochis vollständige Sprungpose.",
          "support-unavailable",
        ),
      );
    this.body.append(this.paginate(supports.length, 3));
    if (view.room.support_id.startsWith("tree_"))
      this.body.append(
        this.action("Wieder herunterkommen", "call", { x: 84, depth: 50 }),
      );
  }

  private socialPanel(view: CatView): void {
    this.body.append(
      this.action("Mit Pochi reden", "care", { action: "talk" }),
      this.action("Kurzer Witz", "social", { category: "single" }, true),
      this.action("Witz mit Pointe", "social", { category: "twopart" }, true),
      this.action("Etwas Wissenswertes", "social", { category: "fact" }, true),
      this.menu("Horoskopbuch", "horoscope"),
    );
    const status = socialStatusLabel(view.social.status);
    if (status) this.body.append(paragraph(status, "secondary"));
    const prepared = record(view.social.prepared);
    if (prepared.source)
      this.body.append(
        this.link(
          wording(prepared.source),
          wording(prepared.permalink) || wording(prepared.source_url),
        ),
      );
    if (view.speech.active)
      this.body.append(this.menu("Pochi zuhören", "speech"));
  }

  private settingsPanel(view: CatView): void {
    if (this.updateControls)
      this.body.append(this.menu("App-Version und Updates", "updates"));
    for (const [key, label] of [
      ["auto_walk", "Selbstständig herumlaufen"],
      ["auto_routine", "Eigene Routinen"],
      ["spontaneous_talk", "Von selbst erzählen"],
      ["online_social", "Online-Witze und Fakten erlauben"],
    ]) {
      const row = element("label", "setting");
      const input = element("input");
      input.type = "checkbox";
      input.checked = view.settings[key ?? ""] === true;
      input.dataset.focus = key;
      input.addEventListener("change", () => {
        void this.command("settings", { [key ?? ""]: input.checked });
      });
      row.append(input, element("span", "", label));
      this.body.append(row);
    }
    const label = element("label", "setting");
    label.append(element("span", "", "Sternzeichen"));
    const signs = element("select");
    signs.dataset.focus = "zodiac";
    for (const [id, name] of [
      ["", "Bitte wählen"],
      ["aries", "Widder"],
      ["taurus", "Stier"],
      ["gemini", "Zwillinge"],
      ["cancer", "Krebs"],
      ["leo", "Löwe"],
      ["virgo", "Jungfrau"],
      ["libra", "Waage"],
      ["scorpio", "Skorpion"],
      ["sagittarius", "Schütze"],
      ["capricorn", "Steinbock"],
      ["aquarius", "Wassermann"],
      ["pisces", "Fische"],
    ]) {
      const option = element("option", "", name);
      option.value = id ?? "";
      signs.append(option);
    }
    signs.value = wording(view.settings.zodiac_sign);
    signs.addEventListener("change", () => {
      void this.command("settings", { zodiac_sign: signs.value || null });
    });
    label.append(signs);
    this.body.append(label);
  }

  private itemsPanel(view: CatView): void {
    const live = view.objects.filter(
      (item) => !["consumed", "removed"].includes(wording(item.state)),
    );
    for (const item of pageItems(live, this.page, 3)) {
      const label = itemDisplayName(
        item.definition_id,
        wording(item.label, "Gegenstand"),
      );
      this.body.append(
        button(`${label} · ${this.itemState(wording(item.state))}`, () => {
          this.chosenItem = wording(item.instance_id);
          this.open("item");
        }),
      );
    }
    this.body.append(this.paginate(live.length, 3));
    const row = element("div", "action-row");
    for (const id of Object.keys(FOOD_NAMES))
      row.append(
        this.action(
          `${FOOD_NAMES[id]} hinlegen`,
          "place",
          { definition_id: id, x: 84, depth: 50 },
          true,
        ),
      );
    this.body.append(
      row,
      paragraph(
        "Du kannst einen Gegenstand im Zimmer ziehen oder antippen.",
        "secondary",
      ),
    );
  }

  private itemState(state: string): string {
    return (
      (
        {
          resting: "im Zimmer",
          user_held: "bei dir",
          pet_held: "bei Pochi",
          falling: "fällt",
          bouncing: "in Bewegung",
        } as Record<string, string>
      )[state] ?? "Gegenstand"
    );
  }

  private itemPanel(view: CatView): void {
    const item = view.objects.find(
      (value) => value.instance_id === this.chosenItem,
    );
    if (!item) {
      this.body.append(
        paragraph("Dieser Gegenstand ist nicht mehr verfügbar."),
      );
      return;
    }
    const instance_id = wording(item.instance_id);
    const revision = numeric(item.revision);
    this.title.textContent = itemDisplayName(item.definition_id);
    this.body.append(
      paragraph(this.itemState(wording(item.state))),
      this.action("Pochi anbieten", "offer", { instance_id, revision }, true),
      this.action(
        "In die Zimmermitte legen",
        "move",
        { instance_id, revision, x: 84, depth: 50 },
        true,
      ),
    );
    if (item.state === "pet_held") {
      const interaction =
        wording(item.interaction_id) ||
        wording(record(view.last_result).interaction_id) ||
        wording(this.lastResult.interaction_id);
      const consume = this.action(
        "Verwenden lassen",
        "item_consume",
        { instance_id, interaction_id: interaction },
        true,
      );
      consume.disabled = !interaction;
      this.body.append(
        consume,
        this.action(
          "Wieder ablegen",
          "item_put_down",
          { instance_id, revision, x: 84, depth: 50 },
          true,
        ),
      );
    }
  }

  private speechPanel(view: CatView): void {
    if (!view.speech.text) {
      this.body.append(paragraph("Pochi hat gerade nichts Neues zu erzählen."));
      return;
    }
    const pages = textPages(view.speech.text, 320);
    this.textPage = Math.min(this.textPage, pages.length - 1);
    this.body.append(paragraph(pages[this.textPage] ?? "", "spoken-text"));
    if (this.textPage > 0)
      this.body.append(
        button("Vorherige Seite", () => {
          this.textPage--;
          this.renderPanel();
        }),
      );
    if (this.textPage < pages.length - 1)
      this.body.append(
        button("Weiterlesen", () => {
          this.textPage++;
          this.renderPanel();
        }),
      );
    else {
      this.body.append(
        button(
          this.acknowledgedSpeech.has(view.speech.id) ? "Weiter" : "Gelesen",
          () => {
            void (async () => {
              if (!this.acknowledgedSpeech.has(view.speech.id)) {
                const reply = await this.command("speech_ack", {
                  id: view.speech.id,
                });
                if (!reply) return;
                this.acknowledgedSpeech.add(view.speech.id);
              }
              if (view.speech.story || view.speech.active)
                await this.command("speech_next", {
                  after_speech_id: view.speech.id,
                });
              else this.close();
            })();
          },
        ),
      );
    }
    this.body.append(
      paragraph(`${this.textPage + 1} / ${pages.length}`, "secondary"),
    );
  }

  private horoscopePanel(view: CatView): void {
    this.body.append(
      this.action("Horoskop vorlesen lassen", "horoscope", {}, true),
    );
    if (!view.settings.zodiac_sign)
      this.body.append(
        paragraph("Für das Horoskop braucht Pochi dein Sternzeichen."),
        this.menu("Sternzeichen wählen", "settings"),
      );
    if (view.speech.active)
      this.body.append(this.menu("Pochi zuhören", "speech"));
    const days = values(view.horoscope.days);
    for (const value of days) {
      const day = record(value);
      this.body.append(
        paragraph(
          `${wording(day.date)}${day.completed ? " · schon gelesen" : ""}`,
          "secondary",
        ),
      );
    }
  }

  private listText(entries: string[], empty: string): void {
    const items = entries.filter(Boolean);
    if (!items.length) {
      this.body.append(paragraph(empty));
      return;
    }
    for (const text of pageItems(items, this.page, 3))
      this.body.append(paragraph(text));
    this.body.append(this.paginate(items.length, 3));
  }

  private absencePanel(view: CatView): void {
    const absence = record(view.absence);
    const lines: string[] = [];
    for (const [key, label] of [
      ["food", "Futter verbraucht"],
      ["water", "Wasser verbraucht"],
      ["food_consumed", "Futter verbraucht"],
      ["water_consumed", "Wasser verbraucht"],
      ["food_remaining", "Futter übrig"],
      ["water_remaining", "Wasser übrig"],
    ]) {
      const value = absence[key ?? ""];
      if (typeof value === "number") lines.push(`${label}: ${value}`);
    }
    this.listText(
      lines,
      "Pochi hat ihren Futter- und Wasservorrat während deiner Abwesenheit genutzt.",
    );
    this.body.append(
      paragraph(
        `Noch im Vorrat: ${values(view.bowls.food).length} Futter · ${values(view.bowls.water).length} Wasser.`,
        "secondary",
      ),
      this.action("Weiter zu Pochi", "absence_ack"),
    );
  }

  private link(label: string, url: string): HTMLElement {
    if (!/^https?:\/\//.test(url)) return paragraph(label);
    const link = element("a", "", label);
    link.href = url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    return link;
  }

  private objectPointer(item: JsonObject, start: PointerEvent): void {
    if (this.drag || start.button !== 0 || !start.isPrimary) return;
    const owner = document.documentElement;
    try {
      owner.setPointerCapture(start.pointerId);
    } catch {
      return;
    }
    let dragging = false;
    let finishing = false;
    const dragId = crypto.randomUUID();
    let latest = { x: start.clientX, y: start.clientY };
    let started: Promise<CommandReply | undefined> | null = null;
    let moving = false;
    const definition = wording(item.definition_id);
    const key = `items.${definition}`;
    const ghost = this.assets.has(key)
      ? this.assets.image(key, "", "item-drag-ghost")
      : element(
          "span",
          "item-drag-ghost item-drag-marker",
          itemMarkerText(definition),
        );
    ghost.setAttribute("aria-hidden", "true");
    const pointArgs = (): Data | null => {
      const view = this.snapshot;
      if (
        view &&
        this.scene.petContains(latest.x, latest.y) &&
        !view.room.elevation
      ) {
        return {
          x: view.room.x,
          depth: view.room.depth,
          height: 0,
          offer: true,
        };
      }
      const point = this.scene.floorAt(latest.x, latest.y);
      return point ? { ...point, height: 0 } : null;
    };
    const sendMove = async (): Promise<void> => {
      if (moving || !dragId || finishing) return;
      const args = pointArgs();
      if (!args) return;
      moving = true;
      await this.command("object_drag_move", { gesture_id: dragId, ...args });
      moving = false;
    };
    const move = (event: PointerEvent): void => {
      if (event.pointerId !== start.pointerId) return;
      latest = { x: event.clientX, y: event.clientY };
      if (
        !dragging &&
        Math.hypot(latest.x - start.clientX, latest.y - start.clientY) >= 8
      ) {
        dragging = true;
        this.host.append(ghost);
        const initial = pointArgs() ?? {
          x: numeric(record(item.position).x, 84),
          depth: numeric(record(item.position).depth, 50),
        };
        started = this.command("object_drag_start", {
          instance_id: item.instance_id,
          revision: item.revision,
          gesture_id: dragId,
          ...initial,
        });
        void started.then((reply) => {
          if (reply) void sendMove();
        });
      }
      if (dragging) {
        event.preventDefault();
        ghost.style.transform = `translate(${latest.x}px,${latest.y}px) translate(-50%,-50%)`;
        void sendMove();
      }
    };
    const finish = async (cancelled: boolean): Promise<void> => {
      if (finishing) return;
      finishing = true;
      this.drag = null;
      ghost.remove();
      document.removeEventListener("pointermove", move, true);
      document.removeEventListener("pointerup", up, true);
      document.removeEventListener("pointercancel", cancel, true);
      document.removeEventListener("visibilitychange", hidden);
      owner.removeEventListener("lostpointercapture", lost);
      window.removeEventListener("blur", cancel);
      if (owner.hasPointerCapture(start.pointerId))
        owner.releasePointerCapture(start.pointerId);
      if (!dragging) {
        if (!cancelled) {
          this.chosenItem = wording(item.instance_id);
          this.open("item");
        }
        return;
      }
      const begun = started ? await started : undefined;
      const args = pointArgs();
      if (begun)
        await this.command(
          cancelled || !args ? "object_drag_cancel" : "object_drag_drop",
          { gesture_id: dragId, ...(args ?? {}) },
        );
    };
    const up = (event: PointerEvent): void => {
      if (event.pointerId === start.pointerId) {
        latest = { x: event.clientX, y: event.clientY };
        void finish(false);
      }
    };
    const cancel = (): void => {
      void finish(true);
    };
    const lost = (event: PointerEvent): void => {
      if (event.pointerId === start.pointerId) cancel();
    };
    const hidden = (): void => {
      if (document.hidden) cancel();
    };
    document.addEventListener("pointermove", move, {
      capture: true,
      passive: false,
    });
    document.addEventListener("pointerup", up, true);
    document.addEventListener("pointercancel", cancel, true);
    document.addEventListener("visibilitychange", hidden);
    owner.addEventListener("lostpointercapture", lost);
    window.addEventListener("blur", cancel);
    this.drag = { cancel };
  }

  private key = (event: KeyboardEvent): void => {
    if (event.key === "Escape" && this.panel) {
      event.preventDefault();
      this.close();
    }
    const modal = !this.game.element.hidden
      ? this.game.element
      : this.panel
        ? this.dialog
        : null;
    if (event.key !== "Tab" || !modal) return;
    const controls = [
      ...modal.querySelectorAll<HTMLElement>(
        "button:not(:disabled),select,input,a[href]",
      ),
    ].filter((node) => !node.hidden && node.offsetParent !== null);
    const first = controls[0],
      last = controls.at(-1);
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last?.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first?.focus();
    }
  };

  private userInput = (event: Event): void => {
    if (this.snapshot?.durability.phase !== "ready") return;
    if (
      !this.inputActivity.sample(
        {
          type: event.type,
          isTrusted: event.isTrusted,
          key: event instanceof KeyboardEvent ? event.key : undefined,
          buttons: event instanceof PointerEvent ? event.buttons : undefined,
        },
        performance.now(),
      )
    )
      return;
    void this.command("frontend_activity", { kind: "input" });
  };

  private message(text: string): void {
    if (this.noticeTimer) clearTimeout(this.noticeTimer);
    const pages = textPages(text, 110);
    this.notice.textContent = `${pages[0] ?? ""}${pages.length > 1 ? " …" : ""}`;
    this.notice.hidden = false;
    this.noticeTimer = setTimeout(() => {
      this.notice.hidden = true;
    }, 9000);
  }

  destroy(): void {
    if (this.destroyed) return;
    this.destroyed = true;
    this.unsubscribe?.();
    this.updateControls?.destroy();
    this.drag?.cancel();
    if (this.sceneInitialized) this.scene.destroy();
    this.game.destroy();
    document.removeEventListener("keydown", this.key);
    this.nativeBoundary.abort();
    document.removeEventListener("visibilitychange", this.visibility);
    if (this.noticeTimer) clearTimeout(this.noticeTimer);
    this.shell.remove();
  }
}
