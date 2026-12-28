# Roadmap

Where 3odesic is going, and the product decisions that shape it.

## Decisions

- **3odesic controls all AI model access.** Every model call goes through a gateway that 3odesic runs. Users never bring, paste or see an API key. The gateway holds the provider keys and handles sign-in, rate limits and metering.
- **AI credits across providers (later).** People will buy AI credits from 3odesic and spend them on models from many providers through one `threo` API. The gateway is where provider routing, pricing and billing live, so cells never depend on a single provider.
- **Decision models as well as language models.** The gateway also serves "system 1" decision models, such as those from TypeSafe. These return probability arrays rather than text and are fast and cheap enough to act as decision gates inside a running process. In `threo` their output is an array, which can be plotted and computed with like any other.
- **Open code, private services, reserved brand.** Everything in this repository (`threo`, the renderer, the scene protocol and the app) is MIT-licensed, so anyone can build on it and a developer community can grow around it. 3odesic earns from services it runs: the AI gateway and credits, hosted compute, and accounts with cloud storage. Their servers live in a separate, private repository. The 3odesic name and logo are not licensed, so forks use their own. Contributors keep their copyright and license their work under MIT, with no contributor agreement. The copyright line is "the 3odesic authors" (listed in `AUTHORS`). When outside contributions start, `CONTRIBUTING.md` will ask for a DCO sign-off (`Signed-off-by:` in each commit).
- **Built for advanced computation and machine learning.** Graphs are expected to do serious numerical work and ML, not only plotting. The browser runtime ships a scientific and ML package set (see [Packages](README.md#packages)), and anything it can't do moves to hosted compute (below).
- **A graph's code runs on a site of its own.** Cells run in a frame from 3odesic.run, so code in a graph someone shares can't read or change what a visitor keeps on 3odesic.com (their graphs and files) or leave code behind for later visits. The frame's service worker checks every file it serves against the build's list of hashes.
- **Sharing needs no account at launch.** Share links are stored in Cloudflare R2 (free up to 10 GB, about 400,000 graphs with their preview pictures), with per-address rate limits, a size limit per graph and a cap on total storage, so nothing is paid for at launch. The browser that shared a link can take it down.
- **The canvas never waits on anything slow.** Code-to-visual in a frame is what makes 3odesic worth using, so it holds for ML too. Work that fits in a frame runs live. Anything slower runs off to the side and streams results into the graph as they arrive. While it does, the graph keeps showing the last result, marked as updating, and never blocks.

## Done

- `threo` package and the 2D web app: reactive cells, draggable points, sliders, loops, folders, function math, equations and inequalities in x and y, offline use, `.py` export.
- Packages: scipy, sympy, pandas, statsmodels, networkx, matplotlib, shapely, scikit-learn, xgboost, lightgbm, scikit-image and pillow are served by 3odesic and load when a cell imports them. The rest of the Pyodide distribution loads from its CDN. Both are cached for offline use after first use.
- `threo.nn`, live training (layer 1 of the machine-learning plan below), with the "Neural network" example.
- Handwriting, the graph 3odesic opens with (December 2026): write a word on the graph and a cell reads it. `threo.ink()` makes the graph a writing surface (a new `ink` scene kind and a ✎ pen toggle), and `threo.model("letters")` is the first pretrained model (layer 2 below). It is a 105k-parameter convolutional network trained with `threo.nn` on UJI Pen Characters (CC BY 4.0), and runs in the browser's numpy: the word updates 30–80 ms after each stroke. Trained on 40 of the data set's writers, it read 90% of the other 20 writers' letters correctly when case doesn't count. On the data set authors' 35-class measure it scored 91%; they report 91.5%. The shipped model is trained on all 60 writers. In a word, look-alikes are read from their neighbours (o or 0, l or 1, I or l) and an o, s or x is a capital when it is as tall as the capitals. `threo.nn` gained `Conv2d`, `MaxPool2d`, `Flatten`, and `save`/`load` for weights.
- The Reference page: a searchable dictionary of every `threo` name, with an example for each that can be added to the graph. Editor hovers link to it.
- Polar coordinates: polar curves, equations and regions in r and θ (over any number of turns), a polar grid, `polarpoint`, and dragging a point around its circle or along its ray.
- Brand: the logo (a sphere with a geodesic triangle cut out of it), the wordmark, app icons and favicon, in `brand/`.
- 3odesic.com, served by Cloudflare Workers as static files.
- Phones and tablets: a phone layout with the graph above the cells (drag the toolbar to resize, a button to hide the cells), side by side on tablets and in landscape, room for notches and the on-screen keyboard, larger touch targets, press-and-hold to move cells, and a Python key strip above the keyboard. The Reference fits on phones.
- A startup audit (December 2026). The page is usable in about 0.7 s on desktop and 1.4 s on a throttled phone, and Python is ready 4–7 s after a first visit. Most of that wait is starting the Python runtime (about 3 s); numpy takes 0.5 s and `threo` about 1 s. The app bundle shrank by a quarter (983 → 714 KB, 236 KB gzipped) now that `threo`'s source ships with the Python worker, and the Reference index is built after Python is ready instead of before.
- `threo` on PyPI (0.1.0, December 2026): `pip install threo`, and scripts that plot open their graph in the browser.
- Training on your own data (December 2026). A graph keeps files: drop one on the page or add it from the ☰ menu, and a cell that opens it appears (pandas for CSV, numpy for `.npy`/`.npz`, pixels for images). Files cells write, such as saved weights or collected samples, are kept too. On the website they are saved in the browser and in the `.3o.json` (25 MB each); with the `threo` command they are the folder's files. `threo.fetch(url)` downloads a file once, from sites that allow it. `threo.nn.fit(net, X, y)` trains a network in one line: live in 3odesic, a little every frame with play/pause, or straight through in a script. It picks the loss from the answers, accepts labels as names, and re-runs (carrying on from the current weights) when its data changes. The "Teach it symbols" example collects drawings with buttons, saves them in a graph file, and trains a small convolutional network on them as you teach.
- Fixes before launch (December 2026). `regress` finds the best fit for periodic models: it scans sizes and frequencies for good starting points, solves the linear parameters exactly, and refines with Levenberg–Marquardt. A sine of any frequency up to the data's limit now fits (R² 0.014 before at b = 3), and a re-fit while dragging starts from the last answer (about 5 ms). `integral` is adaptive Gauss–Kronrod. Where the integrand blows up, it follows the power law there: one that can be integrated is (∫₀¹ x^-0.9 is 10), and one that diverges is undefined, with a warning (∫₀¹ 1/x gave 35.45). A point where the integrand can't be worked out counts as a gap, not an error. A derivative of a derivative is worked out as one higher derivative, with a 4th-order formula, and digits that are only rounding noise are dropped: the third derivative of x³ at 2 is 6 (it was 6.17). An unknown colour name is an error that suggests the closest names. `@threo.on_key` and `threo.keydown` read the keyboard while the graph has focus, for games.
- Review fixes (December 2026). Undo and redo work from anywhere on the page, not only in a cell. One undo takes back a burst of typing or a whole slider drag, and slider animations (even several at once) no longer push real edits out of the history. Opening another graph sends its files and cells together, so the old graph's cells never run on the new files. With the `threo` command, files of any size are sent in pieces, one file after another. Keys held on the graph are let go when the window loses focus or ⌘ is pressed. Loading weights that don't fit the network changes nothing, resetting a network restarts its training, and `nn.fit` with named labels needs one output per label.
- Share links (December 2026). **Share** publishes a copy of a graph at `3odesic.com/g/<id>`, with a 1200×630 picture of it for chats and posts, and the browser that shared it can take it down. Whoever opens a link gets a copy of their own, which joins **Your graphs**: every graph changed in the browser is kept there, so opening a link, an example or a file never replaces one. A graph's code runs in a frame from 3odesic.run, a site of its own, so it can't read what a visitor keeps on 3odesic.com. A graph from a link or a file also gets a new Python of its own, and so does the graph opened after it, so its code can't see another graph. Links are kept in Cloudflare R2 and D1 within the free allowance: a size limit per graph, daily limits per address and in all, and a cap on storage, reserved together in one transaction.
- Before launch (December 2026). The opening graph starts with "Hello" written on it, in one writer's letters from UJI Pen Characters, so a visitor sees the network read before writing anything. What is written on a graph is kept with it, like its files: in the browser, in the `.3o.json` and in share links, and it stays when the ink's cell runs again (it was only in Python's memory, so it was lost on a reload, a switch to another graph, or a link). The "Snake" example shows `@threo.on_key`: arrow keys or WASD steer, with buttons for phones.
- Pictures (December 2026). `threo.image` draws an array of pixels in a rectangle of the graph, as a new `image` kind in the scene protocol whose bytes travel as they are. The "Outliers" example, an original first-person shooter, draws a 200 × 120 picture 30 times a second in Pyodide (each frame takes about 2 ms of numpy on a desktop): walls found by casting a ray per column, a textured floor, outliers that find their way to you around walls, and a map in the corner drawn with an image and points. It is kept as a Python script (`packages/app/src/state/outliers.py`), which the app splits into cells at `# %%` and `threo outliers.py` opens too.
- The `threo` command (0.2.0): the full app in the browser, with cells running on the computer's own Python and graphs saved as `.3o.json` files in the folder. The app talks to the kernel through a channel, which is the Pyodide worker on the website and a WebSocket to a local server for `threo`. The server is only on 127.0.0.1 and needs a per-session token, and Stop and the time limit interrupt native Python without losing state. A script opens as cells and is never written to.

## Machine learning

Three layers, from instant to heavy. Each keeps the rule above: the canvas never waits.

### 1. Live: small networks that train as you watch (done; keep growing)

`threo.nn` is autodiff, layers, losses and optimizers in numpy, with names like PyTorch's: a tiny neural-network library you can watch learn. A model is an observable value. Training is a `@threo.loop` (or `threo.nn.fit`, which runs one for you), so the graph is an animation of learning rather than a final answer, and it keeps learning while you edit. Drag a point, move a slider or change the data, and the network carries on from its current weights instead of restarting. Optimizer state lives on the parameters, so re-running `opt = threo.nn.Adam(net, lr=lr)` keeps its momentum.

This is where Desmos-style creativity comes in: decision boundaries you reshape by dragging points, function fitting you sculpt, gradient descent on a surface you can see, a network learning a picture, physics with learned forces.

How big it can get. Browser numpy is single-threaded with an unoptimized BLAS, and runs 10–160× slower than a laptop:

| Network (batch) | One training step in the browser | Native (same machine) |
|---|---|---|
| 2-32-32-1 (256) | 2 ms (≈480 steps/s) | 0.2 ms |
| 2-64-64-64-1 (1024) | 48 ms (≈21 steps/s) | 1.4 ms |
| 784-128-10 (256) | 83 ms (≈12 steps/s) | 0.7 ms |
| 784-512-256-10 (256) | 560 ms (≈2 steps/s) | 3.6 ms |

So live training means up to roughly 10⁵ parameters and a few thousand samples, which covers every 2D toy problem and small tabular sets. The "Neural network" example (2-12-12-1, 5 Adam steps and a redraw of the decision region each frame) holds 30 frames/s in the browser.

Next for this layer:
- a faster numeric core (a SIMD/threaded BLAS build, or WebGPU kernels for matmul and activations), which would move the ceiling up by about 10×;
- more building blocks: embeddings and attention (convolutions are done), all plottable (weights, activations such as a conv layer's feature maps, loss curves), which needs an image plot kind;
- `threo.plot` for more model kinds (multi-output regressors, 3D surfaces once 3D lands);
- data bigger than the browser holds (a graph's files are capped at 25 MB each, and browser Python has about 4 GB) goes to the `threo` command today, and to hosted compute (layer 3) later. Accounts will move graph files from the browser's storage to cloud storage.

### 2. Pretrained inference in the browser (started)

Run models that were trained elsewhere, behind `threo.model(name)`. The first is `threo.model("letters")`, which reads handwritten letters and digits from `threo.ink()`. It is small enough (105k parameters, 190 KB of float16 weights in the package) to run in `threo.nn` itself, and `packages/threo-py/scripts/train_letters.py` trains it again from the public data set.

Next: bigger models in a worker with ONNX Runtime Web and WebGPU, downloaded on first use and cached for offline use, like packages. Move a slider through an embedding space. Segment an image you drop in. Inference stays fast enough to feel live. Smaller weights for the small models too (8-bit instead of float16 would halve the letters model's download).

### 3. Hosted compute for heavy training (later, with credits)

PyTorch, JAX, GPUs, big datasets and long runs go to a job on 3odesic's servers, paid for with credits. A job is a value in the graph: its loss curve, metrics and checkpoints stream in as they are produced, and cells that read them update as they arrive. A finished checkpoint can be pulled back into layer 2 to run live in the browser.

## Order of work

Agreed on 2026-12-24. Each step goes on its own branch.

1. **`threo` on PyPI** (done). Anyone can `pip install threo`, and `threo` opens the app on their own Python.
2. **Share links** (done, December 2026). A graph is published at a short link (`3odesic.com/g/<id>`) that opens straight into a copy of it, with a preview picture for chats and posts.
3. **Accounts and cloud save.** Easy sign-in, graphs saved to an account, and share links their owner can update.
4. **3D:** a three.js renderer, `threo.plot3d`, surfaces and orbit controls, on the same scene protocol.
5. **Java, then other languages**, on the same scene protocol.

The AI gateway needs accounts (to meter use and charge for it), so it comes after step 3. Its exact place is not decided yet.

## Also planned (not yet in the order)

- **Faster start.** Python is ready 4–7 s after opening the page, mostly the Pyodide runtime starting. Options: start from a saved Pyodide memory snapshot with numpy and `threo` already imported; draw the last graph from a saved scene while Python starts (the renderer already accepts a snapshot); cache `threo`'s compiled bytecode. Measure on real phones (Safari and Chrome on iOS and Android); the audit used Chromium with an emulated phone, which doesn't slow the worker down.
- **Degrees:** a graph setting that makes the trig functions, `P.theta`, polar plots and the polar grid's labels use degrees instead of radians, as Desmos does.
- **AI in graphs (`threo.ai`), through the 3odesic gateway:**
  - one-off requests whose answers are values in the graph (structured output, e.g. a `PointArray`);
  - decisions from "system 1" models (see Decisions): a probability array per call, fast and cheap enough to gate every step of a `@threo.loop`;
  - agents whose tools are the graph itself: read cells and values, edit or add cells, move sliders, look at the rendered graph. Their edits appear live, can be undone, and need approval at first.
  - Because cells re-run as you type, AI calls must never fire on every keystroke: results are cached by prompt, inputs and model, calls run only when asked for, and each shows its cost.
- **AI credits and multiple model providers** (see Decisions).
- **Hosted compute** for work the browser can't do: PyTorch, TensorFlow and JAX, GPUs, more than about 4 GB of memory, several cores (see layer 3 above). The `threo` command already runs `kernel.py` outside the browser, behind a WebSocket, so a hosted kernel can use the same channel. It will need its own sign-in and sandboxing in place of the local token.
- **Show matplotlib figures in cells** (not wired up yet).
- **Packages:** an explicit `threo.install("name")` for pure-Python packages from PyPI (never automatic, so a typo can't pull in the wrong package), and a per-graph package list saved in the file so shared graphs load the same versions.
- **Tables**, as in Desmos.
- **The `threo` command, next:** reload a graph or script when it changes on disk, so people can edit in their own editor beside the graph; read and write the folder's data files from the page (drop a CSV in); and show which packages are installed in the Python it runs on.
