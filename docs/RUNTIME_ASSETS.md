# Runtime asset admission

Private purchased originals remain outside this repository. Only selected
runtime crops are staged under the ignored `web/public/runtime-assets` directory.
The complete game build may incorporate those runtime pixels; the source packs,
original atlases, authoring files and source-only asset bundles must not ship.

Run the build-time extractor with Python and `requirements-assets.txt`:

```text
python tools/prepare_runtime_assets.py --source-root <private purchased-pack root>
python tools/verify_runtime_assets.py
```

The default and only accepted output is the ignored runtime staging directory.
The script pins every private input through `web/assets/paid-source-hashes.json`
and records source-relative provenance, exclusive-edge crops and output hashes.
It does not download, regenerate or modify original assets. Runtime application
code does not require Pillow. The build must consume only manifest-listed images;
it must not recursively publish arbitrary staging or original-source directories.

`web/assets/generated` contains the 33 selected normalized game illustrations;
`web/assets/cards` contains the 52 existing Kenney Playing Cards Pack 1.0 faces
and one back, with their CC0-1.0 provenance. `web/assets/provenance.json` records
the imported byte hashes. Quiz uses its seven native individual images; its
small display atlas is not a runtime atlas. Old generation attempts, prompts,
proofs and raw outputs stay in the external design workspace.

## Purchased artwork terms

The ToffeeCraft paid Pochi and Mobile product pages permit personal/commercial
game use and editing, and prohibit redistribution/resale of standalone assets.
CatUI explicitly permits distribution only as part of a larger project/product.
Those assets retain their own terms and are not relicensed under the project's
MIT license. The source archives contain no license sidecar. Terms checked on
November 30, 2026:

- https://toffeecraft.itch.io/cat-retro
- https://toffeecraft.itch.io/pet-virtual-mobile-pixel-asset
- https://toffeecraft.itch.io/cat-user-interface

Public source commits contain extraction recipes and hash/provenance metadata,
not paid source images. Distribution is the complete game, never an assets-only
download. Browser assets are necessarily fetched by the game; this boundary does
not claim DRM protection or permission to redistribute the source packs.

## Animation and contact contract

The runtime manifest records all 19 inspected Pochi dispositions (126 source
frames). Crying provides a bounded unhappy reaction; the two Dead clips provide
finite playful flops and rest/recovery, without death gameplay. Dead1 uses the
reviewed native-palette cleanup of 109 red pixels. Hurt omits its red frame 6;
Attack uses only the five VFX-free frames 0 through 4. The 26 playback profiles
in `data/pochi_playback.json` define timing, loops, holds and reverse recovery.
Source PNGs provide no authored timing; these are explicit game defaults. Keep
native 64-by-64 cells, fixed clip baselines and source bobbing. Never center each
frame's alpha bounds independently. Loops apply no game effects.

Food and water use the complete Happy sequence, with the unchanged whole cat
drawn last over the whole original bowl. The reviewed frame-5 contact is the
registration reference. At equal 0.70 scale, the cat's native origin relative
to the bowl is (-1,-56): continuous arms/paws rest at the rear rim, the body is
behind it and the opening remains clear. Do not draw a horizontal bowl strip
over the forearms. Accepted food/drink results and stock are owned by the backend.

The room uses original Catroompaid furniture. Only the accepted Mobile portrait
background, window, clock, lamp and separate brush are exceptions. UI uses the
selected CatUI ear frames, cat bars, square/paw controls, navigation, speech
parts and the original cat PLAY button. Frame edges/fills are stretched separately
from motifs and baked labels. German text stays live DOM text; the original PLAY
art remains intact with a German accessible name. The fifteen original Aiko
Kenney emotes are byte-preserved with their CC0 notice and pinned provenance.

## Portrait supports

`world/portrait.py` loads `data/portrait_room.json`. Positions retain separate
x, depth and elevation; projection is `(x, 188 + depth - elevation)`. This does
not replace the retained canonical room-depth state. Floor routes use a
visibility graph around footprint-inflated furniture and caller-supplied dynamic
obstacles. Supports and reversible transition edges are separate from touch
targets and art rectangles. Both tree variants expose elevated chilling and a
return route. Narrow lower levels use only the fitted low-lying hold; stairs
transit is not a stationary pose.

Cancellation must complete to the last known support, not teleport from midair.
Switch variants only after returning to floor. Bed entry/exit and tree transitions
need renderer contact/occlusion review; static geometry tests do not establish
visual or physical-device acceptance. Mastermind's 16-pixel feedback marks need
a cream/high-contrast backing and live counts/legend; verify occupied history,
not only the initial empty board.


## Same-instance mouse display after acquisition

World custody remains PET_HELD during investigation and solo play. A mouth-only
display is insufficient: Chilling and Attack have no authored mouth sockets, and
hiding the item would prevent visible inspection/play acknowledgements.

HeldMousePose retains the measured Idle/Running mouth grip for actual carrying.
On an admitted stationary floor, other bound poses show that same reserved mouse
near the paws at native floor scale 0.4. The opaque upper-back pixel [20,4] aligns
with the existing Attack paw [41,51] and pivot [32,58], with the complete original
cat/paws in front. The previous body-center target [20,16] hid most of the mouse
in Attack0--2. Both directions and all five Attack cells were reviewed from
unaltered source pixels; Chilling shows the toy beside the cat without inventing
a mouth socket. Return retains scale 0.28 and original-palette grip [12,3].

No new raster asset is generated by this display policy. Actor identity, support,
World custody and play effects remain backend-owned. Missing provenance, another
instance or unsupported airborne poses cannot use the floor fallback. The real
browser scenario must complete timed inspection, both saved PLAYED units and the
same-instance home return before this integration is considered runtime-accepted.
