import * as T from 'three';
import {LUTCubeLoader} from 'three/addons/loaders/LUTCubeLoader.js';

/** Use the same OCIO AgX formation as the installed Blender 5.2, rather than
 * Three.js's older Rec.2020 polynomial approximation. The table remains a
 * color transform; it contains no scene or painted-image data. */
export async function loadBlenderDisplay(){
 const lut=await new LUTCubeLoader().setType(T.FloatType).loadAsync('/shot/AgX_Base_sRGB.cube');
 lut.texture3D.minFilter=T.NearestFilter;lut.texture3D.magFilter=T.NearestFilter;
 return {uDisplayLut:{value:lut.texture3D},uLutSize:{value:lut.size},uUseLut:{value:1}};
}
