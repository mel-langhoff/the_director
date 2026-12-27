# Director Visual Chat preview

Requires working The Director 2.0. Extract into the existing repository using `unzip -n` and run Director-Vision.bat. It includes the additive progress bar files if you haven't installed them. The original 2.0 launcher and code are unchanged.

Finish `ollama pull qwen3-vl:4b` on your computer first. No other model or package downloads are required for an existing Director 2.0 install. The new Conversation model chooser defaults to Qwen 3 VL; you can switch to Qwen 2.5 1.5B text-only at any time. Check services lists whether the visual model is installed. If local vision inference fails, the UI reports the error instead of silently claiming it saw the images. Ollama must support Qwen3-VL.

## Use
- Open an existing session or New pair. Type a visual question, such as "Which neck contours in the stencil differ from the original photograph?" and Send. A request such as "Fix the neck" still stages an editable proposal without generation. Use Force edit for ambiguous requests. "Do that" stages the latest applicable advice; do not use advice about a pending preview on an earlier revision.
- Visual review compares the original photo and current stencil, plus the proposed revision if available. Results are suggestions; the model cannot certify likeness, anatomical accuracy or engraving quality.
- For an existing unapproved proposal, Improve proposal with vision requests structured draft wording from Qwen based on both images and the chosen scope. It opens a dialog where you can accept, modify, or cancel. The original proposal is unchanged until you accept the wording. Only Approve generation submits a correction.
- Image inputs are PNG copies resized to at most 768 pixels on the long edge, attached to the latest user message, ordered and labeled. Qwen sees reference pixels, not an identity database. Fine details may be lost during downsampling. Requests are made exclusively to the local Ollama HTTP endpoint. Images are not duplicated into saved chat messages. Sessions still retain their local source/target files. Responses use CPU-first inference and unload after completing. Visual requests, especially three-image reviews, may take time on 16 GB RAM.
- The existing FLUX generation algorithm is unchanged. Better visual feedback and draft prompts may help but cannot guarantee a better stencil. This update doesn't train Qwen, create animal landmarks, or change Backstage models. Save your selected revision only after inspecting it.

## Tests
Run `python -m pytest tests/test_director_vision.py -q`. The 10 vision-specific tests (simulated requests and offscreen GUI) passed together with 27 earlier Director/progress tests on the build host. Live Qwen3-VL inference, Windows launch, model quality and laptop memory/time remain unverified.
