# Shared Room backend parity

Original backend parity checkpoint: November 29, 2026.
The portrait PWA now extends this checkpoint with seven needs, physical room
adapters and durable minigame recovery. See [PWA_DELIVERY.md](PWA_DELIVERY.md)
and [BROWSER_BINDINGS.md](BROWSER_BINDINGS.md) for the current browser contract.
Source: Shared Room PWA commit
`172309c77f2d71f99970aade8c47f2c345a8bb1e`.

This stage completes the functional backend composition. Hygiene has since been
added as a sixth need; see [HYGIENE.md](HYGIENE.md).
The original domain/application owners perform calculations and effects. The
new host does not recreate a smaller pet simulation. This is a Python backend,
independent of the browser. The current browser composes these same owners.

## Functional coverage

| Capability | Existing owners retained | Current host integration |
|---|---|---|
| Satiety, energy, fun, company, affection, hygiene | PetState, care/lifecycle policies | Care commands, ticking and closed-time restoration |
| Mood, moodlets, friendship, care history | PetState and interaction policies | One shared aggregate, persisted with every accepted mutation |
| Food, digestion, variety, drinks | CareController, ObjectConsumption | Explicit food selection and staged item consumption |
| Sleep, waking, routines | Sleep policies, RoomRoutine, ActiveSessionClock | Manual sleep, contact waking, opt-in source room routine, suspend/resume |
| Wishes | Wish policies, RoomTimeProgression | Evaluation across live and closed time, pin/dismiss, expression acknowledgment |
| Forecast | WishForecastService | Detached, bounded preview without modifying the live pet/world |
| Rock-paper-scissors | RockPaperScissorsSequence | Countdown, reveal, score, cancellation, session settlement |
| Tic-tac-toe | TicTacToeSequence | Player/opponent turns, round result and next round |
| Blackjack | BlackjackSequence | Dealing, hit/stand, hidden dealer card, reveal, settlement and next hand |
| Connect Four | ConnectFourSequence | Deferred opponent search, logical drop completion, result and next round |
| Mastermind | MastermindSequence | Guess/feedback phases, concealed code, reveal, result and next round |
| Quiz | QuizSequence, QuizSession | 200 approved source questions, ten-question rounds, delayed reveal and completion |
| Game effects on the pet | GameExperienceCoordinator | Actual round evidence, wishes and bounded rewards; opening alone gives none |
| Sayings, two-part jokes, facts | SocialContentCoordinator, SocialConversationRuntime | Reviewed local stock, provider jobs, waiting/canceling, repeats, durable admission |
| Reviewed local jokes | local_jokes adapter | 17 individually hashed entries from pinned pyjokes; source/license metadata retained |
| External providers | social_api adapter | Original bounded endpoints, response validation, no redirects, quotas and opt-out |
| Horoscope | HoroscopeCoordinator, HoroscopePlayback | Real offline Astronomy Engine, 96 source entries, all signs, daily admission/resume/replay/expiry |
| Intentional contact | ContactCoordinator | Controlled-clock contact, annoyance/boundaries and waking |
| Object state/knowledge | WorldState, ObjectMemory | Placement, custody, explicit inspection, consumption, put-down and restoration |
| Persistence | SqliteStateStore | Independent database identity, revision conflicts, atomic saves and explicit retry |
| Read boundary | Existing read projections | Frozen pet/world/speech/history values and detached game/settings dictionaries |

## Host usage

Install `requirements.txt` for runtime use, or `requirements-dev.txt` for checks.

```python
from pathlib import Path
from magical_handy_cats.host.session import CatSession

session = CatSession.open(Path("local-data/cat.sqlite3"))
session.perform_care("pet")
session.perform_care("feed", food_id="dry_food")
session.open_game("rock_paper_scissors")
session.game_action("choose", "rock")
# The application owning this session calls tick() from its foreground loop.
session.tick()
print(session.game_snapshot())
session.close_game()
session.close()
```

Available game IDs are `rock_paper_scissors`, `tic_tac_toe`, `blackjack`,
`connect_four`, `mastermind` and `quiz`. Actions are validated against the active
game. Scores and unfinished attempts now have private versioned recovery
checkpoints. Completed round evidence and pet effects are durable. Quiz credits complete ten-question
rounds through its original coordinator; closing does not award them again.

