/**
 * Paints the library map's dots on a canvas: flat for Explore, turning in space for Home. WebGL draws them all in one
 * call, which is what makes a map that keeps turning cheap; a browser without it gets a flat, still drawing.
 */
import { type View, fitView } from "./libraryMap";
import { LOOK_WIDTH } from "./mapDots";

export interface Places {
  x: Float32Array;
  y: Float32Array;
  /** Present for the map in space. */
  z?: Float32Array;
}

export interface DotPainter {
  /** Whether `turned` shows the map from the angle asked for. */
  readonly turns: boolean;
  /** What to paint: where the dots are, how they look (`dotLooks`) and in which order (`drawOrder`). */
  load(places: Places, looks: Float32Array, order: Uint32Array): void;
  flat(view: View, width: number, height: number): void;
  /** The map in space seen after `rotation`: a 3 by 3 matrix in column order, z towards the viewer. */
  turned(rotation: readonly number[], width: number, height: number): void;
  dispose(): void;
}

/** Size the canvas's pixel buffer to its CSS size, reallocating it only when that changed; returns the pixel ratio. */
export function fitBuffer(canvas: HTMLCanvasElement, width: number, height: number): number {
  const ratio = window.devicePixelRatio || 1;
  const w = Math.round(width * ratio);
  const h = Math.round(height * ratio);
  if (canvas.width !== w) canvas.width = w;
  if (canvas.height !== h) canvas.height = h;
  return ratio;
}

/** How much of the canvas's height the unit cube spans: the ball of songs, half as wide, then fills it. */
const SPACE_SPAN = 2.1;

// Seen in space, near dots are bigger and more solid than far ones: that is what gives the map its depth.
const VERTEX = `#version 300 es
precision highp float;
in vec3 place; in vec4 colour; in float size;
uniform bool space; uniform mat3 rotation; uniform vec2 centre, span; uniform float ratio;
out vec4 look;
void main() {
  vec3 q = place - vec3(centre, .5);
  float alpha = colour.a, side = size;
  if (space) {
    q = rotation * q;
    float depth = 1.1 / (1.1 - q.z), near = smoothstep(.8, 1.3, depth);
    q *= depth;
    alpha *= mix(.35, 1.35, near);
    side *= mix(.8, 1.6, near);
  }
  gl_Position = vec4(q.x * span.x, -q.y * span.y, 0., 1.);
  gl_PointSize = max(1., side * ratio);
  look = vec4(colour.rgb, min(1., alpha));
}`;
const FRAGMENT = `#version 300 es
precision highp float;
in vec4 look;
out vec4 pixel;
void main() {
  float alpha = look.a * (1. - smoothstep(.55, 1., length(gl_PointCoord - .5) * 2.));
  pixel = vec4(look.rgb * alpha, alpha);
}`;

class GlPainter implements DotPainter {
  readonly turns = true;
  private readonly program: WebGLProgram;
  private readonly places: WebGLBuffer;
  private readonly looks: WebGLBuffer;
  private count = 0;

