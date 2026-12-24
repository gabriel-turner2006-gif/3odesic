/** World ↔ screen mapping. The scale is the same on both axes (squares look square). */
export interface ViewState {
  xmin: number;
  xmax: number;
  ymin: number;
  ymax: number;
  width: number;
  height: number;
}

export class Viewport {
  cx = 0;
  cy = 0;
  /** CSS pixels per world unit. */
  scale = 40;
  width = 800;
  height = 600;

  sx(x: number): number {
    return this.width / 2 + (x - this.cx) * this.scale;
  }

  sy(y: number): number {
    return this.height / 2 - (y - this.cy) * this.scale;
  }

  wx(sx: number): number {
    return this.cx + (sx - this.width / 2) / this.scale;
  }

  wy(sy: number): number {
    return this.cy - (sy - this.height / 2) / this.scale;
  }

  get xmin(): number {
    return this.wx(0);
  }
  get xmax(): number {
    return this.wx(this.width);
  }
  get ymin(): number {
    return this.wy(this.height);
  }
  get ymax(): number {
    return this.wy(0);
  }

  state(): ViewState {
    return { xmin: this.xmin, xmax: this.xmax, ymin: this.ymin, ymax: this.ymax, width: this.width, height: this.height };
  }

  /** Show at least the given box, centred. */
  fit(xmin: number, xmax: number, ymin: number, ymax: number): void {
    const w = Math.max(xmax - xmin, 1e-12);
    const h = Math.max(ymax - ymin, 1e-12);
    this.scale = clampScale(Math.min(this.width / w, this.height / h));
    this.cx = (xmin + xmax) / 2;
    this.cy = (ymin + ymax) / 2;
  }

  /** Zoom by `factor` keeping the world point under (sx, sy) fixed. */
  zoomAt(sx: number, sy: number, factor: number): void {
    const wx = this.wx(sx);
    const wy = this.wy(sy);
    this.scale = clampScale(this.scale * factor);
    this.cx = wx - (sx - this.width / 2) / this.scale;
    this.cy = wy + (sy - this.height / 2) / this.scale;
  }

  panBy(dxPx: number, dyPx: number): void {
    this.cx -= dxPx / this.scale;
    this.cy += dyPx / this.scale;
  }

  resize(width: number, height: number): void {
    this.width = Math.max(1, width);
    this.height = Math.max(1, height);
  }
}

function clampScale(s: number): number {
  return Math.min(1e12, Math.max(1e-9, s));
}
