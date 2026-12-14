import {readFileSync,writeFileSync} from 'node:fs';
import * as T from 'three';
import {parseSourceTopology,meshContourSamples,SourceVisibility} from '../../src/nativeContours.ts';
const manifest=JSON.parse(readFileSync('public/animation/original.json','utf8')),result={};
for(const [scene,number] of [['dance',25],['hug',94]] as const){
 const shot=manifest.shots.find(s=>s.id===scene),frame=shot.frames.find(f=>f.frame===number),load=(p)=>{const b=readFileSync('public/animation/'+p);return b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength)},data=new Float32Array(load(frame.geometry)),topology=parseSourceTopology(load(frame.sourceTopology)),cam=new T.PerspectiveCamera();cam.matrixWorld.fromArray(frame.camera.matrixWorld);cam.matrixWorld.decompose(cam.position,cam.quaternion,cam.scale);cam.matrixWorldInverse.copy(cam.matrixWorld).invert();cam.projectionMatrix.fromArray(frame.camera.projection);cam.projectionMatrixInverse.copy(cam.projectionMatrix).invert();
 const vis=new SourceVisibility(data,frame.parts,cam,topology);result[scene]={};for(const layer of topology)result[scene][layer.layer===2?'Main':'Layer']=meshContourSamples(layer,data,cam,2770/1080,1080,1,vis);vis.dispose();
}
writeFileSync('local/parity-refinement-20261020/browser-contours.json',JSON.stringify(result));
