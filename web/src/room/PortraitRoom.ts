import {
  restoreRestingObject,
  boxTransitionForeground,
  boxTransitionActive,
  BOX_FRONT,
  MOUSE_FLOOR_SCALE,
} from "./ObjectPlacement.ts";
import { poseDirection } from "./PoseDirection.ts";
import { heldMousePose } from "./HeldMousePose.ts";
import { playbackDefinition, playbackFrame } from "./AnimationPlayback.ts";
import { MotionPresenter } from "./MotionPresenter.ts";
import {
  Application,
  Assets,
  Container,
  Rectangle,
  Sprite,
  Text,
  Texture,
} from "pixi.js";
import type { FederatedPointerEvent } from "pixi.js";
import type {
  CatView,
  JsonObject,
  MotionReceipt,
} from "../bridge/contracts.ts";
import {
  containRoom,
  floorPoint,
  groomingIsShown,
  itemDisplayName,
  numeric,
  physicalPlayIsShown,
  projectPoint,
  record,
  values,
  wording,
} from "../ui/model.ts";
import { AssetCatalog } from "./AssetCatalog.ts";
import { alphaBounds } from "./motion.ts";

export interface RoomBounds {
  x: number;
  y: number;
  width: number;
  height: number;
  visible: boolean;
}

export interface RoomEvents {
  station(id: string): void;
  cat(): void;
  floor(point: { x: number; depth: number }): void;
  object(item: JsonObject, event: PointerEvent): void;
  error(message: string): void;
  bounds?(bounds: RoomBounds): void;
  motion?(
    kind: "motion_ready" | "motion_presented",
    args: MotionReceipt,
  ): Promise<boolean>;
  visible(
    view: CatView,
    targetVisible: (id: string) => boolean,
    renderedClip: string,
  ): void;
}

/** Fixed projection and sprite playback; positions/route decisions come from Python. */
export class PortraitRoom {
  private app = new Application();
  private world = new Container();
  private cat = new Sprite();
  private tree = new Sprite();
  private bedFront = new Sprite();
  private supportFront = new Sprite();
  private brush = new Sprite();
  private boxFront = new Sprite();
  private textures = new Map<string, Texture>();
  private pixels = new Map<string, ImageData>();
  private frames = new Map<string, Texture[]>();
  private alpha = new Map<string, ReturnType<typeof alphaBounds>>();
  private objects = new Map<string, Sprite>();
  private heldObjects = new Set<string>();
  private staticObjects = new Map<string, Sprite>();
  private snapshot: CatView | null = null;
  private motion = new MotionPresenter();
  private clip = "idle";
  private profile = "";
  private profileIdentity = "";
  private profileSince = 0;
  private serial = -1;
  private since = 0;
  private received = 0;
  private from = { x: 84, depth: 50, elevation: 0 };
  private display = { x: 84, depth: 50, elevation: 0 };
  private reduced = matchMedia("(prefers-reduced-motion: reduce)");
  private observer?: ResizeObserver;
  private destroyed = false;
  private appReady = false;
  private appDestroyed = false;
  private variant = "";
  private enabled = false;

  constructor(
    private host: HTMLElement,
    private assets: AssetCatalog,
    private events: RoomEvents,
  ) {}

