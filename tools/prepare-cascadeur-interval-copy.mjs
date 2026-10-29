// Prepare a separate saved Dance scene for name-matched native interval copying.
// This changes native controller display names only; it never runs a rig solver.
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { readScene, verifyAnimation } from './verify_cascadeur_animation.mjs';
import { serializeScene } from './organize_cascadeur_saved_scene.mjs';
import { archive, member, replaceMember } from '../blender/addons/animation_roundtrip/native_settings.mjs';

export function prepareIntervalCopy(source, destination, prefix) {
  assert(/^ART_[a-f0-9]{8}__$/.test(prefix), 'Choose one explicit Animation Roundtrip character prefix');
  assert.equal(source.objects.filter(o => o.behaviours?.some(b => b.type === 'RigInfo')).length, 1,
    'The saved Dance source must contain exactly one rig');
  const boxes = source.objects.filter(o => o.type_name === 'Box');
  const targets = destination.objects.filter(o => o.type_name === 'Box' && o.name.startsWith(prefix));
  assert(boxes.length > 0 && boxes.length === targets.length, 'Source and destination box-controller sets differ');
  const names = new Map();
  for (const object of targets) {
    assert(!names.has(object.name), 'Ambiguous destination box name: ' + object.name);
    names.set(object.name, object);
  }
  const scene = structuredClone(source);
  const groups = new Map(scene.update.groups.map(group => [group.id, group]));
  const objectGroups = new Map(scene.update.objects.map(item => [item.object, item.group]));
  const objects = new Map(scene.objects.map(object => [object.id, object]));
  const destinationObjects = new Map(destination.objects.map(object => [object.id, object]));
  const destinationBehaviourOwners = new Map(destination.objects.flatMap(object =>
    (object.behaviours ?? []).map(behaviour => [behaviour.id, object])));
  const mapped = new Set();
  function rename(object, target) {
    assert(target && !mapped.has(target.id), 'Missing or ambiguous destination controller: ' + object.name);
    mapped.add(target.id);
    objects.get(object.id).name = target.name;
    const group = groups.get(objectGroups.get(object.id));
    assert(group, 'Missing source controller update group');
    group.name = target.name;
    return { sourceId: object.id, targetId: target.id, sourceName: object.name, targetName: target.name, type: object.type_name };
  }
  const controllerTypes = new Set(['Box', 'Point', 'Limb Direction', 'Rigid Body']);
  const controllers = source.objects.filter(object => controllerTypes.has(object.type_name));
  const targetControllers = new Map();
  for (const object of destination.objects.filter(object => controllerTypes.has(object.type_name) && object.name.startsWith(prefix))) {
    assert(!targetControllers.has(object.name), 'Ambiguous destination controller: ' + object.name);
    targetControllers.set(object.name, object);
  }
  assert.equal(targetControllers.size, controllers.length, 'Source and destination native-controller sets differ');
  const mapping = controllers.map(object => {
    assert(object.name.startsWith('mixamorig:'), 'Unrecognized source box name: ' + object.name);
    const name = prefix + object.name.replaceAll(':', '_');
    const target = targetControllers.get(name);
    assert(target && target.type_name === object.type_name, 'Missing destination controller: ' + name);
    return rename(object, target);
  });
  const centers = source.objects.filter(o => o.type_name === 'Center of Mass');
  if (centers.length) {
    assert.equal(centers.length, 1, 'Ambiguous source Center of Mass');
    const targetCenters = destination.objects.filter(o => {
      const cm = o.behaviours?.find(b => b.type === 'CenterOfMass');
      return cm?.rigid_bodies?.length && cm.rigid_bodies.every(id =>
        (destinationObjects.get(id) ?? destinationBehaviourOwners.get(id))?.name.startsWith(prefix));
    });
    assert.equal(targetCenters.length, 1, 'Cannot identify the destination character Center of Mass');
    mapping.push(rename(centers[0], targetCenters[0]));
  }
  const report = verifyAnimation(source, scene);
  assert.deepEqual(scene.layers, source.layers, 'Source timeline changed');
  assert.deepEqual(scene.layer_folders, source.layer_folders, 'Source timeline folders changed');
  return { scene, mapping, report: { ...report, renamedBoxControllers: boxes.length,
    mappedControllers: mapping.length, includedCenterOfMass: !!centers.length, targetPrefix: prefix } };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const [sourcePath, destinationPath, prefix, outputDirectory] = process.argv.slice(2);
  assert(sourcePath && destinationPath && prefix && outputDirectory,
    'Usage: node tools/prepare-cascadeur-interval-copy.mjs cleaned.casc main.casc ART_12345678__ NEW_PRIVATE_DIRECTORY');
  const result = prepareIntervalCopy(readScene(sourcePath), readScene(destinationPath), prefix);
  const directory = path.resolve(outputDirectory);
  // An exclusive directory prevents overwriting an artist file or an earlier result.
  fs.mkdirSync(directory);
  const json = path.join(directory, 'scene.json');
  const output = path.join(directory, 'Dance-matched.casc');
  fs.writeFileSync(json, serializeScene(result.scene), { flag: 'wx' });
  const original = archive(fs.readFileSync(sourcePath));
  const sceneEntry = original.entries.find(entry => entry.name === 'scene/scene.json');
  assert([8, 93].includes(sceneEntry.header.readUInt16LE(10)), 'Unsupported source scene compression');
  const patched = replaceMember(original, 'scene/scene.json', Buffer.from(serializeScene(result.scene)));
  const checked = archive(patched);
  for (const entry of original.entries) if (entry.name !== 'scene/scene.json') {
    assert.deepEqual(member(checked, entry.name), member(original, entry.name), 'Opaque native member changed: ' + entry.name);
  }
  fs.writeFileSync(output, patched, { flag: 'wx' });
  verifyAnimation(readScene(sourcePath), readScene(output));
  fs.writeFileSync(path.join(directory, 'mapping.json'), JSON.stringify({
    source: path.resolve(sourcePath), destination: path.resolve(destinationPath),
    output, ...result.report, mapping: result.mapping,
  }, null, 2), { flag: 'wx' });
  console.log(JSON.stringify({ output, readiness: 'Diagnostic copy only; native transfer must be verified separately', ...result.report }, null, 2));
}
