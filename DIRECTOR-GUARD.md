# The Director 2.1 — Stencil Guard

Install over an existing Director 2.0 repository. Close Director first; use Git Bash:

```bash
cd ~/Documents/coding_projects/the_director
unzip -n ~/Downloads/Director-Stencil-Guard.zip -d .
./Director-Guarded.bat
```

The archive adds a launcher, new modules and regression tests; it includes the
existing visual-chat and progress modules for installations missing them. The
original core, session schema, models, training data, and old launchers are not
overwritten. Use the NEW launcher; old launchers still use the old editing logic.
Open an existing session, discard any outstanding old rectangle/whole proposal,
then select the rectangle and send a new instruction, approve one generation.

## Changes
* Whole and rectangle edits stage only the existing stencil (or its selected
  crop). The photograph remains available for Qwen visual review and wording.
* Raw output is checked before compositing. Excess chroma, excess midtones
  or a crop aspect ratio deviation greater than 5% rejects the output. The
  raw result and stencil-guard.json remain in the session files for inspection.
* Previously approved image and all pixels outside a selected rectangle remain
  unchanged unless the artist explicitly keeps a valid new revision. Existing
  inside-edge feathering is retained.
* The user can see a local changed-pixel fraction; a nearly identical result
  triggers a warning rather than being described as a successful artistic edit.
* The specialized Human face path uses the existing Makeup Department
  workflow unchanged, including its original photo reference.
* No auto-regeneration and no new model download.

## Verification
48 tests passed in a combined Director 2.0, Progress, Vision and Stencil Guard
suite on Linux with PySide6 offscreen and mocked generation. Also checked the
archived Makeup job validator and Backstage graph builder with a synthetic
workflow fixture containing an additional stale image loader; only the stencil
input survived. The exact installed ComfyUI workflow, FLUX inference, Qwen
visual responses and Windows launch were not run in this environment.

The photometric thresholds are conservative heuristics, not a reliable photo
classifier or artistic quality judgment; they may reject legitimate grayscale
stencils or allow high-contrast photo-like images. Removing the photo from FLUX
conditioning prevents direct copying of it, but may make likeness corrections
more dependent on good visual instructions. No guarantee FLUX will follow
every instruction. For best results use visual review or improve proposal with
vision, then approve. Do not use the Human face option for animals.

Run the added tests in your existing venv:
```bash
python -m pytest -q tests/test_stencil_guard.py
```
