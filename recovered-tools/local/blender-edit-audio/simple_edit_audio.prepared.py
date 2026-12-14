"""File-local shot music monitoring. Master edit owns timing and mix levels."""
import json
import bpy

MANAGED = 'sb_edit_music_monitor'
_signature = None


def master_scene():
    scene = bpy.data.scenes.get('00_EDIT')
    return scene if scene and scene.get('sb_sync_scene_music') else None


def signature(master):
    editor = master.sequence_editor
    return json.dumps([
        master.render.fps, master.render.fps_base,
        [[s.name, s.type, s.frame_start, s.frame_final_start,
          s.frame_final_end, s.channel, s.mute,
          getattr(getattr(s, 'scene', None), 'name', None),
          getattr(getattr(s, 'sound', None), 'filepath', None),
          getattr(s, 'volume', None), getattr(s, 'sound_offset', None),
          getattr(s, 'frame_offset_start', None),
          getattr(s, 'frame_offset_end', None)] for s in editor.strips],
        [[c.number, c.mute] for c in editor.channels],
        [[s.name, s.frame_start, s.frame_end, s.render.fps, s.render.fps_base]
         for s in bpy.data.scenes if s.get('sb_shot')],
    ], sort_keys=True)


def sync_music(master=None):
    """Share Sound data and map master strip time into each shot's local time.

    Scene-strip volume is zero: the master owns its soundtrack, while generated
    shot strips are audible only when playing that shot independently.
    """
    global _signature
    master = master or master_scene()
    if not master or not master.sequence_editor:
        return []
    editor = master.sequence_editor
    channels = {c.number: c for c in editor.channels}
    muted = lambda strip: strip.mute or bool(channels.get(strip.channel) and channels[strip.channel].mute)
    sounds = [s for s in editor.strips if s.type == 'SOUND' and not muted(s)]
    # Decode once: independent seeks into compressed movie audio can otherwise
    # acquire different codec priming delays in the master and shot scenes.
    for source in sounds:
        source.sound.use_memory_cache = True
    clips = sorted((s for s in editor.strips if s.type == 'SCENE' and s.scene and s.scene.get('sb_shot') and not muted(s)), key=lambda s: (s.frame_final_start, -s.channel))
    fps = master.render.fps / master.render.fps_base
    first = {}
    for clip in clips:
        first.setdefault(clip.scene.name, clip)
    report = []
    for shot in (s for s in bpy.data.scenes if s.get('sb_shot')):
        clip = first.get(shot.name)
        sequence = shot.sequence_editor_create()
        existing = {s.get(MANAGED): s for s in sequence.strips if s.type == 'SOUND' and s.get(MANAGED)}
        keep = set()
        if clip:
            shot_fps = shot.render.fps / shot.render.fps_base
            if abs(shot_fps - fps) > 1e-6:
                raise ValueError('Synced shot music requires matching frame rates: ' + shot.name)
            # Camera picture only in the master; its own Sound strips play once.
            clip.scene_input = 'CAMERA'
            clip.volume = 0
            for source in sounds:
                key = clip.name + '/' + source.name
                delta = shot.frame_start - clip.frame_start
                left = max(shot.frame_start, source.frame_final_start + delta)
                right = min(shot.frame_end + 1, source.frame_final_end + delta)
                if right <= left:
                    continue
                target = existing.get(key)
                if target is None:
                    channel = max((s.channel for s in sequence.strips), default=0) + 1
                    target = sequence.strips.new_sound('Edit music · ' + source.name, bpy.path.abspath(source.sound.filepath), channel, int(source.frame_start + delta))
                    generated_sound = target.sound
                    target.sound = source.sound
                    if generated_sound != source.sound and generated_sound.users == 0:
                        bpy.data.sounds.remove(generated_sound)
                    target[MANAGED] = key
                target.sound = source.sound
                target.frame_offset_start = 0
                target.frame_offset_end = 0
                target.frame_start = source.frame_start + delta
                target.frame_final_start = int(left)
                target.frame_final_end = int(right)
                target.sound_offset = source.sound_offset
                target.volume = source.volume
                target.mute = False
                target.show_waveform = True
                keep.add(key)
                report.append({'shot': shot.name, 'masterClip': clip.name,
                               'sound': source.sound.filepath,
                               'frames': [target.frame_final_start, target.frame_final_end],
                               'sourceOffsetFrames': target.frame_offset_start,
                               'sharedSound': target.sound == source.sound})
            shot.sync_mode = 'AUDIO_SYNC'
            shot['sb_music_from_edit'] = clip.name
        for key, target in existing.items():
            if key not in keep:
                sequence.strips.remove(target)
    master.sync_mode = 'AUDIO_SYNC'
    _signature = signature(master)
    return report


def poll_music():
    master = master_scene()
    if master and master.sequence_editor:
        try:
            if signature(master) != _signature:
                sync_music(master)
        except Exception as error:
            print('Simple Blender music sync:', error)
    return 0.5


class SB_OT_SyncMusic(bpy.types.Operator):
    bl_idname = 'simple_blender.sync_music'
    bl_label = 'Sync Music from Master Edit'
    bl_description = 'Update each shot soundtrack from the master edit timing'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        try:
            result = sync_music()
            self.report({'INFO'}, 'Music synced to ' + str(len(result)) + ' shot tracks')
            return {'FINISHED'}
        except Exception as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}


def register():
    previous = getattr(bpy.types, 'SIMPLE_BLENDER_OT_sync_music', None)
    if previous:
        bpy.utils.unregister_class(previous)
    bpy.utils.register_class(SB_OT_SyncMusic)
    # Replace a previous file-local timer rather than leaving duplicate watchers.
    old = bpy.app.driver_namespace.get('simple_blender_music_timer')
    if old and bpy.app.timers.is_registered(old):
        bpy.app.timers.unregister(old)
    bpy.app.driver_namespace['simple_blender_music_timer'] = poll_music
    bpy.app.timers.register(poll_music, first_interval=0.5, persistent=True)
    sync_music()


if __name__ == '__main__':
    register()
