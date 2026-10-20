import os,pathlib
from .. import settings
def get_asset_filepath():return str(settings.PROJECT/'lookdev')
def get_preset_filepath():
    path=settings.PROJECT/'lookdev/presets';path.mkdir(exist_ok=True);return str(path)
def is_subpath(child_path,parent_path):return pathlib.Path(child_path).is_relative_to(pathlib.Path(parent_path))
