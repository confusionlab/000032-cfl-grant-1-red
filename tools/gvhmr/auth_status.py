"""Upstream auth can return success after a failed fetch; verify the required file."""
from gvhmr.utils.assets import body_models_present, BODY_MODEL_ROOT

if not body_models_present():
    print('Sign-in was saved, but the required SMPL-X body model did not download.', flush=True)
    print('Open https://smpl-x.is.tue.mpg.de/download.php in your signed-in browser.', flush=True)
    print('Download SMPL-X v1.1 (NPZ+PKL), then install that ZIP with install_body_model.py.', flush=True)
    raise SystemExit(2)
print('Required SMPL-X model is installed under', BODY_MODEL_ROOT, flush=True)
