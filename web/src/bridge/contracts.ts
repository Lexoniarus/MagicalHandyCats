/** Detached browser projections. Python owns all gameplay and persistence. */
export type JsonValue =
  null | boolean | number | string | JsonValue[] | JsonObject;
export interface JsonObject {
  [key: string]: JsonValue;
}
export interface WishView extends JsonObject {
  instance_id: number;
  definition_id: string;
  area: string;
  target_id: string;
  pinned: boolean;
  remaining_seconds: number;
}
export interface PetView extends JsonObject {
  satiety: number;
  energy: number;
  fun: number;
  social: number;
  affection: number;
  hygiene: number;
  hydration: number;
  mood: number;
  friendship: number;
  sleeping: boolean;
  wishes: WishView[];
}
export interface RoomPoint {
  x: number;
  depth: number;
  elevation: number;
}
export interface MotionSample extends RoomPoint {
  progress: number;
}
export interface MotionPhase {
  name: "walk" | "prepare" | "flight" | "landing";
  start: number;
  duration: number;
  frame_start: number | null;
  frame_end: number | null;
}
export interface MotionTimeline {
  version: 2;
  elapsed: number;
  total_duration: number;
  phases: MotionPhase[];
  flight_samples: MotionSample[];
  facing: number;
}
export interface MotionReceipt {
  motion_id: string;
  episode_id: string;
  generation: string;
}
export interface PresentationCue {
  id: string;
  actor_id: string;
  generation: string;
  kind: "text" | "emote";
  text: string;
  emote: string;
  elapsed: number;
  duration: number;
  requires_ack: boolean;
}
export interface MotionView {
  version: 1;
  id: string;
  episode_id?: string;
  generation?: string;
  recipe?: string;
  contact_object?: string | null;
  lifecycle?: "planned" | "running" | "awaiting_settle";
  timeline?: MotionTimeline;
  kind: "walk" | "jump";
  phase: "walk" | "prepare" | "flight" | "landing";
  phase_elapsed: number;
  duration: number;
  progress: number;
  from: RoomPoint;
  to: RoomPoint;
  facing: number;
  frame: number | null;
  frame_start?: number;
  frame_end?: number;
  frame_seconds?: number;
  frame_offsets_y?: number[];
  samples: MotionSample[];
  source_support: string | null;
  target_support: string | null;
  hold_pose?: string;
  pose_locked?: boolean;
  hold_frame?: number | null;
}
export interface ReadinessReason extends JsonObject {
  need: string;
  value: number;
  release_at: number;
  text: string;
}
export interface ReadinessView {
  ready: boolean;
  reasons: ReadinessReason[];
}
export interface SupportView extends JsonObject {
  id: string;
  label: string;
  station_id: string;
  allowed_poses: string[];
  available: boolean;
}
export interface RoomView {
  x: number;
  depth: number;
  elevation: number;
  support_id: string;
  variant: "perch" | "stairs";
  moving: boolean;
  route: RoomPoint[];
  station: string | null;
  activity: string | null;
  geometry_revision: number;
  phase?: string | null;
  accepted?: boolean;
  blocked_reason?: string | null;
  supports: SupportView[];
  episode_id: string | null;
  facing: number;
  migration?: {
    version: number;
    phase:
      | "legacy_escape"
      | "legacy_settle"
      | "legacy_departure"
      | "complete"
      | "recovery_required"
      | "recovered";
    reason?: string;
  } | null;
}
export interface PresentationView {
  profile?: string | null;
  profile_elapsed?: number;
  profile_id?: string | null;
  box?: {
    instance_id: string;
    occupied: boolean;
    transitioning?: boolean;
  } | null;
  playback_profile?: string | null;
  generation?: string;
  cue?: PresentationCue | null;
  toy?: {
    instance_id: string;
    phase: string;
    home: { x: number; depth: number };
    joint: boolean;
    elapsed: number;
  } | null;
  clip: string;
  serial: number;
  frame: number | null;
  timings: number[] | null;
  mirror: boolean;
  station_id: string | null;
  expression: string | null;
  inspection?: JsonObject | null;
  feedback?: JsonObject | null;
  physical_play?: JsonObject | null;
  object_phase?: string;
  object_elapsed?: number;
  motion?: MotionView | null;
  expression_id?: number;
}
export interface SpeechView extends JsonObject {
  text: string;
  id: number;
  active: boolean;
  story: boolean;
  emote: string;
  accent: string;
}
export interface DurabilityView {
  phase:
    | "loading"
    | "ready"
    | "python_save_pending"
    | "browser_flush_pending"
    | "uncertain"
    | "load_failed"
    | "other_writer";
  error: string | null;
  pendingRequestId: string | null;
}
export interface CatView {
  actor_id?: string;
  revision: number;
  pet: PetView;
  room: RoomView;
  objects: JsonObject[];
  catalog: JsonObject[];
  speech: SpeechView;
  presentation: PresentationView;
  game: JsonObject | null;
  settings: JsonObject;
  social: { status: string; prepared: JsonValue };
  horoscope: JsonObject;
  bowls: JsonObject;
  forecast: JsonObject[];
  durability: DurabilityView;
  capabilities: JsonObject;
  last_result: JsonValue;
  absence: JsonObject | null;
  readiness?: ReadinessView;
}
export interface CommandReply {
  protocol: "cat-room/v1";
  requestId: string;
  ok: boolean;
  reconciledRequestId?: string;
  outcome: "ok" | "rejected" | "persistence_pending" | "uncertain";
  snapshot?: CatView;
  result?: JsonValue;
  error?: string;
  saved?: boolean;
}
