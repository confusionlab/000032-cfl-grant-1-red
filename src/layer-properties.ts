import {parsePreset, type Control, type Preset, type Settings} from './model.ts';

const editable = (control:Control) => ['NodeSocketBool','NodeSocketFloat','NodeSocketInt'].includes(control.type);

/** Copy evaluated paint controls, including inherited values, without source metadata. */
export function copyLayerProperties(settings:Settings, controls:Control[]):Settings {
  return structuredClone(Object.fromEntries(controls.filter(c=>editable(c)&&Object.hasOwn(settings,c.label)).map(c=>[c.label,settings[c.label]])));
}

/** Validate the complete result before applying anything to the destination layer. */
export function presetWithLayerProperties(preset:Preset, layer:string, value:unknown, controls:Control[], layers:string[]):Preset {
  if(!layers.includes(layer))throw new Error('Unknown destination layer');
  if(!value||typeof value!=='object'||Array.isArray(value))throw new Error('Invalid layer properties');
  const entries=Object.entries(value),allowed=new Set(controls.filter(editable).map(c=>c.label));
  if(!entries.length||entries.some(([key,v])=>!allowed.has(key)||(typeof v!=='boolean'&&(typeof v!=='number'||!Number.isFinite(v)))))throw new Error('Invalid layer paint controls');
  return parsePreset({...preset,layers:{...preset.layers,[layer]:{...preset.layers[layer],...value}}},controls,layers);
}
