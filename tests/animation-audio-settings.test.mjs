import test from "node:test";
import assert from "node:assert/strict";
import zlib from "node:zlib";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import {
  archive,
  member,
  replaceMember,
} from "../blender/addons/animation_roundtrip/native_settings.mjs";

function fixture() {
  const entries = [
    [
      "scene/scene_settings.json",
      '{"Header":{"Type":"SceneSettings"},"Data":{"FPS":30.0,"Gravity":980.0}}',
    ],
    [
      "scene/scene.json",
      {
        animation: [{ frame: 17, pose: [1, 2, 3] }],
        layers: [{ keys: [1, 17] }],
      },
    ],
    ["tool/private.json", { opaque: "keep this payload" }],
  ];
  const locals = [],
    headers = [];
  let offset = 0;
  for (const [name, data] of entries) {
    const filename = Buffer.from(name),
      raw = Buffer.from(typeof data === "string" ? data : JSON.stringify(data)),
      compressed = zlib.zstdCompressSync(raw),
      crc = zlib.crc32(raw);
    const local = Buffer.alloc(30),
      header = Buffer.alloc(46);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt16LE(20, 4);
    local.writeUInt16LE(93, 8);
    local.writeUInt32LE(crc, 14);
    local.writeUInt32LE(compressed.length, 18);
    local.writeUInt32LE(raw.length, 22);
    local.writeUInt16LE(filename.length, 26);
    header.writeUInt32LE(0x02014b50, 0);
    header.writeUInt16LE(20, 4);
    header.writeUInt16LE(20, 6);
    header.writeUInt16LE(93, 10);
    header.writeUInt32LE(crc, 16);
    header.writeUInt32LE(compressed.length, 20);
    header.writeUInt32LE(raw.length, 24);
    header.writeUInt16LE(filename.length, 28);
    header.writeUInt32LE(offset, 42);
    locals.push(local, filename, compressed);
    headers.push(header, filename);
    offset += local.length + filename.length + compressed.length;
  }
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(entries.length, 8);
  end.writeUInt16LE(entries.length, 10);
  end.writeUInt32LE(
    headers.reduce((n, h) => n + h.length, 0),
    12,
  );
  end.writeUInt32LE(offset, 16);
  return Buffer.concat([...locals, ...headers, end]);
}

test("native audio FPS changes preserve animation and opaque ZIP members", () => {
  const bytes = fixture(),
    before = archive(bytes),
    settings = JSON.parse(member(before, "scene/scene_settings.json"));
  settings.Data.FPS = 12;
  const after = archive(
    replaceMember(
      before,
      "scene/scene_settings.json",
      Buffer.from(JSON.stringify(settings)),
    ),
  );
  assert.equal(
    JSON.parse(member(after, "scene/scene_settings.json")).Data.FPS,
    12,
  );
  for (const name of ["scene/scene.json", "tool/private.json"])
    assert.deepEqual(member(after, name), member(before, name));
  assert.deepEqual(
    JSON.parse(member(before, "scene/scene_settings.json")).Data,
    { FPS: 30, Gravity: 980 },
  );
});

test("native ZIP corruption is rejected before reading scene settings", () => {
  const bytes = fixture(),
    zip = archive(bytes),
    entry = zip.entries[0];
  entry.header.writeUInt32LE(123, 16);
  assert.throws(() => member(zip, entry.name));
});

test("FPS command retains Cascadeur floating-point JSON types and source file", () => {
  const folder = fs.mkdtempSync(
    path.join(os.tmpdir(), "cascadeur-audio-types-"),
  );
  try {
    const source = path.join(folder, "source.casc"),
      output = path.join(folder, "result.casc"),
      bytes = fixture();
    fs.writeFileSync(source, bytes);
    const helper = fileURLToPath(
      new URL(
        "../blender/addons/animation_roundtrip/native_settings.mjs",
        import.meta.url,
      ),
    );
    execFileSync(process.execPath, [helper, source, output, "12"]);
    const before = archive(bytes),
      after = archive(fs.readFileSync(output));
    assert.equal(
      member(after, "scene/scene_settings.json").toString(),
      member(before, "scene/scene_settings.json")
        .toString()
        .replace("30.0", "12.0"),
    );
    assert.deepEqual(
      member(after, "scene/scene.json"),
      member(before, "scene/scene.json"),
    );
    assert.deepEqual(fs.readFileSync(source), bytes);
  } finally {
    fs.rmSync(folder, { recursive: true, force: true });
  }
});