  constructor(
    private readonly canvas: HTMLCanvasElement,
    private readonly gl: WebGL2RenderingContext,
  ) {
    const program = (this.program = gl.createProgram());
    for (const [type, source] of [
      [gl.VERTEX_SHADER, VERTEX],
      [gl.FRAGMENT_SHADER, FRAGMENT],
    ] as const) {
      const shader = gl.createShader(type)!;
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      gl.attachShader(program, shader);
      gl.deleteShader(shader);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS) && !gl.isContextLost())
      throw new Error(`The map could not be drawn: ${gl.getProgramInfoLog(program)}`);
    gl.useProgram(program);
    this.places = gl.createBuffer();
    this.looks = gl.createBuffer();
    const attribute = (name: string, size: number, stride: number, offset: number) => {
      const at = gl.getAttribLocation(program, name);
      gl.enableVertexAttribArray(at);
      gl.vertexAttribPointer(at, size, gl.FLOAT, false, stride * 4, offset * 4);
    };
    gl.bindBuffer(gl.ARRAY_BUFFER, this.places);
    attribute("place", 3, 3, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.looks);
    attribute("colour", 4, LOOK_WIDTH, 0);
    attribute("size", 1, LOOK_WIDTH, 4);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  }

  load(places: Places, looks: Float32Array, order: Uint32Array): void {
    const { gl } = this;
    const at = new Float32Array(order.length * 3);
    const look = new Float32Array(order.length * LOOK_WIDTH);
    order.forEach((from, to) => {
      at[3 * to] = places.x[from]!;
      at[3 * to + 1] = places.y[from]!;
      at[3 * to + 2] = places.z?.[from] ?? 0.5;
      for (let k = 0; k < LOOK_WIDTH; k++) look[to * LOOK_WIDTH + k] = looks[from * LOOK_WIDTH + k]!;
    });
    gl.bindBuffer(gl.ARRAY_BUFFER, this.places);
    gl.bufferData(gl.ARRAY_BUFFER, at, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.looks);
    gl.bufferData(gl.ARRAY_BUFFER, look, gl.STATIC_DRAW);
    this.count = order.length;
  }

  flat(view: View, width: number, height: number): void {
    this.paint(width, height, null, [view.cx, view.cy], view.scale);
  }

  turned(rotation: readonly number[], width: number, height: number): void {
    this.paint(width, height, rotation, [0.5, 0.5], SPACE_SPAN * height);
  }

  private paint(
    width: number,
    height: number,
    rotation: readonly number[] | null,
    centre: [number, number],
    scale: number,
  ): void {
    const { gl, program, canvas } = this;
    const uniform = (name: string) => gl.getUniformLocation(program, name);
    const ratio = fitBuffer(canvas, width, height);
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform1i(uniform("space"), rotation ? 1 : 0);
    if (rotation) gl.uniformMatrix3fv(uniform("rotation"), false, rotation);
    gl.uniform2fv(uniform("centre"), centre);
    gl.uniform2f(uniform("span"), (2 * scale) / width, (2 * scale) / height);
    gl.uniform1f(uniform("ratio"), ratio);
    gl.drawArrays(gl.POINTS, 0, this.count);
  }

  dispose(): void {
    this.gl.deleteBuffer(this.places);
    this.gl.deleteBuffer(this.looks);
    this.gl.deleteProgram(this.program);
  }
}

class FlatPainter implements DotPainter {
  readonly turns = false;
  private loaded: { places: Places; looks: Float32Array; order: Uint32Array } | null = null;

  constructor(
    private readonly canvas: HTMLCanvasElement,
    private readonly context: CanvasRenderingContext2D,
  ) {}

  load(places: Places, looks: Float32Array, order: Uint32Array): void {
    this.loaded = { places, looks, order };
  }

  flat(view: View, width: number, height: number): void {
    const { context, loaded } = this;
    const ratio = fitBuffer(this.canvas, width, height);
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.clearRect(0, 0, width, height);
    if (!loaded) return;
    const { places, looks, order } = loaded;
    for (const i of order) {
      const x = (places.x[i]! - view.cx) * view.scale + width / 2;
      const y = (places.y[i]! - view.cy) * view.scale + height / 2;
      if (x < -8 || y < -8 || x > width + 8 || y > height + 8) continue;
      const [r, g, b, alpha, size] = looks.subarray(i * LOOK_WIDTH, (i + 1) * LOOK_WIDTH) as unknown as number[];
      context.globalAlpha = alpha!;
      context.fillStyle = `rgb(${r! * 255} ${g! * 255} ${b! * 255})`;
      context.fillRect(x - size! / 2, y - size! / 2, size!, size!);
    }
    context.globalAlpha = 1;
  }

  turned(_rotation: readonly number[], width: number, height: number): void {
    this.flat({ ...fitView(width, height), scale: SPACE_SPAN * height }, width, height);
  }

  dispose(): void {
    this.loaded = null;
  }
}

/** The painter this browser can use for *canvas*, or null when it can draw nothing at all. */
export function createPainter(canvas: HTMLCanvasElement): DotPainter | null {
  const gl = canvas.getContext("webgl2", { antialias: false, premultipliedAlpha: true });
  if (gl) return new GlPainter(canvas, gl);
  const context = canvas.getContext("2d");
  return context && new FlatPainter(canvas, context);
}
