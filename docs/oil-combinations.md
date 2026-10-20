# Independent oil mechanisms — S019

S018's experiments were mostly cumulative, not three independent alternatives.
Its B added brush pickup while also changing A's local mixing formula; its C
then added pressure-driven transport. That made an A-only versus A+B versus
A+B+C interpretation approximate. S018's outputs and code snapshot are retained.

S019 refactors the mechanisms so the same operator is used whenever its switch
is enabled. All eight combinations are now selectable and rendered with the
same brush, paths, colors, paint load, wetness and lighting:

| Combination | A: interface exchange | B: traveling pickup | C: surface transport |
|---|---|---|---|
| None | off | off | off |
| A | on | off | off |
| B | off | on | off |
| C | off | off | on |
| A+B | on | on | off |
| A+C | on | off | on |
| B+C | off | on | on |
| A+B+C | on | on | on |

## Meaning of the switches

- **A — interface mixing:** fresh paint exchanges pigment with a pressure- and
  wetness-dependent fraction of existing paint under the brush. Turning this
  off removes that exchange. It does not remove the common spectral renderer.
- **B — pickup and drag:** a 64-lane reservoir picks up wet colors and carries
  them along the stroke, with gradual fresh-color replenishment. B necessarily
  mixes material *inside the brush*, even when A is off. The factorial experiment
  exposed self-sampling of freshly deposited paint. Pickup now samples the
  brush's leading edge so it can collect the surface it is entering. This fix
  is applied identically to B, A+B, B+C and A+B+C.
- **C — movement:** local conservative fluxes advect existing thickness and
  pigment under pressure, subject to viscosity/yield. C can blend neighboring
  transported pigment numerically, even when A is off.

All variants retain twelve-band spectral storage, finite optical coating,
the original full-precision brush atlas, common deposition volume and height
lighting. Therefore a thin coat can optically reveal underlying color even
with all switches off. "None" means none of these three exchange/movement
mechanisms, not flat RGB or no shading. Sharing these foundations makes the
comparison more useful than changing the complete renderer between variants.

The fixed physical update order is C transport, B pickup, then A exchange and
deposition. This is a factorial comparison of enabled mechanisms, not every
possible permutation of solver execution order. Reordering the solvers would
be a separate numerical experiment.

For a fair comparison, the new A-only uses exactly the same interface formula
as A within A+B or A+B+C. S018 A-only instead homogenized the entire overlap by
mass. The old control also overwrote some paint height; all S019 variants now
deposit identical height before C transport. Thus labels are feature-equivalent
to the old cumulative studies, not pixel-identical migrations.

## Review and measurements

`/oil-research/combinations.html` contains selectable native-pixel pair
comparisons, eight-way wet/dry/Red/impasto boards, native PNGs and a 5120-wide video.
The main review pair defaults to A+B versus A+B+C, showing C's effect without
changing mixing or pickup. Select None versus A, B, or C to isolate a mechanism.
Select B versus A+B to isolate interface exchange when pickup is enabled.

The user's selected finish is thick tactile impasto. An additional eight-way
study uses load 1.10, pressure 0.78, viscosity 0.62, relief 2.10, roughness 0.28
and interface mixing 0.30. Those values are identical across all eight impasto
variants. The review defaults to that study, and the video uses that preset.
Normal wet/dry/Red studies remain available as references. Selecting the thick
impasto study in the live lab loads the preset controls, which remain editable.

The same six-stroke recipe is used for wet and dry tests. In the dry version,
the blue underpainting is fixed before the yellow stroke. Red uses the original
919 S013 paths and unpainted source colors with the same deterministic palette
variation for every combination. No final Blender paint image is sampled.

The JSON separates replay from native PNG encode/save time. Review timings sum
both. These single-run costs mix warm-up states and are not animation FPS or a
controlled hardware benchmark. Every output records its feature bits, settings,
dimensions, dab/pass counts and finite-height diagnostics.

## Verification

Unit tests enumerate all eight unique masks, verify independent switching and
explicit migration of schema-1 IDs. Shader gates use those same flags.
GPU tests verify eight distinct actual rendered outputs; equal deposited
volume across A/B variants at fixed C; A strength zero matching A off; pickup
zero matching B off within half-float precision; and pressure zero matching C
off within half-float precision. Existing transport, drying and lighting checks
also run. Transport-only rounding loss is recorded, not claimed to be zero.

Schema 2 uses bit 1=A, 2=B, 4=C. Schema 1's old IDs 0,1,2,3 have feature
equivalents 0,1,3,7; the conversion is explicit. New captures use a `combo-`
prefix and new JSON names so old snapshots are not overwritten.

## Limits and research basis

These remain approximations. A single effective wet optical layer cannot retain
every buried pigment stratum. Pickup does not remove a fully conserved brush
load from the canvas. Spectral coefficients are reconstructed from RGB, not
measured tube pigments. Procedural tips, occasional waxy sheen and overworking
of dense character strokes remain. The factorial experiment helps choose
mechanisms; it does not establish equivalence to real oil or certify animation.

The physical inspiration and licensing remain documented in
[the original research notes](oil-research.md):
[Stuyck et al.](https://tuurstuyck.github.io/assets/oilpaint_low_res.pdf),
[Wetbrush](https://www.zhilichen.com/research/wet_brush/2015-WB.pdf), and
the MIT-licensed [Spectral.js basis](https://github.com/rvanwijnen/spectral.js).
No new external code or paint imagery was introduced for this comparison.