  async initialize(): Promise<void> {
    await this.app.init({
      resizeTo: this.host,
      backgroundAlpha: 0,
      antialias: false,
      resolution: Math.min(2, devicePixelRatio || 1),
      autoDensity: true,
      preference: "webgl",
    });
    this.appReady = true;
    if (this.destroyed) {
      this.destroy();
      return;
    }
    this.app.canvas.setAttribute("aria-label", "Katzenzimmer");
    this.host.append(this.app.canvas);
    this.world.sortableChildren = true;
    this.app.stage.addChild(this.world);
    await Promise.all(
      Object.keys(this.assets.manifest.assets)
        .filter(
          (key) =>
            key.startsWith("room.") ||
            key.startsWith("pochi.") ||
            key.startsWith("items."),
        )
        .map(async (key) => {
          const texture = await Assets.load<Texture>(this.assets.url(key));
          texture.source.style.scaleMode = "nearest";
          this.textures.set(key, texture);
          const source = texture.source.resource as CanvasImageSource;
          const canvas = document.createElement("canvas");
          canvas.width = texture.width;
          canvas.height = texture.height;
          const context = canvas.getContext("2d", { willReadFrequently: true });
          if (context) {
            context.drawImage(source, 0, 0);
            this.pixels.set(
              key,
              context.getImageData(0, 0, canvas.width, canvas.height),
            );
          }
        }),
    );
    if (this.destroyed) return;
    const background = new Sprite(
      this.texture(wording(this.assets.manifest.room.background)),
    );
    background.zIndex = -1000;
    background.eventMode = "static";
    background.on("pointertap", (event: FederatedPointerEvent) => {
      const point = this.floorAt(event.clientX, event.clientY);
      if (point) this.events.floor(point);
    });
    this.world.addChild(background);
    const targets: Record<string, string> = {
      bed: "bed",
      food: "food",
      water: "water",
      mouse: "mouse",
    };
    for (const item of this.assets.objects()) {
      const key = wording(item.asset);
      const id = wording(item.id);
      const sprite = new Sprite(this.texture(key));
      const origin = values(item.origin);
      sprite.position.set(numeric(origin[0]), numeric(origin[1]));
      sprite.scale.set(numeric(item.scale, 1));
      sprite.zIndex = numeric(item.depth);
      if (targets[id]) this.bindStation(sprite, key, targets[id] ?? id);
      this.world.addChild(sprite);
      this.staticObjects.set(id, sprite);
    }
    this.tree.zIndex = 275;
    this.world.addChild(this.tree);
    this.cat.eventMode = "static";
    this.cat.cursor = "pointer";
    this.cat.on("pointertap", () => this.events.cat());
    this.world.addChild(this.cat);
    this.bedFront.texture = this.texture("room.bed-front");
    this.bedFront.visible = false;
    const front = values(record(this.assets.manifest.care.bed).frontOrigin);
    this.bedFront.position.set(numeric(front[0], 97), numeric(front[1], 251.4));
    this.bedFront.scale.set(0.7);
    this.world.addChild(this.bedFront);
    this.supportFront.visible = false;
    this.world.addChild(this.supportFront);
    if (this.textures.has("room.brush")) {
      this.brush.texture = this.texture("room.brush");
      this.brush.visible = false;
      this.world.addChild(this.brush);
    }
    const boxTexture = this.textures.get("room.box-empty");
    if (boxTexture) {
      this.boxFront.texture = new Texture({
        source: boxTexture.source,
        frame: new Rectangle(
          BOX_FRONT.x,
          BOX_FRONT.y,
          BOX_FRONT.width,
          BOX_FRONT.height,
        ),
      });
      this.boxFront.anchor.set(
        BOX_FRONT.pivotX / BOX_FRONT.width,
        BOX_FRONT.pivotY / BOX_FRONT.height,
      );
      this.boxFront.scale.set(0.7);
      this.boxFront.visible = false;
      this.world.addChild(this.boxFront);
    }
    this.observer = new ResizeObserver(() => this.fit());
    this.observer.observe(this.host);
    this.app.ticker.add(this.draw);
    this.fit();
  }

  private texture(key: string): Texture {
    const found = this.textures.get(key);
    if (!found) throw new Error(`Missing room texture: ${key}`);
    return found;
  }

  private alphaHit(
    key: string,
    anchorX = 0,
    anchorY = 0,
  ): { contains(x: number, y: number): boolean } {
    return {
      contains: (x, y) => {
        const data = this.pixels.get(key);
        if (!data) return true;
        const px = Math.floor(x + anchorX),
          py = Math.floor(y + anchorY);
        return (
          px >= 0 &&
          py >= 0 &&
          px < data.width &&
          py < data.height &&
          (data.data[(py * data.width + px) * 4 + 3] ?? 0) >= 32
        );
      },
    };
  }

