# Oil material research beyond S013

The accepted S013 Blender match remains intact. This experiment explores a
different target: fresh strokes changing a shared pigment and thickness surface.
Open `http://127.0.0.1:5173/oil-lab.html` to paint, compare methods, dry the paint,
and relight the surface. The review is `/oil-research/research.html`.

## Three hypotheses, implemented

**A — spectral mixing.** Twelve persistent absorption/scattering bands mix by
paint volume. Blue and yellow can make green, rather than an RGB interpolation.
This is the cheapest useful color model, but it homogenizes an overlap.

**B — pickup and drag.** A 64-lane GPU brush reservoir samples existing wet paint
and carries that pigment forward. Lanes retain cross-brush color differences.
Fresh load replenishes the reservoir gradually. The brush also mixes part of
the wet interface and deposits an optical coat. This is my recommended starting
point for an interactive material: it produces visible interaction without a
fluid solver for every pixel.

**C — viscous impasto.** Adds localized donor-cell transport of paint volume and
spectral pigment mass, constrained by pressure, wetness, viscosity and yield.
Pressure levels height gradients and moves some paint toward the stroke edges.
When the brush stops the material holds its shape. This is a quality option,
not a full 3D fluid simulation. Height normals, self-shadowing and dielectric
lighting are evaluated on the resulting shared surface.

The control uses the same study paths and surface renderer but overwrites color
instead of picking up or mixing it. It is an ablation, not an exact S013 render.

## Evidence and limits

[Stuyck et al., Real-Time Oil Painting on Mobile Hardware](https://tuurstuyck.github.io/assets/oilpaint_low_res.pdf)
motivates a shared 2.5D paint surface, reservoir pickup and pressure-dependent
mixing. This prototype implements a much smaller model than the paper.
[Wetbrush](https://www.zhilichen.com/research/wet_brush/2015-WB.pdf) illustrates
the higher-fidelity alternative of bristle-level 3D simulation. It is not
implemented or bundled here.

Spectral reconstruction and color matching data are adapted from
[Spectral.js](https://github.com/rvanwijnen/spectral.js), copyright 2025 Ronald
van Wijnen, MIT. The full notice is in `src/oilLab/LICENSE.spectral.txt`.
The 38-sample basis is compressed to twelve bands. These coefficients are
reconstructed from RGB, not measured pigment properties. No Mixbox code/data
is used. The [National Gallery's description of impasto](https://www.nationalgallery.org.uk/paintings/glossary/impasto)
supports treating raised material and reflected light as an independent target.

The wet surface is one effective optical layer over a fixed dry substrate.
Covered wet strata are not retained independently. Color pickup is heuristic;
it does not remove a fully conserved volume from the canvas. The transport-only
step conserves its mathematical fluxes, with measured half-float rounding loss.
There are no literal bristles, solvent flow, chemical drying or paint overturning.
Stroke ends remain somewhat procedural and the sheen sometimes looks waxy.
No calibrated real-oil macro photograph was used as ground truth, so these
experiments do not establish visual equivalence to real oil paint.

## Reproduction and provenance

1. Keep the original assets in `public/shot/`. Never use final paint render
   pixels as simulation input.
2. `tools/build_oil_spectral.py` produces the twelve-band spectral module from
   the retained upstream numeric data and MIT notice in `local/research/`.
3. `tools/export_oil_source_display.py` transforms the unpainted source EXR with
   Blender's AgX display transform. It does not open/save an artist scene.
4. `tools/prepare_oil_research.py` imports the actual S013 path diagnostics,
   crops Red using the continuous source geometry, and samples unpainted source
   colors. Seeded palette variation is applied equally to all methods because
   the model itself has almost uniform red color. The S013 reference crop is
   labeled comparison-only and is never sampled by the simulator.
5. Run `tools/capture_oil_research.py`, then use the actual lab buttons to export
   the research set, GPU material checks and interaction video frames. The local
   artifact sink at 5175 accepts only the expected local origin and safe names.
6. `tools/package_oil_research.py` lays out native images/crops, encodes the
   2560-wide comparison video, decodes/counts its frames, and writes the review.
   It only composites genuine WebGL output; it does not manufacture paint.
7. Run `pnpm test` and `pnpm build`. See `comparison.json`,
   `material-checks.json`, `video-verification.json`, and `provenance.json`.

Updates are scissored to the brush region. GPU fields are RGBA16F; four MRTs
hold twelve spectral bands plus thickness/wetness. Two wet targets, two dry
targets and two small reservoir targets support feedback without read/write
aliasing. Lighting changes only shade these fields; behavior changes apply to
the next stroke or a manual replay. The full field cost is 128 bytes/pixel,
excluding the brush atlas and browser overhead.

The comparison uses identical geometry and brush inputs for all methods. Wet
versus dry underpainting is a separate controlled comparison. Timings wait for
the GPU; the JSON separates replay and PNG encoding/local-save time. The review
table reports their sum. These single-run samples mix compilation and warm-up
states and are not a hardware benchmark or animation FPS. The 919-stroke Red study intentionally exposes
overworking/merging that a few isolated swatches cannot reveal.

## Direction after review

Use B for the fast material and C as an optional local pressure/relief pass.
Next calibrate pigment opacity, pickup, replenishment, furrow dimensions and
roughness against controlled macro photos of the same real brush crossing wet
and dry paint. Then tune brush ordering/load on the character instead of
reusing every dense S013 stroke. For animation, preserve stable surface and
brush histories and test disocclusions; blindly accumulating screen-space paint
would leave trails when a character moves. None of that animation stability is
claimed by this static material research.

Checkpoints S016, S017 and S018 preserve the successive implementations and
actual rendered evidence. No Blender installation, active artist file, GitHub
remote or deployment is changed by this experiment.
