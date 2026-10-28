# SPDX-License-Identifier: GPL-3.0-or-later
"""Edit-relative music planning and sample-aligned MP3 export; no live scene edits."""
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess

MASTER_NAME = 'Rearranged Shortened Rachmaninoff Music.mp3'
RATE = 48000


def sha256(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(4*1024*1024), b''):
            value.update(block)
    return value.hexdigest()


def signature(plan):
    return hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()


def placement(strip, scene_start, scene_end, scene_fps, edit_fps, fps_mode='edit'):
    """Frame numbers map 1:1 through a scene strip; the edit owns playback time."""
    if min(scene_fps, edit_fps) <= 0 or not all(map(math.isfinite, [scene_fps, edit_fps])):
        raise ValueError('Invalid scene/edit frame rate')
    if strip.get('reverse') or strip.get('retiming'):
        raise ValueError('Reversed/retimed scene strips need an explicit audio mapping')
    raw_start = scene_start + strip.get('animation_offset_start', 0) + strip['visible_start'] - strip['frame_start']
    first = max(scene_start, raw_start)
    last = min(scene_end + 1, raw_start + strip['visible_end'] - strip['visible_start'])
    if last <= first:
        return None
    if any(abs(v-round(v)) > 1e-6 for v in (first, last)):
        raise ValueError('Audio mapping requires whole source frames')
    edit_first = strip['visible_start'] + first - raw_start
    edit_last = edit_first + last - first
    if edit_first < 0:
        raise ValueError('The scene begins before the master music at edit frame 0')
    native_fps = edit_fps if fps_mode == 'edit' else scene_fps
    if fps_mode not in {'edit', 'scene'}:
        raise ValueError('Audio frame-rate mode must be edit or scene')
    return {'edit_start': edit_first, 'edit_end_exclusive': edit_last,
            'source_start': int(round(first)), 'source_end_exclusive': int(round(last)),
            'native_start_frame': int(round(first-scene_start)), 'edit_fps': edit_fps,
            'scene_fps': scene_fps, 'native_fps': native_fps,
            'music_start_seconds': edit_first/edit_fps, 'music_end_seconds': edit_last/edit_fps,
            'duration_seconds': (last-first)/native_fps,
            'tempo': native_fps/edit_fps, 'fps_mode': fps_mode}


def plan_scene(scene, source):
    import bpy
    if scene.get('animation_roundtrip_audio_enabled', True) is False:
        return {'schema': 'animation-roundtrip-audio-1', 'status': 'disabled'}
    edit = bpy.data.scenes.get('00_EDIT')
    if not edit or not edit.sequence_editor:
        return {'schema': 'animation-roundtrip-audio-1', 'status': 'not-in-edit'}
    chosen = scene.get('animation_roundtrip_audio_strip', '')
    matches = []
    for strip in edit.sequence_editor.strips_all:
        if strip.type != 'SCENE' or strip.scene != scene or strip.mute:
            continue
        parent = strip.parent_meta()
        if parent:
            raise ValueError('Move this scene out of its meta strip before automatic music transfer')
        if not chosen or strip.name == chosen:
            matches.append(strip)
    if not matches:
        return {'schema': 'animation-roundtrip-audio-1', 'status': 'not-in-edit'}
    if len(matches) != 1:
        raise ValueError('Scene appears more than once in 00_EDIT; set animation_roundtrip_audio_strip to the intended strip name')
    strip = matches[0]
    mapping = placement({'frame_start': strip.frame_start, 'visible_start': strip.frame_final_start,
                         'visible_end': strip.frame_final_end, 'animation_offset_start': strip.animation_offset_start,
                         'reverse': strip.use_reverse_frames, 'retiming': len(strip.retiming_keys)},
                        scene.frame_start, scene.frame_end, scene.render.fps/scene.render.fps_base,
                        edit.render.fps/edit.render.fps_base, scene.get('animation_roundtrip_audio_fps', 'edit'))
    if mapping is None:
        return {'schema': 'animation-roundtrip-audio-1', 'status': 'outside-edit'}
    override = edit.get('animation_roundtrip_audio_master', '')
    if override:
        master = Path(bpy.path.abspath(override)).resolve()
    else:
        candidates = [parent/'Test Render'/'demo edit'/MASTER_NAME for parent in Path(source).resolve().parents]
        candidates = [p for p in candidates if p.is_file()]
        if len(candidates) != 1:
            raise ValueError('Master MP3 not found uniquely; set 00_EDIT["animation_roundtrip_audio_master"] to its path')
        master = candidates[0]
    if not master.is_file():
        raise ValueError('The master music MP3 is missing: ' + str(master))
    return dict(schema='animation-roundtrip-audio-1', status='planned', master=str(master),
                master_sha256=sha256(master), music_edit_frame_zero=0, edit_scene=edit.name,
                scene=scene.name, strip=strip.name, **mapping)


