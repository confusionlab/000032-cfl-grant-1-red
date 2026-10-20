import {
  AnimationAssets,
  LatestFrame,
  parseSequenceManifest,
  type Sequence,
  type SequenceManifest,
  type SequenceFrame,
} from "./sequences";
import type { PaintEngine } from "./engine";

export function installAnimationStudio(
  engine: PaintEngine,
  hooks: {
    profile: (s: Sequence | null) => void;
    message: (s: string) => void;
    layout: () => void;
    invalidate: () => void;
    flush: () => void;
    preset?: () => unknown;
  },
) {
  const $ = <E extends HTMLElement>(s: string) => document.querySelector<E>(s)!;
  $("#input-mode").insertAdjacentHTML(
    "beforeend",
    '<option value="sequence">Blender animation</option>',
  );
  $("#input-mode").insertAdjacentHTML(
    "afterend",
    '<select id="demo-scene" aria-label="Animation scene"><option value="dance">Dance · original</option><option value="hug">Kiss · original</option></select><button id="load-animation">Load animation</button><input type="file" id="animation-folder" webkitdirectory multiple hidden>',
  );
  const initialScene = new URLSearchParams(location.search).get("scene");
  if (initialScene === "hug" || initialScene === "dance")
    $<HTMLSelectElement>("#demo-scene").value = initialScene;
  $("#export").insertAdjacentHTML(
    "beforebegin",
    '<button id="export-clip" class="hidden">Export clip</button><button id="stop-clip" class="hidden">Stop export</button><a id="clip-download" class="primary hidden" download>Download video</a>',
  );
  $("#clock").insertAdjacentHTML(
    "beforebegin",
    '<button id="frame-prev" title="Previous source frame">‹</button><input id="source-frame" type="number" aria-label="Animation frame" style="width:65px" disabled><button id="frame-next" title="Next source frame">›</button>',
  );
  $("#stage-note").insertAdjacentHTML(
    "afterend",
    '<label id="pigment-toggle" class="hidden" style="position:absolute;bottom:38px;left:24px;background:#20252bd9;padding:6px 10px;font-size:12px"><input id="pigment-enabled" type="checkbox" checked> Color-only sphere</label>',
  );
  let manifest: SequenceManifest | null = null,
    assets: AnimationAssets | null = null,
    selected: Sequence | null = null,
    index = 0,
    active = false,
    playing = false,
    timer: number | undefined,
    session = 0,
    loading = false,
    stopClip = false,
    exporting = false,
    seekVersion = 0;
  const status = (s: string) => {
    hooks.message(s);
    $("#stage-note").textContent = s;
  };
  const queue = new LatestFrame<
    {
      sequence: Sequence;
      frame: SequenceFrame;
      assets: AnimationAssets;
      index: number;
      session: number;
    },
    Awaited<ReturnType<AnimationAssets["frame"]>>
  >(
    (t) => t.assets.frame(t.sequence, t.frame),
    (result, t) => {
      if (t.session !== session || !active) {
        result.lighting.dispose();
        result.pigmentLighting?.dispose();
        result.transmissionLighting?.dispose();
        return;
      }
      // The kiss couple is one original Main paint source; the crowd stays separate.
      const original = t.sequence.appearance === "original-demo/1";
      const frame = {
        ...t.frame,
        parts: t.frame.parts.map((p) => ({
          ...p,
          role: original && p.name === "combined" ? 2 : p.role,
        })),
      };
      engine.setSequenceFrame(
        frame,
        result.data,
        result.lighting,
        t.sequence.fps,
        t.sequence.resolution,
        result.occluder,
        result.pigmentLighting,
        result.seedTriangles,
        result.topology,
        result.transmissionLighting,
      );
      if (!exporting) engine.render();
      if (engine.renderer.getContext().isContextLost())
        throw new Error(
          "Chrome lost the graphics context while painting this frame.",
        );
      index = t.index;
      reference();
      $<HTMLInputElement>("#source-frame").value = String(frame.frame);
      $<HTMLInputElement>("#timeline").value = String(index);
      $("#clock").textContent =
        `${(index / t.sequence.fps).toFixed(2)} s / ${((t.sequence.frames.length - 1) / t.sequence.fps).toFixed(2)} s`;
      status(
        `${t.sequence.label} · frame ${frame.frame} · ${t.sequence.fps} fps source · ${original ? "original-demo paint" : "Custom Paint"} · ${engine.canvas.width} × ${engine.canvas.height}`,
      );
      hooks.layout();
    },
    (r) => {
      r.lighting.dispose();
      r.pigmentLighting?.dispose();
      r.transmissionLighting?.dispose();
    },
  );
  function pause() {
    engine.suspendPreview = false;
    playing = false;
    window.clearTimeout(timer);
    $("#play").textContent = "▶";
  }
  async function seek(next: number) {
    if (!selected || !assets || !active) return false;
    const i = Math.max(
      0,
      Math.min(selected.frames.length - 1, Math.round(next)),
    );
    const revision = ++seekVersion;
    let committed = false;
    for (const id of ["#export", "#export-clip"])
      $<HTMLButtonElement>(id).disabled = true;
    status(`Loading ${selected.label}, frame ${selected.frames[i].frame}…`);
    try {
      committed = await queue.request({
        sequence: selected,
        frame: selected.frames[i],
        assets,
        index: i,
        session,
      });
      return committed;
    } catch (e) {
      pause();
      status("Animation error: " + String(e));
      return false;
    } finally {
      if (revision === seekVersion && !exporting)
        for (const id of ["#export", "#export-clip"])
          $<HTMLButtonElement>(id).disabled = !committed;
    }
  }
  function configure() {
    if (!selected) return;
    const frames = selected.frames;
    const input = $<HTMLInputElement>("#source-frame");
    input.disabled = false;
    input.min = String(frames[0].frame);
    input.max = String(frames.at(-1)!.frame);
    input.step = "1";
    const line = $<HTMLInputElement>("#timeline");
    line.min = "0";
    line.max = String(frames.length - 1);
    line.step = "1";
    $("#animation-clip").classList.add("hidden");
    $("#motion-test").classList.add("hidden");
    $("#pigment-toggle").classList.toggle(
      "hidden",
      !selected.colorOccluderMesh &&
        !selected.frames.some((f) => f.pigmentLighting),
    );
    const original = selected.appearance === "original-demo/1";
    if(original&&['dance','hug'].includes(selected.id)){
      const url=new URL(location.href);url.searchParams.set('checkpoint','original-demo');url.searchParams.set('scene',selected.id);history.replaceState(null,'',url);
    }
    $(".crumb").textContent =
      selected.label +
      (original ? " / Original demo checkpoint" : " / Imported animation");
    $("#export-clip").classList.remove("hidden");
    $(".meta").innerHTML = original
      ? "ORIGINAL DEMO / THREE.JS<br>Native camera-relative stroke units.<br>Widths and lengths follow contour distance."
      : "CUSTOM PAINT / THREE.JS<br>Imported source animation.<br>Paint is generated live.";
    reference();
  }
  function reference() {
    if (selected?.appearance !== "original-demo/1") return;
    const frame=selected.frames[index]?.frame;
    const sphere =
      selected.id === "hug" && $<HTMLInputElement>("#pigment-enabled").checked;
    const available=selected.id==='dance'?[1,25,80]:sphere?[67,94,120,137]:[94];
    const canCompare=available.includes(frame);
    $<HTMLButtonElement>('[data-view="compare"]').disabled=!canCompare;
    if(!canCompare){$("#canvas-wrap").classList.remove("compare");return;}
    $<HTMLImageElement>("#reference").src =
      `/animation/original/references/${selected.id}-${String(frame).padStart(4,'0')}${sphere?'-sphere':''}.png`;
  }
  async function choose(id: string) {
    if (!manifest || !assets) return;
    pause();
    queue.invalidate();
    session++;
    selected = manifest.shots.find((s) => s.id === id) ?? manifest.shots[0];
    active = true;
    engine.playing = false;
    engine.setMode(
      new URLSearchParams(location.search).get("view") === "source"
        ? "source"
        : "paint",
    );
    hooks.profile(selected);
    configure();
    document
      .querySelectorAll<HTMLElement>("[data-view]")
      .forEach((b) =>
        b.classList.toggle("active", b.dataset.view === engine.renderMode),
      );
    $("#canvas-wrap").classList.remove("compare");
    $<HTMLSelectElement>("#input-mode").value = "sequence";
    const target =
      selected.id === "dance"
        ? 25
        : selected.id === "hug"
          ? 94
          : selected.frames[0].frame;
    await seek(
      Math.max(
        0,
        selected.frames.findIndex((f) => f.frame === target),
      ),
    );
  }
  async function enter() {
    if (loading) return;
    loading = true;
    try {
      if (!manifest) {
        const r = await fetch("/animation/original.json");
        if (!r.ok)
          throw new Error("Export the original Blender animation cache first.");
        manifest = parseSequenceManifest(await r.json());
        assets = AnimationAssets.fromUrl(
          new URL("/animation/", location.href).href,
        );
      }
      await engine.loadOriginalCanvas();
      await choose($<HTMLSelectElement>("#demo-scene").value);
    } catch (e) {
      status(String(e));
    } finally {
      loading = false;
    }
  }
  function leave() {
    pause();
    queue.invalidate();
    session++;
    if (active) {
      active = false;
      engine.clearSequence();
      hooks.profile(null);
      $("#export-clip").classList.add("hidden");
      $<HTMLButtonElement>('[data-view="compare"]').disabled = false;
      $("#animation-clip").classList.remove("hidden");
      $("#motion-test").classList.remove("hidden");
      $("#pigment-toggle").classList.add("hidden");
      $<HTMLInputElement>("#source-frame").disabled = true;
      hooks.layout();
    }
  }
  async function tick() {
    if (!playing || !selected) return;
    const started = performance.now();
    const ok = await seek((index + 1) % selected.frames.length);
    if (!playing || !ok) return;
    timer = window.setTimeout(
      () => void tick(),
      Math.max(0, 1000 / selected.fps - (performance.now() - started)),
    );
  }
  $("#demo-scene").onchange = () => {
    if (active) void choose($<HTMLSelectElement>("#demo-scene").value);
    else {
      $<HTMLSelectElement>("#input-mode").value = "sequence";
      void enter();
    }
  };
  $("#load-animation").onclick = () =>
    $<HTMLInputElement>("#animation-folder").click();
  $<HTMLInputElement>("#animation-folder").onchange = async (e) => {
    try {
      const files = (e.target as HTMLInputElement).files;
      if (!files?.length) return;
      const library = AnimationAssets.fromFiles(files),
        next = parseSequenceManifest(JSON.parse(await library.manifest.text()));
      leave();
      assets?.clear();
      manifest = next;
      assets = library.assets;
      $<HTMLSelectElement>("#demo-scene").replaceChildren(
        ...manifest.shots.map((s) => {
          const o = document.createElement("option");
          o.value = s.id;
          o.textContent = s.label;
          return o;
        }),
      );
      await choose(manifest.shots[0].id);
    } catch (e) {
      status(String(e));
    }
  };
  $("#frame-prev").onclick = () => {
    pause();
    void seek(index - 1);
  };
  $("#frame-next").onclick = () => {
    pause();
    void seek(index + 1);
  };
  const commitSourceFrame = () => {
    pause();
    if (selected) {
      const value = Number($<HTMLInputElement>("#source-frame").value);
      const nearest = selected.frames.reduce(
        (best, f, i) =>
          Math.abs(f.frame - value) <
          Math.abs(selected!.frames[best].frame - value)
            ? i
            : best,
        0,
      );
      void seek(nearest);
    }
  };
  $<HTMLInputElement>("#source-frame").onchange=commitSourceFrame;
  $<HTMLInputElement>("#source-frame").onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();commitSourceFrame();}};
  $("#pigment-enabled").onchange = () => {
    hooks.invalidate();
    engine.setPigmentOccluders($<HTMLInputElement>("#pigment-enabled").checked);
    reference();
  };
  $("#stop-clip").onclick = () => {
    stopClip = true;
    status("Stopping after this frame is saved…");
  };
  $("#export-clip").onclick = async () => {
    if (!active || !selected || exporting) return;
    const shot = selected,
      initial = index,
      oldWidth = engine.canvas.width,
      oldQuality = engine.renderQuality,
      sink = "http://127.0.0.1:5176";
    hooks.flush();
    hooks.invalidate();
    exporting = true;
    pause();
    engine.suspendPreview = true;
    queue.invalidate();
    session++;
    stopClip = false;
    let finalMessage = "";
    for (const part of [".toolbar", ".footer", ".sidebar", "#pigment-toggle"])
      $(part).setAttribute("inert", "");
    for (const id of ["#import", "#export", "#export-clip"])
      $<HTMLButtonElement>(id).disabled = true;
    $("#stop-clip").classList.remove("hidden");
    $("#clip-download").classList.add("hidden");
    try {
      try {
        const r = await fetch(sink + "/status");
        if (!r.ok) throw new Error();
        const state = await r.json();
        if (state.status === "encoding")
          throw new Error("The previous clip is still encoding.");
      } catch {
        throw new Error(
          "Start the local video exporter with Start-CustomPaint.ps1, then retry.",
        );
      }
      let done = 0;
      const start = performance.now(),
        width = shot.resolution[0],
        name = `CustomPaint_original_${shot.id}_${Date.now()}.mp4`;
      for (let i = 0; i < shot.frames.length; i++) {
        if (!(await seek(i)))
          throw new Error("Animation frame could not be loaded.");
        status(
          `Exporting ${shot.label} · ${i + 1}/${shot.frames.length} · ${width} px · 16 samples`,
        );
        const rgba = await engine.exportRgba(width, 16, false),
          response = await fetch(
            `${sink}/rawframes/${shot.id}/${String(i).padStart(4, "0")}.rgba`,
            { method: "POST", body: rgba },
          );
        if (!response.ok) throw new Error("Could not save rendered frame.");
        done++;
        if (stopClip) break;
      }
      const r = await fetch(sink + "/finish", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          schema: "custom-paint-video/1",
          format: "rgba",
          pigmentEnabled: engine.pigmentField.enabled,
          name,
          width,
          height: engine.canvas.height,
          samples: 16,
          source: manifest?.source,
          appearance: shot.appearance,
          inputs: shot.frames.slice(0,done).map(f=>({frame:f.frame,geometry:f.geometry,topology:f.sourceTopology,lighting:f.transmissionLighting??f.originalLighting??f.lighting,pigmentLighting:f.pigmentLighting})),
          preset: hooks.preset?.(),
          shots: [
            {
              id: shot.id,
              label: shot.label,
              fps: shot.fps,
              frames: done,
              frameRange: [shot.frames[0].frame, shot.frames[done - 1].frame],
            },
          ],
          elapsedSeconds: (performance.now() - start) / 1000,
        }),
      });
      if (!r.ok) throw new Error("Video encoding could not start.");
      status(`Encoding ${done} painted frames…`);
      for (;;) {
        await new Promise((r) => setTimeout(r, 1500));
        const response = await fetch(sink + "/status");
        if (!response.ok) throw new Error("Video exporter disconnected.");
        const result = await response.json();
        if (result.status === "failed") throw new Error(result.error);
        if (result.status === "complete" && result.videos?.includes(name))
          break;
      }
      const link = $<HTMLAnchorElement>("#clip-download");
      link.href = sink + "/videos/" + name;
      link.download = name;
      link.classList.remove("hidden");
      finalMessage = `Video ready · ${done} frames · ${width} px · original ${shot.fps} fps motion`;
    } catch (e) {
      finalMessage = "Export failed: " + String(e);
    } finally {
      engine.renderQuality = oldQuality;
      engine.resize(oldWidth);
      await seek(initial);
      for (const part of [".toolbar", ".footer", ".sidebar", "#pigment-toggle"])
        $(part).removeAttribute("inert");
      for (const id of ["#import", "#export", "#export-clip"])
        $<HTMLButtonElement>(id).disabled = false;
      $("#stop-clip").classList.add("hidden");
      exporting = false;
      engine.suspendPreview = false;
      status(finalMessage);
    }
  };
  return {
    get active() {
      return active;
    },
    get selected() {
      return selected;
    },
    get index() {
      return index;
    },
    enter,
    leave,
    pause,
    play() {
      if (!active) return false;
      playing = !playing;
      engine.suspendPreview = playing;
      $("#play").textContent = playing ? "Ⅱ" : "▶";
      if (playing) void tick();
      else pause();
      return true;
    },
    timeline() {
      if (!active) return false;
      pause();
      void seek(Number($<HTMLInputElement>("#timeline").value));
      return true;
    },
    freeze() {
      pause();
      queue.invalidate();
      session++;
    },
  };
}