Use `speech_snapshot()`, `acknowledge_speech(id)` and `next_speech()` for the
reading protocol. Acknowledge only a bubble actually displayed to the player.
An unshown bubble cannot advance its reading clock or earn completion. Game
commentary uses the source's separate, interruptible timing. Its text never
blocks dealing, turns or opponent search.

The earlier `CareReply.dialogue_receipt` remains available for a consumer that
presents an entire care sequence itself. Call `acknowledge_dialogue(receipt)`
only after that sequence is fully presented. Interruption invalidates it;
unknown or repeated receipts cannot award another completion.

`settings_snapshot()` and `update_settings(...)` expose `auto_routine`,
`auto_walk`, `spontaneous_talk`, `online_social` and `zodiac_sign`. The first three
are backend preferences; walking now uses the measured portrait spatial adapter.
Fresh sessions keep automatic routine disabled. Enabling it selects the source
room's fixed 23:00–08:00 profile, pending a separate cat routine design.

## Content and network boundaries

The source `online_social` preference still gates the mixed social catalogue,
including its local joke fallback. It defaults to false. Opt-in is saved before
any provider job starts. Local jokes need no provider response; facts and online
stock use the retained bounded worker. Opening or snapshotting a session starts
no thread or request, even when restored preferences contain an opt-in. Actual
provider availability is not asserted by the tests.

Call `select_social("single" | "twopart" | "fact")` after opt-in.
`social_snapshot()` returns the original source, permalink, author and license
metadata with the admitted item. The frontend presents those credits.
Late canceled/disabled replies cannot become a conversation. Provider-wide
retry blocks and durable quotas survive opt-out and reopening.

Set a supported zodiac sign with `update_settings(zodiac_sign="aries")`, then
call `read_horoscope()`. Horoscopes require no network opt-in. The source daily
selection, frozen text, progress, single admission credit and non-renewing book
expiry remain authoritative. A failed reading transaction rolls its provisional
history/credit back. It can resume from the last durable cue. World identities
are never reused, including identities allocated by an aborted reading.

Cat framing and grounded recollections are original German copy. The Aiko
personality/dialogue corpus has not been copied. The 200 general quiz questions
and 96 neutral book entries are source content; quiz identities now use `mhc`.
Further personality and dialogue editing remain product work.

## Original semantic item boundary

`place_item(...)` changes physical stock without teaching its identity to the
cat. `offer_item(instance_id, revision=...)` transfers actual custody.
`complete_item_inspection(instance_id)` is a trusted completion port: a future
adapter reports actual completed examination there. Calling it simply because
an image was loaded would violate this contract.
`consume_item(..., interaction_id=...)` uses the original recognition/appetite
policy and joint World/Pet consumption transaction. Put-down records an actual
own placement. A portion cannot be consumed from the floor through this personal
handover path, before identification, twice, or while sleeping. Known stock also
participates in the original closed-time intake/recovery rules.

The original 180 by 320 logical surface was a headless storage bound, not a floor
or furniture layout. Item footprints in these semantic host commands are zero;
the future room adapter supplies real spatial/presentation geometry. The source
perception, search, navigation, drag, withholding and interaction policies remain
in their original core packages. PortraitItems now binds them to actual floor
coordinates, touch input, movement and visible milestones.
No old panorama, physical Aiko hand choreography, fake eating clip, card prop
animation or guessed Pochi frame duration is shipped.

The source food/drink catalogue remains a functional regression baseline. Its
identities and nutrition do not establish the final cat menu. Purchased artwork,
furniture selection, cat-specific item mappings and detailed behavior remain
separate adaptation work.

## Verification and next work

The same local checker runs Ruff, strict Mypy, Pyright, architecture guards and
the headless regression/integration suite. Integration coverage includes all six
complete game flows, hidden-information boundaries, completion/cancellation,
quota/consent failures, local joke admission, unread dialogue, all horoscope
signs, reading rollback/resume/expiry, item inspection/intake, wishes, forecast,
and suspend/resume. See [TESTING.md](TESTING.md).

Hygiene now has its own configurable decay, grooming action, mood/care-quality
effects and save migration, documented in [HYGIENE.md](HYGIENE.md).
The portrait frontend, real animation mapping, PWA/browser transport, delivery
and actual phone/visual/listening acceptance remain future work.
