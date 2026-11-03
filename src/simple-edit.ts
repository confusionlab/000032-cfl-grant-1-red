import {parseSequenceManifest, type Sequence, type SequenceFrame, type SequenceManifest} from './sequences.ts';
import {validateConfiguration,type ParameterMark} from './camera-marks.ts';
import type {Settings} from './model.ts';
import {mainCharacterFrame} from './paint-roles.ts';

export interface EditClip {
  name:string; scene:string; start:number; endExclusive:number; frameStart:number;
  sourceStart:number; channel:number; mute:boolean; cameraOverride?:string|null;
}
export interface ReviewShot extends SequenceFrame {
  id:string; scene:string; cameraName:string; frameRange:number[];
  fps:number; resolution:number[]; settings:Settings; parameterMark:ParameterMark;
}
export interface ReviewManifest {
  schema:string; source:string; shots:ReviewShot[]; edit:EditClip[];
  editInfo:{name:string; fps:number; frameRange:number[]};
}
export interface PreviewMark {
  source:ReviewShot; clip?:EditClip; range:number[]; cut:number; sample:number;
}
export interface EditPreview { manifest:SequenceManifest; marks:Map<string,PreviewMark[]>; clips:EditClip[] }

/** Scene strips advance in source frames, even when their scene FPS differs. */
export function editFrame(clip:EditClip, sourceFrame:number) {
  return sourceFrame - clip.sourceStart + clip.frameStart;
}
export function buildEditPreview(review:ReviewManifest, profile:Sequence):EditPreview {
  if(review.schema!=='custom-paint-camera-review/1'||!review.editInfo||!review.shots.length)
    throw new Error('Re-export Simple Blender with edit timing before opening the editor.');
  review={...review,shots:review.shots.map(mainCharacterFrame)};
  const clips=review.edit.filter(c=>!c.mute).sort((a,b)=>a.start-b.start);
  for(const s of review.shots){
    if(s.parameterMark)validateConfiguration(s.parameterMark);
    if(!s.parameterMark||!/^mark-[a-f0-9]{20}$/.test(s.parameterMark.markId)||!Array.isArray(s.parameterMark.anchorIds)||
      s.frameRange.length!==2||!s.frameRange.every(Number.isInteger)||s.frameRange[0]>s.frameRange[1]||s.frame<s.frameRange[0]||s.frame>s.frameRange[1])
      throw new Error('Invalid source camera mark or still frame.');
  }
  let end=-Infinity;
  for(const c of clips){
    if(![c.start,c.endExclusive,c.frameStart,c.sourceStart,c.channel].every(Number.isFinite)||c.start>=c.endExclusive||c.start<end||c.cameraOverride)
      throw new Error('Overlapping clips or camera overrides require a dedicated edit export.');
    end=c.endExclusive;
  }
  const marks=new Map<string,PreviewMark[]>();
  const make=(id:string,label:string,list:PreviewMark[],fps:number):Sequence=>{
    if(!list.length)throw new Error('No exported marks for '+label);
    list.sort((a,b)=>a.cut-b.cut);
    marks.set(id,list);
    return {...profile,id,label,fps,frameRange:[list[0].range[0],list.at(-1)!.range[1]],
      resolution:list[0].source.resolution, librarySource:'simple-blender',
      previewOnly:true,
      frames:list.map(m=>({...m.source,frame:m.sample}))};
  };
  const used:PreviewMark[]=[];
  for(const clip of clips)for(const s of review.shots.filter(s=>s.scene===clip.scene)){
    const lo=Math.max(clip.start,editFrame(clip,s.frameRange[0]));
    const hi=Math.min(clip.endExclusive-1,editFrame(clip,s.frameRange[1]));
    if(lo>hi)continue;
    const sample=editFrame(clip,s.frame);
    if(sample<lo||sample>hi)throw new Error('Re-export a still inside the trimmed clip: '+clip.name);
    used.push({source:s,clip,range:[lo,hi],cut:lo,sample});
  }
  for(const clip of clips){
    const parts=used.filter(m=>m.clip===clip).sort((a,b)=>a.cut-b.cut);
    let next=clip.start;
    for(const part of parts){if(part.cut!==next)throw new Error('Missing or overlapping camera marks in '+clip.name);next=part.range[1]+1;}
    if(next!==clip.endExclusive)throw new Error('Missing camera marks in '+clip.name);
  }
  const shots=[make('simple-edit','Simple Blender · 00_EDIT',used,review.editInfo.fps)];
  for(const scene of new Set(review.shots.map(s=>s.scene))){
    const list=review.shots.filter(s=>s.scene===scene);
    shots.push(make(scene,scene+' · source scene',list.map(s=>({source:s,range:s.frameRange,cut:s.frameRange[0],sample:s.frame})),list[0].fps));
  }
  // Use the same strict asset/camera validation as every other animation input.
  const manifest=parseSequenceManifest({schema:'custom-paint-animation/1',appearance:'original-demo/1',source:'simple-blender',shots});
  return {manifest,marks,clips};
}
