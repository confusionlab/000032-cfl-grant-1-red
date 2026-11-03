import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  validateSetting,
  resolveSettings,
  parsePreset,
  groups,
  studioControls,
} from "../src/model.ts";
const controls = JSON.parse(
  readFileSync(new URL("../public/shot/controls.json", import.meta.url)),
);
const shot = JSON.parse(
  readFileSync(new URL("../public/shot/shot.json", import.meta.url)),
);
const find = (name) => controls.find((c) => c.label === name);
test("expensive density cannot exceed Blender limits or accept wrong types", () => {
  const c = find("Viewport Density");
  assert.equal(validateSetting(16, c), 16);
  for (const bad of [300, 17, NaN, Infinity, "16", true, 1.5])
    assert.throws(() => validateSetting(bad, c));
});
test("project/profile/scene/layer precedence and return to inheritance", () => {
  const global = { width: 1, length: 2 },
    profile = { width: 2 },
    scene = { length: 3 },
    layer = { width: 4 };
  assert.deepEqual(resolveSettings(global, profile, scene, layer), {
    'Distance Stroke Scale': 0,
    width: 4,
    length: 3,
  });
  delete layer.width;
  assert.equal(resolveSettings(global, profile, scene, layer).width, 2);
  global.length = 6;
  delete scene.length;
  assert.equal(resolveSettings(global, profile, scene, layer).length, 6);
});
test("all exported layer settings survive real inheritance without flattening", () => {
  for (const l of shot.layers)
    assert.deepEqual(
      resolveSettings(
        shot.global,
        shot.profiles[l.profile],
        shot.sceneOverrides,
        l.overrides,
      ),
      {'Distance Stroke Scale':0,...l.settings},
    );
});
test("every visible paint slider has Blender or Studio metadata", () => {
  for (const names of Object.values(groups))
    for (const name of names) assert.ok(find(name) ?? studioControls.find(c=>c.label===name), name);
});
test("preset validation is atomic, bounded and copies the input", () => {
  const p = {
    schema: "custom-paint-preset/1",
    global: {},
    scene: {},
    layers: { Red: { "Viewport Density": 16 } },
    post: shot.post,
  };
  const accepted = parsePreset(
    p,
    controls,
    shot.layers.map((l) => l.name),
  );
  accepted.layers.Red["Viewport Density"] = 4;
  assert.equal(p.layers.Red["Viewport Density"], 16);
  p.layers.Red["Viewport Density"] = 300;
  assert.throws(() => parsePreset(p, controls, ["Red"]));
  p.layers.Red["Viewport Density"] = 16;
  p.post = { ...shot.post, embossDirection: 361 };
  assert.throws(() => parsePreset(p, controls, ["Red"]));
});
