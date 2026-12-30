"""The threo reference: every public name in a category, with a plain summary and an example.

It feeds the Reference page in 3odesic and autocomplete (see ``kernel.api_reference``). Every
name exported by ``threo`` and ``threo.nn`` appears here exactly once, and the tests run every
example in a real kernel, so keep both true when adding to the package.

Examples are lists of cells. Write assignments with spaces (``a = 1``) and keyword arguments
without (``color="red"``): when an example is added to a graph that already uses one of its
names, the app renames it, and it tells the two apart that way.
"""

from __future__ import annotations

# (category, what it's for, names). "nn.MLP" means threo.nn.MLP.
CATEGORIES: list[tuple[str, str, list[str]]] = [
    ("Random", "Random numbers that stay the same until you press the shuffle button (reroll), so "
     "editing other cells never reshuffles your data.",
     ["unirandom", "normrandom", "randint", "choice", "shuffle", "seed", "reroll"]),
    ("Lists", "Lists of numbers are numpy arrays, so math works on every element at once: "
     "`X + 1`, `X**2`, `threo.sin(X)`.",
     ["seq", "length", "total", "count", "min", "max", "sort", "unique", "join", "repeat"]),
    ("Statistics", "Summaries of a list of numbers (and, for `mean`, of points).",
     ["mean", "median", "quantile", "quartile", "stats", "stdev", "stdevp", "stddev", "stddevp",
      "var", "varp", "mad", "cov", "covp", "corr", "spearman"]),
    ("Distributions", "Probability distributions you can sample, query and plot.",
     ["normaldist", "tdist", "binomialdist", "poissondist", "uniformdist", "Distribution"]),
    ("Regression", "Fit a model to data. The parameter names come from your own function.",
     ["regress", "linreg", "polyreg", "expreg", "logreg", "powreg", "Fit"]),
    ("Calculus", "Derivatives, integrals, sums and products of functions.",
     ["derivative", "integral", "summation", "product"]),
    ("Function math", "Functions are values you can do math on: `f**2`, `2*f + g`, `sin(f)`, "
     "and `f @ g` for f(g(x)). Functions defined in 3odesic work this way automatically.",
     ["fn", "Fn"]),
    ("Numbers", "Everyday math. Each one works on a single number or on a whole list.",
     ["sqrt", "exp", "ln", "log", "abs", "round", "floor", "ceil", "sign", "mod", "gcd", "lcm",
      "factorial", "nCr", "nPr", "pi", "e", "tau", "inf"]),
    ("Trigonometry", "Angles are in radians. Each one works on a single number or on a whole list.",
     ["sin", "cos", "tan", "sec", "csc", "cot", "arcsin", "arccos", "arctan", "arctan2", "arcsec",
      "arccsc", "arccot", "sinh", "cosh", "tanh", "arcsinh", "arccosh", "arctanh"]),
    ("Geometry", "Points, shapes and transformations. Plotted points can be dragged, and cells that "
     "use them follow along.",
     ["point", "pointarray", "polarpoint", "segment", "line", "ray", "vector", "polygon", "circle", "distance",
      "nearest", "midpoint", "angle", "translate", "rotate", "dilate", "reflect",
      "Point", "PointArray", "Segment", "Line", "Ray", "Vector", "Polygon", "Circle"]),
    ("Plotting", "Drawing on the graph. `plot` takes almost anything; the rest make special kinds "
     "of curve or control the view.",
     ["plot", "curve", "polar", "xfunc", "implicit", "inequality", "label", "histogram", "image",
      "viewport", "grid", "clear", "show", "scene", "Plot", "Image"]),
    ("Colours", "Pass a colour to `plot(..., color=...)` as a name (\"red\"), a hex code or one of these.",
     ["rgb", "hsv", "COLORS"]),
    ("Sliders, buttons and state", "Controls shown under a cell, and values that update everything "
     "that uses them. (A cell that is just `name = 3` gets a slider by itself.)",
     ["slider", "button", "state", "Slider", "Button", "State"]),
    ("Animation and events", "Things that happen over time or when you interact with the graph.",
     ["loop", "frame", "sleep", "on_drag", "on_click", "on_key", "keydown"]),
    ("Handwriting", "Write on the graph with the pen, and read what was written with a network "
     "that comes with threo.",
     ["ink", "Ink", "model", "Model"]),
    ("Files", "Drop a file onto the graph (or add it from the ☰ menu) and cells open it by name, like "
     "any file: `open(\"notes.txt\")`, `pd.read_csv(\"data.csv\")`, `np.load(\"data.npz\")`. The graph keeps "
     "its files, and any file a cell writes, such as `net.save(\"model.npz\")`.",
     ["fetch"]),
    ("Neural networks", "`threo.nn`: a tiny neural-network library you can watch learn. "
     "`threo.nn.fit` trains a network on your data live, or write the training step yourself in a "
     "`@threo.loop`; either way the graph animates as it learns.",
     ["nn", "nn.fit", "nn.Training", "nn.MLP", "nn.Linear", "nn.Sequential", "nn.Tanh", "nn.ReLU",
      "nn.Sigmoid", "nn.Module",
      "nn.Conv2d", "nn.MaxPool2d", "nn.Flatten",
      "nn.Adam", "nn.SGD", "nn.mse", "nn.bce", "nn.cross_entropy", "nn.accuracy", "nn.labeled",
      "nn.grad", "nn.Tensor", "nn.tensor", "nn.no_grad", "nn.tanh", "nn.relu", "nn.sigmoid",
      "nn.softmax"]),
]

