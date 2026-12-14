import type { BridgeMetadata } from "./project.ts";

/** Frame numbers alone are not changes: static holds share source/pose work.
 * Camera, lights, material animation, visibility and every crowd agent count. */
export function frameKeys(metadata: BridgeMetadata, animated: boolean) {
  const source = new Map<string, number>(),
    geometry = new Map<string, number>();
  const intern = (map: Map<string, number>, value: unknown) => {
    const key = JSON.stringify(value);
    let id = map.get(key);
    if (id === undefined) {
      id = map.size;
      map.set(key, id);
    }
    return id;
  };
  return metadata.tracks.map((track, i) => {
    const pose = [
      animated ? track.frame : null,
      track.hidden,
      metadata.crowds.map((c) => c.frames[i].agents),
    ];
    return {
      geometry: intern(geometry, pose),
      source: intern(source, [
        pose,
        track.camera,
        track.lights,
        track.materials,
      ]),
    };
  });
}
