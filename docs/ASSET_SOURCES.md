# ToffeeCraft asset sources and native resolution

Reviewed on November 29, 2026. Local source root: `D:\Dropbox\Cat Assets`.
This document records the mapping between the purchased archives, the creator's
product pages and inspected local content.

## Selected cat family

MagicalHandyCats will use Pochi with native 64 by 64 pixel cat frames.
Pochi is the highest native-resolution main cat family in the four available
local packs. Mochi uses 32 by 32 cells. Enlarging a Mochi image does not provide
the source detail of Pochi.

The creator explicitly distinguishes these resolutions in the
[Cat Mega Bundle development log](https://toffeecraft.itch.io/cat-mega-bundle/devlog/1156478/cat-mega-bundle).
The [Pochi product page](https://toffeecraft.itch.io/cat-retro) identifies its paid
archive as `RetroCatsPaid.zip` and describes its cats as 64 by 64 pixel art.

## Archive to product mapping

| Local archive | Creator's product | Inspected local content |
|---|---|---|
| RetroCatsPaid.zip | [Cat Pack - Pochi](https://toffeecraft.itch.io/cat-retro) | Six 1024 by 1216 color sheets with native 64 by 64 cat cells, 19 individual cat strips, room/items and a separate GIFT group |
| CatPackPaid.zip | [Cat Pack - Mochi](https://toffeecraft.itch.io/cat-pack) | Classical 32 by 32 cat cells, additional color/ribbon sheets, dated animation updates and Halloween additions |
| PetMobileGameAsset.zip | [Pet Mobile Pixel Asset Pack](https://toffeecraft.itch.io/pet-virtual-mobile-pixel-asset) | Both cat families, other animals, portrait backgrounds, bowls, furniture and toys |
| CatUIPaid.zip | [Cat User Interface](https://toffeecraft.itch.io/cat-user-interface) | One 512 by 944 UI atlas |

The public pages name these exact archive filenames. Source identity is supported
by those names, the creator's resolution descriptions and the inspected content.
The already-purchased local archives were inspected; the current paid archives
were not downloaded again for a remote byte comparison.
[ASSET_INVENTORY.md](ASSET_INVENTORY.md) records local archive SHA-256 digests.

## Duplicate Pochi sources

The canonical planning reference is:

```text
RetroCatsPaid/RetroCatsPaid/Cats/
```

The following local directory contains byte-identical copies of all six Pochi
color sheets and all 19 individual strips:

```text
PetMobileGameAsset/PetMobileGameAsset/Cats/RetroCats/
```

All 25 paired PNG files were compared directly. Neither directory contains
higher-resolution versions of those 25 files than the other.

## Color sheets

Each sheet has dimensions of 1024 by 1216 pixels. Its 16 by 19 cell grid uses
64 by 64 cells, with unused cells transparent.

| Local filename | Creator's cat variant |
|---|---|
| AllCats.png | Brown |
| AllCatsWhite.png | White with blue eyes |
| AllCatsBlack.png | Black with yellow eyes |
| AllCatsGrey.png | Grey with green eyes |
| AllCatsOrange.png | Orange with green eyes |
| AllCatsGreyWhite.png | Grey and white |

All six sheets have the same occupied cell positions.
That confirms matching grid occupancy, not pixel-exact clip/anchor equivalence
or animation timing.

## Individual strip coverage

All files below are in `RetroCatsPaid/RetroCatsPaid/Cats/Sprites/`.
The frame counts describe 64 by 64 cells in the individual strips.

| File | Image size | Cells |
|---|---|---:|
| Idle.png | 384 by 64 | 6 |
| Running.png | 384 by 64 | 6 |
| Jump.png | 768 by 64 | 12 |
| Sleeping.png | 256 by 64 | 4 |
| Happy.png | 640 by 64 | 10 |
| Crying.png | 256 by 64 | 4 |
| Tickle.png | 256 by 64 | 4 |
| Chilling.png | 512 by 64 | 8 |
| Dance.png | 256 by 64 | 4 |
| Surprised.png | 256 by 64 | 4 |
| Excited.png | 192 by 64 | 3 |
| Box1.png | 768 by 64 | 12 |
| Box2.png | 640 by 64 | 10 |
| Box3.png | 768 by 64 | 12 |
| Attack.png | 448 by 64 | 7 |
| Hurt.png | 512 by 64 | 8 |
| Dead1.png | 384 by 64 | 6 |
| Dead2.png | 320 by 64 | 5 |
| Dead.png | 64 by 64 | 1 |

The product page advertises 18 animations; the local strip directory also
includes the static one-cell `Dead.png`. Its descriptive animation names and
local filenames are not identical in every case. In particular, the advertised
"So full" label must not be assigned to a strip solely from its filename.

## Clip mapping limitations

A comparison of the brown sheet and individual strips found 13 of 19 strips
matching their corresponding row crops directly after normalizing invisible
transparent pixels. Two other strips matched after a whole-strip offset:
`Excited.png` at +2 pixels horizontally and `Box1.png` at -2 horizontally and
+3 vertically.

The other four strips, `Idle.png`, `Running.png`, `Surprised.png` and
`Dead1.png`, retain pixel or frame-layout differences. For example,
`Surprised.png` contains four cells while the associated sheet row has two
occupied cells. Directly copying a single strip's crop assumptions to every color
sheet would therefore be unreliable.

These observations do not change the verified native 64 by 64 resolution.
Before integration, define the actual clip source, regions, ordering, duration,
loops, ground anchors and semantic events explicitly. The backend now records available clip references in data/pochi.json. Timed
playback, verified color-atlas crop definitions and animation acceptance remain
future work.

There is no dedicated `Eating.png` among the 19 Pochi strips. Mochi's additional
eating, illness or bathtub graphics are a different family. Their availability
does not establish equivalent Pochi actions, and upscaling them is not a native
64-pixel Pochi replacement.

## Development log to local content mapping

| Creator update | Matching local material | Resolution consequence |
|---|---|---|
| [Mochi animation update, July 2, 2025](https://toffeecraft.itch.io/cat-pack/devlog/978282/new-animations-update) | Sprites/2Jul2025Update.png in CatPackPaid | Additional Mochi actions; no Pochi resolution upgrade |
| [Mochi bathtub update, July 13, 2025](https://toffeecraft.itch.io/cat-pack/devlog/985776/new-animations-update-bathtub) | Sprites/13Jul2025UpdateBathtab.png | Mochi bathtub artwork in six colors |
| [Mochi illness update, August 3, 2025](https://toffeecraft.itch.io/cat-pack/devlog/1000824/new-animations-update) | Sprites/3Aug2025Update.png and the catsick strips | Hospital/temperature actions for Mochi |
| [Mochi skins, November 25, 2025](https://toffeecraft.itch.io/cat-pack/devlog/1124355/new-cat-skins) | CatPackDifferentSkins/Grey.png, OrangeCat.png and WhiteCat.png | Additional Mochi colors |
| [Mochi Halloween update, December 27, 2025](https://toffeecraft.itch.io/cat-pack/devlog/1210649/halloween-cats-update) | Sprites/Halloween/ files | Themed Mochi variants |
| [Mobile animated bowls, April 10, 2025](https://toffeecraft.itch.io/pet-virtual-mobile-pixel-asset/devlog/922332/update-1-animating-bowls) | BowlSprites.png | Bowl content; does not establish a Pochi eating clip |
| [Mobile backgrounds, October 17, 2025](https://toffeecraft.itch.io/pet-virtual-mobile-pixel-asset/devlog/1086854/background-update) | Backgrounds/Classic and Backgrounds/XmasTheme | 20 classic and five Christmas backgrounds, each locally verified at 180 by 320 |
| [Mobile birds, November 20, 2025](https://toffeecraft.itch.io/pet-virtual-mobile-pixel-asset/devlog/1119283/update-birds) | Bird/ animation folders and bird decoration sheets | Other-animal content; no Pochi resolution upgrade |

The developer's [bundle announcement](https://toffeecraft.itch.io/cat-mega-bundle/devlog/1156478/cat-mega-bundle)
explicitly names Mochi as 32 by 32, Pochi as 64 by 64 and Tiny Pixel Cats as a
lower-resolution family. The purchased four local archives are sufficient to
select Pochi; the separate Cat Mega Bundle archive is not present locally.

## Planning result

- Use native Pochi 64 by 64 cat sources, with the exact color selection still open.
- Use the Mobile pack's portrait backgrounds and appropriate furnishings.
- Use CatUIPaid for UI artwork and German player-facing labels.
- Describe missing Pochi actions as explicit design gaps.
- Retain Aiko's core and adapt behavior through its existing owners.
- Preserve originals and source mappings; do not place purchased source sheets
  or ZIP archives in the public planning repository.

## Authorized native-pixel derivatives (December 3, 2026)

The export tool now admits all 19 brown Pochi source strips. This records asset
availability, not proof that every associated behavior has been played in game.
The 126 source cells remain identified separately from selected runtime cells:
Attack exports source 0--4, omitting impact marks; Hurt exports source
0--5 and 7, omitting the red flash in source cell 6. Every retained cell stays
64 by 64 with one fixed clip pivot. No per-frame recentering or resampling occurs.

The user authorized manual edits to existing art with its native palette. No AI
image generation, new character, source-pack modification or additional download
was used. `web/assets/pochi-derivatives.json` pins the resulting PNG hashes and
derivation metadata; raster outputs remain in ignored runtime staging and ship
only inside the complete game. The existing paid-source hashes still gate all
private inputs.

| Runtime key | Original source and operation | Intended use and limitation |
|---|---|---|
| `pochi.dead_1` | Dead1.png; exactly 109 dark red pixels changed. The 53 pixels touching transparency are distinguished from interior pixels. Native dark-brown outline and cream fill replace the neck effect; five external trail pixels become transparent. Every pixel outside that red mask is unchanged. | Playful side flop, short hold, reverse cells 4--0. The reversed source is a recovery candidate ending in the original low pose, not a vendor-authored stand-up animation. |
| `room.box-empty` | Box3.png cell 0; unchanged original front/base and flap fragments, with a small manually filled rear rim/interior using that box's original ink and brown palette. Rows 44--60 remain exact original pixels. | One placeable cardboard box. This is a derivative reconstruction of an occluded interior, not a discovered empty-box source. |
| `pochi.box-reveal` | The same cell's existing head pixels translated down by 16, 12, 8, 4 and 0 native pixels behind its unchanged front fragments. Last cell is the original composite exactly. | Reversible head reveal/hide inside the box. It does not depict a floor-to-box jump or prove a physical entry/exit. That requires the backend's admitted motion and complete in-room review. |

The manifest includes version 1 `playbackProfiles`, each with explicit asset,
64-pixel frames, fixed pivot, sequence, frame duration and cycle bound. Recovery
profiles are `flop_recovery` and `rest_recovery`; `box_reveal` and `box_hide` use
the five-cell derivative in opposite directions. `jump_flight` selects 0--5 and
`jump_landing` selects 6--9. Ordinary Jump excludes rebound cells 10--11.
Happy uses all ten original cells at 120 ms each for the existing intake period.
Optional reactions use one cycle; quiet Box2 dwell is bounded to three cycles.
These are game-authored presentation choices, not timing supplied by the artist.

Measured alpha unions are stored as `nativePoseUnion`, independently of support
or collision admission. The combined box union is `[9,14,63,61]`, or 37.8 by
32.9 logical units at scale 0.7 with pivot `[32,61]`. An occupied box replaces
both the ordinary cat and empty-box drawing with one composite; no duplicate
cat or box is intended. Geometry, safe approach, carrying, interruption and
effect ownership remain backend responsibilities.

Complete private forward/hold/reverse flop and empty/reveal/all-three-box-clips/
hide/empty sheets and GIFs are retained outside Git under
`E:/MagicalHandyCats/lokale-daten/pochi-animation-implementation-2026-12-03/`.
Local pixel checks and sheet inspection are separate from CI/browser rendering
and actual mobile-device visual acceptance. No Game Development Studio sealed
harness run is claimed: its CLI remains unavailable and was not installed.
