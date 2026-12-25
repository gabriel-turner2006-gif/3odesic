# 3odesic brand

![The 3odesic mark, logo, wordmark, icons and colours](preview.png)

The files in this folder, and the 3odesic name and logo wherever they appear, are not covered by the MIT licence that applies to the rest of the repository. See [Licence and trademarks](../README.md#licence-and-trademarks).

## The mark

The mark is a sphere with a geodesic triangle cut out of it.

On a sphere, the straightest possible lines (the geodesics) are great circles. Each edge of the triangle is an arc of one. That is why the triangle's corners add up to more than 180°: here they come to 3 × 81.5° = 244.5°. The "3" in the name is the triangle and the "o" is the sphere.

The drawing is exact, not traced:

- Seen straight on (orthographic projection), every great circle becomes an ellipse centred on the disc, as wide as the sphere.
- So each edge is exactly one SVG elliptical arc.
- The whole mark is a single path: the disc, with the triangle cut out by the even-odd fill rule.

The triangle's construction, as set in [mark.py](mark.py):

| | |
|---|---|
| Shape | equilateral, each side 80° of arc |
| Position | its centre sits 0.24 of the radius up and to the left of the sphere's centre |
| Turn | one corner points up, the others down-left and down-right |

## Files

| File | Use |
|---|---|
| `logo.svg` | Mark and word, for light backgrounds. The default. |
| `logo-white.svg` | Mark and word, for dark backgrounds (navy, ink, photos). |
| `wordmark.svg`, `wordmark-white.svg` | "3odesic" with the sphere as its "o". For large sizes such as titles, splash screens and slides. |
| `mark.svg` | The mark alone, red. Also the favicon. |
| `mark-ink.svg`, `mark-white.svg` | One-colour versions, for where red isn't available (embossing, single-colour print). |
| `icon.svg` | App icon: the mark on navy, rounded. |
| `icon-light.svg` | App icon on white. |
| `icon-maskable.svg` | Full-bleed navy square for Android and PWA maskable icons. The mark stays inside the central safe zone. |
| `png/` | Exports: `favicon.ico` (16, 32 and 48 px), `favicon-16/32/48.png`, `apple-touch-icon.png` (180), `icon-192.png`, `icon-512.png`, `icon-maskable-512.png`, `mark-1024.png`, `logo.png` and `logo-white.png` (200 px tall). |

## Using it

- **Keep the hole a hole.** The triangle shows whatever is behind the mark, so don't fill it white.
- **Keep the mark red** on both light and dark backgrounds. Use the one-colour versions only where red is impossible.
- **Clear space:** leave at least a quarter of the mark's width empty on every side.
- **Smallest sizes:** 16 px for the mark, and 20 px tall for the logo.
- **Don't** put the mark on a red background, outline it, shade it, rotate it, or stretch the logo.

## Colour

| Name | Hex | Use |
|---|---|---|
| Geodesic red | `#E5463C` | The mark. Only for accents in the interface, never for body text. |
| Ink | `#1D1D1F` | The word on light backgrounds, and text. |
| Navy | `#1F2A44` | Dark surfaces: the app's top bar, the app icon. |
| White | `#FFFFFF` | The word on dark backgrounds. |

## Type

The word is set in **Outfit SemiBold**, kerned and tracked −10/1000 em.

The letters are stored as outlines in [mark.py](mark.py), so drawing the logo needs no font. Outfit is © 2021 The Outfit Project Authors ([github.com/Outfitio/Outfit-Fonts](https://github.com/Outfitio/Outfit-Fonts)) and released under the [SIL Open Font License 1.1](https://openfontlicense.org), which allows its use in logos.

In the logo, the mark is 1.45 × the height of the capitals and centred on them. The gap between the mark and the word is 0.3 × the mark's width.

## Where it's used

- **Top bar:** the app shows `logo-white.svg` (`mark.svg` on narrow screens), imported straight from this folder.
- **App icons:** `packages/app/public/` holds copies:
  - `favicon.svg` is `mark.svg`;
  - `icon.svg` is the same as here;
  - the PNGs and `favicon.ico` come from `png/`.

  A test (`packages/app/src/brand.test.ts`) fails if those copies drift from this folder.
- **Static graph pages:** pages that `threo` writes locally use the mark as their tab icon (`threo/backends/html.py`).
- **The project README:** the logo is its heading.

## Rebuilding

```sh
python3 brand/mark.py   # rewrites every SVG in brand/ (standard library only)
```

Change `SIDE`, `SHIFT`, `TOWARD`, `TURN` or the colours at the top of `mark.py` to redraw everything consistently.

The PNGs are renders of the SVGs at the sizes listed above, with transparent backgrounds except for the icons. Any SVG renderer will do; these were made with headless Chromium. `favicon.ico` bundles the 16, 32 and 48 px PNGs. After changing the mark, copy the files above into `packages/app/public/` again and update the icon in `threo/backends/html.py`.
