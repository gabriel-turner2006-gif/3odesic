import { cell, newSeed, type GraphDoc } from './doc';
import { HELLO } from './hello';
import outliersSource from './outliers.py?raw';

function doc(title: string, viewport: GraphDoc['viewport'], cells: GraphDoc['cells'], settings: Partial<GraphDoc['settings']> = {}, ink?: GraphDoc['ink']): GraphDoc {
  return { format: '3odesic', version: 1, title, seed: newSeed(), viewport, settings: { grid: true, axes: true, polar: false, ...settings }, cells, ...(ink ? { ink } : {}) };
}

/** The first graph a visitor sees: a word written on it, which a network reads, and room to write their own. */
export function starterDoc(): GraphDoc {
  const pen = cell('ink = threo.ink()\nthreo.button("clear", ink.clear)\nthreo.button("undo", ink.undo)');
  return doc('Handwriting', [-1, 11, -3, 5], [
    cell('A small neural network, trained with threo.nn, reads what is written on the graph, right here in your browser. Press clear and write a word of your own with your mouse or a finger, one letter beside the next: it reads each letter as you write. The ✎ button switches between writing and moving the graph.', 'note'),
    pen,
    cell('reader = threo.model("letters")'),
    cell('word = reader.read(ink)'),
    cell('letters = ink.letters()'),
    cell('guesses = reader.guess(letters)'),
    cell('# each guess above its letter\nfor L, (ch, p) in zip(letters, guesses):\n    x0, x1, y0, y1 = L.bounds\n    tag = f"{ch} {p:.0%}"\n    threo.plot(threo.label(tag, (x0, y1)))'),
  ], { axes: false }, { [pen.id]: [HELLO] });
}

function teach(): GraphDoc {
  return doc('Teach it symbols', [-1, 11, -3, 5], [
    cell('Teach a network your own symbols. Draw one on the graph, then press the button that names it. A few of each is enough: it learns as you teach, right here, and guesses what you draw next. Edit the symbols list to teach it others. What you teach is saved with the graph, in symbols.npz.', 'note'),
    cell('ink = threo.ink()\nthreo.button("clear", ink.clear)'),
    cell('symbols = ["✓", "✗", "○"]'),
    cell('# what you have taught it, kept with the graph in symbols.npz\nimport os\nimport numpy as np\n\ndef saved():\n    if not os.path.exists("symbols.npz"):\n        return {"X": [], "y": []}\n    with np.load("symbols.npz") as f:\n        return {"X": list(f["X"]), "y": list(f["y"])}\n\ntaught = threo.state(saved())'),
    cell('def teach(i):\n    if len(ink):\n        d = taught.value\n        d["X"].append(ink.image())\n        d["y"].append(i)\n        np.savez_compressed("symbols.npz", X=np.array(d["X"]), y=np.array(d["y"]))\n        taught.value = d\n        ink.clear()\n\nfor i, s in enumerate(symbols):\n    threo.button(f"that\'s {s}", lambda i=i: teach(i))'),
    cell('counts = {s: taught.value["y"].count(i) for i, s in enumerate(symbols)}'),
    cell('# a small convolutional network: 6 filters, then one score per symbol\nnet = threo.nn.Sequential(\n    threo.nn.Conv2d(1, 6, 5), threo.nn.ReLU(), threo.nn.MaxPool2d(4),\n    threo.nn.Flatten(), threo.nn.Linear(6 * 6 * 6, len(symbols)),\n)'),
    cell('training = threo.nn.fit(net, taught.value["X"], taught.value["y"], epochs=40) if taught.value["y"] else None'),
    cell('p = training.probabilities(ink.image()) if training and len(ink) else None\nguess = symbols[p.argmax()] if p is not None else None'),
    cell('if guess:\n    x0, x1, y0, y1 = ink.bounds\n    threo.plot(threo.label(f"{guess} {p.max():.0%}", (x1 + 0.2, y1)))'),
  ], { axes: false });
}

function randomPoints(): GraphDoc {
  return doc('Random points', [-0.25, 1.25, -0.2, 1.15], [
    cell('Every cell is live Python, and `threo` is pre-imported.\nDrag a point and watch D update. Press the shuffle button to reroll.', 'note'),
    cell('X = threo.unirandom(100, 0, 1)'),
    cell('Y = threo.unirandom(100, 0, 1)'),
    cell('P = threo.pointarray(X, Y)\nthreo.plot(P)'),
    cell('# mean distance from each point to its nearest neighbour\nD = threo.mean([threo.sort(threo.distance(P[i], P))[1] for i in range(len(P))])'),
  ]);
}

