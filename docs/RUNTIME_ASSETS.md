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
frames), while excluded injury/static-death and reserved crying art is not
exported. Attack exports only the five VFX-free frames 0 through 4. Source PNGs
provide no authored timing; durations are provisional playback defaults. Keep
native 64-by-64 cells, fixed clip baselines and source bobbing. Never center each
frame's alpha bounds independently. Loops apply no game effects.

Food and water use Happy frame 5, with the unchanged whole cat drawn last over
the whole original bowl. At equal 0.70 scale, the cat's native origin relative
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
