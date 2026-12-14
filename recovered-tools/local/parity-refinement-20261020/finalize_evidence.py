from pathlib import Path
import hashlib,json,subprocess
root=Path(__file__).resolve().parent;repo=root.parent.parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
tracked=subprocess.check_output(['git','diff','--name-only'],cwd=repo,text=True).splitlines()
untracked=subprocess.check_output(['git','ls-files','--others','--exclude-standard'],cwd=repo,text=True).splitlines()
files=sorted(set(tracked+untracked));diff=subprocess.check_output(['git','diff','--binary'],cwd=repo)
for file in untracked:
    result=subprocess.run(['git','diff','--no-index','--binary','--','/dev/null',file],cwd=repo,stdout=subprocess.PIPE)
    assert result.returncode in [0,1];diff+=result.stdout
(root/'implementation.patch').write_bytes(diff)
film=json.loads((root/'captures/gpu-film-verification.json').read_text())
summary={
    'objective':'Virtually identical Blender to Three.js original-demo animation',
    'visualParityAccepted':False,
    'status':'Source-based refinement verified; visible parity gaps remain',
    'baseCommit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),
    'implementationPatchSha256':sha(root/'implementation.patch'),
    'changedFiles':[{'path':p,'sha256':sha(repo/p)} for p in files],
    'source':json.loads((root/'source-verification.json').read_text()),
    'manifest':{'path':'public/animation/original.json','sha256':sha(repo/'public/animation/original.json'),'nativeFloatInverses':172},
    'checks':{'build':{'passed':True,'logSha256':sha(root/'build-final.log')},'tests':{'passed':35,'failed':0,'skipped':1,'skippedReason':'Unused legacy animation.json fixture is absent; full original.json integration ran','validatedSourceFrames':172,'logSha256':sha(root/'test-final.log')},'gpuFilm':film},
    'comparison':{'aggregate':json.loads((root/'aggregate-metrics.json').read_text()),'cases':json.loads((root/'suite-comparison.json').read_text()),'captureProvenance':json.loads((root/'suite-provenance.json').read_text()),'alignmentOrRescalingForMeasurement':False,'displayPreviewsResized':True,'threeJsSamples':64},
    'video':json.loads((root/'video-verification.json').read_text()),
    'limits':['Contour extraction and float/path precision','Stroke overlap and boundary differences','Partial EEVEE pigment model: stochastic IOR packing, thickness-aware screen tracing, probes and denoising remain unported'],
    'preservation':{'sourceBlendSaved':False,'installedBlenderExtensionChanged':False,'nativePaintGeometryUsedAsBrowserInput':False,'finalBlenderRenderUsedAsBrowserInput':False,'pushed':False,'deployed':False},
}
(root/'verification-summary.json').write_text(json.dumps(summary,indent=2))
print('Evidence complete:',len(files),'changed files;',summary['video']['combined']['frames'],'decoded movie frames')
