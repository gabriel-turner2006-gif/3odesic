# threo

Desmos-style math, data and plotting for Python. `threo` is the standard library of [3odesic](https://3odesic.com), a live graphing workspace where every cell is real Python.

```sh
pip install threo
```

```python
import threo

X = threo.unirandom(100, 0, 1)
Y = threo.unirandom(100, 0, 1)
P = threo.pointarray(X, Y)

threo.plot(P)
threo.plot(threo.linreg(X, Y))
threo.plot(lambda x: threo.sin(3 * x) / x)
threo.plot(lambda x, y: x**2 + 3 * y**4 == 2)   # an equation in x and y
```

Run this as a script and the graph opens in your browser when the script ends. In Jupyter it shows inline. The graph uses the same renderer as 3odesic, bundled in the package, so it works offline. You can pan, zoom and drag points, but nothing re-runs: the graph is a snapshot of what the script drew. Set `THREO_AUTOSHOW=0` to stop it opening at exit, and call `threo.show()` yourself.

For graphs that update as you type, with sliders, animation and draggable points that re-run your code, open [3odesic.com](https://3odesic.com). It runs Python in the browser with `threo` already imported. A local version of the app that runs on your own Python is next for this package.

## What's in it

| Area | Functions |
|---|---|
| Random | `unirandom(n, a, b)`, `normrandom(n, mu, sigma)`, `randint`, `choice`, `shuffle` |
| Lists | `seq(a, b, step)` (inclusive), `length`, `total`, `count`, `sort`, `unique`, `join`, `repeat` |
| Statistics | `mean`, `median`, `quantile`, `quartile`, `stdev`, `var`, `mad`, `cov`, `corr`, `spearman`, `stats` |
| Distributions | `normaldist`, `tdist`, `binomialdist`, `poissondist`, `uniformdist`, each with `.pdf`, `.cdf`, `.quantile` and `.random`, and each can be plotted |
| Regression | `regress(lambda x, a, b: ..., X, Y)`, `linreg`, `polyreg`, `expreg`, `logreg`, `powreg` |
| Calculus | `derivative(f)`, `integral(f, a, b)`, `summation`, `product` |
| Function math | `@threo.fn` makes `f**2`, `a*f`, `f + g`, `threo.sin(f)` and `f @ g` (meaning f(g(x))) new functions |
| Geometry | `point`, `pointarray`, `polarpoint(r, theta)`, `segment`, `line`, `ray`, `vector`, `polygon`, `circle`, `distance`, `midpoint`, `rotate`, `reflect` and more |
| Plotting | `plot(...)` takes points, functions, shapes, fits, distributions and lists of them. A function of x and y is a curve (`==`) or a shaded region (`<`). A function of `theta`, or of `r` and `theta`, is polar. Also `histogram`, `label`, `viewport`, `grid(polar=True)` and `show` |
| Neural networks | `threo.nn`: `MLP([2, 16, 1])`, `Linear`, `Adam`, `SGD`, `mse`, `bce`, `cross_entropy` and `Tensor` with `.backward()`, in plain numpy. `plot(net)` draws what a network has learned |
| Numbers | `ln`, `log` (base 10), `sec`, `csc`, `cot` and their inverses, `mod`, `gcd`, `lcm`, `nCr`, `nPr`, `factorial` |

The [Reference](https://3odesic.com) in the app lists every name with a runnable example.

`threo` needs only numpy. To install the scientific and machine-learning packages that 3odesic serves in the browser, so the same imports work locally:

```sh
pip install "threo[science]"   # scipy, sympy, pandas, statsmodels, networkx, matplotlib, shapely
pip install "threo[ml]"        # the above, plus scikit-learn, xgboost, lightgbm, scikit-image, pillow
```

MIT licensed, copyright the 3odesic authors. The 3odesic name and logo are not covered by the licence. Source and roadmap: [github.com/gabriel-turner2006-gif/3odesic](https://github.com/gabriel-turner2006-gif/3odesic).
