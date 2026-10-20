import "./style.css";
import { OilCanvas } from "./canvas";
import { materialStudy } from "./recipes";
import {
  defaultOil,
  impastoOil,
  methodNames,
  methodOrder,
  features,
  withFeature,
  checkedOil,
  type Recipe,
  type OilSettings,
  type Method,
} from "./types";
import { yieldTask } from "../tasks";
const $ = <E extends HTMLElement>(s: string) => document.querySelector<E>(s)!;
$("#app").innerHTML =
  `<header><h1>Custom Paint · Oil Research</h1><small>BEYOND S013</small><span>Shared pigment · brush pickup · paint volume</span><a class="head-link" href="/">S013 paint studio ↗</a></header><main class="shell"><section class="work"><div class="tools"><select id="method" aria-label="Paint method">${methodNames.map((s, i) => `<option value="${i}" ${i === 3 ? "selected" : ""}>${s}</option>`).join("")}</select><select id="recipe" aria-label="Study"><option value="wet">Wet crossing strokes</option><option value="dry">Dry underpainting</option><option value="portrait">Red portrait · real S013 paths</option></select><button id="replay" disabled>Replay study</button><input id="color" class="paint-color" type="color" value="#e5bf35" aria-label="Brush color"><button id="dry" disabled>Dry current paint</button></div><div class="viewport"><canvas id="canvas" aria-label="Interactive oil paint canvas"></canvas></div><div class="status" id="status" role="status">Loading original oil atlas and spectral surface…</div><p class="hint">Draw on the canvas to test the brush. Yellow crossing wet blue should pick up pigment and carry it onward. Dry underpainting stays fixed.</p><div class="actions"><button id="still" disabled>Export native PNG</button><a id="download" hidden>Download PNG</a><button id="compare" disabled>Render all methods</button><button id="proof" disabled>Export research set</button><button id="movie" disabled>Export interaction video</button></div><div class="metrics" id="metrics"></div><div id="gallery" class="gallery"></div><details id="baseline"><summary>Original S013 portrait reference</summary><p class="hint">The accepted Blender-match baseline, shown only for comparison.</p><img class="reference" src="/oil-research/s013-portrait-reference.png" alt="Original accepted S013 reference crop"></details></section><aside class="sidebar"><h2>Paint behavior · next stroke</h2><p class="hint">These change the next stroke. Replay the study to compare the same strokes.</p><div id="behavior"></div><h2>Surface lighting · live</h2><div id="appearance"></div><h2>What is being tested</h2><p class="hint" id="explanation"></p><p class="warning">Research prototypes. Twelve reconstructed spectral bands, an effective wet surface and a height field. These are approximations, not measured tube-paint formulas or a full 3D bristle-fluid solver. S013 stays unchanged.</p><a href="/oil-research/research.html" target="_blank">Research notes and evidence ↗</a></aside></main>`;
// Keep the cumulative S018 review and captures intact; these exports use schema 2.
const selector = $<HTMLSelectElement>("#method");
selector.innerHTML = methodOrder
  .map(
    (m) =>
      `<option value="${m}" ${m === 7 ? "selected" : ""}>${methodNames[m]}</option>`,
  )
  .join("");
const impastoOption = document.createElement("option");
impastoOption.value = "impasto";
impastoOption.textContent = "Thick tactile impasto · preset";
$("#recipe").append(impastoOption);
const switches = document.createElement("fieldset");
switches.className = "feature-switches";
switches.innerHTML =
  "<legend>Independent mechanisms</legend>" +
  (
    [
      [1, "A · Interface mixing"],
      [2, "B · Brush pickup"],
      [4, "C · Paint movement"],
    ] as const
  )
    .map(
      ([bit, label]) =>
        `<label><input type="checkbox" data-feature="${bit}" checked> ${label}</label>`,
    )
    .join("") +
  '<p class="hint">Every combination shares spectral optics, brush shape, paint load and lighting. A controls mixing at the surface; B can still mix colors inside the brush, and C transports existing pigment.</p>';
