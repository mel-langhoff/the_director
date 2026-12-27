# The Director 2.0

A separate upgrade package for the existing Windows repository. The 1.0 app and the original learning modules stay unchanged. No new weights, model training, cloud API or additional service is introduced. Install uses the internet only for missing Python dependencies. The Director 2.0 uses your existing Ollama, Makeup Department 1.0, Backstage and portable local ComfyUI.

## Install and launch

Git Bash:
```bash
cd ~/Documents/coding_projects/the_director
unzip -n ~/Downloads/The-Director-2.0.zip -d .
./Install-Director-2.0.bat
```
Later: `./Director-2.0.bat` or `./.venv/Scripts/python.exe -m director_studio_v2`.

If the Download filename differs, substitute its exact name. This add-on doesn't overwrite the original Director package, tests, pyproject or launchers. Add outputs/ to .gitignore if absent. Keep private image pairs and conversation logs out of Git. Saved sessions live in outputs/director_v2. The Open session button can copy a completed 1.0 session into the new location. Finish or discard a pending 1.0 proposal in 1.0 before importing. For trusted local sessions only; avoid opening one session in multiple instances simultaneously.

## Biggie correction
1. Start the existing portable ComfyUI server. Start Ollama if needed for discussion. Click Check services. Service checks are limited and do not establish adapter compatibility.
2. Click New pair, select the original photograph and the corresponding stencil. For human portraits, Compare evaluates landmarks. For animals, skip facial comparison. Open overlay shows positional matches; inspect them.
3. Choose scope. **Whole stencil** works on any subject and is the default. **Selected rectangle** is for a particular local detail. **Human face** uses Makeup's human facial geometry, requires a detected face in each image, and can change the entire face oval. Confirm the matched face using the overlay.
4. Type “Correct the eyelids and preserve the original expression.” Click Send or press Enter. Direct editing instructions create a proposal automatically and do not call Qwen. Questions go to Ollama for advice. Ambiguous messages are classified using Qwen if available; Force edit always creates a proposal. The original request stays in the proposal, rather than letting Qwen invent image-edit parameters. “Do that” or “Apply your suggestions” stages the last advisory reply for the current revision. Use suggestion opens it for editing first. Review that text carefully. Neither path executes until artist approval. Use Edit proposal to change the wording. Choose a registered Education adapter ID before proposing (blank uses your unadapted Backstage workflow). Seed defaults to 42, strength to 1.0. To change scope or adapter, discard and create a new proposal.
5. Click Approve generation, confirm once. This executes a single local FLUX job through the Makeup/Backstage bridge. Preflight verifies the graph and adapter; normal execution requires the already-running local ComfyUI. Follow sampler progress in the ComfyUI window. The Director shows workflow phase progress.
6. The new candidate appears in the third preview. Tonal measurements report pixel darkness and midtones, never a likeness score. Face mode also attempts the same geometric comparison. If that check fails, visual review remains possible. Keep preview or Discard, then use Undo/Redo or Export current. Accepting a revision after undo clears forward navigation but generated files remain saved.
7. The original and previous stencils are preserved. A failed preflight stays proposed with a saved attempt record; fix the issue and approve again. After submission starts use Resume known job to collect a recorded ticket or saved output. Without a known ticket the app refuses retry; inspect ComfyUI history and Session files before discarding. Discard does not cancel a running server job. Wait for any active app operation to finish before closing.

## Whole and selected rectangle corrections
Whole edit sends the current stencil as image 1 and original photograph as image 2 in the Backstage multi-reference graph. Its prompt requests the stated change and preservation of other content. This uses FLUX as an image-reference edit; the whole output can be different. It does not guarantee a restored likeness or correct text. Check nameplates by eye.
For a precise change on a person or animal, drag on the current-stencil preview to select a rectangle (minimum 32×32 input pixels). Confirm that the original and current stencil are framed alike; normalized-coordinate cropping requires matched aspect ratio within 2%, but aspect ratio alone doesn't prove alignment. The selected crop of each image is sent to FLUX. A generated patch must match crop aspect ratio within 5%; the result is resized and feathered only within the rectangle. Original decoded RGB pixels outside the rectangle stay exactly unchanged. Feathering may introduce midtones and seams. Original photo/stencil files are never modified. This is a manual spatial constraint, not animal landmark recognition or guaranteed inpainting.
The scope remains the one you choose. There is no automatic face detection for animal landmarks, no unattended iterative correction loop, no automatic training, and no automatic acceptance of previews. Every generation needs approval.

## Configuration and compatibility
Uses sibling repositories makeup_department and backstage, existing Makeup .venv/Scripts/python.exe and workflow_cli from the 1.0 release. Actual installed Backstage graph, ReferenceMultiLatent, Education loader, and portable ComfyUI path must match that bridge. If the loader cannot verify your requested adapter ID, use the default workflow or update the Education installation; the app won't silently substitute weights. ComfyUI check uses 127.0.0.1:8188; the bridge uses the installed Backstage workflow URL. Ollama 127.0.0.1:11434 with qwen2.5:1.5b is used for text-only advice/classification and requests CPU-only inference with immediate unloading. Editing requests such as “Fix the eyes” can be submitted without Ollama. The app includes no models.

## Verification
`python -m pytest tests/test_director_v2.py -q` runs the new tests, including offscreen Qt. The build also verified the existing Makeup 1.0 plan/bridge against the archived Backstage graph builder with a mocked local server, checking source/reference routing, prompt and seed and that exactly one submission produced a preview. Full real-GPU generation, appearance/likeness improvement, Windows installation, real MediaPipe landmark detection on generated drawings, Ollama inference, and the user's installed model/adapter compatibility remain unverified. Report those as local test results rather than assuming success.
