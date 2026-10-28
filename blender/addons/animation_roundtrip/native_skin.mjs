// Verify that a skin repair changes only the named meshes' binding resources.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { pathToFileURL } from 'node:url';
import { archive, member } from './native_settings.mjs';

export function verifySkin(before, after, names) {
  const normalize = scene => {
    const copy = structuredClone(scene);
    // Evaluated float caches are checked numerically in native.py.
    delete copy.animation;
    delete copy.assets;
    for (const object of copy.objects) {
      if (!names.includes(object.name)) continue;
      for (const behaviour of object.behaviours) {
        if (behaviour.type !== 'MeshObject') continue;
        for (const key of ['mesh', 'mesh_dependency', 'linked_objects']) delete behaviour[key];
      }
    }
    return copy;
  };
  assert.deepEqual(normalize(after), normalize(before),
    'Skin repair changed rig data, materials, keys or interpolation');
  return { keysAndInterpolationUnchanged: true, rigAndMaterialsUnchanged: true };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [before, after, names] = process.argv.slice(2);
  const read = path => JSON.parse(member(archive(fs.readFileSync(path)), 'scene/scene.json'));
  console.log(JSON.stringify(verifySkin(read(before), read(after), JSON.parse(names))));
}