$(".tools").after(switches);
const oldReview = document.createElement("a");
oldReview.href = "/oil-research/combinations.html";
oldReview.textContent = "Eight-combination comparison ↗";
$(".sidebar").append(oldReview);
const checkButton = document.createElement("button");
checkButton.id = "checks";
checkButton.textContent = "Run material checks";
$(".actions").append(checkButton);
const engine = new OilCanvas($<HTMLCanvasElement>("#canvas"));
function description(method: Method) {
  const f = features(method);
  return `${f.mixing ? "A on: exchanges pigment at the brush/canvas interface." : "A off: no fresh-paint/interface stirring."} ${f.pickup ? "B on: the brush picks up wet pigment and carries it forward." : "B off: the brush retains its selected color."} ${f.flow ? "C on: pressure moves existing paint volume and pigment." : "C off: existing paint is not advected."} All variants have the same optical coat, deposited volume, original brush and height lighting.`;
}
const settings: {
  key: keyof OilSettings;
  label: string;
  min: number;
  max: number;
  step: number;
  appearance?: boolean;
}[] = [
  { key: "pressure", label: "Brush pressure", min: 0, max: 1, step: 0.01 },
  { key: "load", label: "Paint load · mm", min: 0.02, max: 1.2, step: 0.01 },
  { key: "pickup", label: "Pigment pickup", min: 0, max: 1, step: 0.01 },
  { key: "mixing", label: "Interface mixing", min: 0, max: 1, step: 0.01 },
  { key: "viscosity", label: "Viscosity / yield", min: 0, max: 1, step: 0.01 },
  { key: "wetness", label: "Fresh paint wetness", min: 0, max: 1, step: 0.01 },
  {
    key: "relief",
    label: "Height relief",
    min: 0,
    max: 3,
    step: 0.01,
    appearance: true,
  },
  {
    key: "roughness",
    label: "Surface roughness",
    min: 0.12,
    max: 0.8,
    step: 0.01,
    appearance: true,
  },
  {
    key: "light",
    label: "Light direction",
    min: 0,
    max: 360,
    step: 1,
    appearance: true,
  },
  {
    key: "grain",
    label: "Canvas tooth",
    min: 0,
    max: 1,
    step: 0.01,
    appearance: true,
  },
];
for (const s of settings) {
  const div = document.createElement("div");
  div.className = "control";
  div.innerHTML = `<label for="${s.key}">${s.label}</label><output id="${s.key}-value">${engine.settings[s.key]}</output><input id="${s.key}" aria-label="${s.label}" type="range" min="${s.min}" max="${s.max}" step="${s.step}" value="${engine.settings[s.key]}">`;
  $(s.appearance ? "#appearance" : "#behavior").append(div);
  div.querySelector("input")!.oninput = (e) => {
    const v = checkedOil(s.key, Number((e.target as HTMLInputElement).value));
    engine.settings[s.key] = v as never;
    $(`#${s.key}-value`).textContent = v.toFixed(s.step < 1 ? 2 : 0);
    if (s.appearance) engine.display();
  };
}
let busy = false,
  portrait: Recipe,
  recipe = materialStudy(),
  lastStats: unknown;
