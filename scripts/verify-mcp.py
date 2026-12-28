"""Check the MCP server with the official Python client, in both protocol eras. Needs: pip install mcp==2.4.1"""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
REPO=Path(__file__).resolve().parents[1];sys.path[:0]=[str(REPO),str(REPO/"tests")]
import test_v301 as t
from mcp import Client,StdioServerParameters
from mcp.client.stdio import stdio_client
from reverseforge import mcp_server

async def check(mode,ident,env):
    server=StdioServerParameters(command=sys.executable,args=["-m","reverseforge.cli","mcp-serve"],env=env)
    async with Client(stdio_client(server),mode=mode) as c:
        tools=(await c.list_tools()).tools;assert [x.name for x in tools]==list(mcp_server.TOOLS),tools
        r=await c.call_tool("search",{"project":ident,"text":"540"});assert not r.is_error and "F0002" in r.content[0].text,r
        r=await c.call_tool("show",{"project":"not-allowed","ident":"F0001"});assert r.is_error,r
        print("ok",mode,c.protocol_version,json.dumps(len(tools)))

def main():
    case=t.McpTests("test_questions");case.setUp()
    try:
        case.g.allow(case.p,authorized=True);env={**os.environ,"PYTHONPATH":str(REPO)}
        for mode in ("auto","legacy"):asyncio.run(asyncio.wait_for(check(mode,case.id,env),60))
    finally:case.doCleanups()
    print("MCP_OK")

if __name__=="__main__":main()
