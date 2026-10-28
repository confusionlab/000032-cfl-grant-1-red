import assert from 'node:assert/strict';
import test from 'node:test';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';
import { verifySkin } from '../blender/addons/animation_roundtrip/native_skin.mjs';

const scene = () => ({ animation: 'evaluated cache', assets: ['geometry'],
  layers: [{ key: { frame: 2, value: 3 }, interpolation: 'cubic' }],
  objects: [{ name: 'Red', behaviours: [
    { type: 'MeshObject', mesh: 'old', mesh_dependency: 'old', linked_objects: ['self'], textures: ['paint'] },
    { type: 'Transform', global_position: 'authored channel' },
  ] }, { name: 'Black', behaviours: [{ type: 'MeshObject', mesh: 'keep' }] }] });

test('skin repair allows only named geometry, weights, links and evaluated caches', () => {
  const before = scene(), after = structuredClone(before);
  Object.assign(after.objects[0].behaviours[0], { mesh: 'fixed', mesh_dependency: 'fixed', linked_objects: ['Red joint'] });
  after.animation = 'recomputed cache';
  after.assets.push('fixed');
  assert.equal(verifySkin(before, after, ['Red']).keysAndInterpolationUnchanged, true);
});

test('skin repair rejects changes to keys, interpolation, rig channels, materials and the other mesh', () => {
  for (const change of [
    s => s.layers[0].key.value++,
    s => s.layers[0].interpolation = 'linear',
    s => s.objects[0].behaviours[1].global_position = 'replaced channel',
    s => s.objects[0].behaviours[0].textures = ['lost paint'],
    s => s.objects[1].behaviours[0].mesh = 'wrong character',
  ]) {
    const before = scene(), after = structuredClone(before);
    change(after);
    assert.throws(() => verifySkin(before, after, ['Red']));
  }
});

test('standalone native verifier runs with an absolute Windows-compatible path', () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'native skin test '));
  try {
    const data = Buffer.from(JSON.stringify(scene())), name = Buffer.from('scene/scene.json');
    const local = Buffer.alloc(30), central = Buffer.alloc(46), end = Buffer.alloc(22);
    local.writeUInt32LE(0x04034b50); local.writeUInt16LE(20, 4);
    local.writeUInt32LE(zlib.crc32(data), 14);
    local.writeUInt32LE(data.length, 18); local.writeUInt32LE(data.length, 22);
    local.writeUInt16LE(name.length, 26);
    central.writeUInt32LE(0x02014b50); central.writeUInt16LE(20, 6);
    central.writeUInt32LE(zlib.crc32(data), 16);
    central.writeUInt32LE(data.length, 20); central.writeUInt32LE(data.length, 24);
    central.writeUInt16LE(name.length, 28);
    end.writeUInt32LE(0x06054b50); end.writeUInt16LE(1, 8); end.writeUInt16LE(1, 10);
    end.writeUInt32LE(central.length+name.length, 12);
    end.writeUInt32LE(local.length+name.length+data.length, 16);
    const filename = path.join(directory, 'scene.casc');
    fs.writeFileSync(filename, Buffer.concat([local, name, data, central, name, end]));
    const script = fileURLToPath(new URL('../blender/addons/animation_roundtrip/native_skin.mjs', import.meta.url));
    const result = JSON.parse(execFileSync(process.execPath, [script, filename, filename, '["Red"]'], { encoding: 'utf8' }));
    assert.equal(result.rigAndMaterialsUnchanged, true);
  } finally {
    assert(path.resolve(directory).startsWith(path.resolve(os.tmpdir())+path.sep+'native skin test '));
    fs.rmSync(directory, { recursive: true, force: true });
  }
});
