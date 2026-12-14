import asyncio,json,sys
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
 params=StdioServerParameters(command='/Users/kihaahn/.local/share/blender-mcp-official/.venv/bin/blender-mcp',env={'BLENDER_MCP_HOST':'127.0.0.1','BLENDER_MCP_PORT':'9876','BLENDER_PATH':'/Applications/Blender/Blender.app/Contents/MacOS/Blender'})
 async with stdio_client(params) as (read,write):
  async with ClientSession(read,write) as session:
   init=await session.initialize()
   if sys.argv[1]=='list':
    response=await session.list_tools();data={'server':init.serverInfo.model_dump(),'tools':[{'name':t.name,'inputSchema':t.inputSchema} for t in response.tools]}
   else:
    request_path=Path(sys.argv[1])
    if request_path.suffix=='.json':
     request=json.loads(request_path.read_text());response=await session.call_tool(request['tool'],request['arguments'])
    else:response=await session.call_tool('execute_blender_code',{'code':request_path.read_text()})
    data=response.model_dump(mode='json')
   Path(sys.argv[2]).write_text(json.dumps(data,indent=2));print(json.dumps(data))
asyncio.run(main())
