import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, writeFile, readFile, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import {
  importGvhmr,
  sha256,
  validateRecovery,
} from "../tools/import-gvhmr.mjs";
import { mergeLibraryCatalog } from "../tools/mocap-catalog.mjs";

test("GVHMR library imports require measured recovery and FBX verification", () => {
  const recovered = {
    status: "motion-recovered",
    sourceVideo: "dance.mov",
    sourceSha256: "a".repeat(64),
    conversion: {
      frames: 60,
      fps: 30,
      joints: Array(22).fill("joint"),
      maxSourceJointErrorMeters: 0.00001,
    },
  };
  const fbx = {
    frames: 60,
    fps: 30,
    jointsChecked: 22,
    maxFbxRoundtripErrorMeters: 0.00001,
    fbxSha256: "b".repeat(64),
  };
  const completed = { status: "completed" };
  assert.equal(validateRecovery(completed, recovered, fbx).frames, 60);
  for (const changed of [
    { status: "error" },
    { frames: 30 },
    { maxFbxRoundtripErrorMeters: 0.1 },
  ]) {
    const last = { ...fbx, ...changed };
    assert.throws(() =>
      validateRecovery(
        { ...completed, ...("status" in changed ? changed : {}) },
        recovered,
        last,
      ),
    );
  }
  assert.throws(() =>
    validateRecovery(
      completed,
      { ...recovered, sourceVideo: "../artist.blend" },
      fbx,
    ),
  );
  assert.throws(() =>
    validateRecovery(
      completed,
      {
        ...recovered,
        conversion: {
          ...recovered.conversion,
          maxSourceJointErrorMeters: null,
        },
      },
      fbx,
    ),
  );
});

test("GVHMR entries retain separate provenance and cannot masquerade as Mixamo", () => {
  const clip = {
    id: "GVHMR_sample",
    source: "GVHMR",
    credit: "Local recovery",
    files: { bvh: { role: "derived" }, fbx: { role: "derived" } },
  };
  assert.equal(
    mergeLibraryCatalog({ clips: [] }, { data: [] }, undefined, {
      schema: "motion-library-import-1",
      clips: [clip],
    }).clips[0],
    clip,
  );
  assert.throws(
    () =>
      mergeLibraryCatalog(
        { clips: [] },
        { data: [] },
        { schema: "motion-library-import-1", clips: [clip] },
      ),
    /unsafe/,
  );
  assert.throws(
    () =>
      mergeLibraryCatalog({ clips: [] }, { data: [] }, undefined, {
        schema: "motion-library-import-1",
        clips: [clip, clip],
      }),
    /Duplicate/,
  );
});

test("import preserves verified bytes, is idempotent, and rejects altered recovered motion", async () => {
  const directory = await mkdtemp(path.join(os.tmpdir(), "gvhmr-library-"));
  try {
    const run = path.join(directory, "20261028-010000-abcdef12"),
      library = path.join(directory, "library");
    const exports = path.join(run, "recovery/exports"),
      source = path.join(run, "recovery/source");
    const provenance = path.join(library, "imports/gvhmr/provenance");
    for (const folder of [exports, source, provenance])
      await mkdir(folder, { recursive: true });
    const id = "GVHMR_20261028_010000_abcdef12";
    // A license-free BVH chain and independently specified static joint samples.
    const names = Array.from({ length: 22 }, (_, i) =>
      i ? `Joint${i}` : "Hips",
    );
    const hierarchy =
      names
        .map(
          (name, i) =>
            `${i ? "JOINT" : "ROOT"} ${name}\n{\nOFFSET 0 ${i ? 1 : 0} 0\nCHANNELS ${i ? "3" : "6 Xposition Yposition Zposition"} Zrotation Yrotation Xrotation`,
        )
        .join("\n") +
      "\nEnd Site\n{\nOFFSET 0 1 0\n}\n" +
      "}\n".repeat(22);
    const frame = Array(69).fill(0).join(" ");
    await writeFile(
      path.join(exports, "motion.bvh"),
      `HIERARCHY\n${hierarchy}MOTION\nFrames: 2\nFrame Time: 0.0333333333333333\n${frame}\n${frame}\n`,
    );
    await writeFile(
      path.join(exports, "motion-joints.npz"),
      "synthetic test sample marker",
    );
    await writeFile(
      path.join(exports, "motion.fbx"),
      "synthetic FBX preservation fixture",
    );
    await writeFile(
      path.join(source, "test.mov"),
      "synthetic source preservation fixture",
    );
    const record = {
      status: "motion-recovered",
      sourceVideo: "test.mov",
      focalMm35Equivalent: 13,
      sourceSha256: await sha256(path.join(source, "test.mov")),
      conversion: {
        frames: 2,
        fps: 30,
        joints: names,
        maxSourceJointErrorMeters: 0,
      },
    };
    await writeFile(
      path.join(run, "completed.json"),
      JSON.stringify({ status: "completed" }),
    );
    await writeFile(
      path.join(run, "recovery/recovery.json"),
      JSON.stringify(record),
    );
    await writeFile(
      path.join(exports, "fbx-verification.json"),
      JSON.stringify({
        frames: 2,
        fps: 30,
        jointsChecked: 22,
        maxFbxRoundtripErrorMeters: 0,
        fbxSha256: await sha256(path.join(exports, "motion.fbx")),
      }),
    );
    const sample = Object.fromEntries(
      names.map((name, i) => [name, [0, i, 0]]),
    );
    await writeFile(
      path.join(provenance, id + ".samples.json"),
      JSON.stringify({
        sourceJointSha256: await sha256(
          path.join(exports, "motion-joints.npz"),
        ),
        fps: 30,
        samples: [sample, sample],
      }),
    );
    const config = {
      library,
      blender: "not-invoked-for-cached-independent-fixture",
    };
    const first = await importGvhmr(config, run, "Test recovery");
    assert.equal(first.frames, 2);
    assert.deepEqual(await importGvhmr(config, run), first);
    const manifest = JSON.parse(
      await readFile(path.join(library, "imports/gvhmr/catalog.json")),
    );
    assert.equal(manifest.clips.length, 1);
    assert.equal(manifest.clips[0].files.mov.sha256, record.sourceSha256);
    assert.equal(manifest.clips[0].recovery.focalMm35Equivalent, 13);
    assert.equal(manifest.clips[0].title, "Test recovery");
    await writeFile(path.join(exports, "motion.bvh"), "changed motion");
    await assert.rejects(importGvhmr(config, run), /BVH|source|motion/i);
    assert.equal(
      JSON.parse(
        await readFile(path.join(library, "imports/gvhmr/catalog.json")),
      ).clips.length,
      1,
    );
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});
