// Independent native RENDER IDs are validation data, never engine inputs.
import fs from 'node:fs';
import * as T from 'three';
import {parseSourceTopology,SourceVisibility,sourceCornerSelection} from '../src/nativeContours.ts';
import {sourceMeshSeeds} from '../src/blenderRandom.ts';
const root=new URL('../',import.meta.url),read=p=>fs.readFileSync(new URL(p,root));
const manifest=JSON.parse(read('public/animation/original.json'));
const native=JSON.parse(read('local/original-demo/actual-render-dance/actual-render-ids.json'));
const nativePaths=JSON.parse(read('local/original-demo/actual-render-dance/actual-render-paths.json'));
const frame=manifest.shots[0].frames.find(f=>f.frame===25);
const dataBytes=read('public/animation/'+frame.geometry),data=new Float32Array(dataBytes.buffer.slice(dataBytes.byteOffset,dataBytes.byteOffset+dataBytes.byteLength));
const indexBytes=read('public/animation/'+frame.seedTriangles),indices=new Uint32Array(indexBytes.buffer.slice(indexBytes.byteOffset,indexBytes.byteOffset+indexBytes.byteLength));
const topo=read('public/animation/'+frame.sourceTopology),topology=parseSourceTopology(topo.buffer.slice(topo.byteOffset,topo.byteOffset+topo.byteLength));
const camera=new T.PerspectiveCamera();new T.Matrix4().fromArray(frame.camera.matrixWorld).decompose(camera.position,camera.quaternion,camera.scale);camera.updateMatrixWorld();camera.projectionMatrix.fromArray(frame.camera.projection);camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
const visibility=new SourceVisibility(data,frame.parts,camera,topology),selection=sourceCornerSelection(data,frame.parts,camera,visibility);
const report=[];
for(const [layer,density,name] of [[1,13,'Layer_PAINTFILTER_LAYER'],[2,16,'Main_PAINTFILTER_LAYER']]){
 const points=sourceMeshSeeds(data,indices,frame.parts,layer,density*2**density,4,camera.matrixWorld.elements,camera.matrixWorldInverse.elements,camera.projectionMatrix.elements,1000000,selection);
 const ids=new Set(points.map(p=>p.id>>>0)),expected=native[name].ids;
 const missing=expected.filter(id=>!ids.has(id)),byId=new Map(points.map(p=>[p.id>>>0,p]));
 const errors=nativePaths[layer===2?'Main':'Env'].filter(n=>byId.has(n.id)).map(n=>{const p=byId.get(n.id),projected=new T.Vector3().fromArray(n.anchor).project(camera);return Math.hypot(((projected.x+1)*.5-p.x)*2770,((projected.y+1)*.5-p.y)*1080);}).sort((a,b)=>a-b);
 report.push({layer,candidates:points.length,nativeRetained:expected.length,covered:expected.length-missing.length,missing:missing.length,anchorPixels:[.1,.5,.9,1].map(q=>errors[Math.min(errors.length-1,Math.floor(q*errors.length))]),missingIds:missing.slice(0,30)});
}
visibility.dispose();const result={context:manifest.geometryEvaluationContext,frame:frame.frame,layers:report};fs.writeFileSync(new URL('local/original-demo/actual-source-id-coverage.json',root),JSON.stringify(result,null,2));console.log(JSON.stringify(result,null,2));
