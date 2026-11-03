interface RenderedShot { id: string; scene: string; cameraName: string; frame: number; frameRange: number[]; settings: Record<string, unknown>; parameterMark?: { anchors: { kind: string; frame: number; owner?: string; path?: string }[] } }
async function showStills() {
  const state = document.querySelector('#state')!;
  try {
    const latestResponse = await fetch('/camera-review/latest.json', { cache: 'no-store' });
    if (!latestResponse.ok) throw new Error('No completed hardware still set is available yet.');
    const { run } = await latestResponse.json();
    if (typeof run !== 'string' || !/^[\d-]+$/.test(run)) throw new Error('Invalid capture run.');
    const root = `/camera-review/runs/${run}/`;
    const [renderResponse, shotResponse] = await Promise.all([fetch(root + 'render.json'), fetch(root + 'shots.json')]);
    if (!renderResponse.ok || !shotResponse.ok) throw new Error('The still manifest is unavailable.');
    const render = await renderResponse.json(), source: { shots: RenderedShot[] } = await shotResponse.json();
    if (render.state !== 'complete') throw new Error('The still set is incomplete.');
    state.textContent = `${Object.keys(render.images).length} stills · 3840 × 1600 · ${render.samples??render.completed?.[0]?.samples??16} samples · ${render.gpu.renderer}`;
    for (const s of source.shots) {
      if (!Object.hasOwn(render.images, s.id) || !/^[\w-]+$/.test(s.id)) continue;
      const figure = document.createElement('figure'), caption = document.createElement('figcaption'), link = document.createElement('a'), img = document.createElement('img');
      const reasons = [...new Set(s.parameterMark?.anchors.map(a => a.kind) ?? ['camera-marker'])].join(' + ');
      caption.textContent = `${s.scene} · mark ${s.frameRange[0]} (${reasons}) · still frame ${s.frame} · camera ${s.cameraName} · segment ${s.frameRange.join('–')}`;
      link.href = root + s.id + '.png'; link.target = '_blank'; link.rel = 'noopener';
      img.src = link.href; img.alt = `${s.scene}, ${s.cameraName}, frame ${s.frame}: Three.js paint preview`; img.loading = 'lazy'; img.width = 3840; img.height = 1600; link.append(img);
      const detail = document.createElement('details'), summary = document.createElement('summary'), settings = document.createElement('pre');
      summary.textContent = 'Stroke settings and source keyframes'; settings.textContent = JSON.stringify({ settings: render.completed.find((item: { id: string }) => item.id === s.id)?.settings ?? s.settings, sourceAnchors: s.parameterMark?.anchors }, null, 2); detail.append(summary, settings);
      figure.append(caption, link, detail); document.querySelector('#stills')!.append(figure);
    }
  } catch (error) { state.textContent = String(error); }
}
void showStills();
