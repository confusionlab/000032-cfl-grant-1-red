import type {SequenceFrame} from './sequences.ts';

/** Named hero rig, distinct from realized crowd geometry and legacy demo parts. */
export function isBlackMainCharacter(name?:string){
  return !!name&&!/crowd/i.test(name)&&/(?:^|\.)black\.control\.black(?:\.|$)/i.test(name);
}

/** Upgrade old camera inputs without rewriting their geometry, lights or camera IDs. */
export function mainCharacterFrame<T extends SequenceFrame>(frame:T):T {
  const move=(p:SequenceFrame['parts'][number])=>isBlackMainCharacter(p.name)&&(p.role===3||p.role===2&&p.sourceLayer!==undefined&&p.sourceLayer!==2);
  if(!frame.parts.some(move))return frame;
  return {...frame,
    parts:frame.parts.map(p=>move(p)?{...p,role:2,...(p.sourceLayer===undefined?{}:{sourceLayer:2})}:p),
    // Old ranges grouped Black with Environment. Recompute both depth groups.
    sourceDepthRanges:undefined,
    // Aggregated old topology cannot be split by object name. Use source labels
    // for contours until a fresh correctly-grouped topology export is available.
    sourceTopology:undefined,
  };
}
