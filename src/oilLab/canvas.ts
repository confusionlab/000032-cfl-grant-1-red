import * as T from "three";
import { EXRLoader } from "three/addons/loaders/EXRLoader.js";
import {
  quadVertex,
  copyField,
  carryField,
  moveField,
  depositField,
  dryField,
  displayField,
} from "./shaders";
import { colorKS } from "./spectral";
import {
  defaultOil,
  features,
  methodOrder,
  type OilSettings,
  type PaintStroke,
  type Recipe,
} from "./types";
import { yieldTask } from "../tasks";
type Box = { x: number; y: number; w: number; h: number };
const uniform = (value: unknown) => ({ value });
const target = (w: number, h: number) =>
  new T.WebGLRenderTarget(w, h, {
    type: T.HalfFloatType,
    count: 4,
    depthBuffer: false,
    stencilBuffer: false,
    minFilter: T.LinearFilter,
    magFilter: T.LinearFilter,
  });
export class OilCanvas {
  renderer: T.WebGLRenderer;
  scene = new T.Scene();
  camera = new T.Camera();
  quad: T.Mesh<T.PlaneGeometry, T.RawShaderMaterial>;
  wet: T.WebGLRenderTarget[] = [];
  base: T.WebGLRenderTarget[] = [];
  reservoir = [target(64, 1), target(64, 1)];
  active = 0;
  baseActive = 0;
  carryActive = 0;
  settings: OilSettings = { ...defaultOil };
  aspect = 1.5;
  width = 1;
  height = 1;
  lastBox: Box | null = null;
  passes = 0;
  strokes = 0;
  dabs = 0;
  elapsedMs = 0;
  atlas: T.Texture | null = null;
  uniforms: Record<string, T.IUniform> = {
    uK0: uniform(null),
    uK1: uniform(null),
    uK2: uniform(null),
    uMat: uniform(null),
    uB0: uniform(null),
    uB1: uniform(null),
    uB2: uniform(null),
    uBMat: uniform(null),
    uR0: uniform(null),
    uR1: uniform(null),
    uR2: uniform(null),
    uRMat: uniform(null),
    uAtlas: uniform(null),
    uSize: uniform(new T.Vector2()),
    uAspect: uniform(1.5),
    uCenter: uniform(new T.Vector2()),
    uTangent: uniform(new T.Vector2(1, 0)),
    uWidth: uniform(0.1),
    uAlong: uniform(0),
    uStep: uniform(0.25),
    uTile: uniform(0),
    uEnableA: uniform(1),
    uEnableB: uniform(1),
    uPressure: uniform(0.56),
    uLoad: uniform(0.34),
    uPickup: uniform(0.55),
    uMix: uniform(0.38),
    uViscosity: uniform(0.48),
    uWet: uniform(1),
    uRelief: uniform(1),
    uRough: uniform(0.32),
    uLight: uniform(128),
    uGrain: uniform(0.35),
    uReset: uniform(1),
    uFresh0: uniform(new T.Vector4()),
    uFresh1: uniform(new T.Vector4()),
    uFresh2: uniform(new T.Vector4()),
  };
  materials = [
    copyField,
    carryField,
    moveField,
    depositField,
    dryField,
    displayField,
  ].map(
    (fragmentShader) =>
      new T.RawShaderMaterial({
        glslVersion: T.GLSL3,
        vertexShader: quadVertex,
        fragmentShader,
        uniforms: this.uniforms,
        depthTest: false,
        depthWrite: false,
        blending: T.NoBlending,
      }),
  );
  constructor(public canvas: HTMLCanvasElement) {
    this.renderer = new T.WebGLRenderer({
      canvas,
      alpha: false,
      antialias: false,
      preserveDrawingBuffer: true,
      powerPreference: "high-performance",
    });
    this.renderer.autoClear = false;
    this.renderer.outputColorSpace = T.LinearSRGBColorSpace;
    this.renderer.toneMapping = T.NoToneMapping;
    this.renderer.debug.onShaderError = (gl, p, v, f) => {
      throw new Error(
        "Oil surface shader: " +
          gl.getProgramInfoLog(p) +
          " " +
          gl.getShaderInfoLog(f),
      );
    };
    this.quad = new T.Mesh(new T.PlaneGeometry(2, 2), this.materials[0]);
    this.quad.frustumCulled = false;
    this.scene.add(this.quad);
  }
  async load() {
    this.atlas = await new EXRLoader()
      .setDataType(T.HalfFloatType)
      .loadAsync("/shot/oil-atlas.exr");
    this.atlas.colorSpace = T.NoColorSpace;
    this.atlas.generateMipmaps = true;
    this.atlas.minFilter = T.LinearMipmapLinearFilter;
    this.uniforms.uAtlas.value = this.atlas;
    this.resize(1200, 1.5);
  }
  resize(longEdge: number, aspect: number) {
    if (
      !Number.isInteger(longEdge) ||
      longEdge < 256 ||
      longEdge > 2400 ||
      !Number.isFinite(aspect) ||
      aspect < 0.2 ||
      aspect > 4
    )
      throw new Error("Simulation size outside safe bounds");
    this.aspect = aspect;
    this.width =
      aspect >= 1 ? Math.round(longEdge) : Math.round(longEdge * aspect);
    this.height =
      aspect >= 1 ? Math.round(longEdge / aspect) : Math.round(longEdge);
    this.renderer.setSize(this.width, this.height, false);
    this.wet.forEach((t) => t.dispose());
    this.base.forEach((t) => t.dispose());
    this.wet = [
      target(this.width, this.height),
      target(this.width, this.height),
    ];
    this.base = [
      target(this.width, this.height),
      target(this.width, this.height),
    ];
    this.uniforms.uSize.value.set(this.width, this.height);
    this.uniforms.uAspect.value = aspect;
    this.clear();
  }
  clear() {
    this.renderer.setScissorTest(false);
    this.renderer.setClearColor(0, 0);
    for (const t of [...this.wet, ...this.base, ...this.reservoir]) {
      this.renderer.setRenderTarget(t);
      this.renderer.clear(true, false, false);
    }
    this.active = 0;
    this.baseActive = 0;
    this.carryActive = 0;
    this.lastBox = null;
    this.passes = 0;
    this.strokes = 0;
    this.dabs = 0;
    this.elapsedMs = 0;
    this.display();
  }
  private bind() {
    const a = this.wet[this.active],
      b = this.base[this.baseActive],
      r = this.reservoir[this.carryActive];
    ["uK0", "uK1", "uK2", "uMat"].forEach(
      (k, i) => (this.uniforms[k].value = a.textures[i]),
    );
    ["uB0", "uB1", "uB2", "uBMat"].forEach(
      (k, i) => (this.uniforms[k].value = b.textures[i]),
    );
    ["uR0", "uR1", "uR2", "uRMat"].forEach(
      (k, i) => (this.uniforms[k].value = r.textures[i]),
    );
  }
  private render(
    material: T.RawShaderMaterial,
    target: T.WebGLRenderTarget | null,
    box?: Box,
  ) {
    this.quad.material = material;
    this.renderer.setRenderTarget(target);
    this.renderer.setScissorTest(!!box);
    if (box) this.renderer.setScissor(box.x, box.y, box.w, box.h);
    this.renderer.render(this.scene, this.camera);
    this.passes++;
  }
  private update(material: T.RawShaderMaterial, box: Box) {
    this.bind();
    const other = this.wet[1 - this.active];
    if (this.lastBox) this.render(this.materials[0], other, this.lastBox);
    this.render(material, other, box);
    this.active = 1 - this.active;
    this.lastBox = box;
  }
  private parameters() {
    const u = this.uniforms,
      s = this.settings;
    const flags = features(s.method);
    u.uEnableA.value = Number(flags.mixing);
    u.uEnableB.value = Number(flags.pickup);
    for (const [key, name] of [
      ["pressure", "uPressure"],
      ["load", "uLoad"],
      ["pickup", "uPickup"],
      ["mixing", "uMix"],
      ["viscosity", "uViscosity"],
      ["wetness", "uWet"],
      ["relief", "uRelief"],
      ["roughness", "uRough"],
      ["light", "uLight"],
      ["grain", "uGrain"],
    ] as [keyof OilSettings, string][])
      u[name].value = s[key];
  }
  begin(color: number[], id = 0) {
    this.parameters();
    const coeff = colorKS(color);
    this.uniforms.uFresh0.value.fromArray(coeff, 0);
    this.uniforms.uFresh1.value.fromArray(coeff, 4);
    this.uniforms.uFresh2.value.fromArray(coeff, 8);
    this.uniforms.uTile.value = (Math.abs(id) * 17 + 13) % 36;
    this.uniforms.uReset.value = 1;
    this.strokes++;
  }
  dab(
    x: number,
    y: number,
    dx: number,
    dy: number,
    width: number,
    along: number,
    weight = 0.28,
  ) {
    const t = performance.now();
    this.parameters();
    const u = this.uniforms;
    u.uCenter.value.set(x, y);
    u.uTangent.value.set(dx, dy).normalize();
    u.uWidth.value = Math.max(0.001, width);
    u.uAlong.value = Math.max(0, Math.min(1, along));
    u.uStep.value = weight;
    const margin = Math.ceil(width * this.height * 0.85) + 4,
      cx = Math.round(x * this.height),
      cy = Math.round(y * this.height),
      x0 = Math.max(0, cx - margin),
      y0 = Math.max(0, cy - margin),
      x1 = Math.min(this.width, cx + margin),
      y1 = Math.min(this.height, cy + margin);
    if (x1 <= x0 || y1 <= y0) return;
    const box = { x: x0, y: y0, w: x1 - x0, h: y1 - y0 };
    const flags = features(this.settings.method);
    if (flags.flow)
      for (let i = 0; i < 2; i++) this.update(this.materials[2], box);
    if (flags.pickup) {
      this.bind();
      this.render(this.materials[1], this.reservoir[1 - this.carryActive]);
      this.carryActive = 1 - this.carryActive;
      u.uReset.value = 0;
    }
    this.update(this.materials[3], box);
    this.dabs++;
    this.elapsedMs += performance.now() - t;
  }
  stroke(stroke: PaintStroke, fraction = 1) {
    if (stroke.dryBefore) this.dry();
    const original = this.settings.load;
    this.settings.load = original * (stroke.load ?? 1);
    this.begin(stroke.color, stroke.id);
    const segments = stroke.path
        .slice(1)
        .map((p, i) =>
          Math.hypot(p[0] - stroke.path[i][0], p[1] - stroke.path[i][1]),
        ),
      total = segments.reduce((a, b) => a + b, 0);
    let traveled = 0;
    for (let i = 0; i < segments.length; i++) {
      const len = segments[i],
        a = stroke.path[i],
        b = stroke.path[i + 1],
        dx = (b[0] - a[0]) / Math.max(len, 1e-9),
        dy = (b[1] - a[1]) / Math.max(len, 1e-9),
        steps = Math.max(1, Math.ceil(len / (stroke.width * 0.21)));
      for (let j = 0; j < steps; j++) {
        const f = (j + 0.5) / steps,
          along = (traveled + len * f) / Math.max(total, 1e-9);
        if (along > fraction) break;
        this.dab(
          a[0] + (b[0] - a[0]) * f,
          a[1] + (b[1] - a[1]) * f,
          dx,
          dy,
          stroke.width,
          along,
          Math.min(0.7, (len / steps / stroke.width) * 1.65),
        );
      }
      traveled += len;
    }
    this.settings.load = original;
  }
  dry() {
    this.bind();
    this.render(this.materials[4], this.base[1 - this.baseActive]);
    this.baseActive = 1 - this.baseActive;
    this.renderer.setScissorTest(false);
    for (const t of this.wet) {
      this.renderer.setRenderTarget(t);
      this.renderer.clear(true, false, false);
    }
    this.lastBox = null;
    this.display();
  }
  display() {
    if (!this.wet.length) return;
    this.parameters();
    this.bind();
    this.render(this.materials[5], null);
    this.renderer.setScissorTest(false);
  }
  async recipe(
    recipe: Recipe,
    onProgress?: (done: number, total: number) => void,
  ) {
    this.clear();
    for (let i = 0; i < recipe.strokes.length; i++) {
      this.stroke(recipe.strokes[i]);
      if (i % 12 === 0 || i === recipe.strokes.length - 1) {
        onProgress?.(i + 1, recipe.strokes.length);
        await yieldTask();
      }
    }
    this.display();
    this.renderer.getContext().finish();
    return {
      strokes: this.strokes,
      dabs: this.dabs,
      passes: this.passes,
      submitMs: this.elapsedMs,
      width: this.width,
      height: this.height,
      memoryMiB: (this.width * this.height * 128) / 1024 ** 2,
    };
  }
  async png() {
    this.display();
    return new Promise<Blob>((resolve, reject) =>
      this.canvas.toBlob(
        (b) => (b ? resolve(b) : reject(new Error("Image export failed"))),
        "image/png",
      ),
    );
  }
  heightStats() {
    const raw = new Uint16Array(this.width * this.height * 4);
    this.renderer.readRenderTargetPixels(
      this.wet[this.active],
      0,
      0,
      this.width,
      this.height,
      raw,
      undefined,
      3,
    );
    let mass = 0,
      max = 0,
      bad = 0;
    for (let i = 0; i < raw.length; i += 4) {
      const v = T.DataUtils.fromHalfFloat(raw[i]);
      mass += v;
      max = Math.max(max, v);
      if (!Number.isFinite(v) || v < 0) bad++;
    }
    return { sumThickness: mass, maxThickness: max, invalidPixels: bad };
  }
  private fieldMass() {
    const channels = Array.from(
      { length: 4 },
      () => new Uint16Array(this.width * this.height * 4),
    );
    channels.forEach((v, i) =>
      this.renderer.readRenderTargetPixels(
        this.wet[this.active],
        0,
        0,
        this.width,
        this.height,
        v,
        undefined,
        i,
      ),
    );
    let volume = 0,
      invalid = 0;
    const pigment = Array(12).fill(0) as number[];
    for (let p = 0; p < this.width * this.height; p++) {
      const h = T.DataUtils.fromHalfFloat(channels[3][p * 4]);
      volume += h;
      for (let c = 0; c < 12; c++) {
        const k = T.DataUtils.fromHalfFloat(
          channels[Math.floor(c / 4)][p * 4 + (c % 4)],
        );
        pigment[c] += h * k;
        if (!Number.isFinite(k) || k < 0) invalid++;
      }
    }
    return { volume, pigment, invalid };
  }
  private pixels() {
    this.display();
    const raw = new Uint8Array(this.width * this.height * 4);
    const gl = this.renderer.getContext();
    gl.readPixels(
      0,
      0,
      this.width,
      this.height,
      gl.RGBA,
      gl.UNSIGNED_BYTE,
      raw,
    );
    return raw;
  }
  async combinationChecks(recipe: Recipe) {
    const original = { ...this.settings };
    this.resize(480, recipe.aspect);
    const images = new Map<number, Uint8Array>(),
      surfaces = new Map<number, ReturnType<OilCanvas["heightStats"]>>();
    const rows = [];
    const difference = (a: Uint8Array, b: Uint8Array) => {
      let s = 0;
      for (let i = 0; i < a.length; i++)
        if (i % 4 !== 3) s += Math.abs(a[i] - b[i]);
      return s / ((a.length / 4) * 3);
    };
    try {
      for (const method of methodOrder) {
        this.settings = { ...defaultOil, method };
        await this.recipe(recipe);
        const pixels = this.pixels(),
          surface = this.heightStats();
        images.set(method, pixels);
        surfaces.set(method, surface);
        const hash = Array.from(
          new Uint8Array(await crypto.subtle.digest("SHA-256", pixels)),
        )
          .map((v) => v.toString(16).padStart(2, "0"))
          .join("");
        rows.push({
          method,
          features: features(method),
          hash,
          surface,
          passes: this.passes,
        });
      }
      const renderOff = async (
        method: 7 | 0 | 1 | 2 | 4,
        override: Partial<OilSettings>,
      ) => {
        this.settings = { ...defaultOil, method, ...override };
        await this.recipe(recipe);
        return this.pixels();
      };
      const zeroMix = difference(
        images.get(0)!,
        await renderOff(1, { mixing: 0 }),
      );
      const zeroPickup = difference(
        images.get(0)!,
        await renderOff(2, { pickup: 0 }),
      );
      const pressureOff = await renderOff(0, { pressure: 0 }),
        zeroFlow = difference(pressureOff, await renderOff(4, { pressure: 0 }));
      const sameHeight = (ids: number[]) =>
        ids.every(
          (m) =>
            surfaces.get(m)!.sumThickness ===
            surfaces.get(ids[0])!.sumThickness,
        );
      const checks = [
        {
          name: "All eight GPU outputs are distinct",
          pass: new Set(rows.map((r) => r.hash)).size === 8,
        },
        {
          name: "A/B leave deposited volume unchanged when C is off",
          pass: sameHeight([0, 1, 2, 3]),
        },
        {
          name: "A/B leave volume unchanged when C is on",
          pass: sameHeight([4, 5, 6, 7]),
        },
        {
          name: "Zero interface mixing disables A",
          pass: zeroMix === 0,
          meanByteError: zeroMix,
        },
        {
          name: "Zero pickup disables B within half-float color tolerance",
          pass: zeroPickup < 0.2,
          meanByteError: zeroPickup,
        },
        {
          name: "Zero pressure disables C within half-float tolerance",
          pass: zeroFlow < 0.2,
          meanByteError: zeroFlow,
        },
        {
          name: "Every combination produces finite nonnegative paint",
          pass: rows.every(
            (r) =>
              r.surface.invalidPixels === 0 &&
              Number.isFinite(r.surface.sumThickness),
          ),
        },
      ];
      return {
        schema: "oil-factorial-gpu-checks/2",
        passed: checks.every((c) => c.pass),
        checks,
        rows,
        size: [this.width, this.height],
      };
    } finally {
      this.settings = original;
    }
  }
  async materialChecks(blue: PaintStroke) {
    const original = { ...this.settings };
    this.settings = { ...defaultOil, method: 7 };
    this.resize(320, 1.5);
    this.stroke(blue);
    this.renderer.getContext().finish();
    const before = this.fieldMass();
    const box = { x: 0, y: 0, w: this.width, h: this.height };
    this.uniforms.uCenter.value.set(0.7, 0.4);
    this.uniforms.uWidth.value = 0.3;
    this.uniforms.uTangent.value.set(1, 0);
    this.settings.pressure = 0;
    this.parameters();
    for (let i = 0; i < 16; i++) this.update(this.materials[2], box);
    const still = this.fieldMass();
    this.settings.pressure = 0.95;
    this.settings.viscosity = 0.1;
    this.parameters();
    for (let i = 0; i < 32; i++) this.update(this.materials[2], box);
    const moved = this.fieldMass();
    const relative = (a: number, b: number) =>
      Math.abs(a - b) / Math.max(1e-9, Math.abs(a));
    const volumeError = relative(before.volume, moved.volume),
      pigmentError = Math.max(
        ...before.pigment.map((v, i) => relative(v, moved.pigment[i])),
      );
    const yellow = [0.95, 0.8, 0.16],
      fresh = colorKS(yellow);
    this.begin(yellow, 25);
    this.uniforms.uCenter.value.set(0.7, 0.4);
    this.uniforms.uWidth.value = 0.2;
    const carryDistance = () => {
      this.bind();
      this.render(this.materials[1], this.reservoir[1 - this.carryActive]);
      this.carryActive = 1 - this.carryActive;
      this.uniforms.uReset.value = 0;
      this.bind();
      this.render(this.materials[1], this.reservoir[1 - this.carryActive]);
      this.carryActive = 1 - this.carryActive;
      const raw = new Uint16Array(64 * 4);
      this.renderer.readRenderTargetPixels(
        this.reservoir[this.carryActive],
        0,
        0,
        64,
        1,
        raw,
        undefined,
        0,
      );
      return Math.max(
        ...Array.from({ length: 64 * 4 }, (_, i) =>
          Math.abs(T.DataUtils.fromHalfFloat(raw[i]) - fresh[i % 4]),
        ),
      );
    };
    const wetCarry = carryDistance();
    this.dry();
    this.begin(yellow, 25);
    const dryCarry = carryDistance();
    const h0 = this.heightStats();
    this.settings.light = 275;
    this.display();
    const h1 = this.heightStats();
    const checks = [
      {
        name: "Zero pressure does not move paint",
        pass: relative(before.volume, still.volume) < 1e-6,
        error: relative(before.volume, still.volume),
      },
      {
        name: "Transport conserves wet volume within half-float tolerance",
        pass: volumeError < 0.015,
        error: volumeError,
      },
      {
        name: "Transport conserves spectral pigment mass",
        pass: pigmentError < 0.02,
        error: pigmentError,
      },
      {
        name: "Wet paint enters brush reservoir",
        pass: wetCarry > 0.02,
        distance: wetCarry,
      },
      {
        name: "Dried underpainting does not enter reservoir",
        pass: dryCarry < 0.01,
        distance: dryCarry,
      },
      {
        name: "Relighting does not modify paint volume",
        pass: h0.sumThickness === h1.sumThickness,
      },
      {
        name: "Surface remains finite and nonnegative",
        pass: moved.invalid === 0 && h0.invalidPixels === 0,
      },
    ];
    this.settings = original;
    return {
      schema: "oil-material-checks/1",
      passed: checks.every((c) => c.pass),
      precision: "RGBA16F",
      size: [320, 213],
      checks,
    };
  }
  dispose() {
    this.wet.forEach((t) => t.dispose());
    this.base.forEach((t) => t.dispose());
    this.reservoir.forEach((t) => t.dispose());
    this.materials.forEach((m) => m.dispose());
    this.atlas?.dispose();
    this.quad.geometry.dispose();
    this.renderer.dispose();
  }
}
