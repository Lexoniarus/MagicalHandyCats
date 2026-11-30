/** Detached browser projections. Python owns all gameplay and persistence. */
export type JsonValue = null | boolean | number | string | JsonValue[] | JsonObject;
export interface JsonObject { [key: string]: JsonValue }
export interface WishView extends JsonObject {
  instance_id: number; definition_id: string; area: string;
  target_id: string; pinned: boolean; remaining_seconds: number;
}
export interface PetView extends JsonObject {
  satiety: number; energy: number; fun: number; social: number;
  affection: number; hygiene: number; hydration: number;
  mood: number; friendship: number; sleeping: boolean; wishes: WishView[];
}
export interface RoomPoint { x: number; depth: number; elevation: number }
export interface SupportView extends JsonObject {
  id: string; label: string; station_id: string;
  allowed_poses: string[]; available: boolean;
}
export interface RoomView {
  x: number; depth: number; elevation: number; support_id: string;
  variant: 'perch' | 'stairs'; moving: boolean; route: RoomPoint[];
  station: string | null; activity: string | null; geometry_revision: number;
  phase?: string | null; accepted?: boolean; blocked_reason?: string | null;
  supports: SupportView[]; episode_id: string | null; facing: number;
}
export interface PresentationView {
  clip: string; serial: number; frame: number | null; timings: number[] | null;
  mirror: boolean; station_id: string | null; expression: string | null;
  inspection?: JsonObject | null; feedback?: JsonObject | null;
  physical_play?: JsonObject | null;
  object_phase?: string; object_elapsed?: number;
}
export interface SpeechView extends JsonObject {
  text: string; id: number; active: boolean; story: boolean; emote: string;
}
export interface DurabilityView {
  phase: 'loading' | 'ready' | 'python_save_pending' | 'browser_flush_pending' |
    'uncertain' | 'load_failed' | 'other_writer';
  error: string | null; pendingRequestId: string | null;
}
export interface CatView {
  revision: number; pet: PetView; room: RoomView;
  objects: JsonObject[]; catalog: JsonObject[]; speech: SpeechView;
  presentation: PresentationView; game: JsonObject | null;
  settings: JsonObject; social: {status: string; prepared: JsonValue};
  horoscope: JsonObject; bowls: JsonObject; forecast: JsonObject[];
  durability: DurabilityView; capabilities: JsonObject;
  last_result: JsonValue; absence: JsonObject | null;
}
export interface CommandReply {
  protocol: 'cat-room/v1'; requestId: string; ok: boolean;
  reconciledRequestId?: string;
  outcome: 'ok' | 'rejected' | 'persistence_pending' | 'uncertain';
  snapshot?: CatView; result?: JsonValue; error?: string; saved?: boolean;
}
