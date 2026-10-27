import { AnimationMixer, LoopOnce, Vector3 } from "three";
import { BVHLoader } from "three/addons/loaders/BVHLoader.js";

/** Compare the viewer's decoded skeleton with independently sampled FBX joints. */
export function verifyBvhSamples(text, expected, fps = 30) {
  if (!Array.isArray(expected) || expected.length < 2)
    throw new Error("Missing animated source samples");
  const source = new BVHLoader().parse(text);
  const root = source.skeleton.bones[0];
  const bones = source.skeleton.bones.filter((bone) => expected[0][bone.name]);
  if (bones.length !== Object.keys(expected[0]).length)
    throw new Error("BVH is missing source joints");
  if (Math.abs(source.clip.duration - (expected.length - 1) / fps) > 1e-5)
    throw new Error("BVH timing differs from the source FBX");
  const mixer = new AnimationMixer(root);
  const action = mixer.clipAction(source.clip);
  action.setLoop(LoopOnce, 1);
  action.clampWhenFinished = true;
  action.play();
  const position = new Vector3(),
    measured = new Vector3();
  let maxPositionErrorMeters = 0;
  for (let frame = 0; frame < expected.length; frame++) {
    mixer.setTime(frame / fps);
    root.updateMatrixWorld(true);
    for (const bone of bones) {
      const values = expected[frame][bone.name];
      if (!values?.every(Number.isFinite))
        throw new Error("Nonfinite source sample");
      const distance = bone
        .getWorldPosition(position)
        .distanceTo(measured.fromArray(values));
      if (!Number.isFinite(distance))
        throw new Error("Nonfinite decoded BVH sample");
      maxPositionErrorMeters = Math.max(maxPositionErrorMeters, distance);
    }
  }
  mixer.stopAllAction();
  mixer.uncacheRoot(root);
  if (maxPositionErrorMeters > 0.001)
    throw new Error(`BVH differs from the FBX by ${maxPositionErrorMeters} m`);
  return {
    frames: expected.length,
    joints: bones.length,
    maxPositionErrorMeters,
  };
}
