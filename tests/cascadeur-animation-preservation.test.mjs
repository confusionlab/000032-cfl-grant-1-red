import test from 'node:test';
import assert from 'node:assert/strict';
import { organizeSceneData, serializeScene } from '../tools/organize_cascadeur_saved_scene.mjs';
import { verifyAnimation, verifyOrganization } from '../tools/verify_cascadeur_animation.mjs';

function scenes() {
  const sections = [0, 12, 30].map(frame => ({
    frame,
    key: { label: 'NONE', ik_fk: 'GLOBAL', fixation: 'FREE',
      settingsValues: [{ object: 0, values: [0] }, { object: 1, values: [1] }] },
    interval: { interpolation: 'FIXED', ik_fk: 'GLOBAL', fixation: 'FREE',
      settingsValues: [{ object: 0, values: [0] }, { object: 1, values: [1] }] },
  }));
  const before = {
    animation_size: 8, animation: Buffer.alloc(8).toString('base64'), statics: { mass: 70 },
    objects: [{ id: 'red', name: 'Center of mass', data: [] }, { id: 'black', name: 'Center of mass', data: [] }],
    update: { groups: [{ id: 'red-group', name: 'Center of mass', dependency: 'red' }] },
    layers: [{ id: 'shared', object_ids: ['red', 'black'], sections }],
  };
  const after = structuredClone(before);
  after.objects[0].name = 'Red · Center of Mass';
  after.objects[1].name = 'Black · Center of Mass';
  after.update.groups[0].name = 'Red · Center of Mass';
  after.layers = after.objects.map((object, index) => ({
    id: object.id + '-track', object_ids: [object.id], sections: sections.map(section => ({
      ...section,
      key: { ...section.key, settingsValues: section.key.settingsValues.filter(value => value.object === index) },
      interval: { ...section.interval, settingsValues: section.interval.settingsValues.filter(value => value.object === index) },
    })),
  }));
  return { before, after };
}

test('Cascadeur regrouping preserves per-object keys and settings across split tracks', () => {
  const { before, after } = scenes();
  assert.equal(verifyAnimation(before, after).objectTimelinesUnchanged, true);
});

test('Cascadeur preservation check rejects a moved CoM losing its source keys', () => {
  const { before, after } = scenes();
  after.layers[0].sections = after.layers[0].sections.slice(0, 1);
  assert.throws(() => verifyOrganization(before, after), /Keyframe\/interpolation semantics changed/);
});

test('Cascadeur layout checks report changed samples without claiming animation preservation', () => {
  const { before, after } = scenes();
  after.animation = Buffer.from([1, 0, 0, 0, 0, 0, 0, 0]).toString('base64');
  assert.equal(verifyOrganization(before, after).animationSamplesIdentical, false);
  assert.throws(() => verifyAnimation(before, after), /Stored animation samples changed/);
});

test('Cascadeur display-name changes cannot conceal rig connection changes', () => {
  const { before, after } = scenes();
  after.update.groups[0].dependency = 'black';
  assert.throws(() => verifyOrganization(before, after), /Rig update graph changed/);
});


test('Cascadeur file migration omits the null object from animated setting indices', () => {
  const { before } = scenes();
  before.objects.unshift({ id: '00000000-0000-0000-0000-000000000000', name: 'Null', data: [] });
  before.statics.signedZero = -0;
  before.update.groups.push({ id: 'black-group', name: 'Center of mass' });
  before.update.objects = [{ object: 'red', group: 'red-group' }, { object: 'black', group: 'black-group' }];
  before.layer_folders = [{ id: 'root', name: 'Scene', children: ['shared', 'red-folder'] },
    { id: 'red-folder', name: 'Standard_model', children: [] }];
  const plan = { root: 'root', characters: [{ label: 'Red', folder: 'red-folder', rig_owner: 'red' }],
    names: [{ object: 'red', name: 'Red · Center of Mass' }], cameras: [],
    relocations: [{ character: 0, name: 'Center of Mass', source: 'shared', objects: ['red'] }] };
  const { scene, report } = organizeSceneData(before, plan);
  const moved = scene.layers.find(layer => layer.name === 'Center of Mass');
  assert.deepEqual(moved.sections[0].key.settingsValues, [{ object: 0, values: [0] }]);
  assert.deepEqual(scene.layers.find(layer => layer.id === 'shared').sections[0].key.settingsValues,
    [{ object: 1, values: [1] }]);
  assert.equal(report.animationSamplesIdentical, true);
  const saved = JSON.parse(serializeScene(scene));
  assert(Object.is(saved.statics.signedZero, -0));
  assert.equal(verifyAnimation(before, saved).objectTimelinesUnchanged, true);
});