def find_ffmpeg():
    import bpy
    local = Path(bpy.utils.user_resource('CONFIG'))/'animation-roundtrip-tools'/'ffmpeg.exe'
    executable = str(local) if local.is_file() else shutil.which('ffmpeg')
    if not executable:
        raise ValueError('FFmpeg is missing; put ffmpeg.exe in Blender config/animation-roundtrip-tools or install it on PATH')
    return executable


def native_tools():
    import bpy
    tools = Path(bpy.utils.user_resource('CONFIG'))/'animation-roundtrip-tools'
    node = tools/'node.exe'
    helper = Path(__file__).with_name('native_settings.mjs')
    if not node.is_file() or not helper.is_file():
        raise ValueError('Audio frame-rate support is missing; install the private Node tool and native_settings.mjs')
    return {'node': str(node), 'settings_helper': str(helper)}


def native_template(root, plan, executable, request):
    """Load a preconfigured empty scene rather than deleting a newly created GUI scene."""
    import bpy
    tools = native_tools()
    cache = Path(bpy.utils.user_resource('CONFIG'))/'animation-roundtrip-tools'/'empty-native.casc'
    if not cache.exists():
        answer = request(executable, 'audio-template', root)
        shutil.copy2(answer['file'], cache)
    output = Path(root)/'audio-template.casc'
    subprocess.run([tools['node'], tools['settings_helper'], str(cache), str(output), str(plan['native_fps'])],
                   capture_output=True, check=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return dict(plan, template=str(output))


def export_audio(root, plan):
    root = Path(root)
    digest = signature(plan)
    if plan['status'] != 'planned':
        return dict(plan, signature=digest)
    ffmpeg = find_ffmpeg()
    master = Path(plan['master'])
    if sha256(master) != plan['master_sha256']:
        raise ValueError('The master music changed while Send was running; send again')
    directory = root/'Audio'
    directory.mkdir(exist_ok=True)
    output = directory/('music-' + digest[:20] + '.mp3')
    receipt = output.with_suffix('.json')
    if output.exists():
        if not receipt.exists():
            raise ValueError('Preserving an unverified existing audio file: ' + str(output))
        existing = json.loads(receipt.read_text(encoding='utf-8'))
        if existing['signature'] != digest or existing['sha256'] != sha256(output):
            raise ValueError('Existing music differs; preserving it and stopping')
        return existing
    start = round(plan['music_start_seconds']*RATE)
    end = round(plan['music_end_seconds']*RATE)
    expected = round(plan['duration_seconds']*RATE)
    filters = f'aresample={RATE},atrim=start_sample={start}:end_sample={end},asetpts=PTS-STARTPTS'
    if abs(plan['tempo']-1) > 1e-9:
        filters += f',atempo={plan["tempo"]:.12g},apad,atrim=end_sample={expected}'
    temporary = output.with_name(output.stem + '.partial.mp3')
    command = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-n', '-i', str(master), '-map', '0:a:0',
               '-af', filters, '-c:a', 'libmp3lame', '-q:a', '2', '-ar', str(RATE), '-ac', '2', str(temporary)]
    creation = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    result = subprocess.run(command, capture_output=True, creationflags=creation)
    output.with_suffix('.log').write_bytes(result.stderr)
    if result.returncode:
        raise RuntimeError('Music trim failed; see ' + str(output.with_suffix('.log')))
    # Count decoded PCM, honoring MP3 gapless tags instead of container padding.
    decoded = subprocess.run([ffmpeg, '-v', 'error', '-i', str(temporary), '-f', 's16le', '-ac', '2',
                              '-ar', str(RATE), 'pipe:1'], capture_output=True, check=True, creationflags=creation)
    samples = len(decoded.stdout)//4
    if abs(samples-expected) > 1:
        raise ValueError(f'Music length changed: expected {expected} decoded samples, got {samples}')
    if sha256(master) != plan['master_sha256']:
        raise ValueError('The master music changed during extraction; original native animation is retained')
    temporary.rename(output)
    data = dict(plan, status='ready', signature=digest, file=str(output), sha256=sha256(output),
                sample_rate=RATE, decoded_samples=samples)
    receipt.write_text(json.dumps(data, indent=2), encoding='utf-8')
    return data
