import type { ContourSample } from "./nativeContours";

/** Blender Sample Nearest (EDGE) and Geometry Proximity (EDGES) query line
 * segments. Point-domain tangent attributes are averaged onto the selected edge.
 * This balanced tree is generated from the browser's own mesh contours. */
export function contourSegmentTree(samples: ContourSample[]) {
  const segments = samples
    .filter((p) => p.next)
    .map((p) => ({
      a: [p.x, p.y],
      b: [p.next!.x, p.next!.y],
      tangent: [(p.tx + p.next!.tx) / 2, (p.ty + p.next!.ty) / 2],
    }));
  const bounds: number[] = [],
    nodes: number[] = [],
    edges: number[] = [],
    tangents: number[] = [];
  const build = (items: typeof segments): number => {
    const index = nodes.length / 4;
    let x0 = Infinity,
      y0 = Infinity,
      x1 = -Infinity,
      y1 = -Infinity;
    for (const p of items) {
      x0 = Math.min(x0, p.a[0], p.b[0]);
      y0 = Math.min(y0, p.a[1], p.b[1]);
      x1 = Math.max(x1, p.a[0], p.b[0]);
      y1 = Math.max(y1, p.a[1], p.b[1]);
    }
    bounds.push(x0, y0, x1, y1);
    nodes.push(0, 0, 0, 0);
    if (items.length <= 8) {
      const start = edges.length / 4;
      for (const p of items) {
        edges.push(...p.a, ...p.b);
        tangents.push(...p.tangent, 0, 0);
      }
      nodes.splice(index * 4, 4, -1, -1, start, items.length);
    } else {
      const axis = x1 - x0 >= y1 - y0 ? 0 : 1;
      items.sort((a, b) => a.a[axis] + a.b[axis] - b.a[axis] - b.b[axis]);
      const middle = items.length >> 1,
        left = build(items.slice(0, middle)),
        right = build(items.slice(middle));
      nodes.splice(index * 4, 4, left, right, 0, 0);
    }
    return index;
  };
  if (segments.length) build(segments);
  return {
    bounds: new Float32Array(bounds),
    nodes: new Float32Array(nodes),
    edges: new Float32Array(edges),
    tangents: new Float32Array(tangents),
    count: nodes.length / 4,
  };
}

export const contourSegmentQuery = `
uniform sampler2D uContourBounds,uContourNodes,uContourEdges,uContourTangents;
uniform int uContourCount;
vec4 contourFetch(sampler2D image,int index){int width=textureSize(image,0).x;return texelFetch(image,ivec2(index%width,index/width),0);}
float contourBoxDistance(vec2 p,int index){vec4 box=contourFetch(uContourBounds,index);vec2 d=max(max(box.xy-p,p-box.zw),0.);return dot(d,d);}
vec4 contourNearest(vec2 p,vec4 fallback){
 if(uContourCount==0)return fallback;
 float best=fallback.z*fallback.z+1e-10;vec2 position=nativeNearestPosition,tangent=fallback.xy;int stack[32];int top=1;stack[0]=0;
 while(top>0){int index=stack[--top];if(contourBoxDistance(p,index)>best)continue;
  ivec4 node=ivec4(contourFetch(uContourNodes,index));
  if(node.w>0){for(int j=0;j<8;j++){if(j>=node.w)break;int edge=node.z+j;vec4 s=contourFetch(uContourEdges,edge);vec2 d=s.zw-s.xy;
   float t=clamp(dot(p-s.xy,d)/max(dot(d,d),1e-30),0.,1.);vec2 q=s.xy+t*d;float distance=dot(p-q,p-q);
   if(distance<best){best=distance;position=q;tangent=contourFetch(uContourTangents,edge).xy;}
  }}else{float left=contourBoxDistance(p,node.x),right=contourBoxDistance(p,node.y);
   if(left<right){if(right<=best)stack[top++]=node.y;if(left<=best)stack[top++]=node.x;}
   else{if(left<=best)stack[top++]=node.x;if(right<=best)stack[top++]=node.y;}
  }
 }
 nativeNearestPosition=position;return vec4(tangent,sqrt(best),1.);
}
`;
