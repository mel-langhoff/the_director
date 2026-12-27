# The Director 2.0 progress update

Requires an installed Director 2.0. Extract into its repository root with `unzip -n`. Run Director-Progress.bat (or `python -m director_studio_v2.progress_app` using its existing .venv). The old launcher still starts the old UI. No packages or models need to be installed. This update is additive and reuses the existing Director session storage, editing approval, and generation logic.

The bottom of the window shows five workflow stages:
1. Prepare and verify photo/stencil inputs.
2. Check the ComfyUI workflow and model.
3. Generate or collect the candidate.
4. Build the revised image preview.
5. Assess the new image.

The main bar advances as stages actually complete. While a stage is active, the thin animated bar indicates activity and a clock measures wall time. Stage completion is not percent of generation time. Text conversations, service checks and other shorter operations use an indeterminate bar until completion. Errors stop the clock without indicating success.

While generating, a background thread checks the current proposal's saved prompt-id.txt and queries the local ComfyUI /queue or /history endpoint using only GET. It shows queued, running or server-reported completion/error if the exact ticket is found. If the server is temporarily unreachable, it displays unavailable. The default local ComfyUI address is 127.0.0.1:8188; a custom port won't show queue status. It does not expose sampler-step percentages or predict the remaining time. The existing Backstage transport still handles submission, waiting and recovery; no extra request to generate, retry or cancel is made by this patch.

To verify locally: `python -m pytest tests/test_director_progress.py -q`. The 10 new tests and 17 existing tests passed together on the build host with simulated stage and queue responses and offscreen PySide6. Windows and live ComfyUI queue reporting remain to be tested on your machine. Existing generation quality is unchanged.
