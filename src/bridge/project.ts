export interface BridgeShot {
  id: string;
  label: string;
  revision: string;
  scene: string;
  metadata: string;
  fps: number;
  frameRange: [number, number];
  resolution: [number, number];
}
export interface BridgeClip {
  id: string;
  shot: string;
  start: number;
  end: number;
  sourceStart: number;
  channel: number;
  opacity: number;
  blend: string;
}
export interface BridgeAudio {
  id: string;
  asset: string;
  start: number;
  end: number;
  sourceStart: number;
  volume: number;
}
export interface BridgeProject {
  schema: string;
  revision: string;
  label: string;
  shots: BridgeShot[];
  edit: {
    fps: number;
    frameRange: [number, number];
    resolution: [number, number];
    clips: BridgeClip[];
    audio: BridgeAudio[];
  };
}
export interface BridgeCamera {
  matrixWorld: number[];
  projection: number[];
  near: number;
  far: number;
}
export interface BridgeMetadata {
  id: string;
  fps: number;
  frameRange: [number, number];
  resolution: [number, number];
  world: { color: number[]; strength: number };
  tracks: {
    frame: number;
    camera: BridgeCamera;
    lights: {
      node: string;
      type: string;
      color: number[];
      energy: number;
      size: number;
    }[];
    materials: {
      name: string;
      color: number[];
      roughness: number;
      metalness: number;
    }[];
    hidden: string[];
  }[];
  crowds: {
    prefix: string;
    frames: {
      frame: number;
      agents: {
        id: number;
        position: number[];
        rotation: number[];
        scale: number[];
      }[];
    }[];
  }[];
}
const finite = (v: unknown): v is number =>
  typeof v === "number" && Number.isFinite(v);
const integer = (v: unknown): v is number => finite(v) && Number.isInteger(v);
const pair = (v: unknown) =>
  Array.isArray(v) && v.length === 2 && v.every(integer) && v[1] >= v[0];
export function safeAsset(value: unknown): string {
  if (
    typeof value !== "string" ||
    !value ||
    value.startsWith("/") ||
    /[\\:?#\x00-\x1f]/.test(value) ||
    value.split("/").some((p) => !p || p === "." || p === "..")
  )
    throw new Error("Bridge asset path must stay inside the project folder.");
  return value;
}
export function parseProject(value: unknown): BridgeProject {
  const p = value as BridgeProject;
  if (
    !p ||
    p.schema !== "simple-blender-project/1" ||
    typeof p.revision !== "string" ||
    !Array.isArray(p.shots) ||
    !p.shots.length ||
    p.shots.length > 128 ||
    !p.edit ||
    !pair(p.edit.frameRange) ||
    !finite(p.edit.fps) ||
    p.edit.fps <= 0 ||
    p.edit.fps > 240 ||
    !Array.isArray(p.edit.clips) ||
    !Array.isArray(p.edit.audio)
  )
    throw new Error("Invalid Simple Blender project.");
  const ids = new Set<string>();
  for (const s of p.shots) {
    if (
      !s ||
      typeof s.id !== "string" ||
      !/^[A-Za-z0-9_]{1,64}$/.test(s.id) ||
      ids.has(s.id) ||
      !pair(s.frameRange) ||
      !Array.isArray(s.resolution) ||
      s.resolution.length !== 2 ||
      !finite(s.fps) ||
      s.fps <= 0 ||
      s.fps > 240 ||
      s.resolution.some((n) => !integer(n) || n < 1 || n > 16384) ||
      typeof s.revision !== "string"
    )
      throw new Error("Invalid bridge shot.");
    ids.add(s.id);
    safeAsset(s.scene);
    safeAsset(s.metadata);
  }
  for (const c of p.edit.clips) {
    const s = p.shots.find((s) => s.id === c.shot);
    if (
      !s ||
      ![c.start, c.end, c.sourceStart, c.channel].every(integer) ||
      c.end <= c.start ||
      c.sourceStart < s.frameRange[0] ||
      c.sourceStart + c.end - c.start - 1 > s.frameRange[1] ||
      !finite(c.opacity) ||
      c.opacity !== 1 ||
      Math.abs(s.fps - p.edit.fps) > 1e-6
    )
      throw new Error(
        "Unsupported edit timing or opacity. Push matching frame rates and full-opacity Scene Strips.",
      );
  }
  for (const a of p.edit.audio) {
    safeAsset(a.asset);
    if (
      ![a.start, a.end].every(integer) ||
      a.end <= a.start ||
      !finite(a.sourceStart) ||
      a.sourceStart < 0 ||
      !finite(a.volume) ||
      a.volume < 0 ||
      a.volume > 10
    )
      throw new Error("Invalid soundtrack timing.");
  }
  return p;
}
export function parseMetadata(
  value: unknown,
  shot: BridgeShot,
): BridgeMetadata {
  const m = value as BridgeMetadata;
  if (
    !m ||
    m.id !== shot.id ||
    m.fps !== shot.fps ||
    !Array.isArray(m.tracks) ||
    m.tracks.length !== shot.frameRange[1] - shot.frameRange[0] + 1 ||
    !Array.isArray(m.crowds) ||
    !m.world ||
    !Array.isArray(m.world.color) ||
    m.world.color.length !== 3 ||
    !m.world.color.every(finite) ||
    !finite(m.world.strength)
  )
    throw new Error("Invalid shot tracks.");
  for (let i = 0; i < m.tracks.length; i++) {
    const t = m.tracks[i];
    if (
      t.frame !== shot.frameRange[0] + i ||
      !t.camera ||
      [t.camera.matrixWorld, t.camera.projection].some(
        (a) => !Array.isArray(a) || a.length !== 16 || !a.every(finite),
      ) ||
      !finite(t.camera.near) ||
      !finite(t.camera.far) ||
      t.camera.near <= 0 ||
      t.camera.far <= t.camera.near ||
      !Array.isArray(t.lights) ||
      !Array.isArray(t.materials) ||
      !Array.isArray(t.hidden)
    )
      throw new Error("Invalid camera or appearance track.");
  }
  for (const crowd of m.crowds) {
    if (
      typeof crowd.prefix !== "string" ||
      !Array.isArray(crowd.frames) ||
      crowd.frames.length !== m.tracks.length
    )
      throw new Error("Invalid crowd tracks.");
    for (const f of crowd.frames)
      for (const a of f.agents)
        if (
          !integer(a.id) ||
          a.id < 0 ||
          a.id > 1024 ||
          [a.position, a.scale].some(
            (v) => !Array.isArray(v) || v.length !== 3 || !v.every(finite),
          ) ||
          !Array.isArray(a.rotation) ||
          a.rotation.length !== 4 ||
          !a.rotation.every(finite)
        )
          throw new Error("Invalid crowd transform.");
  }
  return m;
}
export function frameAt(
  project: BridgeProject,
  frame: number,
  shotId: string | null,
): { shot: BridgeShot; frame: number } | null {
  if (shotId) {
    const shot = project.shots.find((s) => s.id === shotId);
    if (!shot) return null;
    return {
      shot,
      frame: Math.max(
        shot.frameRange[0],
        Math.min(shot.frameRange[1], Math.round(frame)),
      ),
    };
  }
  const clip = project.edit.clips
    .filter((c) => frame >= c.start && frame < c.end)
    .sort((a, b) => b.channel - a.channel)[0];
  if (!clip) return null;
  return {
    shot: project.shots.find((s) => s.id === clip.shot)!,
    frame: clip.sourceStart + Math.floor(frame) - clip.start,
  };
}
