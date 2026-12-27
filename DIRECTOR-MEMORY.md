# Director memory coordinator

For the existing Director 2.0 with the Stencil Guard update installed.
No new downloads or Python packages are needed. In Git Bash, with Director
closed:

```bash
cd ~/Documents/coding_projects/the_director
unzip -n ~/Downloads/Director-Memory-Coordinator.zip -d .
./Director-Memory.bat
```

The new launcher adds memory turn-taking to the Stencil Guard version.
Existing sessions, previous launchers, models and source files remain intact.
Use the new launcher for every session.

## How it operates
* Before approved generation, ask Ollama to unload the Director's two Qwen
  models, then poll the model list until it is empty (up to 90 seconds after
  the unload requests). If the server reports another model, leave it alone
  and ask the user to stop it manually. A timeout prevents new submission.
* Before any actual conversational model call (including text intent
  classification), check ComfyUI's queue. If busy, stop the chat request and
  ask the artist to wait; never cancel a job.
* If idle, request ComfyUI's model/cache release and allow a short settling
  interval. The release route is asynchronous; it does not confirm actual
  memory release. After FLUX generation completes, request cleanup if idle.
* Existing requests already use CPU-only Ollama and keep_alive=0.
* Keep a single Director window and do not submit simultaneous work from
  other clients; queue checks are not a global cross-process lock. No
  file deletions, process kills, model changes, or retries.

## Standalone script
```bash
python -m director_studio_v2.memory_coordinator status
python -m director_studio_v2.memory_coordinator before-flux
python -m director_studio_v2.memory_coordinator before-chat
```

The first command is read-only. The second unloads the two named Director
models via the local Ollama API when loaded. The third requests safe idle
ComfyUI model cleanup but does not launch Ollama.

## Testing and limits
59 automated tests passed combined with the previous Director, progress,
vision, and Stencil Guard suites. New tests use mocked service responses
and verify that failed memory handoffs block generation. Windows launch
and actual Ollama/ComfyUI memory behavior on your RTX 3060 were not tested.
Loading/unloading takes time; this is a low-memory mode rather than a
speed guarantee. ComfyUI may retain other process memory, and asynchronous
release is not proof of a drop in RAM. If ComfyUI is not running, visual
chat can proceed; generation still has its normal service preflight.
