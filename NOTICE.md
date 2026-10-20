Custom Paint Web is a Three.js recreation of the project-owned Custom Paint
Blender pipeline. The screen-space dimensions, fit formulas, coverage design,
settings and guide design are derived from that pipeline. The corresponding
Blender 0.3.7 Python source is retained under blender/addons/custom_paint.

The original Live Paint Filter nodes, shaders, brush and canvas assets originate
with Tradigital3D and TinkerBoi. Original copyright, GPL notices and provenance
are retained in blender/addons/custom_paint/NOTICE.txt and LICENSE. The oil atlas
is exported unchanged from the local project engine. Exporting it does not
establish a new license or claim exclusive ownership of those assets.

Generated shot assets, Blender source snapshots, renders, and dependencies are
local files excluded from Git. This repository has not published those assets.
Three.js is MIT licensed; its license is included by the installed package.

The deterministic hash, LCG distribution, bump, octahedral normal storage,
refraction precision and film filter translations are
derived from Blender 5.2 sources, copyright Blender Authors, licensed
GPL-2.0-or-later. See https://github.com/blender/blender/tree/blender-v5.2-release.
Blender's AgX formation LUT is copied without alteration from the installed
Blender color configuration; AgX is by Troy Sobotka, with the E-Gamut formation
by Eary Chow. Its source and notices remain in Blender's color-management
distribution: https://github.com/blender/blender/tree/blender-v5.2-release/release/datafiles/colormanagement.

The GPU BVH implementation uses three-mesh-bvh by Garrett Johnson and
contributors, MIT licensed: https://github.com/gkjohnson/three-mesh-bvh. Its
license is retained in the installed package.

The separate Oil Research lab adapts spectral reconstruction basis functions
and D65 color matching data from Spectral.js, copyright (c) 2025 Ronald van
Wijnen, MIT licensed: https://github.com/rvanwijnen/spectral.js.
The full MIT notice is retained in src/oilLab/LICENSE.spectral.txt. Our twelve
band compression is an approximation. No Mixbox code or data is included.
