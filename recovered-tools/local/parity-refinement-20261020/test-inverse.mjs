import fs from 'node:fs';import * as T from 'three';
const f=Math.fround;
function inverse(a){
 const m=(i,j)=>a[j*4+i];
 const minor=(i,j)=>{const is=[1,2,3].map(k=>(i+k)%4),js=[1,2,3].map(k=>(j+k)%4),det=(x,y,z)=>f(m(x,js[0])*f(f(m(y,js[1])*m(z,js[2]))-f(m(y,js[2])*m(z,js[1]))));return f(f(det(...is)+det(is[1],is[2],is[0]))+det(is[2],is[0],is[1]));};
 const out=new Float32Array(16);for(let j=0;j<4;j++)for(let i=0;i<4;i++)out[j*4+i]=((i+j)%2?-1:1)*minor(j,i);
 const determinant=f(f(f(m(0,0)*out[0])+f(m(1,0)*out[4]))+f(f(m(2,0)*out[8])+f(m(3,0)*out[12])));
 return Array.from(out,v=>f(v/determinant));
}
const rows=JSON.parse(fs.readFileSync('local/parity-refinement-20261020/camera-native-inverse.json'));let equal=0,total=0;for(const r of rows){const a=inverse(r.matrixWorld);total+=16;equal+=a.filter((v,i)=>v===r.matrixWorldInverse[i]).length;if(r.frame===25&&r.scene==='dance')console.log('native',r.matrixWorldInverse,'cofactor',a,'double',new T.Matrix4().fromArray(r.matrixWorld).invert().elements.map(f));}console.log(equal,total);