# Plain summaries where the docstring's first paragraph won't do (numpy's own functions, aliases)
SUMMARIES: dict[str, str] = {
    "sqrt": "Square root.",
    "exp": "e to the power x.",
    "ln": "Natural logarithm (base e).",
    "floor": "Round down to a whole number.",
    "ceil": "Round up to a whole number.",
    "abs": "Absolute value (distance from 0).",
    "round": "Round to `digits` decimal places (to a whole number by default).",
    "sin": "Sine.",
    "cos": "Cosine.",
    "tan": "Tangent.",
    "arcsin": "Inverse sine, in radians.",
    "arccos": "Inverse cosine, in radians.",
    "arctan": "Inverse tangent, in radians.",
    "arctan2": "The angle of the point (x, y) from the positive x-axis, in radians (−π to π). "
               "Note the order: y first.",
    "sinh": "Hyperbolic sine.",
    "cosh": "Hyperbolic cosine: the shape of a hanging chain.",
    "tanh": "Hyperbolic tangent: squashes any number into −1…1.",
    "arcsinh": "Inverse hyperbolic sine.",
    "arccosh": "Inverse hyperbolic cosine.",
    "arctanh": "Inverse hyperbolic tangent.",
    "stddev": "Same as `stdev`: sample standard deviation (n−1).",
    "stddevp": "Same as `stdevp`: population standard deviation (n).",
    "pi": "π, the ratio of a circle's circumference to its diameter.",
    "e": "e, the base of natural logarithms.",
    "tau": "τ = 2π, a full turn in radians.",
    "inf": "Infinity. Useful as a limit: `threo.integral(f, 0, threo.inf)`.",
    "COLORS": "The default colours, in the order plots use them.",
    "nn.Module": "The base of every layer and network. Subclass it, with a `forward(x)` method, to "
                 "build your own model.",
}

# Signatures to show instead of the real one: numpy's functions have long technical ones, and
# types you get from a function (rather than build yourself) show none.
_X = "(x)"
SIGNATURES: dict[str, str] = {
    **{n: _X for n in ("sqrt", "exp", "ln", "floor", "ceil", "sin", "cos", "tan", "arcsin",
                       "arccos", "arctan", "sinh", "cosh", "tanh", "arcsinh", "arccosh", "arctanh")},
    "arctan2": "(y, x)",
    "abs": "(x)",
    "round": "(x, digits=0)",
    **{n: "" for n in ("Plot", "Fit", "Fn", "Slider", "State", "Button", "Distribution", "Point",
                       "PointArray", "Segment", "Line", "Ray", "Vector", "Polygon", "Circle",
                       "nn.Module", "nn.Tensor", "Ink", "Model", "Image")},
}

