# Original Aiko reaction emotes

These fifteen PNGs are copied byte-for-byte from Aiko Shared Room PWA commit
`172309c77f2d71f99970aade8c47f2c345a8bb1e`, directory
`aiko_pet/assets/emotes/`. No image conversion, recoloring, scaling, or metadata
rewrite is applied to the admitted source files or their runtime copies.

`provenance.json` pins every source path and SHA-256 digest. The runtime builder
copies the original bytes, and the runtime verifier checks the same digests and
the complete fifteen-image roster. The original Kenney CC0 notice is preserved
in `KENNEY_CC0.md` and distributed as `licenses/kenney-emotes-cc0.txt`.

Authored emote identifiers take priority over the six communication-expression
fallbacks. Neutral uses no fallback; positive uses `faceHappy`, questioning uses
`question`, worried uses `cloud`, downcast uses `faceSad`, and firm uses `anger`.
These presentation choices never replace physical station or movement clips.