function sliders(): GraphDoc {
  return doc('Sliders & functions', [-7, 7, -4, 4], [
    cell('Number cells become sliders. Drag one: everything that uses it re-runs.', 'note'),
    cell('a = 2', 'code', { meta: { slider: { min: -5, max: 5, step: 0.01 } } }),
    cell('b = 1', 'code', { meta: { slider: { min: 0, max: 5, step: 0.01 } } }),
    cell('def f(x):\n    return a * threo.sin(b * x)\n\nthreo.plot(f)'),
    cell('threo.plot(threo.derivative(f), color="red", line="dashed")'),
    cell('area = threo.integral(f, 0, threo.pi)'),
    cell('threo.plot(threo.inequality(lambda x, y: (y < f(x)) & (y > 0) & (x > 0) & (x < threo.pi)), color="blue")'),
  ]);
}

function regression(): GraphDoc {
  return doc('Regression', [-1, 11, -2, 24], [
    cell('Fit any model: the parameter names come from your function.', 'note'),
    cell('X = threo.seq(0, 10, 0.25)\nY = 0.2 * X**2 + X + 1 + threo.normrandom(len(X), 0, 1.2)\nthreo.plot(X, Y)'),
    cell('fit = threo.regress(lambda x, a, b, c: a * x**2 + b * x + c, X, Y)\nthreo.plot(fit, color="purple")'),
    cell('fit.r2'),
    cell('fit.params'),
  ]);
}

function animation(): GraphDoc {
  return doc('Animation without a ticker', [-6, 6, -1, 7], [
    cell('A loop moves the ball, and every cell that reads it follows along. Use the controls under the loop to pause, step one frame, or reset (drop it again).', 'note'),
    cell('ball = threo.point(0, 6)\nthreo.plot(ball, size=18, color="orange")'),
    cell('v = threo.state(0.0)\n\n@threo.loop(fps=60)\ndef fall(dt):\n    v.value -= 9.8 * dt\n    ball.y += v.value * dt\n    if ball.y < 0:\n        ball.y = 0\n        v.value = -v.value * 0.85'),
    cell('height = round(ball.y, 2)'),
  ]);
}

function snake(): GraphDoc {
  return doc('Snake', [-1, 21, -1.5, 16], [
    cell('Snake, played with the keyboard. Click the board, then steer with the arrow keys or W A S D: @threo.on_key calls a function when a key is pressed. Eat the red apples to grow, and don\'t run into the walls or yourself. Space starts a new game. On a phone, steer with the buttons in the last cell. Move the speed slider to change how many squares a second it moves.', 'note'),
    cell('W, H = 20, 14  # the board, in squares\na, b = 0.08, 0.92  # a tile\'s corners\nTILE = threo.polygon((a, a), (b, a),\n                     (b, b), (a, b))\n\nboard = threo.polygon((0, 0), (W, 0),\n                      (W, H), (0, H))\nthreo.plot(board, color="gray", fill=0.08)'),
    cell('snake = threo.pointarray([])  # head first\napple = threo.point(0, 0)\nheading = threo.state(None)  # no key yet\nover = threo.state(False)\n\ndef new_game():\n    snake.set([(6, 7), (5, 7), (4, 7)])\n    apple.set(14, 7)\n    heading.value = None\n    over.value = False\n\nnew_game()'),
    cell('UP, DOWN = (0, 1), (0, -1)\nLEFT, RIGHT = (-1, 0), (1, 0)\nKEYS = {"up": UP, "down": DOWN,\n        "left": LEFT, "right": RIGHT,\n        "w": UP, "s": DOWN, "a": LEFT, "d": RIGHT}\n\ndef turn(d):\n    # never straight back into its own neck\n    if not over.value and snake[0] + d != snake[1]:\n        heading.value = d\n\n@threo.on_key\ndef steer(key):\n    if key in KEYS:\n        turn(KEYS[key])\n    elif key == "space":\n        new_game()'),
    cell('speed = 8', 'code', { meta: { slider: { min: 2, max: 20, step: 1 } } }),
    cell('@threo.loop(fps=speed)\ndef move():\n    if over.value or heading.value is None:\n        return\n    head = snake[0] + heading.value\n    inside = 0 <= head.x < W and 0 <= head.y < H\n    # (the head may follow its tail)\n    if not inside or head in snake[:-1]:\n        over.value = True\n        return\n    snake.insert(0, head)\n    if head == apple:\n        # it grows (the tail stays), and a new\n        # apple appears where the snake isn\'t\n        free = [(x, y) for x in range(W)\n                for y in range(H) if (x, y) not in snake]\n        apple.set(*threo.choice(free))\n    else:\n        snake.pop()'),
    cell('score = len(snake) - 3'),
    cell('if over.value:\n    status = f"Game over, score {score}. Space plays again."\nelif heading.value is None:\n    status = "Click the board, then press an arrow key."\nelse:\n    status = f"score {score}"\nstatus'),
    cell('for i, (x, y) in enumerate(snake):\n    color = "teal" if i == 0 else "green"\n    tile = threo.translate(TILE, x, y)\n    threo.plot(tile, color=color, fill=0.9)\napple_xy = apple + (0.5, 0.5)\nthreo.plot(threo.circle(apple_xy, 0.38), color="red", fill=0.9)\nthreo.plot(threo.label(status, (0, H)))'),
    cell('# on a phone, steer with these\nthreo.button("←", lambda: turn(LEFT))\nthreo.button("↑", lambda: turn(UP))\nthreo.button("↓", lambda: turn(DOWN))\nthreo.button("→", lambda: turn(RIGHT))\nthreo.button("new game", new_game)'),
  ], { grid: false, axes: false });
}