  private bindStation(sprite: Sprite, key: string, id: string): void {
    sprite.eventMode = "static";
    sprite.cursor = "pointer";
    sprite.hitArea = this.alphaHit(key);
    sprite.on("pointertap", (event: FederatedPointerEvent) => {
      event.stopPropagation();
      this.events.station(id);
    });
  }

  update(view: CatView): void {
    this.from = { ...this.display };
    this.received = performance.now();
    this.snapshot = view;
    if ((view.presentation.profile_id ?? "") !== this.profileIdentity) {
      this.profileIdentity = view.presentation.profile_id ?? "";
      this.profileSince =
        this.received - (view.presentation.profile_elapsed ?? 0) * 1000;
    }
    this.motion.update(view.presentation.motion, this.received);
    if (this.variant !== view.room.variant) {
      this.variant = view.room.variant;
      const variant = record(
        record(this.assets.manifest.room.variants)[this.variant],
      );
      const key = wording(variant.asset);
      this.tree.texture = this.texture(key);
      const origin = values(variant.origin);
      this.tree.position.set(numeric(origin[0]), numeric(origin[1]));
      this.tree.scale.set(numeric(variant.scale, 0.7));
      this.tree.removeAllListeners();
      this.bindStation(this.tree, key, "tree");
    }
    this.updateObjects(view);
  }

  private updateObjects(view: CatView): void {
    const live = new Set<string>();
    const staticMouse = this.staticObjects.get("mouse");
    if (staticMouse)
      staticMouse.visible = !view.objects.some(
        (item) => item.definition_id === "toy_mouse",
      );
    this.heldObjects.clear();
    for (const item of view.objects) {
      const id = wording(item.instance_id);
      const position = record(item.position);
      const held = item.state === "pet_held";
      if (
        !id ||
        (!held && !Object.keys(position).length) ||
        ["consumed", "removed", "user_held"].includes(wording(item.state))
      )
        continue;
      live.add(id);
      if (held) this.heldObjects.add(id);
      const definition = wording(item.definition_id);
      let sprite = this.objects.get(id);
      if (!sprite) {
        const illustrated = this.textures.has(`items.${definition}`);
        const key =
          definition === "toy_mouse"
            ? "room.mouse"
            : ["cat_box", "cardboard_box"].includes(definition)
              ? "room.box-empty"
              : illustrated
                ? `items.${definition}`
                : "ui.button";
        sprite = new Sprite(this.texture(key));
        sprite.anchor.set(0.5, 1);
        sprite.scale.set(definition === "toy_mouse" ? MOUSE_FLOOR_SCALE : 0.7);
        if (
          !illustrated &&
          !["toy_mouse", "cat_box", "cardboard_box"].includes(definition)
        ) {
          const marker = new Text({
            text:
              definition === "horoscope_book"
                ? "Buch"
                : definition === "water"
                  ? "Wasser"
                  : "Objekt",
            style: {
              fontFamily: "monospace",
              fontSize: 10,
              fontWeight: "bold",
              fill: 0x523d43,
            },
          });
          marker.anchor.set(0.5);
          marker.position.set(0, -sprite.texture.height / 2);
          sprite.addChild(marker);
          sprite.label = itemDisplayName(definition);
        }
        sprite.hitArea = this.alphaHit(
          key,
          sprite.texture.width / 2,
          sprite.texture.height,
        );
        sprite.eventMode = "static";
        sprite.cursor = "grab";
        sprite.on("pointerdown", (event: FederatedPointerEvent) => {
          event.stopPropagation();
          const current = this.snapshot?.objects.find(
            (entry) => entry.instance_id === id,
          );
          if (current)
            this.events.object(current, event.nativeEvent as PointerEvent);
        });
        this.world.addChild(sprite);
        this.objects.set(id, sprite);
      }
      const depth = numeric(position.depth, numeric(item.depth));
      const [x, y] = projectPoint(
        numeric(position.x),
        depth,
        numeric(position.height),
      );
      sprite.position.set(x, y);
      if (!held) restoreRestingObject(sprite, definition);
      if (["cat_box", "cardboard_box"].includes(definition))
        sprite.anchor.set(0.5, 61 / 64);
      sprite.zIndex = 188 + depth + 0.1;
    }
    for (const [id, sprite] of this.objects)
      if (!live.has(id)) {
        sprite.destroy();
        this.objects.delete(id);
      }
  }