# Properties and methods of the types, as you would write them, with what each one does
MEMBERS: dict[str, list[tuple[str, str]]] = {
    "Point": [
        (".x", "The x coordinate. Assign to it to move the point."),
        (".y", "The y coordinate. Assign to it to move the point."),
        (".r", "Distance from the origin. Assign to it to move the point along its ray."),
        (".theta", "Angle from the positive x-axis, in radians (−π to π). Assign to it to move "
                   "the point around its circle."),
        (".set(x, y)", "Move the point to (x, y)."),
        (".copy()", "An independent copy."),
    ],
    "PointArray": [
        ("P[i]", "The i-th point, as a live `Point`: changing it moves the point in `P`."),
        ("P[i] = (x, y)", "Move the i-th point."),
        (".x", "All the x coordinates, as a list. Assign a list to replace them."),
        (".y", "All the y coordinates, as a list. Assign a list to replace them."),
        (".r", "Every point's distance from the origin. Assign a list to move them along their rays."),
        (".theta", "Every point's angle, in radians. Assign a list to move them around their circles."),
        (".append(p)", "Add a point at the end."),
        (".extend(points)", "Add several points at the end."),
        (".insert(i, p)", "Add a point at position i."),
        (".pop(i=-1)", "Remove and return a point (the last one by default)."),
        (".clear()", "Remove every point."),
        (".set(data)", "Replace all the points."),
        (".copy()", "An independent copy."),
        (".tolist()", "The points as a list of (x, y) tuples."),
    ],
    "Segment": [
        (".a", "The start point."),
        (".b", "The end point."),
        (".length", "Its length."),
        (".midpoint", "The point halfway along it."),
    ],
    "Line": [
        (".a", "One point on the line."),
        (".b", "Another point on the line."),
        (".slope", "Rise over run (infinite for a vertical line)."),
    ],
    "Ray": [
        (".a", "The point it starts from."),
        (".b", "A point it passes through."),
    ],
    "Vector": [
        (".a", "Where the arrow starts."),
        (".b", "Where the arrow ends."),
        (".dx", "Its x component."),
        (".dy", "Its y component."),
        (".length", "Its length."),
    ],
    "Polygon": [
        (".vertices", "The corners, as a `PointArray`."),
        (".area", "The area inside it."),
        (".perimeter", "The distance around it."),
        (".centroid", "Its centre of mass."),
    ],
    "Circle": [
        (".center", "The centre point."),
        (".r", "The radius."),
        (".area", "The area inside it."),
        (".circumference", "The distance around it."),
        (".contains(p)", "Whether point p is inside it."),
    ],
    "Distribution": [
        (".pdf(x)", "The density at x (for a discrete distribution, the probability of exactly x)."),
        (".cdf(x)", "The probability of a value ≤ x."),
        (".cdf(a, b)", "The probability of a value between a and b."),
        (".quantile(p)", "The value below which a fraction p of draws fall."),
        (".random(n)", "n random draws."),
        (".mean", "The mean."),
        (".var", "The variance."),
        (".stdev", "The standard deviation."),
    ],
    "Fit": [
        ("fit(x)", "The fitted model's value at x (works on lists too)."),
        (".params", "The fitted parameters, as a dictionary of name → value."),
        ("fit.a, fit.b, …", "Each parameter by its name in your model."),
        (".r2", "R²: how much of the variation the model explains (1 is a perfect fit)."),
        (".rmse", "The typical size of an error (root mean square)."),
        (".residuals", "Data minus prediction, for each point."),
    ],
    "Plot": [
        (".color", "Its colour."),
        (".size", "Point diameter, in pixels."),
        (".width", "Line width, in pixels."),
        (".opacity", "0 (invisible) to 1."),
        (".line", "\"solid\", \"dashed\" or \"dotted\"."),
        (".fill", "Fill opacity for shapes and regions, 0 to 1."),
        (".label", "Text shown beside it (True shows a point's coordinates)."),
        (".hidden", "True hides it."),
        (".drag", "For points: \"xy\", \"x\", \"y\" or None (not draggable)."),
        (".remove()", "Take it off the graph."),
    ],
    "Slider": [
        (".value", "Where the slider is. Setting it moves the slider."),
        (".min", "The lowest value."),
        (".max", "The highest value."),
        (".step", "The step between values (None for smooth)."),
    ],
    "State": [
        (".value", "The value. Setting it updates every cell that uses it."),
        (".set(v)", "Set the value (handy in a lambda); returns the state."),
    ],
    "Button": [
        (".label", "The text on the button."),
        (".click()", "Do what a click does."),
    ],
    "Fn": [
        ("f(x)", "Call it like the original function."),
        ("f + g, f * 2, f**2, -f", "New functions, worked out point by point."),
        ("threo.sin(f)", "A numpy or threo function applied to a function is a function."),
        ("f @ g", "Composition: the function x ↦ f(g(x))."),
    ],
    "nn.Module": [
        ("net(x)", "Run it on data: one row per sample."),
        (".predict(x)", "Its output as a plain array (faster: no gradients)."),
        (".parameters()", "The tensors it learns."),
        (".num_params", "How many numbers it learns."),
        (".reset()", "Start over from fresh random weights."),
        (".forward(x)", "What a subclass defines: how it turns input into output."),
        (".save(path)", "Write the weights to a .npz file."),
        (".load(path)", "Read weights written by `save` into a network built the same way."),
        (".state_dict()", "Every weight by name, as plain arrays."),
        (".load_state_dict(weights)", "Set every weight from a dict like the one `state_dict` gives."),
    ],
    "Image": [
        (".pixels", "The picture, height × width × 4 bytes (red, green, blue, alpha). Assign a new "
                    "array to show a new picture."),
        (".extent", "(xmin, xmax, ymin, ymax): the rectangle it fills. Assign to move or stretch it."),
        (".width", "Pixels across."),
        (".height", "Pixels down."),
        (".smooth", "True blends the pixels when they are drawn large; False keeps them sharp squares."),
        (".set(pixels)", "Show a new picture, the same as assigning `.pixels`."),
    ],
    "Ink": [
        ("ink[i]", "Stroke i, as points."),
        ("len(ink)", "How many strokes have been drawn."),
        (".letters()", "The strokes grouped into letters, left to right: strokes that overlap from "
                       "side to side make one letter, so the dot of an i joins it."),
        (".image(size=28)", "The strokes drawn as a size × size picture (0 is paper, 1 is ink): what "
                            "a network reads."),
        (".bounds", "(xmin, xmax, ymin, ymax) around every stroke."),
        (".add(points)", "Add a stroke, as drawing one does."),
        (".undo()", "Remove the last stroke."),
        (".clear()", "Remove every stroke."),
    ],
    "Model": [
        ("reader(letter)", "Probabilities for one letter (an `Ink` or a 28 × 28 picture), one for each "
                           "of `labels`."),
        (".read(ink)", "The word written in `ink`."),
        (".guess(ink)", "Each letter written in `ink` with how sure the network is, shown as `H 97%`: "
                        "what `read` reads. Each unpacks as `letter, p`."),
        (".labels", "What each output means: a–z, A–Z and 0–9 for \"letters\"."),
        (".net", "The network itself, a `threo.nn` model."),
    ],
    "nn.Training": [
        (".loss", "The average loss over the last pass through the data."),
        (".accuracy", "For labels: the fraction it got right over the last pass through the data "
                      "(None when it learns numbers)."),
        (".losses", "The loss after every step: the whole history."),
        (".curve", "The losses against epochs, as (epoch, loss) rows: "
                   "`threo.plot(training.curve, connect=True)`."),
        (".epoch", "How many passes through the data so far."),
        (".predict(x)", "The network's answer for `x`, in the data's own labels."),
        (".probabilities(x)", "How sure it is of each class, in the order of `.classes`."),
        (".classes", "The labels it learned, sorted (None when they were already class numbers)."),
        (".run(epochs)", "Train for `epochs` more passes right away."),
        (".done", "Whether it has trained the `epochs` it was asked for."),
    ],
    "nn.Adam": [
        (".step(loss)", "One training step: work out gradients from `loss` and update the weights. "
                       "Returns the loss."),
        (".lr", "The learning rate."),
        (".zero_grad()", "Clear the gradients (step does this for you)."),
    ],
    "nn.SGD": [
        (".step(loss)", "One training step: work out gradients from `loss` and update the weights. "
                       "Returns the loss."),
        (".lr", "The learning rate."),
        (".momentum", "How much of the previous step carries over (0 for none)."),
        (".zero_grad()", "Clear the gradients (step does this for you)."),
    ],
    "nn.Tensor": [
        (".data", "The numbers, as a numpy array."),
        (".backward()", "Work out the gradient of this number (a loss) with respect to everything "
                       "it was computed from."),
        (".grad", "After `backward()`, the gradient for a tensor made with `requires_grad=True`."),
        (".item()", "A one-number tensor as a plain number."),
        (".shape", "Its dimensions."),
        (".sum(), .mean()", "Totals, keeping the gradient."),
        (".reshape(…), .T", "Rearranged numbers, keeping the gradient."),
        (".exp(), .log(), .sqrt(), .sin(), .cos(), .tanh(), .relu(), .sigmoid()", "Elementwise functions, "
                                                                          "keeping the gradient."),
    ],
}

