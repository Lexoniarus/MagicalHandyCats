import type { ActorCue } from "./ActorCue.ts";
import type { CommandReply } from "../bridge/contracts.ts";
import type { AssetCatalog } from "../room/AssetCatalog.ts";
import type { UpdateControls } from "./UpdateControls.ts";
import type { Data } from "./model.ts";

/** Navigation drafts and application ports shared by menu presenters. */
export interface MenuSurface {
  assets: AssetCatalog;
  cue: ActorCue;
  body: HTMLElement;
  title: HTMLElement;
  page: number;
  textPage: number;
  chosenGame: string;
  chosenItem: string;
  lastResult: Data;
  updateControls: UpdateControls | undefined;
  acknowledgedSpeech: Set<number>;
  action(
    label: string,
    command: string,
    args?: Data,
    stay?: boolean,
  ): HTMLButtonElement;
  command(name: string, args?: Data): Promise<CommandReply | undefined>;
  menu(label: string, panel: string): HTMLButtonElement;
  paginate(count: number, size: number): HTMLElement;
  open(panel: string): void;
  close(returnToGame?: boolean): void;
  renderPanel(): void;
  wishTitle(wish: Data): string;
  link(label: string, url: string): HTMLElement;
}