let previewUrl: string | undefined;
const status = (s: string) => ($("#status").textContent = s);
function lock(b: boolean) {
  busy = b;
  for (const id of [
    "#replay",
    "#dry",
    "#still",
    "#compare",
    "#proof",
    "#movie",
    "#checks",
    "#method",
    "#recipe",
  ])
    $(id).toggleAttribute("disabled", b);
  document.querySelectorAll("input").forEach((el) => (el.disabled = b));
}
function metrics(value: unknown) {
  lastStats = value;
  $("#metrics").textContent = Array.isArray(value)
    ? value
        .map(
          (v) =>
            `${v.study} · ${methodNames[v.method]} · ${v.stats.width} × ${v.stats.height} · ${v.stats.wallMs} ms replay`,
        )
        .join("\n")
    : JSON.stringify(value, null, 2);
}
function currentRecipe() {
  const value = $<HTMLSelectElement>("#recipe").value;
  return value === "portrait"
    ? portrait
    : value === "impasto"
      ? { ...materialStudy(), name: "Thick tactile impasto" }
      : materialStudy(value === "dry");
}
function chosen() {
  return Number($<HTMLSelectElement>("#method").value) as Method;
}
async function replay(longEdge = 1200) {
  if (busy) return;
  lock(true);
  try {
    recipe = currentRecipe();
    engine.settings.method = chosen();
    $("#explanation").textContent = description(chosen());
    engine.resize(longEdge, recipe.aspect);
    const started = performance.now();
    const r = await engine.recipe(recipe, (n, t) =>
      status(`Painting ${recipe.name}: ${n}/${t} strokes…`),
    );
    metrics({
      ...r,
      wallMs: Math.round(performance.now() - started),
      surface: engine.heightStats(),
    });
    status(`${methodNames[chosen()]} · ready · draw to test the surface`);
  } catch (e) {
    status(String(e));
    console.error(e);
  } finally {
    lock(false);
  }
}
async function save(blob: Blob, name: string) {
  const r = await fetch("http://127.0.0.1:5175/png/" + name, {
    method: "POST",
    body: blob,
  });
  if (!r.ok) throw new Error(await r.text());
}
async function saveJSON(data: unknown, name: string) {
  const r = await fetch("http://127.0.0.1:5175/json/" + name, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data, null, 2),
  });
  if (!r.ok) throw new Error(await r.text());
}
function syncSwitches() {
  for (const el of document.querySelectorAll<HTMLInputElement>(
    "[data-feature]",
  ))
    el.checked = !!(chosen() & Number(el.dataset.feature));
}
$("#method").onchange = () => {
  syncSwitches();
  replay();
};
document.querySelectorAll<HTMLInputElement>("[data-feature]").forEach(
  (el) =>
    (el.onchange = () => {
      selector.value = String(
        withFeature(
          chosen(),
          Number(el.dataset.feature) as 1 | 2 | 4,
          el.checked,
        ),
      );
      replay();
    }),
);
$("#recipe").onchange = () => {
  if ($<HTMLSelectElement>("#recipe").value === "impasto") {
    Object.assign(engine.settings, impastoOil);
    for (const s of settings) {
      $<HTMLInputElement>("#" + s.key).value = String(engine.settings[s.key]);
      $("#" + s.key + "-value").textContent = String(engine.settings[s.key]);
    }
  }
  replay();
};
$("#replay").onclick = () => replay();
$("#dry").onclick = () => {
  engine.dry();
  status(
    "Underlying paint is dry. Fresh strokes now interact with a fixed underpainting.",
  );
};
$("#still").onclick = async () => {
  try {
    const blob = await engine.png();
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = URL.createObjectURL(blob);
    const link = $<HTMLAnchorElement>("#download");
    link.href = previewUrl;
    link.download = `oil-${$<HTMLSelectElement>("#recipe").value}-m${chosen()}.png`;
    link.hidden = false;
    link.textContent = "Download PNG";
    status(`Native ${engine.width} × ${engine.height} PNG is ready.`);
  } catch (e) {
    status(String(e));
  }
};
async function compare(all = false) {
  if (busy) return;
  lock(true);
  const gallery = $("#gallery");
  gallery.innerHTML = "";
  const original = { ...engine.settings };
  const data: unknown[] = [];
  try {
    const studies: {
      id: string;
      recipe: Recipe;
      preset?: Partial<OilSettings>;
    }[] = all
      ? [
          { id: "wet", recipe: materialStudy() },
          { id: "dry", recipe: materialStudy(true) },
          { id: "portrait", recipe: portrait },
          {
            id: "impasto",
            recipe: { ...materialStudy(), name: "Thick tactile impasto" },
            preset: impastoOil,
          },
        ]
      : [
          {
            id: $<HTMLSelectElement>("#recipe").value,
            recipe: currentRecipe(),
          },
        ];
    for (const study of studies)
      for (const method of methodOrder) {
        engine.settings = {
          ...original,
          ...study.preset,
          method: method as Method,
        };
        engine.resize(all ? 2000 : 1500, study.recipe.aspect);
        const started = performance.now();
        status(`Research render · ${study.id} · ${methodNames[method]}`);
        const stats = await engine.recipe(study.recipe, (n, t) =>
          status(`${study.id} · ${methodNames[method]} · ${n}/${t} strokes`),
        );
        const replayMs = performance.now() - started;
        const blob = await engine.png(),
          name = `combo-${study.id}-m${method}.png`;
        await save(blob, name);
        const url = URL.createObjectURL(blob);
        const figure = document.createElement("figure");
        figure.innerHTML = `<figcaption>${study.recipe.name} · ${methodNames[method]}</figcaption><a href="${url}" download="${name}"><img src="${url}" alt="${methodNames[method]} ${study.id} paint simulation"></a>`;
        gallery.append(figure);
        data.push({
          study: study.id,
          method,
          features: features(method),
          name,
          settings: { ...engine.settings },
          stats: {
            ...stats,
            wallMs: Math.round(replayMs),
            exportMs: Math.round(performance.now() - started - replayMs),
          },
          height: engine.heightStats(),
        });
        await yieldTask();
      }
    await saveJSON(
      {
        schema: "oil-research-combinations/2",
        order: methodOrder,
        featureDefinitions: {
          A: "local interface pigment exchange",
          B: "traveling brush pickup",
          C: "local pressure-driven surface transport",
        },
        common:
          "Twelve-band spectral storage/optics, deposition volume, brush path/atlas, dry substrate and height lighting are fixed.",
        baseline: "S013",
        notes:
          "Original atlas and S013 source paths. No generated imagery or final Blender paint image used as simulation input.",
        results: data,
      },
      "combinations.json",
    );
    status("Research renders saved. Compare the native PNGs below.");
    metrics(data);
  } catch (e) {
    status(String(e));
    console.error(e);
  } finally {
    engine.settings = original;
    lock(false);
    await replay();
  }
}
$("#compare").onclick = () => compare();
$("#proof").onclick = () => compare(true);
$("#checks").onclick = async () => {
  if (busy) return;
  lock(true);
  try {
    status("Checking pigment transport, drying and lighting on the GPU…");
    const basic = await engine.materialChecks(materialStudy().strokes[0]);
    const independent = await engine.combinationChecks(materialStudy());
    const results = {
      schema: "oil-combination-checks/2",
      passed: basic.passed && independent.passed,
      basic,
      independent,
    };
    await saveJSON(results, "combination-checks.json");
    metrics(results);
    status(
      results.passed
        ? "All GPU material checks passed. Replay to restore the study."
        : "A material check failed; see results below.",
    );
  } catch (e) {
    status(String(e));
    console.error(e);
  } finally {
    lock(false);
  }
};
$("#movie").onclick = async () => {
  if (busy) return;
  lock(true);
  const original = { ...engine.settings },
    count = 72,
    fps = 12;
  try {
    for (const method of methodOrder) {
      engine.settings = { ...original, method: method as Method };
      engine.resize(1280, 1.5);
      const strokes = materialStudy().strokes;
      for (let f = 0; f < count; f++) {
        engine.clear();
        engine.stroke(strokes[0]);
        engine.stroke(strokes[1]);
        const progress = Math.min(1, Math.max(0, (f / fps - 0.4) / 2.5));
        if (progress > 0) engine.stroke(strokes[2], progress);
        if (f / fps > 3.1) {
          engine.stroke(strokes[3]);
          engine.stroke(strokes[4], Math.min(1, (f / fps - 3.1) / 1.1));
          engine.stroke(strokes[5], Math.min(1, (f / fps - 3.1) / 1.1));
        }
        engine.settings.light =
          original.light + (f / fps > 4.3 ? (f / fps - 4.3) * 45 : 0);
        engine.display();
        const blob = await engine.png();
        await save(
          blob,
          `combo-movie-m${method}-${String(f).padStart(4, "0")}.png`,
        );
        status(
          `Interaction video · ${methodNames[method]} · ${f + 1}/${count}`,
        );
        await yieldTask();
      }
    }
    await saveJSON(
      {
        schema: "oil-combinations-video/2",
        frames: count,
        fps,
        methods: methodOrder.map((id) => ({
          id,
          name: methodNames[id],
          features: features(id),
        })),
        settings: original,
        study: $<HTMLSelectElement>("#recipe").value,
        width: engine.width,
        height: engine.height,
      },
      "combinations-movie.json",
    );
    status("All interaction video frames are saved. Ready for encoding.");
  } catch (e) {
    status(String(e));
    console.error(e);
  } finally {
    engine.settings = original;
    lock(false);
  }
};
let painting = false,
  previous: number[] | null = null,
  travel = 0,
  brushId = 30000;
