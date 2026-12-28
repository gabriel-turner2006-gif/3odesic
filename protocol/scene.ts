/**
 * The 3odesic scene protocol, version 1.
 *
 * A language binding (threo for Python today; others later) describes what to draw as a list of
 * scene objects and sends incremental ops. The renderer knows nothing about the language.
 * See PROTOCOL.md for the full description.
 */

export const PROTOCOL_VERSION = 1;

/** Numeric arrays arrive as Float64Array (from the kernel) or plain arrays with null for NaN (JSON). */
export type NumArray = Float64Array | ArrayLike<number | null>;

export type LineDash = 'solid' | 'dashed' | 'dotted';
/** `r` keeps the point on its line through the origin, `theta` on its circle about the origin. */
export type DragMode = 'xy' | 'x' | 'y' | 'r' | 'theta';

export interface Style {
  color: string;
  /** Overall opacity (0–1). */
  opacity?: number;
  /** Point diameter in CSS pixels. */
  size?: number;
  /** Line width in CSS pixels. */
  width?: number;
  line?: LineDash;
  /** Fill opacity for polygons, circles, bars, regions (0–1). */
  fill?: number;
  /** Text label; the special value "coords" shows the point's coordinates. */
  label?: string | null;
  hidden?: boolean;
  /** Points only: whether and how they can be dragged. */
  drag?: DragMode | null;
}

interface Base<K extends string, D> {
  id: string;
  kind: K;
  /** The cell (or other source) that made this object. */
  owner?: string | null;
  /** Draw order: lower first. */
  z?: number;
  style: Style;
  data: D;
}

export interface GridField {
  xmin: number;
  xmax: number;
  ymin: number;
  ymax: number;
  nx: number;
  ny: number;
  /** Row-major ny × nx samples; row 0 is ymin. */
  values: NumArray;
}

export type PointsObj = Base<'points', { xs: NumArray; ys: NumArray }>;
/** Samples of y = f(x) (axis "x") or x = f(y) (axis "y"); the binding resamples when the viewport changes. NaN breaks the line. */
export type FnObj = Base<'fn', { axis: 'x' | 'y'; xs: NumArray; ys: NumArray }>;
export type PolylineObj = Base<'polyline', { xs: NumArray; ys: NumArray; closed?: boolean }>;
/**
 * Strokes drawn with the pen, NaN between strokes (a stroke of one point is a dot). A graph with
 * ink lets the user draw: the renderer reports each finished stroke, and the binding adds it.
 */
export type InkObj = Base<'ink', { xs: NumArray; ys: NumArray }>;
export type LineObj = Base<'line', { x1: number; y1: number; x2: number; y2: number; extend: 'none' | 'end' | 'both' }>;
export type VectorObj = Base<'vector', { x1: number; y1: number; x2: number; y2: number }>;
export type PolygonObj = Base<'polygon', { xs: NumArray; ys: NumArray }>;
export type CircleObj = Base<'circle', { cx: number; cy: number; r: number }>;
export type LabelObj = Base<'label', { x: number; y: number; text: string }>;
/** The zero level set of the sampled field. */
export type ImplicitObj = Base<'implicit', GridField>;
/** Shaded where the sampled field is > 0.5. */
export type RegionObj = Base<'region', GridField>;
export type BarsObj = Base<'bars', { xs: NumArray; heights: NumArray; width: number }>;
/**
 * A picture: `ny` rows of `nx` pixels, four bytes each (red, green, blue, alpha), row 0 at the
 * top, filling the rectangle xmin…xmax × ymin…ymax. Pixels stay sharp squares when drawn large,
 * unless `smooth` blends them. `rgba` is a Uint8Array from the kernel, or plain numbers in JSON.
 */
export type ImageObj = Base<
  'image',
  { xmin: number; xmax: number; ymin: number; ymax: number; nx: number; ny: number; rgba: Uint8Array | ArrayLike<number>; smooth?: boolean }
>;

export type SceneObject =
  | PointsObj
  | FnObj
  | PolylineObj
  | InkObj
  | LineObj
  | VectorObj
  | PolygonObj
  | CircleObj
  | LabelObj
  | ImplicitObj
  | RegionObj
  | BarsObj
  | ImageObj;

export type SceneKind = SceneObject['kind'];

export interface Settings {
  viewport?: [number, number, number, number];
  grid?: boolean;
  axes?: boolean;
  /** A polar grid (circles about the origin and rays every π/12) instead of a square one. */
  polar?: boolean;
}

export type SceneOp =
  | { op: 'upsert'; obj: SceneObject }
  | { op: 'remove'; id: string }
  | { op: 'clear' }
  | { op: 'settings'; settings: Settings };

export interface SceneSnapshot {
  version: number;
  objects: SceneObject[];
  settings: Settings;
}
