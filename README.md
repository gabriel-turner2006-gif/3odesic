<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/logo-white.svg">
    <img src="brand/logo.svg" alt="3odesic" height="64">
  </picture>
</h1>

Desmos, but for code. Every cell is ordinary Python and draws as you type. It runs in the browser, works offline, and comes with `threo`, a library modelled on Desmos's functions. [Visit 3odesic](https://3odesic.com)

```python
X = threo.unirandom(100, 0, 1)
Y = threo.unirandom(100, 0, 1)
P = threo.pointarray(X, Y)
threo.plot(P)
```

Type those four cells and 100 points appear. Drag any point and every cell that uses `P` re-runs. The cells that made `X` and `Y` don't.

The same app also runs on your own Python. Run `pip install threo`, then `threo`. The app opens in your browser, its cells run on your computer with whatever packages you have installed, and graphs are saved as files in the folder you ran it from (see [Running on your own Python](#running-on-your-own-python)). Scripts that `import threo` run anywhere, and their graph opens in a browser tab.

## Quick start

Requirements: Node ≥ 22.12 (22.8 works, see below), pnpm, and [uv](https://docs.astral.sh/uv/) for the Python package.

```sh
pnpm install
pnpm dev            # http://localhost:5173. Downloads Python (Pyodide) and the bundled packages (~76 MB) into packages/app/public/pyodide the first time
```

| Command | What it does |
|---|---|
| `pnpm dev` | Dev server. Editing a `.py` file in `packages/threo-py` reloads the page with the new code. |
| `pnpm build` | Renderer bundle, the app in `packages/app/dist` (static files, deploy anywhere), then the local app |
| `pnpm build:local` | Only the app for the `threo` command, into `packages/threo-py/src/threo/_app` |
| `pnpm preview` | Serve the production build on :4173 |
| `pnpm test` | Renderer and app unit tests (vitest) |
| `pnpm test:py` | `threo` and kernel tests (pytest) |
| `pnpm test:e2e` | Browser tests against the production build (`pnpm build` first). The local app's tests also need `packages/threo-py/.venv`, and are skipped without it |
| `pnpm release` | Build, then put it live at https://3odesic.com (see [Deploy](#deploy)) |

The Python package lives in `packages/threo-py`:

```sh
cd packages/threo-py
uv venv && uv pip install -e . pytest ruff     # or -e ".[ml]" for the same packages the app bundles
.venv/bin/python -m pytest
```

To run the `threo` command from the checkout, build the local app once (`pnpm build:local`) and run `.venv/bin/threo` in any folder. A venv made before the command existed needs `uv pip install -e .` again first. Run the build again after changing the app. Changes to the Python take effect the next time `threo` starts.

## Using the app

- **Enter** after a complete statement makes a new cell. Enter after `:` or inside brackets continues the cell, and an empty line ends an indented block, as in the Python REPL. **Shift+Enter** always inserts a newline, **⌘/Ctrl+Enter** runs the cell with no time limit, and **Backspace** in an empty cell deletes it.
- **Moving cells.** Drag a cell by its number tab to move it. Drop it between other cells, or into and out of folders. At the end of an open folder, the pointer's left–right position decides whether the cell goes inside the folder or after it. Dropping onto a collapsed folder adds the cell to it. A folder moves with everything in it. **Alt+↑/↓** moves the current cell from the keyboard. On a touchscreen, press and hold the tab until it lights up, then drag; a quick swipe over the tabs scrolls the list instead.
- **Reactivity.** Editing a cell re-runs it and the cells that depend on it, in dependency order, so cells can come in any order. A name defined by two cells is an error, as in Desmos. Top-level loop variables (`for j in ...`) are scratch, though, so any number of cells can loop over `j`. Mutating an object (`P[0] = (1, 2)`, `P.append(...)`, dragging a point, a `@threo.loop` tick) re-runs the cells that read it.
- **Programs.** A `@threo.loop` is how something runs over time, the counterpart of Desmos's ticker. Its cell shows play/pause, step (one frame) and reset controls, plus a frame counter. `autoplay=False` starts it paused, and returning `False` from the function stops it (for example once an algorithm converges). Reset re-runs the cells the loop depends on, and because random numbers are stable that restores the exact starting state. The k-means example shows the pattern.
- **Functions are values you can do math on.** After `def f(x): ...`, `threo.plot(f**2)`, `threo.plot(a*f)`, `f + g`, `threo.sin(f)` and `f @ g` (meaning f(g(x))) are new functions, and `f` itself doesn't change. `threo.derivative(f)` is a function too. Locally, wrap a function with `@threo.fn` to get the same behaviour. Exported scripts do this for you.
- **Equations and inequalities** are functions of x and y. `threo.plot(lambda x, y: x**2 + 3*y**4 == 2)` draws the curve, `threo.plot(lambda x, y: y < x**2)` shades the region, and `def E(x, y): return y**2 - (x**3 + a*x + b)` followed by `threo.plot(E)` draws the elliptic curve E = 0, which follows sliders for `a` and `b`.
- **Polar coordinates.** Name a function's argument `theta` and it is a polar curve: `threo.plot(lambda theta: 2 * threo.cos(3 * theta))` draws a rose. A function of `r` and `theta` is an equation or a shaded region: `lambda r, theta: r**2 == 4 * threo.cos(2 * theta)` is a lemniscate and `lambda r, theta: r < 1 + threo.cos(theta)` shades a cardioid. Curves and equations cover one turn unless you give `threo.polar(..., theta=(0, 6 * threo.pi))`. Like a textbook, they allow negative r, so r = cos 2θ has four petals; regions use r ≥ 0. `threo.polarpoint(r, theta)` makes a point, every point has `.r` and `.theta`, and `drag="theta"` (or `"r"`) keeps a dragged point on its circle (or its ray). Turn on **Polar grid** in the ⚙ menu, or call `threo.grid(polar=True)`. See the "Polar" example.
- **Neural networks that train live.** `threo.nn` is a tiny neural-network library you can watch learn, written in numpy. `training = threo.nn.fit(net, X, y)` trains `net = threo.nn.MLP([2, 16, 16, 1])` on your data a little every frame, with play/pause controls on its cell. It picks the loss to suit the answers: class numbers or names like `"cat"` and `"dog"` (one output per class), 0/1 with one output, or plain numbers. `threo.plot(net)` shades the region the network assigns to class 1 as it learns, and `training.loss`, `training.accuracy` and `training.curve` follow along. Make the network in a cell of its own: then dragging a data point or moving the learning-rate slider re-runs only the fit, which keeps learning from the weights the network has. For full control, write the step yourself in a `@threo.loop`: `opt.step(threo.nn.bce(net(X), y))`. See the "Neural network" example, and "Teach it symbols", where a small convolutional network learns symbols you draw.
- **Writing on the graph.** `ink = threo.ink()` turns the graph into a writing surface. Draw with a mouse, a pen or a finger, and every cell that reads `ink` re-runs after each stroke. The ✎ button in the graph's corner switches between writing and moving the graph, and two fingers always move it. `ink.letters()` splits the strokes into letters, left to right, and `ink.image()` is what a network sees (28×28 pixels). `threo.model("letters")` is a small convolutional network, trained with `threo.nn`, that reads letters and digits: `reader.read(ink)` is the word and `reader.guess(ink)` how sure it is of each letter. Whether an o, s or x is a capital comes from its height next to the other letters, as a person would read it. What is written is kept with the graph: in the browser, in its `.3o.json` and in its share links, and it stays when the ink's cell runs again. This is the graph 3odesic opens with ("Handwriting" in the examples), with "Hello" already written on it.
- **Data files.** Drop a file anywhere on the page, or use **Add a file…** in the ☰ menu, and a cell opens it: a CSV becomes a pandas table, `.npy`/`.npz` numpy arrays, an image an array of pixels, JSON and text what they hold. Cells open files by name, as in any Python (`open("notes.txt")`, `pd.read_csv("data.csv")`), and a file a cell writes (`net.save("model.npz")`, `np.savez(...)`) is kept too. On the website the graph keeps its files, up to 25 MB each: they are saved in the browser and in its `.3o.json`, and listed under **Files in this graph** in the ☰ menu, to download or remove. With the `threo` command they are ordinary files in the folder. `threo.fetch(url)` downloads a file from the web once and returns its name, for sites that allow it.
- **Your graphs.** On the website, every graph you change is kept in the browser, and **Your graphs…** in the ☰ menu lists them, newest first, to open or delete. Opening an example, a file, a new graph or a shared link never replaces one: a graph joins the list once you change it, and the next visit reopens the graph you had open last. **Download a copy** (⌘/Ctrl+S) saves it as a `.3o.json` file.
- **Sharing.** **Share** makes a link (`3odesic.com/g/…`) to a copy of the graph as it is, files and all, with a picture of the graph for chats and posts. Whoever opens it gets a copy of their own: what they change stays with them, and the copy joins their graphs once they change it. Change your graph and Share again for a new link; the old link keeps showing the old version. The browser that shared a link can take it down (Share → Take the link down, or **Links you've shared**). There are no accounts, so a link can only be taken down from that browser.
- **Keyboard.** Click the graph and its keys go to your cells: `@threo.on_key("space")` runs a function when a key is pressed (`@threo.on_key` alone gets every key's name), and `threo.keydown("left")` says whether a key is held, for steering inside a `@threo.loop`. The "Snake" example is a game played this way, with buttons to steer on a phone.
- **Pictures.** `threo.image(pixels, extent=(xmin, xmax, ymin, ymax))` draws an array as a picture on the graph: a height × width array is grey, and a last axis of 3 or 4 is RGB or RGBA. Floats run from 0 to 1, integers from 0 to 255, and NaN is see-through. Pixels stay sharp squares when zoomed in, unless `smooth=True`. Assign `img.pixels = new_array` in a `@threo.loop` and the graph shows each new picture; the bytes go to the browser as they are, so a picture can change 30 times a second. The "Outliers" example is a first-person shooter drawn this way: a ray for every column of pixels finds the nearest wall, in numpy. Its levels are text you can edit, and the game starts again on them.
- **Big numbers** show in scientific notation (`10**1000` → 1×10¹⁰⁰⁰). Click the value to see every digit.
- **Sliders.** A cell that is exactly `name = <number>` gets a slider. Moving it rewrites the number in the code. Click the bounds to edit them, and press ▶ to animate. Use `threo.slider(...)` and `threo.button(...)` for controls written in code.
- **Randomness is stable.** Each cell's random numbers stay the same until you press the shuffle button (reroll), so editing an unrelated cell never reshuffles your data.
- **Runaway code.** A run started by typing or dragging that takes more than about 1.5 s is paused, and the cell shows "Run anyway". **Stop** (or ⌘/Ctrl+.) interrupts anything.
- **The colour dot** hides or shows a cell's plots; right-click it to pick a colour. Click a point on the graph to highlight its cell, and double-click a draggable point to type exact coordinates.
- **Phones and tablets.** Wider than about 700 px (tablets, phones on their side, desktop), the cells sit beside the graph; drag the divider to resize, and the ‹ button hides them. On a phone held upright the graph sits above the cells, as in Desmos's phone app: drag the cell toolbar up or down to give either more room, and the ▾ button hides the cells. While you type in a cell, a strip of Python keys (indent, brackets, `:`, `=`, `threo.`, operators and arrow keys) sits above the keyboard.
- **Saving.** Graphs autosave in the browser. The ☰ menu saves and opens `.3o.json` files and opens `.py` files. **Export Python** writes a script with the cells in dependency order, which runs with the local `threo` package. Opening an exported script splits it back into its code cells (folders and notes are not kept).

## Running on your own Python

```sh
pip install threo
threo                  # a new graph in this folder
threo orbits.3o.json   # open a graph (or start one with that name)
threo script.py        # open a script as cells
```

`threo` starts a small server on this computer and opens 3odesic in your browser. It is the same app as 3odesic.com, but the cells run on the Python that `threo` was installed into: anything installed there can be imported (PyTorch and GPUs included), files are read from and written to your disk, and nothing has to download first. The terminal says which Python it is, and so does the status in the top bar.

- **Files.** A graph is a `.3o.json` file, saved about half a second after each change. A new graph is called `untitled.3o.json` (or `untitled-2.3o.json`, and so on) and isn't written until you change something. `threo script.py` splits the script into cells and saves them to `script.3o.json`; the script itself is never changed. The ☰ menu starts a new graph, opens the other graphs and scripts in the folder, downloads a copy and exports Python. Examples open as new files. A file is never overwritten by a new one.
- **One tab.** One page at a time is connected to Python. Opening the address in a second tab moves it there, and the first tab says so.
- **Stopping.** Stop and the time limit for live typing work as on the website, and they don't lose the cells' state. Ctrl+C in the terminal stops `threo`; the page then says it isn't connected. Press Ctrl+C twice to stop at once if a cell won't let go.
- **Security.** The server listens only on 127.0.0.1, at a random port unless you give `--port`. The address carries a random token that changes each time `threo` starts, and every request without it is refused. Requests must also name the server's own host and come from its own pages, so other websites open in your browser can't reach it. Cells can do anything Python can on your computer, so open only graphs and scripts you trust, as you would any script.

`threo --no-browser` prints the address without opening a browser. `python -m threo` does the same as `threo`.

## Packages

`threo`, `np` (numpy) and `math` are ready in every cell, and the whole Python standard library can be imported. Other packages load the first time a cell imports them (the top bar says what is loading), and that first load doesn't count against the time limit for live typing.

| | Packages |
|---|---|
| **Bundled** (served by 3odesic; offline once used) | scipy, sympy, pandas, statsmodels, networkx, matplotlib, shapely, scikit-learn, xgboost, lightgbm, scikit-image, pillow |
| **Any other package in the [Pyodide distribution](https://pyodide.org/en/stable/usage/packages-in-pyodide.html)** (from its CDN the first time, so online; cached afterwards) | polars, pyarrow, duckdb, opencv-python, astropy, biopython, sqlalchemy and ~300 more |
| **Not available in the browser** | PyTorch, TensorFlow and JAX (no WebAssembly builds; use `threo.nn` for small networks), and packages with native code Pyodide doesn't build. All of them work with the [`threo` command](#running-on-your-own-python) |

Browser Python is single-threaded (scikit-learn's `n_jobs` has no effect), has no GPU, and can use up to about 4 GB of memory. On your own computer, `pip install "threo[ml]"` installs the bundled set, and anything else you install works as usual, in scripts and in the `threo` command. The bundled list lives in `packages/app/scripts/fetch-pyodide.mjs`; keep it in step with the `science` and `ml` extras in `packages/threo-py/pyproject.toml`.

## threo at a glance

| Area | Functions |
|---|---|
| Random | `unirandom(n, a, b)`, `normrandom(n, mu, sigma)`, `randint`, `choice`, `shuffle` |
| Lists | `seq(a, b, step)` (inclusive), `length`, `total`, `count`, `sort`, `unique`, `join`, `repeat` |
| Statistics | `mean`, `median`, `quantile`, `quartile`, `stdev`, `stdevp`, `var`, `varp`, `mad`, `cov`, `corr`, `spearman`, `stats` |
| Distributions | `normaldist`, `tdist`, `binomialdist`, `poissondist`, `uniformdist`, each with `.pdf` `.cdf` `.quantile` `.random` (and they can be plotted) |
| Regression | `regress(lambda x, a, b: …, X, Y)` (parameter names come from the function), `linreg`, `polyreg`, `expreg`, `logreg`, `powreg` |
| Calculus | `derivative(f)`, `integral(f, a, b)`, `summation`, `product` |
| Function math | `fn(f)` / `@fn`, which makes `f**2`, `a*f`, `f + g`, `sin(f)` and `f @ g` work (automatic for functions defined in the app) |
| Geometry | `point`, `pointarray`, `polarpoint(r, theta)`, `segment`, `line`, `ray`, `vector`, `polygon`, `circle`, `distance`, `nearest`, `midpoint`, `angle`, `translate`, `rotate`, `dilate`, `reflect`. Points have `.x`, `.y`, `.r` and `.theta` |
| Plotting | `plot(...)` takes points, functions, shapes, fits, distributions and lists of them (`connect=True` joins points with a line). A function of x and y is a curve or region: `plot(lambda x, y: x**2 + 3*y**4 == 2)`, `plot(lambda x, y: y < x**2)`, or a `def E(x, y)` (drawn where it is 0). A function of `theta`, or of `r` and `theta`, is polar. Also `curve`, `polar`, `xfunc`, `implicit`, `inequality`, `label`, `histogram`, `viewport`, `grid(polar=True)`, `clear`, `show` |
| Neural networks (`threo.nn`) | `fit(net, X, y)` (trains live; `.loss`, `.accuracy`, `.curve`, `.predict(x)`), `MLP([2, 16, 1], activation="tanh")`, `Linear`, `Conv2d`, `MaxPool2d`, `Flatten`, `Sequential`, `Adam`, `SGD`, `mse`, `bce`, `cross_entropy`, `accuracy`, `labeled(A, B)` (points → `X, y`), `grad(f)` (exact derivatives), `Tensor` with `.backward()`. `net.save(path)` and `net.load(path)` keep weights in a `.npz` file. `plot(net)` draws a network of x as a curve and a classifier of (x, y) as regions |
| Handwriting | `ink()` (strokes drawn on the graph, with `.letters()`, `.image()`, `.undo()`, `.clear()`), `model("letters")` (a pretrained reader: `.read(ink)`, `.guess(ink)`) |
| Live state | `state(v)`, `slider(...)`, `button(...)`, `@loop(fps=60, autoplay=True)`, `await frame()`, `await sleep(s)`, `@on_drag(obj)`, `@on_click`, `@on_key("space")`, `keydown("left")` |
| Files | `fetch(url)` (download once, returns the file's name); cells open a graph's files by name |
| Numbers | `ln`, `log` (base 10), `sec`/`csc`/`cot` and their inverses, `mod`, `gcd`, `lcm`, `nCr`, `nPr`, `factorial`, `round(x, digits)` |

In the app, the **Reference** button in the top bar opens a searchable dictionary of every `threo` name, grouped by topic. Each entry has a runnable example, and **Add to graph** drops it in as a new cell (renaming `X` to `X2` if your graph already uses `X`). Search finds things by what they do as well as by name: "standard deviation" finds `stdev`. Hover over `threo.<name>` in a cell to see its signature and summary, with a link to its entry, or type `threo.` (or `threo.nn.`) to get completions. The reference is built from the package itself (`threo.kernel.api_reference()`), and its examples are run by the test suite.

## How it fits together

```
protocol/            Scene protocol v1: the JSON + typed-array format plots are sent in
packages/threo-py/   The threo package, threo/kernel.py (the reactive cell runner) and threo/local (the threo command)
packages/renderer/   Canvas 2D graph (no framework). It is bundled into the app and into threo for local use
packages/app/        React app. Python runs in a Web Worker (Pyodide) in a frame from 3odesic.run, or over a WebSocket in the local app; the UI never blocks on it
packages/app/worker/ The 3odesic Worker's code: share links, kept in Cloudflare R2 and D1
brand/               The logo, icons and colours. brand/mark.py draws them
```

The browser and local Python both draw through the same scene protocol and the same renderer. Other languages, and later AI agents, can target the same protocol. Where the project is going, and the decisions behind it, are in [ROADMAP.md](ROADMAP.md).

## Deploy

https://3odesic.com is served by Cloudflare Workers as static files: Python runs in each visitor's browser, so there is no server to scale, and Cloudflare serves static files free with no bandwidth limit. A first visit downloads about 10 MB, nearly all of it Python and numpy (Cloudflare compresses them; they are 17.5 MB unpacked); after that service workers serve the app and Python from the browser's cache.

```sh
npx wrangler login   # once per machine
pnpm release         # build, then deploy
```

`pnpm release` applies new database migrations for share links, then deploys three Workers:

- **`3odesic-run`** ([deploy/run.jsonc](deploy/run.jsonc)) serves `packages/app/dist-run` at 3odesic.run: the page that runs a graph's Python, which the app opens in a frame. Graph code runs there, on a site of its own, so a graph someone shares can't reach what a visitor keeps on 3odesic.com. It goes first, so the app never asks for a frame that isn't there.
- **`3odesic`** ([wrangler.jsonc](wrangler.jsonc)) serves `packages/app/dist` at 3odesic.com, and share links. Only `/api/*` and `/g/*` run Worker code ([packages/app/worker](packages/app/worker)); every other request is a static file.
- **`3odesic-www`** ([deploy/www-redirect.jsonc](deploy/www-redirect.jsonc)) redirects www.3odesic.com to it. Saved graphs live in the browser per address, so the app has only one address (no `*.workers.dev` copy either).

`pnpm build` makes both builds: `vite build` for the app and `vite build --mode run` for 3odesic.run. To build for other addresses, set `VITE_APP_ORIGIN` and `VITE_RUN_ORIGIN`. `pnpm preview` serves the two together, the app at http://localhost:4173 and the Python page at http://run.localhost:4173, which the browser treats as another site.

### Share links

A shared graph is kept in Cloudflare R2 (the bucket `3odesic-graphs`), gzipped, with a 1200×630 picture of it. A D1 database (`3odesic`) keeps each link's title, the SHA-256 of the key that takes it down (the browser that shared it has the key), and running totals. Sharing stays within Cloudflare's free allowance by these limits, set in `LIMITS` in [packages/app/worker/share.ts](packages/app/worker/share.ts):

| Limit | | Why |
|---|---|---|
| A graph, packed | 5 MB | its files take the most room |
| Its picture | 400 KB | |
| Links from one address | 30 a day | so one person can't use up the day's links |
| Links from everyone | 3,000 a day | two R2 writes each; R2 allows a million a month free |
| Everything kept | 8 GB | R2 is free up to 10 GB |

A sharer's address is never stored: for the daily limit, the database keeps a salted hash of it and the day, and clears it the next day. The Worker has about 10 ms of CPU per request on the free plan, so it doesn't unpack graphs. It checks that the first bytes are a gzipped 3odesic graph and that the picture is a PNG or JPEG, and it serves both only as data (`nosniff`, a sandboxing CSP), never as a page. The app checks the rest when it opens a link, and stops unpacking at 64 MB.

Once, before the first deploy with share links (R2 needs a payment method on the Cloudflare account; with these limits nothing is charged):

```sh
npx wrangler r2 bucket create 3odesic-graphs
npx wrangler d1 create 3odesic       # put the database_id it prints into wrangler.jsonc
```

`pnpm release` applies the database's migrations (`packages/app/worker/migrations`) each time, which only does anything when there is a new one. `pnpm dev` and `pnpm preview` answer share links too, from memory and Node's SQLite, so links last until the server stops. Node before 22.13 needs `--experimental-sqlite` for that, which the scripts pass.

To take down a graph that shouldn't be shared (`<id>` is the end of its link):

```sh
npx wrangler r2 object delete 3odesic-graphs/g/<id> --remote
npx wrangler r2 object delete 3odesic-graphs/p/<id> --remote
npx wrangler d1 execute 3odesic --remote --command "DELETE FROM graphs WHERE id = '<id>'"
```

### Domains

Both domains are registered at Porkbun and their nameservers point to Cloudflare, which manages their DNS. Wrangler creates the DNS records for every address. "Always Use HTTPS" is on for both domains in Cloudflare (SSL/TLS → Edge Certificates): the service workers and interrupting Python only work over HTTPS. `wrangler dev` needs macOS ≥ 13.5; on older macOS, use `pnpm preview` to try a build locally. Wrangler is pinned to 4.158.0, the last version that runs on Node 22.8. Once Node is ≥ 22.19 it can be updated.

## Releasing threo

`threo` is published to PyPI by [.github/workflows/threo.yml](.github/workflows/threo.yml), which also tests it on Python 3.10–3.14 on Linux, macOS and Windows for every pull request that touches `packages/threo-py` or the app. The package includes the local app: the workflow builds it (`pnpm build:local`) before building the package, and checks that the package can start `threo` on its own. To release a version:

1. Set the same version in `packages/threo-py/pyproject.toml` and `__version__` in `packages/threo-py/src/threo/__init__.py`.
2. Merge, then tag the commit and push the tag: `git tag threo-v0.3.4 && git push origin threo-v0.3.4`.

The tag runs the tests, builds the package, checks that the tag matches the version, and uploads it. PyPI trusts this workflow directly (trusted publishing), so there is no API token to keep. PyPI never accepts the same version twice, so a mistake means a new version number.

## Licence and trademarks

The code in this repository (`threo`, the renderer, the scene protocol and the app) is released under the [MIT licence](LICENSE), copyright [the 3odesic authors](AUTHORS). Anyone can use it, change it and build on it, commercially too. 3odesic's paid services (the AI gateway and credits, hosted compute, accounts and cloud storage) will run from a separate, private repository.

The 3odesic name and logo are not covered by the licence. That includes the files in [brand/](brand/) and the logo wherever it appears, such as the app icons. A fork or another project built from this code needs its own name and logo. Saying that it is based on 3odesic, or works with it, is fine.

The handwriting model (`threo.model("letters")`) was trained on the [UJI Pen Characters (Version 2)](https://doi.org/10.24432/C5FG8S) data set by David Llorens and others, which is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). `packages/threo-py/scripts/train_letters.py` downloads it and trains the model again. The "Hello" written on the Handwriting example is one writer's letters from the same data set.

## Notes

- **Node 22.8.** `pnpm-workspace.yaml` sets `nodeVersion: 22.12.0` so pnpm installs Vite's native bindings on this machine's Node 22.8. Once Node is upgraded to ≥ 22.12, that line can go.
- **Interrupting Python** needs cross-origin isolation (COOP/COEP), in the page and in the frame from 3odesic.run that runs Python. The dev and preview servers set these headers, and `public/_headers` (and the `_headers` the run build writes) cover Cloudflare, where both sites are hosted, and Netlify. On any other host the service workers add them after the first load. Without isolation, runaway code is stopped by restarting Python.
- **What a graph's code can reach.** On the website, cells run in a frame from 3odesic.run, so even code that reaches the browser through `js` can't read the page, the visitor's saved graphs or their files. The frame talks to the page only by messages, and the page treats every message from it as untrusted: there is no HTML built from kernel data, and file names and contents from Python are checked. The frame's service worker keeps only files whose hashes match the build's list (and packages that match `pyodide-lock.json`), so code can't leave a changed file in the cache for the next visit. `pnpm dev` runs Python in a worker of the page itself, without the frame.
- **Script graphs are snapshots.** `threo.plot` in a script (outside the app and the `threo` command) writes a standalone HTML file. Curves are pre-sampled over a wide range, so panning far enough reaches their ends. Points can be dragged, but nothing re-runs.
- Cells that watch state (loops, event handlers, buttons) aren't re-run by the mutations they observe; otherwise a loop would restart itself on every tick.
