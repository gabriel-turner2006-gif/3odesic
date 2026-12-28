# The 3odesic scene protocol (v1)

3odesic separates *what to draw* from *the language that computed it*. A language binding
(today: the `threo` Python package) produces scene objects, and the renderer draws them. A new
language, or an AI agent, only has to emit this protocol.

The TypeScript definitions in [`scene.ts`](scene.ts) are the reference; [`scene.schema.json`](scene.schema.json)
is a JSON Schema for the snapshot form.

## Objects

Every object has the same envelope:

```json
{ "id": "c3:1", "kind": "points", "owner": "c3", "z": 3001,
  "style": { "color": "#2f6fbf", "drag": "xy" },
  "data": { "xs": [0.1, 0.4], "ys": [0.9, 0.2] } }
```

| kind | data | notes |
|---|---|---|
| `points` | `xs`, `ys` | draggable when `style.drag` is set |
| `fn` | `axis`, `xs`, `ys` | samples of y = f(x) (or x = f(y)); NaN breaks the curve; resampled per viewport |
| `polyline` | `xs`, `ys`, `closed?` | parametric and polar curves |
| `ink` | `xs`, `ys` | strokes drawn with the pen, NaN between strokes; a one-point stroke is a dot. A graph with ink turns on the pen |
| `line` | `x1 y1 x2 y2`, `extend` | `none` = segment, `end` = ray, `both` = line |
| `vector` | `x1 y1 x2 y2` | arrow from 1 to 2 |
| `polygon` | `xs`, `ys` | filled with `style.fill` (default 0.35) |
| `circle` | `cx cy r` | |
| `label` | `x y text` | |
| `implicit` | grid field | draws the zero contour (marching squares) |
| `region` | grid field | shades where the value > 0.5 |
| `bars` | `xs`, `heights`, `width` | histograms, discrete distributions |
| `image` | `xmin xmax ymin ymax nx ny`, `rgba`, `smooth?` | a picture: `ny` rows of `nx` pixels, 4 bytes each (RGBA), row 0 at the top, filling the rectangle; sharp pixels unless `smooth` |

A *grid field* is `{xmin, xmax, ymin, ymax, nx, ny, values}` with `values` row-major, `ny` rows of
`nx` samples, row 0 at `ymin`.

Style keys: `color`, `opacity`, `size` (point diameter px), `width` (line px), `line`
(`solid`/`dashed`/`dotted`), `fill`, `label` (`"coords"` shows coordinates), `hidden`, `drag`
(`xy`/`x`/`y`, or `r` to keep the point on its ray from the origin and `theta` on its circle
about the origin).

## Ops (live updates)

A live binding sends batches of ops:

* `{"op": "upsert", "obj": …}` adds or replaces an object by id (the draw position is kept on replace)
* `{"op": "remove", "id": …}`
* `{"op": "clear"}`
* `{"op": "settings", "settings": {"viewport": [xmin, xmax, ymin, ymax], "grid": true, "axes": true, "polar": false}}`
  (`polar` draws circles about the origin and rays every π/12 instead of a square grid)

The renderer reports back viewport changes (so `fn`, `implicit` and `region` can be resampled),
drags (`id`, point `index`, new `x`, `y`), clicks, and strokes drawn with the pen (the `ink`
object's `id` and the stroke's `xs`, `ys`), which the binding adds to that ink.

## Transport

In a snapshot (standalone HTML, JSON), arrays are plain arrays with `null` for NaN. Over the
kernel's live channel, arrays are sent as raw little-endian float64 buffers: the JSON carries
`{"$buf": i, "dtype": "f64"}` placeholders that index a list of transferred buffers. Bytes (an
image's `rgba`) are sent as they are, with `"dtype": "u8"`.
