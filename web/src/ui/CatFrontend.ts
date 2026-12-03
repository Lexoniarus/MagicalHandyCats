import { ActorCue } from "./ActorCue.ts";
import { ObjectDragController } from "./ObjectDragController.ts";
import { InformationMenus } from "./InformationMenus.ts";
import { ObjectMenus } from "./ObjectMenus.ts";
import { CareMenus } from "./CareMenus.ts";
import type { CatView, CommandReply, JsonObject } from "../bridge/contracts.ts";
import { CatRoomClient } from "../bridge/CatRoomClient.ts";
import { AssetCatalog } from "../room/AssetCatalog.ts";
import { PortraitRoom } from "../room/PortraitRoom.ts";
import { GamePanel } from "../games/GamePanel.ts";
import { button, element, paragraph } from "./dom.ts";
import {
  durabilityRecovery,
  commandSucceeded,
  numeric,
  pageItems,
  panelViewSignature,
  physicalPlayIsShown,
  record,
  roomActivityLabel,
  ResultNotices,
  textPages,
  wording,
  type Data,
} from "./model.ts";
import { VisibleReceipts } from "./VisibleReceipts.ts";
import { SpeechBubble } from "./SpeechBubble.ts";
import { InputActivity } from "./InputActivity.ts";
import { UpdateControls, type UpdateSource } from "./UpdateControls.ts";

const STATIONS: Record<string, string> = {
  food: "food",
  water: "water",
  bed: "bed",
  tree: "tree",
  mouse: "mouse",
};

/** DOM composition root: only navigation, focus and input drafts are local state. */
export class CatFrontend {
  private informationMenus = new InformationMenus();
  private objectMenus = new ObjectMenus();
  private careMenus = new CareMenus();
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
  private actorCue = new ActorCue();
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
  private drag: ObjectDragController | null = null;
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
    this.speech = new SpeechBubble(
      this.stage,
      assets,
      this.command,
      this.actorCue,
    );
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
    this.game = new GamePanel(
      assets,
      this.command,
      () => this.open("care"),
      this.actorCue,
    );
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
      motion: async (kind, args) => {
        const reply = await this.command(kind, { ...args });
        return commandSucceeded(reply);
      },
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
      "motion_ready",
      "motion_presented",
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
    this.actorCue.update(view, performance.now());
    this.scene.update(view);
    this.game.updateSpeech(
      this.actorCue.value ?? view.speech,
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
      this.actorCue.value ?? view.speech,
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
        physicalPlayIsShown(view, renderedClip) &&
          (physicalPlay.kind !== "toy" ||
            targetVisible(wording(view.presentation.toy?.instance_id)) ||
            this.drag?.visibleInstanceId ===
              view.presentation.toy?.instance_id),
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
        this.visibleReceipts.complete(id, commandSucceeded(reply));
      });
    }
    this.visibleReceipts.retain(current);
  }

  private visibility = (): void => {
    this.visibleReceipts.reset();
    this.scene.resetPresentationClock();
    this.game.resetSpeechVisibility();
    this.speech.resetVisibility();
    if (!document.hidden) {
      this.presentationModal = null;
      this.syncModal();
      if (this.panel) this.renderPanel();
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
        this.careMenus.statusPanel(this.menuSurface(), view);
        break;
      case "wishes":
        this.careMenus.wishesPanel(this.menuSurface(), view);
        break;
      case "moodlets":
        this.careMenus.moodletsPanel(this.menuSurface(), view);
        break;
      case "care":
        this.careMenus.carePanel(this.menuSurface());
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
        this.careMenus.foodPanel(this.menuSurface(), view);
        break;
      case "water":
        this.careMenus.waterPanel(this.menuSurface(), view);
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
        this.careMenus.playPanel(this.menuSurface(), view);
        break;
      case "tree":
        this.careMenus.treePanel(this.menuSurface(), view);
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
        this.careMenus.socialPanel(this.menuSurface(), view);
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
        this.careMenus.settingsPanel(this.menuSurface(), view);
        break;
      case "updates":
        if (this.updateControls) this.body.append(this.updateControls.element);
        break;
      case "items":
        this.objectMenus.itemsPanel(this.menuSurface(), view);
        break;
      case "item":
        this.objectMenus.itemPanel(this.menuSurface(), view);
        break;
      case "speech":
        this.informationMenus.speechPanel(this.menuSurface(), view);
        break;
      case "horoscope":
        this.informationMenus.horoscopePanel(this.menuSurface(), view);
        break;
      case "forecast":
        this.informationMenus.listText(
          this.menuSurface(),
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
        this.informationMenus.absencePanel(this.menuSurface(), view);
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

  private menuSurface(): import("./MenuSurface.ts").MenuSurface {
    const owner = this;
    return {
      assets: this.assets,
      cue: this.actorCue,
      body: this.body,
      title: this.title,
      get page() {
        return owner.page;
      },
      set page(value) {
        owner.page = value;
      },
      get textPage() {
        return owner.textPage;
      },
      set textPage(value) {
        owner.textPage = value;
      },
      get chosenGame() {
        return owner.chosenGame;
      },
      set chosenGame(value) {
        owner.chosenGame = value;
      },
      get chosenItem() {
        return owner.chosenItem;
      },
      set chosenItem(value) {
        owner.chosenItem = value;
      },
      lastResult: this.lastResult,
      updateControls: this.updateControls,
      acknowledgedSpeech: this.acknowledgedSpeech,
      action: (label, command, args, stay) =>
        this.action(label, command, args, stay),
      command: this.command,
      menu: (label, panel) => this.menu(label, panel),
      paginate: (count, size) => this.paginate(count, size),
      open: (panel) => this.open(panel),
      close: (resume) => this.close(resume),
      renderPanel: () => this.renderPanel(),
      wishTitle: (wish) => this.wishTitle(wish),
      link: (label, url) => this.link(label, url),
    };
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
    const controller = new ObjectDragController(
      {
        host: this.host,
        assets: this.assets,
        command: this.command,
        point: (x, y) => {
          const view = this.snapshot;
          if (view && this.scene.petContains(x, y) && !view.room.elevation)
            return {
              x: view.room.x,
              depth: view.room.depth,
              height: 0,
              offer: true,
            };
          const point = this.scene.floorAt(x, y);
          return point ? { ...point, height: 0 } : null;
        },
        inspect: (current) => {
          this.chosenItem = wording(current.instance_id);
          this.open("item");
        },
        done: () => {
          this.drag = null;
        },
      },
      item,
      start,
    );
    this.drag = controller.active ? controller : null;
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
    this.informationMenus.destroy();
    document.removeEventListener("keydown", this.key);
    this.nativeBoundary.abort();
    document.removeEventListener("visibilitychange", this.visibility);
    if (this.noticeTimer) clearTimeout(this.noticeTimer);
    this.shell.remove();
  }
}
