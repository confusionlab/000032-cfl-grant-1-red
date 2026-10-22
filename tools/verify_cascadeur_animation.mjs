// Compare native Cascadeur animation and per-object timeline semantics after
// a layout-only repair. Requires Node 24 for ZIP Zstandard decompression.
import fs from 'node:fs';
import zlib from 'node:zlib';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { isDeepStrictEqual } from 'node:util';

export function readScene(path) {
  const zip = fs.readFileSync(path);
  const end = zip.lastIndexOf(Buffer.from([0x50, 0x4b, 0x05, 0x06]));
  assert(end >= 0, 'Missing ZIP directory');
  let offset = zip.readUInt32LE(end + 16);
  for (let i = 0; i < zip.readUInt16LE(end + 10); i++) {
    assert.equal(zip.readUInt32LE(offset), 0x02014b50);
    const length = zip.readUInt16LE(offset + 28);
    const name = zip.toString('utf8', offset + 46, offset + 46 + length);
    if (name === 'scene/scene.json') {
      assert.equal(zip.readUInt16LE(offset + 8) & 1, 0, 'Encrypted ZIP unsupported');
      const local = zip.readUInt32LE(offset + 42);
      assert.equal(zip.readUInt32LE(local), 0x04034b50);
      const start = local + 30 + zip.readUInt16LE(local + 26) + zip.readUInt16LE(local + 28);
      const bytes = zip.subarray(start, start + zip.readUInt32LE(offset + 20));
      const method = zip.readUInt16LE(offset + 10);
      const decoded = method === 93 ? zlib.zstdDecompressSync(bytes)
        : method === 8 ? zlib.inflateRawSync(bytes) : method === 0 ? bytes : null;
      assert(decoded, `Unsupported ZIP method ${method}`);
      assert.equal(decoded.length, zip.readUInt32LE(offset + 24));
      assert.equal(zlib.crc32(decoded), zip.readUInt32LE(offset + 16));
      return JSON.parse(decoded);
    }
    offset += 46 + length + zip.readUInt16LE(offset + 30) + zip.readUInt16LE(offset + 32);
  }
  throw new Error('Missing native scene JSON');
}

export function objectSettingIndices(scene) {
  // Cascadeur's animated-setting indices omit the global null object.
  return new Map(scene.objects.filter(object => object.id !== '00000000-0000-0000-0000-000000000000')
    .map((object, i) => [object.id, i]));
}

function objectTimelines(scene) {
  const indices = objectSettingIndices(scene);
  const result = new Map();
  for (const layer of scene.layers) {
    for (const id of layer.object_ids) {
      assert(!result.has(id), 'An object is assigned to multiple tracks');
      const index = indices.get(id);
      result.set(id, layer.sections.map(section => ({
        ...section,
        key: { ...section.key, settingsValues: section.key.settingsValues?.filter(value => value.object === index) ?? [] },
        interval: { ...section.interval, settingsValues: section.interval.settingsValues?.filter(value => value.object === index) ?? [] },
      })));
    }
  }
  return result;
}

export function verifyOrganization(before, after) {
  assert.equal(after.animation_size, before.animation_size, 'Animation buffer size changed');
  assert(isDeepStrictEqual(after.statics, before.statics), 'Static rig data changed');
  const graph = scene => {
    const update = structuredClone(scene.update);
    for (const group of update.groups ?? []) delete group.name;
    return update;
  };
  assert(isDeepStrictEqual(graph(after), graph(before)), 'Rig update graph changed');
  assert.deepEqual(after.objects.map(object => object.id), before.objects.map(object => object.id), 'Objects changed');
  for (let i = 0; i < before.objects.length; i++) {
    const { name: oldName, ...oldObject } = before.objects[i];
    const { name: newName, ...newObject } = after.objects[i];
    assert.deepEqual(newObject, oldObject, `Object data changed: ${oldName}`);
  }
  const oldTimelines = objectTimelines(before);
  const newTimelines = objectTimelines(after);
  assert.equal(newTimelines.size, oldTimelines.size);
  for (const [id, timeline] of oldTimelines) {
    assert(isDeepStrictEqual(newTimelines.get(id), timeline), `Keyframe/interpolation semantics changed: ${id}`);
  }
  return {
    animationBufferBytes: before.animation_size, objects: before.objects.length,
    animationBytes: Buffer.from(before.animation, 'base64').length,
    animationSHA256: createHash('sha256').update(before.animation).digest('hex'),
    animationSamplesIdentical: after.animation === before.animation,
    objectTimelinesUnchanged: true, rigGraphUnchangedExceptNames: true,
  };
}

export function verifyAnimation(before, after) {
  const report = verifyOrganization(before, after);
  assert(report.animationSamplesIdentical, 'Stored animation samples changed');
  return report;
}

if (process.argv[1] && import.meta.url === new URL(process.argv[1], 'file:').href) {
  const args = process.argv.slice(2);
  const layoutOnly = args[0] === '--layout-only';
  if (layoutOnly) args.shift();
  const [before, after] = args;
  assert(before && after, 'Usage: node tools/verify_cascadeur_animation.mjs [--layout-only] before.casc after.casc');
  const verify = layoutOnly ? verifyOrganization : verifyAnimation;
  console.log(JSON.stringify(verify(readScene(before), readScene(after)), null, 2));
}
