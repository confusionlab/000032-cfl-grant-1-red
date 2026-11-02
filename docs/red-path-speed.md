# Red running path speed

In **SH020_Running**, select **SH020.Red.RunPath**, then open **Object
Properties → Custom Properties → Path Speed**.

- **1** restores the original travel speed.
- **2** travels twice as fast (the current setting).
- **0.5** travels at half speed; **0** holds at the route start.

The existing animated **Path Progress** remains unchanged. The Follow Path
driver multiplies it by Path Speed and clamps the result to 0–1. With the
current linear progress keys at frames 1 and 750, 2× reaches the end at frame
375.5, then holds there. Red's skeletal run cycle, actions, keys and timing are
unchanged, so travel speed can differ from the footfalls.

`tools/red_path_speed.py` provides `install(speed=2.0)` for the existing setup.
It changes the existing path driver and adds the custom property; it does not
save, install an add-on, or change any animation actions. It refuses an
unexpected driver rather than replacing artist edits. Keep a private save-copy
before applying it to another file. Creative `.blend` files and backups remain
in private Drive, outside Git.

The Blender regression runs against an isolated save-copy and compares path
positions, unchanged body poses at the same frames, and every action's keys and
handles at 0×, 0.5×, 1× and 2×. It never saves its input:

```powershell
& 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe' --background --factory-startup --disable-depsgraph-on-file-load 'PRIVATE_COPY.blend' --python-exit-code 1 --python tests/blender/red_path_speed.py -- 'REPOSITORY'
```

The fixture evaluates the real path, skeleton and parent chain in a temporary
scene, removing unrelated scenes/objects only in that unsaved background copy.
Animation fingerprints use bounded buffers, including dense mocap actions.

Verified on the Windows PC on 2026-11-02: all four speeds passed, including
fractional endpoint and hold checks; sampled local body pose error was zero,
and all action keys/handles matched. The live file was saved with Path Speed
**2.0** and independently reopened to verify the saved property and driver.
The current scene, frame, selection and active object were retained. The
pre-change private save-copy is under the blend file's **Path Speed Backups**
folder. `pnpm build` and all **70** `pnpm test` checks passed.
