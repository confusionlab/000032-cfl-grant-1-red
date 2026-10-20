"""Reduce the MIT Spectral.js spectral basis to 12 persistent GPU bands."""
from pathlib import Path
import re,ast,json,numpy as np,shutil
root=Path(__file__).resolve().parents[1];source=(root/'local/research/spectral.js').read_text(encoding='utf-8');out=root/'src/oilLab';out.mkdir(exist_ok=True)
b=source.split('const BASE_SPECTRA = Object.freeze({')[1].split('});')[0]
bases={k:ast.literal_eval(a) for k,a in re.findall(r'([WCMYRGB]):\s*(\[.*?\])',b,re.S)}
c=source.split('const CIE = Object.freeze({')[1].split('});')[0];cmf=np.array(ast.literal_eval(c[c.index('['):c.rindex(']')+1]))
groups=np.array_split(np.arange(38),12);weights=cmf.sum(axis=0)
reduced={k:[float(np.average(np.array(v)[g],weights=weights[g])) for g in groups] for k,v in bases.items()};matching=np.array([cmf[:,g].sum(axis=1) for g in groups]).T.tolist()
text='''// Spectral basis / D65 matching data adapted from Spectral.js.
// Copyright (c) 2025 Ronald van Wijnen. MIT; see LICENSE.spectral.txt.
// Twelve bands are a research approximation, not measured paint formulations.
'''
text+='export const basis='+json.dumps(reduced,separators=(',',':'))+';\n'
text+='export const cmf='+json.dumps(matching,separators=(',',':'))+';\n'
text+='''export const linear=(v:number)=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4;
export const srgb=(v:number)=>v<=.0031308?12.92*v:1.055*Math.max(0,v)**(1/2.4)-.055;
export const ks=(r:number)=>{r=Math.min(.9999,Math.max(.0001,r));return (1-r)**2/(2*r)};
export const reflectance=(k:number)=>1/(1+Math.max(0,k)+Math.sqrt(Math.max(0,k)*(Math.max(0,k)+2)));
export function colorKS(rgb:number[]){const l=rgb.map(linear),w=Math.min(...l),[r,g,b]=l.map(v=>v-w);const weights=[w,Math.min(g,b),Math.min(r,b),Math.min(r,g),Math.max(0,Math.min(r-b,r-g)),Math.max(0,Math.min(g-b,g-r)),Math.max(0,Math.min(b-g,b-r))];const spectra=Object.values(basis);return Array.from({length:12},(_,i)=>ks(spectra.reduce((s,v,j)=>s+v[i]*weights[j],0)))}
export function toRGB(coeff:number[]){const R=coeff.map(reflectance),xyz=cmf.map(row=>row.reduce((s,v,i)=>s+v*R[i],0));return [3.24096994*xyz[0]-1.53738318*xyz[1]-.49861076*xyz[2],-.96924364*xyz[0]+1.8759675*xyz[1]+.04155506*xyz[2],.05563008*xyz[0]-.20397696*xyz[1]+1.05697151*xyz[2]].map(srgb)}
export function massMix(a:number[],ma:number,b:number[],mb:number){const m=ma+mb;return a.map((v,i)=>m>1e-9?(v*ma+b[i]*mb)/m:0)}
'''
(out/'spectral.ts').write_text(text,encoding='utf-8');shutil.copy2(root/'local/research/spectral-license.txt',out/'LICENSE.spectral.txt');print('SPECTRAL_12_BAND_DATA_READY')