# Which attribute each member list is checked against (tests): name → what it lives on
MEMBER_ATTRS: dict[str, dict[str, str]] = {
    "PointArray": {"P[i]": "__getitem__", "P[i] = (x, y)": "__setitem__"},
    "Fit": {"fit(x)": "__call__", "fit.a, fit.b, …": "__getattr__"},
    "Fn": {"f(x)": "__call__", "f + g, f * 2, f**2, -f": "__add__", "threo.sin(f)": "__array_ufunc__",
           "f @ g": "__matmul__"},
    "nn.Module": {"net(x)": "__call__"},
    "Ink": {"ink[i]": "__getitem__", "len(ink)": "__len__"},
    "Model": {"reader(letter)": "__call__"},
    "nn.Tensor": {".sum(), .mean()": "mean", ".reshape(…), .T": "reshape",
                  ".exp(), .log(), .sqrt(), .sin(), .cos(), .tanh(), .relu(), .sigmoid()": "sigmoid"},
    "Distribution": {".cdf(a, b)": "cdf"},
}

EXAMPLES: dict[str, list[str]] = {
    # Random
    "unirandom": ["X = threo.unirandom(200, 0, 1)\nY = threo.unirandom(200, 0, 1)\nthreo.plot(X, Y)"],
    "normrandom": ["heights = threo.normrandom(500, 170, 8)\nthreo.plot(threo.histogram(heights, width=2))"],
    "randint": ["threo.randint(10, 1, 6)  # ten dice rolls"],
    "choice": ['threo.choice(["rock", "paper", "scissors"])'],
    "shuffle": ["threo.shuffle([1, 2, 3, 4, 5])"],
    "seed": ["threo.seed(42)  # fixes the random numbers in the rest of this cell\nthreo.unirandom(3)"],
    "reroll": ["threo.reroll()  # new random numbers everywhere, like the shuffle button"],
    # Lists
    "seq": ["threo.seq(0, 2, 0.5)"],
    "length": ["threo.length([4, 8, 15, 16])"],
    "total": ["threo.total([4, 8, 15, 16])"],
    "count": ["threo.count([3, 8, 1, 9, 4], lambda v: v > 3)"],
    "min": ["threo.min([4, 8, 15, 16])"],
    "max": ["threo.max(3, 7, 5)"],
    "sort": ["threo.sort([5, 3, 9, 1], reverse=True)"],
    "unique": ["threo.unique([3, 1, 3, 2, 1])"],
    "join": ["threo.join([1, 2], 3, [4, 5])"],
    "repeat": ["threo.repeat(0, 4)"],
    # Statistics
    "mean": ["threo.mean([2, 4, 9])"],
    "median": ["threo.median([7, 1, 3, 9])"],
    "quantile": ["threo.quantile([1, 2, 3, 4, 5, 6], 0.9)"],
    "quartile": ["threo.quartile([1, 3, 5, 7, 9, 11], 1)"],
    "stats": ["threo.stats([1, 3, 5, 7, 9, 11])"],
    "stdev": ["threo.stdev([2, 4, 4, 4, 5, 5, 7, 9])"],
    "stdevp": ["threo.stdevp([2, 4, 4, 4, 5, 5, 7, 9])"],
    "stddev": ["threo.stddev([2, 4, 4, 4, 5, 5, 7, 9])"],
    "stddevp": ["threo.stddevp([2, 4, 4, 4, 5, 5, 7, 9])"],
    "var": ["threo.var([2, 4, 4, 4, 5, 5, 7, 9])"],
    "varp": ["threo.varp([2, 4, 4, 4, 5, 5, 7, 9])"],
    "mad": ["threo.mad([2, 4, 4, 4, 5, 5, 7, 9])"],
    "cov": ["threo.cov([1, 2, 3, 4], [2, 4, 5, 9])"],
    "covp": ["threo.covp([1, 2, 3, 4], [2, 4, 5, 9])"],
    "corr": ["threo.corr([1, 2, 3, 4], [2, 4, 5, 9])"],
    "spearman": ["threo.spearman([1, 2, 3, 4], [1, 4, 9, 16])"],
    # Distributions
    "normaldist": ["bell = threo.normaldist(0, 1)\nthreo.plot(bell)", "bell.cdf(1.96)"],
    "tdist": ["threo.tdist(5).cdf(2)"],
    "binomialdist": ["coin = threo.binomialdist(10, 0.5)\nthreo.plot(coin)", "coin.pdf(5)"],
    "poissondist": ["threo.poissondist(4).random(10)"],
    "uniformdist": ["threo.uniformdist(0, 10).mean"],
    "Distribution": ["iq = threo.normaldist(100, 15)\niq.quantile(0.95)"],
    # Regression
    "regress": [
        "X = [0, 1, 2, 3, 4, 5]\nY = [1.2, 2.8, 9.1, 19.3, 33.2, 50.9]\nthreo.plot(X, Y)",
        "fit = threo.regress(lambda x, a, b: a * x**2 + b, X, Y)\nthreo.plot(fit)",
        "fit.params",
    ],
    "linreg": ["line_fit = threo.linreg([1, 2, 3, 4], [2.1, 3.9, 6.2, 7.8])\nline_fit.m"],
    "polyreg": ["threo.polyreg([0, 1, 2, 3, 4], [1.1, 1.9, 5.2, 9.8, 17.1], degree=2).params"],
    "expreg": ["threo.expreg([0, 1, 2, 3], [1, 2.7, 7.4, 20.1]).params"],
    "logreg": ["threo.logreg([1, 2, 4, 8], [0.1, 0.8, 1.4, 2.2]).params"],
    "powreg": ["threo.powreg([1, 2, 3, 4], [1, 4, 9, 16]).params"],
    "Fit": ["fit = threo.linreg([1, 2, 3, 4], [2, 4.1, 5.9, 8.2])\nfit.r2"],
    # Calculus
    "derivative": ["def f(x):\n    return x**3 - 3*x\n\n"
                   "threo.plot(f)\nthreo.plot(threo.derivative(f), line=\"dashed\")"],
    "integral": ["threo.integral(lambda x: x**2, 0, 3)",
                 "def F(x, u):\n    return threo.exp(-x * u**2)\n\n"
                 "def G(x):  # the integral of F(x, u) over u\n"
                 "    return threo.integral(lambda u: F(x, u), 0, 1)\n\nthreo.plot(G)"],
    "summation": ["threo.summation(lambda k: 1 / k**2, 1, 1000)"],
    "product": ["threo.product(lambda k: k, 1, 5)"],
    # Function math
    "fn": ["g = threo.fn(lambda x: x**2 - 1)\nthreo.plot(g)\nthreo.plot(2 * g, color=\"red\")"],
    "Fn": ["g = threo.fn(lambda x: x**2)\nthreo.plot(threo.sin @ g)  # sin(x²)"],
    # Numbers
    "sqrt": ["threo.sqrt([1, 2, 9])"],
    "exp": ["threo.exp(1)"],
    "ln": ["threo.ln(threo.e**3)"],
    "log": ["threo.log(1000), threo.log(8, 2)"],
    "abs": ["threo.abs(-4.5)"],
    "round": ["threo.round(threo.pi, 3)"],
    "floor": ["threo.floor(2.7)"],
    "ceil": ["threo.ceil(2.1)"],
    "sign": ["threo.sign([-3, 0, 5])"],
    "mod": ["threo.mod(-1, 3)"],
    "gcd": ["threo.gcd(12, 18)"],
    "lcm": ["threo.lcm(4, 6)"],
    "factorial": ["threo.factorial(5)"],
    "nCr": ["threo.nCr(5, 2)  # ways to pick 2 of 5"],
    "nPr": ["threo.nPr(5, 2)  # ordered ways to pick 2 of 5"],
    "pi": ["threo.pi"],
    "e": ["threo.e"],
    "tau": ["threo.tau"],
    "inf": ["threo.integral(lambda x: threo.exp(-x), 0, threo.inf)"],
    # Trigonometry
    "sin": ["threo.plot(threo.sin)"],
    "cos": ["threo.cos(threo.pi)"],
    "tan": ["threo.tan(threo.pi / 4)"],
    "sec": ["threo.sec(0)"],
    "csc": ["threo.csc(threo.pi / 2)"],
    "cot": ["threo.cot(threo.pi / 4)"],
    "arcsin": ["threo.arcsin(1)"],
    "arccos": ["threo.arccos(0)"],
    "arctan": ["threo.arctan(1)"],
    "arctan2": ["threo.arctan2(1, -1)  # the angle of the point (-1, 1)"],
    "arcsec": ["threo.arcsec(2)"],
    "arccsc": ["threo.arccsc(2)"],
    "arccot": ["threo.arccot(1)"],
    "sinh": ["threo.plot(threo.sinh)"],
    "cosh": ["threo.plot(threo.cosh)"],
    "tanh": ["threo.plot(threo.tanh)"],
    "arcsinh": ["threo.arcsinh(1)"],
    "arccosh": ["threo.arccosh(2)"],
    "arctanh": ["threo.arctanh(0.5)"],
    # Geometry
    "point": ["A = threo.point(1, 2)\nthreo.plot(A, label=True)  # drag it"],
    "pointarray": ["P = threo.pointarray([(0, 0), (1, 2), (3, 1)])\nthreo.plot(P)"],
    "polarpoint": ['P = threo.polarpoint(2, threo.pi / 3)\nthreo.plot(P, drag="theta")  # drag it around its circle',
                   "P.r, P.theta  # its polar coordinates"],
    "segment": ["threo.plot(threo.segment((0, 0), (3, 2)))"],
    "line": ["threo.plot(threo.line((0, 0), (1, 2)))"],
    "ray": ["threo.plot(threo.ray((0, 0), (2, 1)))"],
    "vector": ["threo.plot(threo.vector((1, 1), (3, 2)))"],
    "polygon": ["tri = threo.polygon((0, 0), (4, 0), (1, 3))\nthreo.plot(tri)", "tri.area"],
    "circle": ["threo.plot(threo.circle((0, 0), 2))"],
    "distance": ["threo.distance((0, 0), (3, 4))"],
    "nearest": ["threo.nearest((0.9, 0.2), [(0, 0), (1, 0), (0, 1)])"],
    "midpoint": ["threo.midpoint((0, 0), (4, 2))"],
    "angle": ["threo.angle((1, 0), (0, 0), (0, 1))  # a right angle: π/2"],
    "translate": ["threo.translate(threo.point(0, 0), (2, 1))"],
    "rotate": ["sq = threo.polygon((0, 0), (1, 0), (1, 1), (0, 1))\nthreo.plot(sq)\n"
               "threo.plot(threo.rotate(sq, threo.pi / 6), color=\"red\")"],
    "dilate": ["tri = threo.polygon((0, 0), (1, 0), (0, 1))\nthreo.plot(tri)\n"
               "threo.plot(threo.dilate(tri, 2), color=\"red\")"],
    "reflect": ["A = threo.point(2, 1)\nthreo.plot(A, label=True)",
                "mirror = threo.line((0, 0), (1, 1))\nthreo.plot(mirror, line=\"dashed\")\n"
                "threo.plot(threo.reflect(A, mirror), color=\"red\", drag=False)"],
    "Point": ["A = threo.point(1, 2)\nA.x = 3\nA"],
    "PointArray": ["P = threo.pointarray([(0, 0), (1, 1)])\nP.append((2, 0))\nP.x"],
    "Segment": ["threo.segment((0, 0), (3, 4)).length"],
    "Line": ["threo.line((0, 0), (2, 1)).slope"],
    "Ray": ["threo.ray((0, 0), (1, 1)).b"],
    "Vector": ["threo.vector((1, 1), (4, 5)).length"],
    "Polygon": ["threo.polygon((0, 0), (4, 0), (4, 3)).perimeter"],
    "Circle": ["threo.circle((0, 0), 2).contains((1, 1))"],
    # Plotting
    "plot": ["threo.plot(lambda x: x * threo.sin(x), color=\"purple\", width=3)"],
    "curve": ["threo.plot(threo.curve(threo.cos, lambda t: threo.sin(2 * t), t=(0, threo.tau)))"],
    "polar": ["threo.plot(threo.polar(lambda th: th / 4, theta=(0, 6 * threo.pi)))  # a spiral, three turns",
              "threo.plot(lambda r, theta: r < 1 + threo.cos(theta))  # inside a cardioid"],
    "xfunc": ["threo.plot(threo.xfunc(lambda y: y**2 - 2))"],
    "implicit": ["threo.plot(threo.implicit(lambda x, y: x**2 + 3 * y**4 - 2))"],
    "inequality": ["threo.plot(threo.inequality(lambda x, y: y > x**2))"],
    "label": ["threo.plot(threo.label(\"the origin\", (0, 0)))"],
    "image": ["x = threo.seq(-2, 2, 0.02)\nZ = threo.sin(3 * x[None, :]) * threo.cos(3 * x[:, None])\n"
              "img = threo.image(np.stack([Z, Z**2, -Z], axis=-1), extent=(-2, 2, -2, 2))\nthreo.plot(img)"],
    "Image": ["img = threo.image(threo.unirandom(24 * 32).reshape(24, 32))\nthreo.plot(img)",
              "threo.button(\"new noise\", lambda: img.set(threo.unirandom(24 * 32).reshape(24, 32)))"],
    "histogram": ["threo.plot(threo.histogram(threo.normrandom(300, 0, 1), width=0.25))"],
    "viewport": ["threo.viewport(-5, 5, -3, 3)"],
    "grid": ["threo.grid(polar=True)  # circles about the origin and rays every π/12"],
    "clear": ["threo.plot(threo.point(1, 1))\nthreo.clear()  # removes the plots this cell has made so far"],
    "show": ["threo.show()  # in local Python, opens the graph in your browser; in 3odesic it's already shown"],
    "scene": ["threo.plot(threo.point(1, 2))\n[obj[\"kind\"] for obj in threo.scene()[\"objects\"]]"],
    "Plot": ["h = threo.plot(lambda x: x**3)\nh.color = \"red\"\nh.line = \"dashed\""],
    # Colours
    "rgb": ["threo.plot(threo.circle((0, 0), 1), color=threo.rgb(255, 120, 0), fill=0.3)"],
    "hsv": ["for k in range(12):\n"
            "    threo.plot(threo.circle((k - 5.5, 0), 0.45), color=threo.hsv(30 * k, 0.8, 0.9), fill=0.6)"],
    "COLORS": ["threo.COLORS"],
    # Sliders, buttons and state
    "slider": ["a = threo.slider(0, 5, step=0.1, value=2)", "threo.plot(lambda x: a * threo.sin(x))"],
    "button": ["n = threo.state(3)\n\n@threo.button(\"add a point\")\ndef add():\n    n.value += 1",
               "threo.plot(threo.pointarray(threo.seq(1, n.value), 0))"],
    "state": ["level = threo.state(1)\nthreo.button(\"level up\", lambda: level.set(level.value + 1))",
              "level.value * 100"],
    "Slider": ["s = threo.slider(0, 10, value=4)\ns.max"],
    "State": ["s = threo.state(5)\ns.set(6)\ns.value"],
    "Button": ["b = threo.button(\"say hi\", lambda: print(\"hi\"))\nb.label"],
    # Animation and events
    "loop": ["ball = threo.point(0, 0)\nthreo.plot(ball, size=14)",
             "@threo.loop(fps=60)\ndef move(dt):\n    ball.x = (ball.x + 2 * dt) % 4"],
    "frame": ["dot = threo.point(0, 0)\nthreo.plot(dot)\n"
              "for i in range(60):\n    dot.x = i / 20\n    await threo.frame()"],
    "sleep": ["dot = threo.point(0, 0)\nthreo.plot(dot, size=12)\n"
              "for i in range(6):\n    dot.y = i\n    await threo.sleep(0.3)"],
    "on_drag": ["A = threo.point(1, 1)\nthreo.plot(A, label=True)\n\n@threo.on_drag(A)\n"
                "def snap(i, x, y):\n    A.set(round(x), round(y))  # snaps to whole numbers"],
    "on_click": ["clicks = threo.pointarray([])\nthreo.plot(clicks, color=\"red\")\n\n@threo.on_click\n"
                 "def add(x, y):\n    clicks.append((x, y))  # click empty space on the graph"],
    "fetch": ["iris_file = threo.fetch(\"https://raw.githubusercontent.com/mwaskom/seaborn-data/master/iris.csv\")",
              "rows = open(iris_file).read().splitlines()"],
    "on_key": ["dot = threo.point(0, 0)\nthreo.plot(dot, size=14)\n\n@threo.on_key(\"space\")\n"
               "def jump():\n    dot.y += 1  # click the graph, then press space"],
    "keydown": ["ship = threo.point(0, 0)\nthreo.plot(ship, size=16, color=\"blue\")\n\n@threo.loop\n"
                "def steer(dt):  # click the graph, then hold the arrow keys\n"
                "    ship.x += 4 * dt * (threo.keydown(\"right\") - threo.keydown(\"left\"))\n"
                "    ship.y += 4 * dt * (threo.keydown(\"up\") - threo.keydown(\"down\"))"],
    # Neural networks
    "nn": [
        "A = threo.pointarray([(0, 0), (0.6, 0.3), (-0.4, 0.5), (0.1, -0.6)])\n"
        "B = threo.pointarray([(2, 0.5), (-1.8, 1.2), (0.3, 2), (-0.5, -2), (1.6, -1.4)])\n"
        "X, y = threo.nn.labeled(A, B)",
        "net = threo.nn.MLP([2, 8, 8, 1])\nopt = threo.nn.Adam(net, lr=0.05)",
        "@threo.loop(fps=30)\ndef train():\n    opt.step(threo.nn.bce(net(X), y))",
        "threo.plot(net, color=\"blue\")\nthreo.plot(A, color=\"orange\")\nthreo.plot(B, color=\"blue\")",
    ],
    "nn.fit": [
        "A = threo.pointarray([(0, 0), (0.6, 0.3), (-0.4, 0.5), (0.1, -0.6)])\n"
        "B = threo.pointarray([(2, 0.5), (-1.8, 1.2), (0.3, 2), (-0.5, -2), (1.6, -1.4)])\n"
        "X, y = threo.nn.labeled(A, B)",
        "net = threo.nn.MLP([2, 8, 8, 1])  # its own cell: new data re-runs only the fit",
        "training = threo.nn.fit(net, X, y, lr=0.05)",
        "threo.plot(net, color=\"blue\")\nthreo.plot(A, color=\"orange\")\nthreo.plot(B, color=\"blue\")",
        "training.accuracy  # drag a point: it keeps learning",
    ],
    "nn.Training": [
        "X = [[1, 1], [2, 1], [-1, -2], [-2, -1]]\ny = [\"cat\", \"cat\", \"dog\", \"dog\"]",
        "net = threo.nn.MLP([2, 8, 2])  # one output per label",
        "training = threo.nn.fit(net, X, y, epochs=100)",
        "training.predict([1.5, 2])",
        "threo.plot(training.curve, connect=True)",
    ],
    "nn.MLP": ["threo.nn.MLP([2, 16, 16, 1])"],
    "nn.Conv2d": ["conv = threo.nn.Conv2d(1, 4, 3, padding=1)  # 4 filters, 3×3\n"
                  "out = conv(threo.unirandom(64).reshape(8, 8))\nout.shape  # 1 image, 4 channels, 8×8"],
    "nn.MaxPool2d": ["threo.nn.MaxPool2d(2)(threo.seq(1, 16).reshape(4, 4))"],
    "nn.Flatten": ["net = threo.nn.Sequential(threo.nn.Conv2d(1, 2, 3), threo.nn.Flatten(), "
                   "threo.nn.Linear(2 * 6 * 6, 10))\nnet(threo.unirandom(64).reshape(8, 8)).shape"],
    "nn.Linear": ["layer = threo.nn.Linear(2, 3)\nlayer([[1.0, 2.0]])"],
    "nn.Sequential": ["threo.nn.Sequential(threo.nn.Linear(1, 8), threo.nn.ReLU(), threo.nn.Linear(8, 1))"],
    "nn.Tanh": ["threo.nn.Tanh()([-2.0, 0.0, 2.0])"],
    "nn.ReLU": ["threo.nn.ReLU()([-2.0, 0.0, 2.0])"],
    "nn.Sigmoid": ["threo.nn.Sigmoid()([-2.0, 0.0, 2.0])"],
    "nn.Module": ["class Wave(threo.nn.Module):\n    def __init__(self):\n"
                  "        self.a = threo.nn.tensor(1.0, requires_grad=True)\n\n"
                  "    def forward(self, x):\n        return self.a * x.sin()\n\nwave = Wave()\nwave.num_params"],
    "nn.Adam": ["net = threo.nn.MLP([1, 16, 1])\nopt = threo.nn.Adam(net, lr=0.02)\nxs = threo.seq(-3, 3, 0.1)\n"
                "for _ in range(300):\n    opt.step(threo.nn.mse(net(xs), threo.sin(xs)))\nthreo.plot(net)"],
    "nn.SGD": ["net = threo.nn.MLP([1, 1])\nopt = threo.nn.SGD(net, lr=0.1)\nfor _ in range(200):\n"
               "    opt.step(threo.nn.mse(net([0, 1, 2]), [1, 3, 5]))\nthreo.plot(net)  # learns y = 2x + 1"],
    "nn.mse": ["threo.nn.mse([1.0, 2.0, 3.0], [1.0, 2.5, 2.0])"],
    "nn.bce": ["threo.nn.bce([2.0, -1.0, 0.5], [1, 0, 0])"],
    "nn.cross_entropy": ["threo.nn.cross_entropy([[2.0, 0.5, -1.0], [0.1, 0.2, 3.0]], [0, 2])"],
    "nn.accuracy": ["net = threo.nn.MLP([2, 4, 1])\nthreo.nn.accuracy(net, [[0, 0], [1, 1]], [0, 1])"],
    "nn.labeled": ["X, y = threo.nn.labeled([(0, 0), (1, 1)], [(5, 5)])\ny"],
    "nn.grad": ["def f(x):\n    return x**3 - 2 * x\n\nthreo.plot(f)\nthreo.plot(threo.nn.grad(f), line=\"dashed\")"],
    "nn.Tensor": ["t = threo.nn.tensor([1.0, 2.0, 3.0], requires_grad=True)\n(t**2).sum().backward()\nt.grad"],
    "nn.tensor": ["threo.nn.tensor([[1, 2], [3, 4]]).T"],
    "nn.no_grad": ["net = threo.nn.MLP([2, 4, 1])\nwith threo.nn.no_grad():\n    out = net([[0.5, -0.5]])\nout"],
    "nn.tanh": ["threo.nn.tanh([-1.0, 0.0, 1.0])"],
    "nn.relu": ["threo.nn.relu([-1.0, 0.0, 1.0])"],
    "nn.sigmoid": ["threo.nn.sigmoid([-1.0, 0.0, 1.0])"],
    "nn.softmax": ["threo.nn.softmax([1.0, 2.0, 3.0])"],
    # Handwriting
    "ink": ["ink = threo.ink()\nthreo.button(\"clear\", ink.clear)", "n = len(ink)  # draw on the graph"],
    "Ink": ["ink = threo.ink([[(0, 0), (0, 2)], [(1, 0), (1, 2)], [(1.5, 0), (2, 2)]])",
            "parts = [len(letter) for letter in ink.letters()]"],
    "model": ["reader = threo.model(\"letters\")", "ink = threo.ink()",
              "word = reader.read(ink)  # write on the graph"],
    "Model": ["reader = threo.model(\"letters\")",
              "ink = threo.ink([[(0, 0), (0, 2)], [(0, 0), (1, 0)]])  # an L",
              "p = reader(ink)\nbest = reader.labels[p.argmax()]"],
}
