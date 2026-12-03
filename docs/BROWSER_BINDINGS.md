# Browser bindings

`browser/endpoint.py` accepts only the finite `cat-room/v1` wire protocol.
`browser/validation.py` rejects unknown fields, coercions and stale action
identities before invoking an owner. The following table covers all 25 retained
Room commands. Snapshot fields are detached, filtered projections.

| Room command | Browser surface and owning behavior |
|---|---|
| snapshot | Initial worker load; public pet, room, world, content and save projections |
| tick | Foreground progression and playback; no browser-calculated effects |
| suspend | Visibility/page lifecycle; pause game timeline and interrupt transient physical play |
| resume | Foreground return; reconcile absence through canonical time owners |
| care | Contact, talk, sleep/wake and cat-specific care; spatial actions use stations |
| call | Floor touch and return-from-tree; checked canonical route |
| place | Items menu; definition becomes a real World instance on checked floor |
| move | Selected-item placement; revision-bound reposition and route recheck |
| object_drag_start | Pointer custody; instance/revision/gesture identity |
| object_drag_move | Real held-instance position; spatial approach/withholding cues |
| object_drag_drop | Floor release or actual personal offering |
| object_drag_cancel | Touch cancellation; safe custody restoration |
| offer | Item menu; handover through recognition and contact owners |
| speech_next | Paginated conversation, bound to the current text identity |
| speech_ack | Actual completed visible reading, bound to the displayed ID |
| game_open | All six games; authoritative owner plus private checkpoint |
| game_action | Current game episode, finite owner action/value union |
| game_close | Explicit settlement/cancellation exactly once |
| wish_pin | Wishes menu; actual wish instance |
| wish_dismiss | Wishes menu; actual wish instance |
| settings | Routine/walking/talk/provider preferences and zodiac sign |
| social | Reviewed local or consent-gated provider content with credits |
| horoscope | Offline calculator, daily reading, book identity and retained history |
| forecast | Bounded detached forecast shown in the menu |
| contact | Cat interaction and canonical contact/waking behavior |

Additional commands connect `station_start`, `station_cancel`, `room_variant`,
`bowl_stock`, `bowl_water`, `play_start`, `play_unit_complete`, `item_inspected`,
`object_feedback_ack`, `item_consume`, `item_put_down`, `dialogue_ack`,
`absence_ack`, `game_wake`, `game_resume`, `frontend_activity`, `room_recover`,
`save`, `retry_save`, `close` and `reconcile`.
Each completion validates its current episode, inspection, feedback, interaction
or speech identity. Rendering a sprite alone cannot grant an effect.
Restored games pause while the cat sleeps. The in-game wake command uses the
canonical care owner and retains the same game checkpoint and episode.

`frontend_activity` accepts only real `input`, `presentation_pause` and
`presentation_resume` categories. These serialized streams do not replace the
last retained user-mutation receipt. A covered room suppresses voluntary play
and roaming, while necessary care remains live. `game_resume` requires recovered
readiness and preserves the paused private game. `room_recover` is available
only for an explicitly flagged, unprovable legacy position; it relocates the
cat to a checked floor point without resetting pet progress.

The public view includes detached readiness reasons and the current versioned
motion phase, path samples and frame range. Presentation may interpolate within
that phase but cannot announce contact, advance a phase or grant an effect.

## Retained host methods

The original host entry points remain callable for headless clients. Browser
composition routes spatial mutations through PortraitSession/PortraitItems,
rather than bypassing those owners to call a legacy floorless operation.

| Host methods | Projection or binding |
|---|---|
| open, snapshot, world_snapshot | Worker bootstrap and public snapshot |
| perform_care, contact, tick | care, contact, tick and station effects |
| save, retry_save | save and retained-operation retry, followed by browser flush |
| acknowledge_dialogue | dialogue_ack after actual complete sequence presentation |
| place_item, offer_item, complete_item_inspection | Spatial place/offer/inspection adapters |
| consume_item, put_down_item | Identity-bound item consumption and checked put-down |
| open_game, game_action, close_game, game_snapshot | Six game overlays and filtered DTO |
| speech_snapshot, acknowledge_speech, next_speech | Paginated German reading surface |
| settings_snapshot, update_settings | Settings menu and detached current values |
| social_snapshot, select_social | Conversation UI with original attribution |
| horoscope_snapshot, read_horoscope | Horoscope UI and ISO-formatted retained history |
| set_wish_pinned, dismiss_wish | Wishes menu |
| forecast | Forecast menu |
| suspend, resume, close | Worker lifecycle, paused games and durable final state |

The worker keeps one SQLite state owner. State, consumption, private game
checkpoint and bounded command result are committed together, then flushed to
IndexedDB before acknowledging success. A lost response is reconciled by stable
installation/request identity. A retry repeats persistence, not domain execution.

TypeScript contracts live in `web/src/bridge/contracts.ts`; the complete runtime
asset/animation disposition contract is in [RUNTIME_ASSETS.md](RUNTIME_ASSETS.md).
Tests cover both real endpoint calls and the frontend's visible acknowledgment
gates. See [TESTING.md](TESTING.md) for actual-browser and device boundaries.
