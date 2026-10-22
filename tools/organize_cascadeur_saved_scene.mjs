// Apply an audited layout plan to a saved scene without running its rig solver.
import fs from 'node:fs';
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { readScene, objectSettingIndices, verifyAnimation } from './verify_cascadeur_animation.mjs';

export function organizeSceneData(before, plan) {
  const scene = structuredClone(before);
  const objects = new Map(scene.objects.map(object => [object.id, object]));
  const indices = objectSettingIndices(scene);
  const layers = new Map(scene.layers.map(layer => [layer.id, layer]));
  const folders = new Map(scene.layer_folders.map(folder => [folder.id, folder]));
  const groups = new Map(scene.update.groups.map(group => [group.id, group]));
  const objectGroups = new Map(scene.update.objects.map(item => [item.object, item.group]));
  function rename(id, name) {
    assert(objects.has(id));
    objects.get(id).name = name;
    groups.get(objectGroups.get(id)).name = name;
  }
  function detach(id) {
    for (const folder of folders.values()) folder.children = folder.children.filter(child => child !== id);
  }
  function filterSettings(sections, objectIds) {
    const allowed = new Set(objectIds.map(id => indices.get(id)));
    for (const section of sections) for (const part of [section.key, section.interval]) {
      if (part.settingsValues) part.settingsValues = part.settingsValues.filter(value => allowed.has(value.object));
    }
  }
  for (const character of plan.characters) {
    assert(folders.has(character.folder));
    folders.get(character.folder).name = character.label;
    rename(character.rig_owner, character.label + ' · Rig');
  }
  for (const item of plan.names) rename(item.object, item.name);
  for (const move of plan.relocations) {
    const source = layers.get(move.source);
    assert(source && move.objects.every(id => source.object_ids.includes(id)));
    const destination = structuredClone(source);
    destination.id = randomUUID();
    destination.name = move.name;
    destination.object_ids = move.objects;
    filterSettings(destination.sections, move.objects);
    source.object_ids = source.object_ids.filter(id => !move.objects.includes(id));
    filterSettings(source.sections, source.object_ids);
    layers.set(destination.id, destination);
    const folder = folders.get(plan.characters[move.character].folder);
    if (move.name === 'Center of Mass') folder.children.unshift(destination.id);
    else folder.children.push(destination.id);
  }
  if (plan.cameras.length) {
    const id = plan.camera_folder ?? randomUUID();
    if (!folders.has(id)) {
      folders.set(id, { id, name: 'Cameras', children: [] });
      folders.get(plan.root).children.push(id);
    }
    for (const camera of plan.cameras) {
      detach(camera.layer);
      layers.get(camera.layer).name = camera.name;
      folders.get(id).children.push(camera.layer);
    }
  }
  for (const [id, layer] of layers) if (!layer.object_ids.length) {
    detach(id); layers.delete(id);
  }
  let removed;
  do {
    removed = false;
    for (const [id, folder] of folders) if (id !== plan.root && !folder.children.length) {
      detach(id); folders.delete(id); removed = true;
    }
  } while (removed);
  scene.layers = [...layers.values()];
  scene.layer_folders = [...folders.values()];
  const report = verifyAnimation(before, scene);
  return { scene, report };
}

// Preserve signed zero in rig statics rather than normalizing it on serialization.
export function serializeScene(scene) {
  return JSON.stringify(scene, (_, value) =>
    typeof value === 'number' && Object.is(value, -0) ? JSON.rawJSON('-0') : value);
}

if (process.argv[1] && import.meta.url === new URL(process.argv[1], 'file:').href) {
  const [planPath, output] = process.argv.slice(2);
  assert(planPath && output, 'Usage: node tools/organize_cascadeur_saved_scene.mjs plan.json scene.json');
  const plan = JSON.parse(fs.readFileSync(planPath));
  const { scene, report } = organizeSceneData(readScene(plan.source), plan);
  fs.writeFileSync(output, serializeScene(scene));
  console.log(JSON.stringify(report, null, 2));
}
