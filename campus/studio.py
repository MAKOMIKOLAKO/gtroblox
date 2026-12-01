"""Small MCP stdio client and Roblox Studio renderer; no SDK dependency.

Uses the same public, permission-gated Studio tools exposed to agent clients.
No local asset loading, uploads, publishing, or private engine capabilities.
"""
from __future__ import annotations
import base64
import json
import os
from pathlib import Path
import queue
import subprocess
import threading
import time


class MCPError(RuntimeError):
    pass


class StudioClient:
    def __init__(self, command: list[str], timeout=180):
        self.process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                                      text=True,encoding="utf-8",bufsize=1)
        self.responses=queue.Queue();self.next_id=0;self.timeout=timeout;self.tools={}
        threading.Thread(target=self._reader,daemon=True).start()
        self.request("initialize",{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"CampusToRoblox","version":"0.1.0"}})
        self.send({"jsonrpc":"2.0","method":"notifications/initialized"})
        self.tools={t["name"]:t for t in self.request("tools/list",{}).get("tools",[])}
        self.call("list_roblox_skills",{})

    @classmethod
    def from_config(cls,path:Path,server="Roblox_Studio"):
        if path.suffix==".toml":
            import tomllib
            config=tomllib.loads(path.read_text(encoding="utf-8"))
            servers=config.get("mcp_servers",{})
        else:
            config=json.loads(path.read_text(encoding="utf-8"))
            servers=config.get("mcpServers",config.get("servers",{}))
        entry=servers[server]
        if entry.get("env"):raise MCPError("Set MCP server environment in the calling shell; inline config environment is not executed")
        return cls([os.path.expandvars(entry["command"]),*[os.path.expandvars(a) for a in entry.get("args",[])]])

    def _reader(self):
        for line in self.process.stdout:
            try:self.responses.put(json.loads(line))
            except ValueError:continue
        self.responses.put({"error":{"message":"MCP server exited"}})

    def send(self,data):
        self.process.stdin.write(json.dumps(data,separators=(",",":"))+"\n")
        self.process.stdin.flush()

    def request(self,method,params):
        self.next_id+=1;request_id=self.next_id
        self.send({"jsonrpc":"2.0","id":request_id,"method":method,"params":params})
        deadline=time.monotonic()+self.timeout
        while True:
            try:response=self.responses.get(timeout=max(.01,deadline-time.monotonic()))
            except queue.Empty:raise MCPError(f"MCP request timed out: {method}") from None
            if "error" in response:raise MCPError(str(response["error"]))
            if response.get("id")==request_id:return response.get("result",{})
            if time.monotonic()>deadline:raise MCPError(f"MCP request timed out: {method}")

    def call(self,name,args):
        exact=next((n for n in self.tools if n==name or n.endswith("__"+name)),None)
        if not exact:raise MCPError(f"Studio tool unavailable: {name}")
        result=self.request("tools/call",{"name":exact,"arguments":args})
        if result.get("isError"):raise MCPError("; ".join(c.get("text","") for c in result.get("content",[])))
        return result

    @staticmethod
    def value(result):
        text="\n".join(c.get("text","") for c in result.get("content",[]) if c.get("type")=="text")
        try:return json.loads(text)
        except ValueError:return text

    def studios(self):
        value=self.value(self.call("list_roblox_studios",{}))
        return value.get("studios",[]) if isinstance(value,dict) else []

    def execute(self,studio_id,code,mode="Edit"):
        result=self.call("execute_luau",{"studio_id":studio_id,"datamodel_type":mode,"code":code})
        value=self.value(result)
        if isinstance(value,str) and ("Error:" in value or "lacking capability" in value):raise MCPError(value)
        return value

    def capture(self,studio_id,path,camera,target):
        arguments={"studio_id":studio_id,"capture_id":path.stem}
        if camera is not None:arguments["camera_position"]=camera
        if target is not None:arguments["look_at_position"]=target
        result=self.call("screen_capture",arguments)
        image=next((c for c in result.get("content",[]) if c.get("type")=="image"),None)
        if not image:raise MCPError("Studio returned no screenshot")
        path=path.with_suffix(".jpg" if image.get("mimeType")=="image/jpeg" else ".png")
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(base64.b64decode(image["data"]))
        return path

    def close(self):
        if self.process.poll() is None:
            self.process.stdin.close()
            try:self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:self.process.terminate()


def import_scene(client,studio_id,scene,replace=False):
    from .packing import batches
    if replace:
        client.execute(studio_id,"local m=workspace:FindFirstChild('CampusToRobloxPreview');if m then assert(m:GetAttribute('GeneratedBy')=='CampusToRoblox/0.1','Unrelated model');m:Destroy() end;return true")
    source=Path(__file__).with_name("importer.luau").read_text(encoding="utf-8")
    client.execute(studio_id,source)
    for index,batch in enumerate(batches(scene)):
        payload=json.dumps(batch,separators=(",",":"))
        client.execute(studio_id,"local d=game:GetService('HttpService'):JSONDecode([====["+payload+"]====]);_G.CampusImport(d);return #d.p")
        print(json.dumps({"event":"studio_import","batch":index+1,"parts":min((index+1)*1000,len(scene["parts"]))}),flush=True)
    client.execute(studio_id,"local l=game:GetService('Lighting');l.ClockTime=14;l.Brightness=2.5;l.GlobalShadows=true;l.Ambient=Color3.fromRGB(141,151,167);l.OutdoorAmbient=Color3.fromRGB(169,179,190);local a=l:FindFirstChildOfClass('Atmosphere');if a then a.Density=.12;a.Haze=.4 end;return true")