  private clipFrames(
    id: string,
    definition?: Record<string, unknown>,
  ): Texture[] {
    const cached = this.frames.get(id);
    if (cached) return cached;
    const clip =
      definition ??
      this.assets.manifest.clips[id] ??
      this.assets.manifest.clips.idle ??
      {};
    const sheet = this.texture(wording(clip.asset, "pochi.idle"));
    const frames = values(clip.frames).map((value) => {
      const r = values(value);
      return new Texture({
        source: sheet.source,
        frame: new Rectangle(
          numeric(r[0]),
          numeric(r[1]),
          numeric(r[2], 64),
          numeric(r[3], 64),
        ),
      });
    });
    this.frames.set(id, frames);
    return frames;
  }

  private draw = (): void => {
    const view = this.snapshot;
    if (!view) return;
    const now = performance.now();
    const room = view.room;
    const display = this.motion.sample(
      now,
      this.enabled && !document.hidden && view.durability.phase === "ready",
    );
    const motion = display?.motion;
    const sampled = display;
    const receipt = this.motion.receipt(now, this.enabled && !document.hidden);
    if (receipt && this.events.motion)
      void this.events
        .motion(receipt.kind, receipt.args)
        .then((accepted) => {
          this.motion.complete(
            receipt.kind,
            receipt.args.motion_id,
            accepted,
            receipt.args.generation,
          );
        })
        .catch(() =>
          this.motion.complete(
            receipt.kind,
            receipt.args.motion_id,
            false,
            receipt.args.generation,
          ),
        );
    const fraction =
      this.reduced.matches || !room.moving
        ? 1
        : Math.min(1, (now - this.received) / 250);
    this.display = sampled?.point ?? {
      x: this.from.x + (room.x - this.from.x) * fraction,
      depth: this.from.depth + (room.depth - this.from.depth) * fraction,
      elevation:
        this.from.elevation + (room.elevation - this.from.elevation) * fraction,
    };
    const heldMotionPose =
      motion?.kind === "jump" &&
      (motion.phase === "prepare" || motion.pose_locked);
    const requested = heldMotionPose
      ? (motion?.hold_pose ?? "idle")
      : motion?.kind === "jump"
        ? "jump"
        : motion?.kind === "walk"
          ? "running"
          : view.presentation.clip;
    const clipId = this.assets.manifest.clips[requested]
      ? requested
      : view.pet.sleeping
        ? "sleeping"
        : "idle";
    const profileId = motion
      ? ""
      : (view.presentation.profile ?? view.presentation.playback_profile ?? "");
    if (
      this.clip !== clipId ||
      this.profile !== profileId ||
      this.serial !== view.presentation.serial
    ) {
      this.clip = clipId;
      this.profile = profileId;
      this.serial = view.presentation.serial;
      this.since = now;
    }
    const clip = playbackDefinition(
      this.assets.manifest.clips,
      this.assets.manifest.playbackProfiles ?? {},
      this.clip,
      this.profile,
    );
    const frames = this.clipFrames(`${this.clip}:${this.profile}`, clip);
    const physicalPlay = physicalPlayIsShown(view, this.clip);
    const phaseFrame = playbackFrame(
      clip,
      frames.length,
      now - (this.profileIdentity ? this.profileSince : this.since),
      view.presentation.timings,
      physicalPlay,
    );
    const selected =
      motion?.kind === "jump" &&
      !heldMotionPose &&
      sampled?.frame !== null &&
      sampled?.frame !== undefined
        ? sampled.frame
        : heldMotionPose
          ? (motion?.hold_frame ?? (this.clip === "dead_2" ? 4 : 0))
          : room.activity === "groom" && this.clip === "chilling"
            ? 0
            : physicalPlay
              ? this.reduced.matches
                ? 0
                : phaseFrame
              : (view.presentation.frame ??
                (this.reduced.matches ? 0 : phaseFrame));
    this.cat.texture =
      frames[Math.max(0, Math.min(frames.length - 1, selected))] ??
      Texture.EMPTY;
    this.app.canvas.dataset.catClip = this.clip;
    this.app.canvas.dataset.supportId = room.support_id;
    this.app.canvas.dataset.moving = String(room.moving);
    this.app.canvas.dataset.motionId = motion?.id ?? "";
    this.app.canvas.dataset.motionPhase = motion?.phase ?? "";
    this.app.canvas.dataset.catFrame = String(selected);
    const baseline = numeric(
      values(clip.pivot)[1],
      numeric(clip.baselineY, 64),
    );
    this.cat.anchor.set(0.5, baseline / 64);
    this.cat.scale.set(
      motion
        ? poseDirection(this.clip, motion.facing, numeric(clip.nativeFacing)) *
            0.7
        : view.presentation.mirror
          ? -0.7
          : 0.7,
      0.7,
    );
    const [x, y] = projectPoint(
      this.display.x,
      this.display.depth,
      this.display.elevation,
    );
    this.cat.position.set(x, y + (sampled?.offsetY ?? 0));
    this.cat.zIndex = 188 + this.display.depth;
    this.bedFront.visible = false;
    this.supportFront.visible = false;
    const maskSupport =
      motion?.kind === "jump"
        ? motion.phase === "flight"
          ? ""
          : motion.phase === "prepare"
            ? (motion.source_support ?? "")
            : (motion.target_support ?? "")
        : room.support_id;
    if (
      motion?.kind === "jump" &&
      [motion.source_support, motion.target_support].some((id) =>
        id?.startsWith("tree_"),
      )
    )
      this.cat.zIndex = 275.1;
    const station = view.presentation.station_id ?? room.station;
    if (
      ["food", "food_bowl", "water", "water_bowl"].includes(station ?? "") &&
      this.clip === "happy" &&
      !room.moving
    ) {
      const water = station?.includes("water");
      const bowl = this.staticObjects.get(water ? "water" : "food");
      if (bowl) {
        this.cat.anchor.set(0, 0);
        this.cat.scale.set(0.7);
        this.cat.position.set(bowl.x - 0.7, bowl.y - 39.2);
        this.cat.zIndex = 315.5;
      }
    } else if (maskSupport === "bed" && this.clip === "sleeping") {
      const bed = record(this.assets.manifest.care.bed);
      const origin = values(bed.origin);
      this.cat.anchor.set(0, 0);
      this.cat.position.set(numeric(origin[0], 113), numeric(origin[1], 213));
      this.cat.zIndex = 266.1;
      this.bedFront.zIndex = 266.2;
      this.bedFront.visible = true;
    } else if (maskSupport === "bed") {
      this.cat.zIndex = Math.max(266.1, this.cat.zIndex);
      this.bedFront.zIndex = this.cat.zIndex + 0.1;
      this.bedFront.visible = !room.moving || motion?.phase === "landing";
    } else if (
      maskSupport.startsWith("tree_") &&
      maskSupport !== "tree_entry"
    ) {
      this.cat.zIndex = 275.1;
      const variant = record(
        record(this.assets.manifest.room.variants)[this.variant],
      );
      const mask = record(record(variant.foregrounds)[maskSupport]);
      const key = wording(mask.asset);
      if (key && this.textures.has(key)) {
        this.supportFront.texture = this.texture(key);
        const origin = values(mask.origin);
        this.supportFront.position.set(numeric(origin[0]), numeric(origin[1]));
        this.supportFront.scale.set(numeric(mask.scale, 0.7));
        this.supportFront.zIndex = 275.2;
        this.supportFront.visible = true;
      }
    }
    if (
      room.activity === "physical_play" &&
      ["mouse", "play_mouse", "toy"].includes(station ?? "")
    )
      this.cat.zIndex = 315.5;
    this.boxFront.visible = false;
    const boxTransition = boxTransitionActive(motion, view.presentation.box);
    const boxOccupied =
      ["box_1", "box_2", "box_3"].includes(this.clip) ||
      this.profile.startsWith("box_");
    for (const item of view.objects) {
      if (["cat_box", "cardboard_box"].includes(wording(item.definition_id))) {
        const sprite = this.objects.get(wording(item.instance_id));
        if (sprite) {
          const boxDepth = numeric(
            record(item.position).depth,
            numeric(item.depth),
          );
          sprite.zIndex = 188 + boxDepth + 0.1;
          if (
            item.instance_id === view.presentation.box?.instance_id &&
            boxTransitionForeground(
              motion,
              view.presentation.box,
              this.display.depth,
              boxDepth,
            )
          ) {
            sprite.zIndex = this.cat.zIndex - 0.1;
            this.boxFront.position.copyFrom(sprite.position);
            this.boxFront.zIndex = this.cat.zIndex + 0.1;
            this.boxFront.visible = true;
          }
          sprite.visible = !(view.presentation.box
            ? view.presentation.box.occupied &&
              view.presentation.box.instance_id === item.instance_id
            : boxOccupied);
        }
      }
    }
    this.app.canvas.dataset.boxFrontVisible = String(this.boxFront.visible);
    this.app.canvas.dataset.boxMotionRecipe = boxTransition
      ? (motion?.recipe ?? "")
      : "";
    const groomTime = now - this.since;
    this.brush.visible =
      groomingIsShown(view, this.clip) &&
      groomTime < 1200 &&
      this.textures.has("room.brush");
    if (this.brush.visible) {
      const progress = this.reduced.matches
        ? 0.5
        : (Math.sin(Math.min(1, groomTime / 1200) * Math.PI * 4) + 1) / 2;
      const nativeX = 39 + progress,
        nativeY = 44 + 4 * progress;
      this.brush.anchor.set(0.5, 5 / this.brush.texture.height);
      this.brush.rotation = (135 * Math.PI) / 180;
      this.brush.scale.set(0.5);
      this.brush.position.set(
        this.cat.x - 22.4 + nativeX * 0.7,
        this.cat.y - 44.8 + nativeY * 0.7,
      );
      this.brush.zIndex = this.cat.zIndex + 0.5;
    }
    this.app.canvas.dataset.heldMouseMode = "";
    this.app.canvas.dataset.heldMouseInstance = "";
    for (const id of this.heldObjects) {
      const sprite = this.objects.get(id);
      if (sprite) {
        const item = view.objects.find((entry) => entry.instance_id === id);
        const attachment =
          item?.definition_id === "toy_mouse"
            ? heldMousePose({
                instanceId: id,
                floorSupported:
                  !room.moving &&
                  room.elevation === 0 &&
                  this.cat.anchor.x === 0.5,
                toy: view.presentation.toy,
                clipId: this.clip,
                clip,
                carry: this.assets.manifest.toyCarry ?? {},
                playContact: record(
                  values(record(this.assets.manifest.room.geometry).supports)
                    .map(record)
                    .find((support) => support.id === "toy")?.playContact,
                ),
                frame: selected,
                mirror: this.cat.scale.x < 0,
                actor: this.cat.position,
                itemAnchor: {
                  x: sprite.texture.width * sprite.anchor.x,
                  y: sprite.texture.height * sprite.anchor.y,
                },
              })
            : null;
        if (item?.definition_id === "toy_mouse") {
          sprite.visible = attachment !== null;
          if (attachment) {
            sprite.position.set(attachment.x, attachment.y);
            sprite.scale.set(attachment.scaleX, attachment.scaleY);
            this.app.canvas.dataset.heldMouseMode = attachment.mode;
            this.app.canvas.dataset.heldMouseInstance = id;
          }
        } else {
          sprite.position.set(
            this.cat.x + (this.cat.scale.x < 0 ? -11 : 11),
            this.cat.y - 6,
          );
          sprite.scale.set(0.4);
        }
        sprite.zIndex = this.cat.zIndex + (attachment?.layerOffset ?? 0.3);
      }
    }
    this.cat.hitArea = {
      contains: (px, py) => {
        const frame = this.cat.texture.frame;
        const data = this.pixels.get(wording(clip.asset));
        const ix = Math.floor(px + this.cat.anchor.x * 64 + frame.x),
          iy = Math.floor(py + this.cat.anchor.y * 64 + frame.y);
        return (
          !data ||
          (ix >= frame.x &&
            iy >= frame.y &&
            ix < frame.x + 64 &&
            iy < frame.y + 64 &&
            (data.data[(iy * data.width + ix) * 4 + 3] ?? 0) >= 32)
        );
      },
    };
    this.reportBounds(wording(clip.asset));
    if (this.enabled && !document.hidden)
      this.events.visible(
        view,
        (id) => this.objects.get(id)?.visible === true,
        this.clip,
      );
  };

