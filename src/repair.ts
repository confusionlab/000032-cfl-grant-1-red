import {blenderHash} from './blenderRandom.ts';
/** Compact occupied brush cells after gap detection; empty image cells never
 * consume the safety budget. Cell centroids retain native source coordinates. */
export function compactGaps(raw:Float32Array,cellX:number,cellY:number,angle:number,pass:number,spacing:number,limit=2048){
 const c=Math.cos(angle),s=Math.sin(angle),shift=pass*.381966;
 const cells=new Map<string,{x:number,y:number,sumX:number,sumY:number,alpha:number,n:number}>();
 for(let i=0;i<raw.length;i+=4){if(raw[i+2]<.5)continue;const px=raw[i],py=raw[i+1],x=Math.floor((c*px+s*py)/cellX+shift),y=Math.floor((-s*px+c*py)/cellY+shift),key=x+','+y;let entry=cells.get(key);if(!entry){entry={x,y,sumX:0,sumY:0,alpha:0,n:0};cells.set(key,entry);}entry.sumX+=px;entry.sumY+=py;entry.alpha+=raw[i+3];entry.n++;}
 const selected=[...cells.values()].map(e=>{const x=e.sumX/e.n,y=e.sumY/e.n,id=Math.round(x/spacing-pass*.37)+Math.round(y/spacing-pass*.61)*1024+7000000+pass*1048576;return{x,y,priority:e.alpha/e.n*.5+blenderHash(pass,id)/4294967296*.5};}).sort((a,b)=>a.priority-b.priority).slice(0,limit);
 return selected;
}

