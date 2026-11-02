export const strokeFields = ['Min Stroke Width', 'Max Stroke Width', 'Min Stroke Length', 'Max Stroke Length', 'Render Density'] as const;
export type StrokeParameters = Record<string, number>;
export interface CameraConfiguration {
  schema:'camera-configuration/1'; scene:string; cameraName:string;
  fields:Record<string,number|string|boolean>;
}
export interface ParameterMark {
  cameraId?:string; configuration?:CameraConfiguration;
  markId: string; anchorIds: string[]; frame: number; frameRange: number[]; interpolation: 'CONSTANT';
  anchors: { kind: string; frame: number; owner?: string; path?: string }[];
}
export interface MarkPreset { markId: string; anchorIds: string[]; cameraId?:string; configuration?:CameraConfiguration; settings: StrokeParameters }
export interface MarkPresetBank { schema: 'custom-paint-camera-presets/2'; marks: MarkPreset[] }

export function parseMarkPresets(value: unknown): MarkPresetBank {
  const bank = value as MarkPresetBank;
  if (!bank || bank.schema !== 'custom-paint-camera-presets/2' || !Array.isArray(bank.marks) || bank.marks.length > 2048) throw new Error('Load a source-anchored camera preset file (/2). Legacy scene-order presets need manual reassignment.');
  const ids = new Set<string>();
  const marks = bank.marks.map(entry => {
    if (!entry || !/^mark-[a-f0-9]{20}$/.test(entry.markId) || ids.has(entry.markId) || !Array.isArray(entry.anchorIds) || entry.anchorIds.length > 256 || entry.anchorIds.some(id => typeof id !== 'string' || !/^[a-f0-9]{20}$/.test(id))) throw new Error('Invalid or duplicate parameter mark.');
    ids.add(entry.markId);
    const settings = entry.settings;
    if (!settings || Object.keys(settings).length !== strokeFields.length || strokeFields.some(key => typeof settings[key] !== 'number' || !Number.isFinite(settings[key]) || settings[key] <= 0 || settings[key] > (key === 'Render Density' ? 20 : 100))) throw new Error('Invalid stroke parameters.');
    if (settings['Min Stroke Width'] > settings['Max Stroke Width'] || settings['Min Stroke Length'] > settings['Max Stroke Length']) throw new Error('Stroke minimum exceeds maximum.');
    validateConfiguration(entry);
    return { ...entry, markId: entry.markId, anchorIds: [...entry.anchorIds], settings: { ...settings } };
  });
  return { schema: 'custom-paint-camera-presets/2', marks };
}

export function matchMarkPreset(mark: ParameterMark, bank: MarkPresetBank): MarkPreset | undefined {
  const matches = matchingCameraEntries(mark, bank.marks);
  if (matches.length > 1 && (!mark.configuration||matches.some(m=>!m.configuration||stableStringify(m.settings)!==stableStringify(matches[0].settings)))) throw new Error('Multiple saved styles match a camera configuration. Review the changed marks.');
  return matches[0];
}

export function validateConfiguration(mark:{cameraId?:string;configuration?:CameraConfiguration}) {
  if(mark.cameraId===undefined&&mark.configuration===undefined)return;
  const c=mark.configuration;
  if(!/^camera-[a-f0-9]{20}$/.test(mark.cameraId??'')||!c||c.schema!=='camera-configuration/1'||
    typeof c.scene!=='string'||typeof c.cameraName!=='string'||c.scene.length>256||c.cameraName.length>256||
    !c.fields||typeof c.fields!=='object'||Array.isArray(c.fields)||Object.keys(c.fields).length>8192||
    Object.entries(c.fields).some(([k,v])=>k.length>1024||!['number','boolean','string'].includes(typeof v)||(typeof v==='number'&&!Number.isFinite(v))))
    throw new Error('Invalid durable camera configuration.');
}
export function equivalentConfiguration(a?:CameraConfiguration,b?:CameraConfiguration):boolean {
  if(!a||!b||a.schema!==b.schema||a.scene!==b.scene||a.cameraName!==b.cameraName)return false;
  const keys=Object.keys(a.fields);
  return keys.length===Object.keys(b.fields).length&&keys.every(k=>{
    const x=a.fields[k],y=b.fields[k];
    return typeof x==='number'&&typeof y==='number'?Math.abs(x-y)<=Math.max(1e-4,1e-5*Math.max(Math.abs(x),Math.abs(y))):x===y;
  });
}
/** Known changed content never falls back to an old anchor. Legacy banks can. */
export function matchingCameraEntries<T extends {markId:string;anchorIds:string[];configuration?:CameraConfiguration}>(mark:Pick<ParameterMark,'markId'|'anchorIds'|'configuration'>,entries:T[]):T[] {
  const config=entries.filter(e=>equivalentConfiguration(mark.configuration,e.configuration));
  if(config.length)return config;
  const legacy=entries.filter(e=>!mark.configuration||!e.configuration);
  const direct=legacy.filter(e=>e.markId===mark.markId);
  return direct.length?direct:legacy.filter(e=>e.anchorIds.some(id=>mark.anchorIds.includes(id)));
}
export const cameraStyleId=(mark:ParameterMark)=>mark.cameraId??mark.markId;
/** Stable keys make the cache independent of object insertion order. */
export function stableStringify(value:unknown):string {
  return JSON.stringify(value,(_key,v)=>v&&typeof v==='object'&&!Array.isArray(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);
}

/** Step at the source cut: never blend styles through a hard camera jump. */
export function parametersAtFrame<T extends { frameRange: number[]; settings: Record<string, unknown> }>(shots: T[], frame: number) {
  const matching = shots.filter(s => s.frameRange[0] <= frame && frame < s.frameRange[1] + 1);
  if (!Number.isFinite(frame) || matching.length !== 1) throw new Error('Frame must belong to exactly one source parameter mark.');
  return { ...matching[0].settings };
}