function point(e: PointerEvent) {
  const r = engine.canvas.getBoundingClientRect();
  return [
    ((e.clientX - r.left) / r.width) * engine.aspect,
    1 - (e.clientY - r.top) / r.height,
  ];
}
engine.canvas.onpointerdown = (e) => {
  if (busy) return;
  painting = true;
  engine.canvas.setPointerCapture(e.pointerId);
  previous = point(e);
  travel = 0;
  const c = $<HTMLInputElement>("#color").value;
  engine.begin(
    [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16) / 255),
    brushId++,
  );
  engine.dab(previous[0], previous[1], 1, 0, 0.055, 0.05);
  engine.display();
};
engine.canvas.onpointermove = (e) => {
  if (!painting || !previous || busy) return;
  const p = point(e),
    length = Math.hypot(p[0] - previous[0], p[1] - previous[1]),
    steps = Math.min(60, Math.ceil(length / 0.009));
  for (let j = 1; j <= steps; j++) {
    const f = j / steps;
    engine.dab(
      previous[0] + (p[0] - previous[0]) * f,
      previous[1] + (p[1] - previous[1]) * f,
      p[0] - previous[0],
      p[1] - previous[1],
      0.055,
      Math.min(0.96, 0.05 + travel / 0.5),
    );
  }
  travel += length;
  previous = p;
  engine.display();
};
engine.canvas.onpointerup = () => {
  painting = false;
  previous = null;
  metrics({
    strokes: engine.strokes,
    dabs: engine.dabs,
    height: engine.heightStats(),
  });
};
engine.canvas.onpointercancel = () => (painting = false);
async function start() {
  try {
    portrait = await fetch("/oil-research/portrait.json").then((r) => r.json());
    await engine.load();
    lock(false);
    await replay();
  } catch (e) {
    status(String(e));
    console.error(e);
  }
}
start();
