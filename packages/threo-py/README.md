# threo

The standard library of [3odesic](../../README.md): Desmos-style math, data and live plotting for Python.

```python
import threo

X = threo.unirandom(100, 0, 1)
Y = threo.unirandom(100, 0, 1)
P = threo.pointarray(X, Y)
threo.plot(P)
```

Inside 3odesic every cell has `threo` pre-imported and plots draw live as you type.
Run the same code as an ordinary script and, when the script ends, the graph opens in your browser
using the same renderer (bundled in the package, works offline). In Jupyter the graph shows inline.
Set `THREO_AUTOSHOW=0` to turn off opening at exit, and call `threo.show()` yourself.
