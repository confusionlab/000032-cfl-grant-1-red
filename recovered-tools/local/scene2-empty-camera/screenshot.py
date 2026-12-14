import asyncio,base64
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
async def main():
 p=StdioServerParameters(command='/Users/kihaahn/.local/share/blender-mcp-official/.venv/bin/blender-mcp')
 async with stdio_client(p) as (r,w):
  async with ClientSession(r,w) as s:
   await s.initialize()
   result=await s.call_tool('get_screenshot_of_window_as_image',{'size_limit_in_bytes':1500000})
   for c in result.content:
    if c.type=='image':
     path=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/local/scene2-empty-camera/blender-final.png');path.write_bytes(base64.b64decode(c.data));print(path)
    elif c.type=='text':print(c.text[:1200])
asyncio.run(main())
