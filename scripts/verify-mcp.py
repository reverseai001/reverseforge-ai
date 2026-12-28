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
from reverseforge import mcp_server,notes

async def check(mode,ident,env,want):
    server=StdioServerParameters(command=sys.executable,args=["-m","reverseforge.cli","mcp-serve"],env=env)
    async with Client(stdio_client(server),mode=mode) as c:
        tools=(await c.list_tools()).tools;assert [x.name for x in tools]==want,tools
        r=await c.call_tool("search",{"project":ident,"text":"540"});assert not r.is_error and "F0002" in r.content[0].text,r
        if "state" in want:
            for name in ("state","files","jobs","results","workers"):r=await c.call_tool(name,{"project":ident});assert not r.is_error and json.loads(r.content[0].text),r
        r=await c.call_tool("show",{"project":"not-allowed","ident":"F0001"});assert r.is_error,r
        print("ok",mode,c.protocol_version,json.dumps(len(tools)))

def main():
    case=t.McpTests("test_questions");case.setUp()
    try:
        env={**os.environ,"PYTHONPATH":str(REPO)};names=list(mcp_server.TOOLS)
        # Only what the owner allowed and what has something to answer is listed.
        for types,data,noted in ((),False,False),(("inspect",),False,False),((),True,False),(("inspect",),True,True):
            can={"queries",*(["jobs"] if types else []),*(["data"] if data else []),*(["notes"] if noted else [])};want=[n for n in names if n=="projects" or can&set(mcp_server.TOOLS[n]["of"])]
            if noted:notes.add(case.p,"decision","Keep alpha")
            case.g.allow(case.p,types=types,data=data,authorized=True)
            for mode in ("auto","legacy"):asyncio.run(asyncio.wait_for(check(mode,case.id,env,want),60))
    finally:case.doCleanups()
    print("MCP_OK")

if __name__=="__main__":main()
