import test from 'node:test';
import assert from 'node:assert/strict';
import { prepareIntervalCopy } from '../tools/prepare-cascadeur-interval-copy.mjs';

function fixtures() {
  const source = {
    animation_size: 12, animation: Buffer.from('cleaned dance').toString('base64'),
    statics: { signedZero: -0, mass: 70 },
    objects: [
      { id: 'rig', name: 'Rig info', behaviours: [{ type: 'RigInfo' }] },
      ...['Hips', 'LeftFoot', 'RightFoot'].map(name => ({ id: name, name: `mixamorig:${name}_Box`, type_name: 'Box', data: [] })),
    ],
    update: {
      groups: ['Hips', 'LeftFoot', 'RightFoot'].map(id => ({ id: id + '-group', name: id, dependency: 'unchanged' })),
      objects: ['Hips', 'LeftFoot', 'RightFoot'].map(id => ({ object: id, group: id + '-group' })),
    },
    layers: [{ id: 'motion', object_ids: ['Hips', 'LeftFoot', 'RightFoot'], sections: [
      { frame: 0, key: { fixation: 'FIXED' }, interval: { interpolation: 'BEZIER' } },
      { frame: 20, key: { fixation: 'FREE' }, interval: { interpolation: 'FIXED' } },
    ] }],
    layer_folders: [{ id: 'root', name: 'Cleaned dance', children: ['motion'] }],
  };
  const destination = { objects: ['ART_12345678__', 'ART_87654321__'].flatMap(prefix =>
    ['Hips', 'LeftFoot', 'RightFoot'].map(name => ({ id: prefix + name, name: prefix + `mixamorig_${name}_Box`, type_name: 'Box' }))) };
  return { source, destination };
}

test('interval-copy preparation preserves cleaned samples, keys, fixation, rig data and source identities', () => {
  const { source, destination } = fixtures();
  const before = structuredClone(source);
  const result = prepareIntervalCopy(source, destination, 'ART_12345678__');
  assert.deepEqual(source, before);
  assert.equal(result.report.animationSamplesIdentical, true);
  assert.equal(result.report.renamedBoxControllers, 3);
  assert.deepEqual(result.scene.layers, before.layers);
  assert.deepEqual(result.scene.objects.map(o => o.id), source.objects.map(o => o.id));
  assert.equal(result.scene.objects.find(o => o.id === 'LeftFoot').name, 'ART_12345678__mixamorig_LeftFoot_Box');
  assert(result.mapping.every(pair => pair.targetId.startsWith('ART_12345678__')));
});

test('interval-copy preparation refuses partial and ambiguous target mappings', () => {
  const { source, destination } = fixtures();
  destination.objects = destination.objects.filter(o => o.id !== 'ART_12345678__LeftFoot');
  assert.throws(() => prepareIntervalCopy(source, destination, 'ART_12345678__'), /sets differ/);
  destination.objects.push({ ...destination.objects[0], id: 'duplicate' });
  assert.throws(() => prepareIntervalCopy(source, destination, 'ART_12345678__'), /Ambiguous/);
});

test('interval-copy preparation refuses multiple source rigs and unknown controller names', () => {
  const { source, destination } = fixtures();
  source.objects[1].name = 'unknown';
  assert.throws(() => prepareIntervalCopy(source, destination, 'ART_12345678__'), /Unrecognized/);
  source.objects.push({ id: 'second-rig', behaviours: [{ type: 'RigInfo' }] });
  assert.throws(() => prepareIntervalCopy(source, destination, 'ART_12345678__'), /exactly one rig/);
});

test('Center of Mass mapping follows rigid-body ownership when two characters share its display name', () => {
  const { source, destination } = fixtures();
  source.objects.push({ id: 'cm', name: 'mixamorig:Center of mass', type_name: 'Center of Mass', data: [] });
  source.update.groups.push({ id: 'cm-group', name: 'mixamorig:Center of mass' });
  source.update.objects.push({ object: 'cm', group: 'cm-group' });
  for (const prefix of ['ART_12345678__', 'ART_87654321__']) {
    destination.objects.find(o => o.id === prefix + 'Hips').behaviours = [{ type: 'RigidBody', id: prefix + 'body-behaviour' }];
    destination.objects.push({ id: prefix + 'cm', name: 'Center of mass', type_name: 'Center of Mass',
      behaviours: [{ type: 'CenterOfMass', rigid_bodies: [prefix + 'body-behaviour'] }] });
  }
  const result = prepareIntervalCopy(source, destination, 'ART_12345678__');
  assert.equal(result.mapping.find(pair => pair.sourceId === 'cm').targetId, 'ART_12345678__cm');
  assert.equal(result.report.includedCenterOfMass, true);
  assert.equal(result.report.animationSamplesIdentical, true);
});

test('native point controls require a complete matching set alongside boxes', () => {
  const { source, destination } = fixtures();
  const point = { id: 'point', name: 'mixamorig:LeftFoot_MainPoint', type_name: 'Point', data: [] };
  source.objects.push(point);
  source.update.groups.push({ id: 'point-group', name: point.name });
  source.update.objects.push({ object: point.id, group: 'point-group' });
  assert.throws(() => prepareIntervalCopy(source, destination, 'ART_12345678__'), /native-controller sets differ/);
  destination.objects.push({ id: 'target-point', name: 'ART_12345678__mixamorig_LeftFoot_MainPoint', type_name: 'Point' });
  const result = prepareIntervalCopy(source, destination, 'ART_12345678__');
  assert.equal(result.mapping.find(pair => pair.sourceId === 'point').targetId, 'target-point');
  assert.equal(result.report.mappedControllers, 4);
});
