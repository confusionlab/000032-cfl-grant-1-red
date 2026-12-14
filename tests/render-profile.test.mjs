import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  defaultRenderLook,
  originalProfile,
  isRenderLook,
} from "../src/renderProfile.ts";
const layers = ["Background", "Red", "Black", "Shadow"].map((name, i) => ({
  name,
  id: i + 1,
}));
test("original demo defaults preserve authored Dance and Kiss settings independently", () => {
  const native = JSON.parse(
    readFileSync("tests/fixtures/original-demo-settings.json", "utf8"),
  );
  assert.equal(defaultRenderLook, "original-dance");
  for (const [look, id] of [
    ["original-dance", "dance"],
    ["original-kiss", "hug"],
  ]) {
    const profile = originalProfile(layers, look);
    for (const [name, settings] of Object.entries(profile.layers)) {
      const reference =
        native[id][
          (name === "Red"
            ? "Main_PAINTFILTER_LAYER"
            : "Layer_PAINTFILTER_LAYER") + (id === "hug" ? ".003" : "")
        ];
      for (const key of [
        "Render Density",
        "Min Stroke Length",
        "Max Stroke Length",
        "Min Stroke Width",
        "Max Stroke Width",
        "Bump Strength",
        "Random Seed Per Frame",
        "Hue Vairation",
        "Canvas Scale",
      ])
        assert.deepEqual(settings[key], reference[key], `${id}/${name}/${key}`);
      assert.equal(settings["Original Demo"], true);
      assert.equal(settings["Fill Coverage"], false);
    }
    assert.equal(profile.post.embossStrength, 0);
  }
  const a = originalProfile(layers, "original-dance");
  a.layers.Red["Bump Strength"] = 99;
  assert.equal(
    originalProfile(layers, "original-dance").layers.Red["Bump Strength"],
    0,
  );
  assert.equal(
    originalProfile(layers, "original-dance").layers.Background[
      "Max Stroke Opacity"
    ],
    0,
  );
  assert.ok(
    originalProfile(layers, "original-kiss").layers.Background[
      "Max Stroke Opacity"
    ] > 0,
  );
  assert.equal(isRenderLook("oil-lab"), false);
  assert.equal(isRenderLook("s013"), true);
});
