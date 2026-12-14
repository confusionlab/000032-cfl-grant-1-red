import {createServer} from 'vite';
const server=await createServer({configFile:false,server:{middlewareMode:true},logLevel:'error'});
try {
 const {PaintEngine}=await server.ssrLoadModule('/src/engine.ts');
 const engine=Object.create(PaintEngine.prototype);
 Object.assign(engine,{settings:new Map([['Red',{'Original Demo':true,'Min Stroke Length':.1}]]),changedLayers:new Set(),stateDirty:true,layers:[],fills:[],requestRender(){}});
 engine.updateLayer('Red',{'Original Demo':true,'Min Stroke Length':.2});
 console.log(JSON.stringify({fullRebuildPending:engine.stateDirty&&engine.changedLayers.size===0,changed:[...engine.changedLayers]}));
}finally{await server.close()}