/**
 * A graph from a Python script split into cells at `# %%` lines (as `threo script.py` opens it):
 * the comment it starts with becomes the note, without its imports or how to open it.
 */
export function fromScript(source: string): GraphDoc['cells'] {
  const [head, ...parts] = source.split(/^# %%.*$/m);
  const paragraphs: string[] = [];
  let lines: string[] = [];
  for (const line of head.split('\n')) {
    if (line.startsWith('#') && !line.startsWith('# Open with:')) {
      const text = line.replace(/^#\s?/, '');
      if (text) lines.push(text);
      else if (lines.length) {
        paragraphs.push(lines.join(' '));
        lines = [];
      }
    }
  }
  if (lines.length) paragraphs.push(lines.join(' '));
  const code = parts.map((p) => p.replace(/^\s*\n/, '').replace(/\s+$/, '')).filter(Boolean);
  return [cell(paragraphs.join('\n'), 'note'), ...code.map((c) => cell(c))];
}

function outliers(): GraphDoc {
  return doc('Outliers', [-0.4, 16.4, -1.2, 10.7], fromScript(outliersSource), { grid: false, axes: false });
}

function kmeans(): GraphDoc {
  return doc('k-means', [-0.15, 1.15, -0.15, 1.15], [
    cell('k-means: press play on the kmeans cell to run it. It stops by itself once the centers settle. Step runs one iteration, reset starts over. Drag the gray points or the black centers and run it again.', 'note'),
    cell('Test clusters', 'folder'),
    cell('C = [(0.2, 0.8), (0.8, 0.8), (0.5, 0.5), (0.25, 0.2), (0.8, 0.25)]\nP = threo.pointarray([])\nfor cx, cy in C:\n    P.extend(threo.pointarray(threo.normrandom(80, cx, 0.05), threo.normrandom(80, cy, 0.04)))\nthreo.plot(P, color="gray", size=6)'),
    cell('# k centers, starting on a circle around the data\nk = 5\nangles = 2 * threo.pi * threo.seq(0, k - 1) / k + 0.3\nM = threo.pointarray(0.5 + 0.6 * threo.cos(angles), 0.5 + 0.6 * threo.sin(angles))\nthreo.plot(M, color="black", size=14)'),
    cell('# each point joins its nearest center\nlabels = threo.nearest(P, M)\nfor j in range(k):\n    threo.plot(P[labels == j], color=threo.COLORS[j], size=7, drag=False)'),
    cell('# move every center to the middle of its group, drawing where it went\ntrails = [threo.pointarray([c]) for c in M]\nfor j in range(k):\n    threo.plot(trails[j], connect=True, color=threo.COLORS[j])\n\n@threo.loop(fps=2, autoplay=False)\ndef kmeans():\n    moved = 0\n    for j in range(k):\n        group = P[labels == j]\n        if len(group):\n            center = threo.mean(group)\n            moved += threo.distance(center, M[j])\n            M[j] = center\n            trails[j].append(center)\n    return moved > 1e-9  # False stops the loop: converged'),
    cell('energy = threo.total(threo.distance(P, M[labels]) ** 2)'),
  ].map((c, i, all) => (i === 2 ? { ...c, parent: all[1].id } : c)));
}

function geometry(): GraphDoc {
  return doc('Geometry', [-6, 6, -4, 6], [
    cell('Drag the vertices.', 'note'),
    cell('A = threo.point(-3, -2)\nB = threo.point(4, -1)\nC = threo.point(0, 4)\nthreo.plot([A, B, C], label=True)'),
    cell('tri = threo.polygon(A, B, C)\nthreo.plot(tri, color="blue")'),
    cell('G = threo.mean([A, B, C])\nthreo.plot(G, color="black", drag=False)\nthreo.plot(threo.circle(G, 1), color="purple")'),
    cell('tri.area'),
  ]);
}

function neuralNetwork(): GraphDoc {
  return doc('Neural network', [-3.2, 3.2, -2.4, 2.4], [
    cell('A small neural network learns, live, to tell the orange points from the blue ones. The shaded area is where it says "blue". Drag any point and it keeps learning from where it is. Try a different width or learning rate, or reset it.', 'note'),
    cell('A = threo.pointarray(threo.normrandom(18, 0, 0.5), threo.normrandom(18, 0, 0.5))'),
    cell('t = threo.unirandom(26, 0, 2 * threo.pi)\nr = 1.8 + threo.normrandom(26, 0, 0.15)\nB = threo.pointarray(r * threo.cos(t), r * threo.sin(t))'),
    cell('X, y = threo.nn.labeled(A, B)  # A is class 0, B is class 1'),
    cell('width = 12', 'code', { meta: { slider: { min: 2, max: 32, step: 1 } } }),
    cell('lr = 0.03', 'code', { meta: { slider: { min: 0.001, max: 0.2, step: 0.001 } } }),
    cell('net = threo.nn.MLP([2, width, width, 1])\nthreo.button("reset", net.reset)'),
    cell('opt = threo.nn.Adam(net, lr=lr)'),
    cell('@threo.loop(fps=30)\ndef train():\n    for _ in range(5):\n        opt.step(threo.nn.bce(net(X), y))'),
    cell('loss = threo.nn.bce(net(X), y)'),
    cell('accuracy = threo.nn.accuracy(net, X, y)'),
    cell('threo.plot(net, color="blue")\nthreo.plot(A, color="orange", size=9)\nthreo.plot(B, color="blue", size=9)'),
  ]);
}

function polar(): GraphDoc {
  return doc(
    'Polar',
    [-6, 6, -4.5, 4.5],
    [
      cell('Polar coordinates. A function of `theta` is a polar curve r = f(θ), and a function of `r` and `theta` is an equation or a shaded region. Move k to change the rose, and drag the point around its circle. The ⚙ menu switches back to a square grid.', 'note'),
      cell('k = 3', 'code', { meta: { slider: { min: 1, max: 8, step: 1 } } }),
      cell('threo.plot(lambda theta: 2 * threo.cos(k * theta), color="blue")  # a rose: k petals, or 2k when k is even'),
      cell('threo.plot(lambda r, theta: r < 1 + threo.cos(theta), color="orange")  # inside a cardioid'),
      cell('threo.plot(threo.polar(lambda theta: theta / 4, theta=(0, 6 * threo.pi)), color="purple")  # three turns'),
      cell('P = threo.polarpoint(4, threo.pi / 4)\nthreo.plot(P, drag="theta", color="green", size=11)'),
      cell('angle = P.theta  # follows the point as you drag it'),
    ],
    { polar: true },
  );
}

export const EXAMPLES: { name: string; make: () => GraphDoc }[] = [
  { name: 'Handwriting', make: starterDoc },
  { name: 'Teach it symbols', make: teach },
  { name: 'Random points', make: randomPoints },
  { name: 'Sliders & functions', make: sliders },
  { name: 'Regression', make: regression },
  { name: 'Geometry', make: geometry },
  { name: 'Animation', make: animation },
  { name: 'Snake', make: snake },
  { name: 'Outliers', make: outliers },
  { name: 'k-means', make: kmeans },
  { name: 'Polar', make: polar },
  { name: 'Neural network', make: neuralNetwork },
];
