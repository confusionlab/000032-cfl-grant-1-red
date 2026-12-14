import * as T from '/node_modules/three/build/three.module.js';
import {fullscreenVertex,strokeVertex} from '/src/shaders.ts';
export async function probeVertices(engine,label){
 const shader=strokeVertex.replace('invariant gl_Position;','').replace('in vec3 position;in vec2 uv;in float aIndex;','vec3 position;vec2 uv;float aIndex;vec4 computedPosition;').replaceAll('gl_Position','computedPosition').replaceAll('flat out ','').replace(/\bout (?=(vec[234]|float))/g,'').replace('void main(){','void evaluateStroke(){')+'\nout vec4 result;void main(){int vertex=int(gl_FragCoord.x);aIndex=floor(gl_FragCoord.y);uv=vec2(float(vertex%5)/4.,float(vertex/5)/(uPathPoints-1.));position=vec3(0);evaluateStroke();result=vec4(vPosition,1.);}';
 const records=[];
 for(const layer of engine.layers){if(!layer.count)continue;const uniforms=layer.mesh.material.uniforms,target=new T.WebGLRenderTarget(60,layer.count,{type:T.FloatType,depthBuffer:false,minFilter:T.NearestFilter,magFilter:T.NearestFilter}),mat=new T.RawShaderMaterial({glslVersion:T.GLSL3,vertexShader:fullscreenVertex,fragmentShader:shader,uniforms});engine.pass(mat,target);const pixels=new Float32Array(60*layer.count*4);engine.renderer.readRenderTargetPixels(target,0,0,60,layer.count,pixels);const name=label+'-'+layer.description.name;await fetch('http://127.0.0.1:5178/'+name+'.bin',{method:'POST',body:pixels});records.push({name,ids:layer.seedIds,count:layer.count});mat.dispose();target.dispose();}
 await fetch('http://127.0.0.1:5178/'+label+'-vertices.json',{method:'POST',body:JSON.stringify(records)});engine.requestRender();
}
