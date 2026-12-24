# Roadmap

Where 3odesic is going, and the product decisions that shape it.

## Decisions

- **3odesic controls all AI model access.** Every model call goes through a gateway that 3odesic runs. Users never bring, paste or see an API key. The gateway holds the provider keys and handles sign-in, rate limits and metering.
- **AI credits across providers (later).** People will buy AI credits from 3odesic and spend them on models from many providers through one `threo` API. The gateway is where provider routing, pricing and billing live, so cells never depend on a single provider.
- **Built for advanced computation and machine learning.** Graphs are expected to do serious numerical work and ML, not only plotting. The browser runtime ships a scientific and ML package set (see [Packages](README.md#packages)), and anything it can't do moves to hosted compute (below).

## Done

- `threo` package and the 2D web app: reactive cells, draggable points, sliders, loops, folders, function math, equations and inequalities in x and y, offline use, `.py` export.
- Packages: scipy, sympy, pandas, statsmodels, networkx, matplotlib, shapely, scikit-learn, xgboost, lightgbm, scikit-image and pillow are served by 3odesic and load when a cell imports them. The rest of the Pyodide distribution loads from its CDN. Both are cached for offline use after first use.

## Next

- **3D:** a three.js renderer, `threo.plot3d`, surfaces and orbit controls, on the same scene protocol.

## Later

- **AI in graphs (`threo.ai`), through the 3odesic gateway:**
  - one-off requests whose answers are values in the graph (structured output, e.g. a `PointArray`);
  - agents whose tools are the graph itself: read cells and values, edit or add cells, move sliders, look at the rendered graph. Their edits appear live, can be undone, and need approval at first.
  - Because cells re-run as you type, AI calls must never fire on every keystroke: results are cached by prompt, inputs and model, calls run only when asked for, and each shows its cost.
- **AI credits and multiple model providers** (see Decisions).
- **Hosted compute** for work the browser can't do: PyTorch, TensorFlow and JAX, GPUs, more than about 4 GB of memory, several cores. The kernel already talks to the app through messages, so a server-side kernel running the same `kernel.py` can stand in for the in-browser one.
- **Show matplotlib figures in cells** (not wired up yet).
- **Packages:** an explicit `threo.install("name")` for pure-Python packages from PyPI (never automatic, so a typo can't pull in the wrong package), and a per-graph package list saved in the file so shared graphs load the same versions.
- More languages on the same scene protocol, tables, sharing and cloud save, an interactive local server for `threo.plot`, and publishing `threo` to PyPI (check the name is free first).
