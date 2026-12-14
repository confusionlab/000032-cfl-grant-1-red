import asyncio,base64
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
async def main():
 p=StdioServerParameters(command='/Users/kihaahn/.local/share/blender-mcp-official/.venv/bin/blender-mcp')
 async with stdio_client(p) as (r,w):
  async with ClientSession(r,w) as client:
   await client.initialize()
   for name in ['Exit','Dance','Running']:
    code="""import bpy
s=bpy.data.scenes[SCENE];bpy.context.window.scene=s;bpy.context.view_layer.update()
o=(bpy.data.objects['Running.Crowd.CameraPopulation'] if s.name=='Running' else bpy.data.objects['Exit.Crowd.AuthoredLayout'] if s.name=='Exit' else next(o for o in s.objects if o.get('sb_source_id')=='red.mesh'))
for selected in bpy.context.selected_objects:selected.select_set(False)
o.select_set(True);bpy.context.view_layer.objects.active=o
for a in bpy.context.screen.areas:
 if a.type=='PROPERTIES':
  a.spaces.active.pin_id=None
  try:a.spaces.active.context='MODIFIER' if s.name!='Dance' else 'OBJECT'
  except TypeError:pass
 if a.type=='VIEW_3D' and a.spaces.active.region_3d.view_perspective=='CAMERA':a.spaces.active.region_3d.view_perspective='CAMERA'
 a.tag_redraw()
bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=2)
result={'scene':s.name,'selected':o.name,'camera':s.camera.name}
""".replace('SCENE',repr(name))
    response=await client.call_tool('execute_blender_code',{'code':code});data=response.model_dump(mode='json');status=data.get('structuredContent')
    if status and status.get('status')=='error':raise RuntimeError(status)
    await asyncio.sleep(1.0)
    await client.call_tool('execute_blender_code',{'code':"import bpy\nfor a in bpy.context.screen.areas:\n if a.type=='PROPERTIES':\n  try:a.spaces.active.context='OBJECT' if bpy.context.scene.name=='Dance' else 'MODIFIER'\n  except TypeError:pass\nbpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=2)\nresult={'scene':bpy.context.scene.name,'selected':bpy.context.active_object.name if bpy.context.active_object else None}"})
    await asyncio.sleep(.5)
    shot=await client.call_tool('get_screenshot_of_window_as_image',{'size_limit_in_bytes':1500000})
    for content in shot.content:
     if content.type=='image':
      path=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/local/scene-layout')/(name.lower()+'.png');path.write_bytes(base64.b64decode(content.data));print(str(path))
     elif content.type=='text':print(content.text[:1000])
asyncio.run(main())
