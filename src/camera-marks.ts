export const strokeFields = ['Min Stroke Width', 'Max Stroke Width', 'Min Stroke Length', 'Max Stroke Length', 'Render Density'] as const;
export type StrokeParameters = Record<string, number>;
export interface ParameterMark {
  markId: string; anchorIds: string[]; frame: number; frameRange: number[]; interpolation: 'CONSTANT';
  anchors: { kind: string; frame: number; owner?: string; path?: string }[];
}
export interface MarkPreset { markId: string; anchorIds: string[]; settings: StrokeParameters }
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
    return { markId: entry.markId, anchorIds: [...entry.anchorIds], settings: { ...settings } };
  });
  return { schema: 'custom-paint-camera-presets/2', marks };
}

export function matchMarkPreset(mark: ParameterMark, bank: MarkPresetBank): MarkPreset | undefined {
  const direct = bank.marks.find(entry => entry.markId === mark.markId);
  if (direct) return direct;
  const matches = bank.marks.filter(entry => entry.anchorIds.some(id => mark.anchorIds.includes(id)));
  if (matches.length > 1) throw new Error('Multiple saved styles match a source keyframe. Review the changed marks.');
  return matches[0];
}

/** Step at the source cut: never blend styles through a hard camera jump. */
export function parametersAtFrame<T extends { frameRange: number[]; settings: Record<string, unknown> }>(shots: T[], frame: number) {
  const matching = shots.filter(s => s.frameRange[0] <= frame && frame < s.frameRange[1] + 1);
  if (!Number.isFinite(frame) || matching.length !== 1) throw new Error('Frame must belong to exactly one source parameter mark.');
  return { ...matching[0].settings };
}
