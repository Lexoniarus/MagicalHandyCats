# MagicalHandyCats asset inventory

Reviewed on November 29, 2026. Source: `D:\Dropbox\Cat Assets`.
Original archives and extracted files were inspected without modification.
Vendor filenames and local source path names are preserved in this English
inventory.

## Packages and file counts

Counts exclude ZIP archives, `__MACOSX`, `._*` and `.DS_Store`.

| Package | Content files | PNG | GIF | Aseprite |
|---|---:|---:|---:|---:|
| CatPackPaid | 81 | 74 | 5 | 2 |
| CatUIPaid | 1 | 1 | 0 | 0 |
| PetMobileGameAsset | 407 | 407 | 0 | 0 |
| RetroCatsPaid | 94 | 86 | 5 | 3 |
| Total | 583 | 568 | 10 | 5 |

There are 475 distinct file contents by SHA-256. The other 108 files are
additional byte-identical copies within or across packs.
PetMobileGameAsset includes dogs, birds and rabbits, so its 407 files do not
represent cat-only coverage.

All 583 extracted content files match their corresponding archive entries.
The inspected PNG and GIF files were readable. This establishes file
consistency, not runtime or animation playback acceptance.

## Backgrounds and furniture

`PetMobileGameAsset/PetMobileGameAsset/Backgrounds` contains:

- 20 classic backgrounds, each 180 by 320 pixels.
- 5 Christmas backgrounds, each 180 by 320 pixels.

These backgrounds show a fixed room with walls and a floor. They provide the
planned starting point for the complete portrait room.

Furniture, scratching towers, beds, bowls, plants, balls, toy mice and other
accessories are supplied as individual files or combined sheets.
`Furnitures,Playgrounds,Toys.png`, for example, is a 1024 by 1184 pixel sheet.
Its regions, ground anchors and interaction points require explicit definitions.

The included 512 by 512 pixel room examples use an oblique view.
They are source examples and do not define the new phone room layout.

## Source identification and selected family

The paid archives map to ToffeeCraft's Mochi, Pochi, Pet Mobile Pixel Asset Pack
and Cat User Interface products. [ASSET_SOURCES.md](ASSET_SOURCES.md) records
primary product links, developer logs, duplicate-file checks and clip differences.
MagicalHandyCats will use Pochi with native 64 by 64 cat frames.

## Cat families

### Classical or Mochi reference assets

Individual base animations mostly use 32 by 32 pixel cells.
Examples from `CatPackPaid/CatPackPaid/Sprites/Classical/Individual`:

| File | Image size | Geometrically possible cells |
|---|---|---:|
| Idle.png | 320 by 32 | 10 cells of 32 by 32 |
| Eating.png | 480 by 32 | 15 cells of 32 by 32 |
| Sleep.png | 128 by 32 | 4 cells of 32 by 32 |
| Sleepy.png | 256 by 32 | 8 cells of 32 by 32 |
| Box2.png | 384 by 32 | 12 cells of 32 by 32 |

Cell counts are not verified clip definitions. Names, durations, loops, ground
anchors and semantic events must be mapped explicitly.

Other sheets contain color variants, ribbons and additional animations.
Grey, OrangeCat and WhiteCat each have a 512 by 640 pixel sheet.
Update sheets have different occupancy. In particular,
`3Aug2025Update.png` is not a complete replacement for the earlier clips.
A color variant therefore does not establish identical full action coverage.

### Retro or Pochi selected assets

Individual animations in `RetroCatsPaid/RetroCatsPaid/Cats/Sprites` mostly use
64 by 64 pixel cells.

| File | Image size | Geometrically possible cells |
|---|---|---:|
| Running.png | 384 by 64 | 6 cells of 64 by 64 |
| Jump.png | 768 by 64 | 12 cells of 64 by 64 |
| Sleeping.png | 256 by 64 | 4 cells of 64 by 64 |
| Idle.png | 384 by 64 | 6 cells of 64 by 64 |

The pack also includes reactions and box actions. The GIFT subgroup contains
other character layouts and is not automatically combined with the main Retro
character.

Pochi is the selected character family. Its available views and movement clips
determine presentation coverage. All six color sheets and 19 individual strips
are byte-identical to their copies in the Mobile pack. Individual strips and
sheet-row crops are not uniformly identical; see ASSET_SOURCES.md before mapping
clips. A full Aiko-style gaze atlas or arbitrary direction coverage has not been
established.

## UI atlas and animation definitions

`CatUIPaid/CatUIPaid/catUI.png` is a single 512 by 944 pixel atlas.
It contains frames, buttons, bars, icons, cat motifs and glyphs.
It does not include layout or interaction code.

Some artwork embeds English labels. The new UI requires German player-facing
copy, so text and button backgrounds are planned separately.
Full German glyph coverage in the atlas has not been established.
Documentation, atlas keys and code identifiers remain English.

The PNG sheets have no accompanying JSON clip definitions. The four archives
contain no text or JSON sidecar files.
Regions, timing, loops and events will be described in an animation catalog.
Animated toy GIFs may provide additional timing information.

No audio files are supplied. A coin icon, bathtub animation or death pose does
not define a corresponding gameplay mechanic.

## Provenance and future storage

Originals remain in Dropbox. Private working material belongs in
`E:\MagicalHandyCats\lokale-daten`.
Only mapped runtime assets required for an authorized feature will be imported.
Record source regions and transformations during that work.

The archives include no license or purchase documents as sidecar files.
Associate the relevant purchase records and terms during asset integration.

## Archive checksums

SHA-256 of the original archives inspected on November 29, 2026:

```text
CatPackPaid.zip
7f0d3cc7127b40b578ab92a7bfcafc6813262853395e7ccc2e55d29367896706

CatUIPaid.zip
9a0d9a735066a722de654b086aa25da32aa78f9379b4fc3d4fa91ab8abd979c5

PetMobileGameAsset.zip
93bd3ce5f3ff073aaad422698d984c6f255e26e3a045e4c519fbf909c6989aea

RetroCatsPaid.zip
9ef5063af23c0c84075a30eb1180dd648304f31b06eea45bb2231801acad5209
```