  private reportBounds(asset: string): void {
    if (!this.events.bounds) return;
    const frame = this.cat.texture.frame;
    const key = `${asset}:${frame.x}:${frame.y}`;
    let bounds = this.alpha.get(key);
    if (bounds === undefined) {
      const source = this.pixels.get(asset);
      bounds = source ? alphaBounds(source.data, source.width, frame) : null;
      this.alpha.set(key, bounds);
    }
    if (!bounds) {
      this.events.bounds({ x: 0, y: 0, width: 0, height: 0, visible: false });
      return;
    }
    const left = bounds.x - this.cat.anchor.x * 64;
    const top = bounds.y - this.cat.anchor.y * 64;
    const first = this.cat.toGlobal({ x: left, y: top });
    const last = this.cat.toGlobal({
      x: left + bounds.width,
      y: top + bounds.height,
    });
    const canvas = this.app.canvas.getBoundingClientRect();
    const host = this.host.getBoundingClientRect();
    const scaleX = canvas.width / this.app.screen.width;
    const scaleY = canvas.height / this.app.screen.height;
    this.events.bounds({
      x: canvas.left - host.left + Math.min(first.x, last.x) * scaleX,
      y: canvas.top - host.top + Math.min(first.y, last.y) * scaleY,
      width: Math.abs(last.x - first.x) * scaleX,
      height: Math.abs(last.y - first.y) * scaleY,
      visible: this.cat.visible && !document.hidden,
    });
  }

  resetPresentationClock(): void {
    this.motion.resetClock(performance.now());
  }

  setEnabled(enabled: boolean): void {
    if (enabled !== this.enabled) this.resetPresentationClock();
    this.enabled = enabled;
    this.world.eventMode = enabled ? "passive" : "none";
  }

  floorAt(
    clientX: number,
    clientY: number,
  ): { x: number; depth: number } | null {
    const bounds = this.app.canvas.getBoundingClientRect();
    const fit = containRoom(bounds.width, bounds.height);
    return fit.scale > 0
      ? floorPoint(
          (clientX - bounds.left - fit.x) / fit.scale,
          (clientY - bounds.top - fit.y) / fit.scale,
        )
      : null;
  }

  petContains(clientX: number, clientY: number): boolean {
    const canvas = this.app.canvas.getBoundingClientRect();
    const bounds = this.cat.getBounds();
    const x = clientX - canvas.left,
      y = clientY - canvas.top;
    return (
      x >= bounds.x &&
      y >= bounds.y &&
      x <= bounds.x + bounds.width &&
      y <= bounds.y + bounds.height
    );
  }

  private fit(): void {
    if (this.host.clientWidth > 0 && this.host.clientHeight > 0) {
      this.app.renderer.resize(this.host.clientWidth, this.host.clientHeight);
    }
    const frame = containRoom(this.host.clientWidth, this.host.clientHeight);
    this.world.position.set(frame.x, frame.y);
    this.world.scale.set(frame.scale);
  }

  destroy(): void {
    this.destroyed = true;
    this.observer?.disconnect();
    if (!this.appReady || this.appDestroyed) return;
    this.appDestroyed = true;
    this.app.ticker.remove(this.draw);
    this.app.destroy(true, { children: true });
  }
}
