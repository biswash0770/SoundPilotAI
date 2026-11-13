"""Local stdio MCP mock. Static fixture input only; no HTTP/control or cloud dependency."""
import json
import sys
from pathlib import Path

TOOLS=[dict(name='soundpilot_status',description='Read a sanitized local status fixture; does not start any workflow.',inputSchema={'type':'object','properties':{},'additionalProperties':False},annotations=dict(readOnlyHint=True,destructiveHint=False,openWorldHint=False)),dict(name='soundpilot_setup_summary',description='Read a sanitized setup summary fixture; physical control is unavailable.',inputSchema={'type':'object','properties':{},'additionalProperties':False},annotations=dict(readOnlyHint=True,destructiveHint=False,openWorldHint=False))]

def dispatch(message,fixture):
    key=message.get('id');method=message.get('method');params=message.get('params',{})
    def result(v):return dict(jsonrpc='2.0',id=key,result=v)
    if method=='notifications/initialized':return None
    if method=='initialize':return result(dict(protocolVersion='2025-03-26',capabilities={'tools':{}},serverInfo={'name':'SoundPilot local read-only mock','version':'0.9.0'}))
    if method=='ping':return result({})
    if method=='tools/list':return result({'tools':TOOLS})
    if method=='tools/call':
        if not isinstance(params,dict) or params.get('name')not in {t['name'] for t in TOOLS} or params.get('arguments',{})!={}:return dict(jsonrpc='2.0',id=key,error=dict(code=-32602,message='Only explicitly listed read-only fixture tools with empty arguments are allowed'))
        name=params['name'];data=fixture.get('status',{}) if name=='soundpilot_status' else fixture.get('setup_summary',{})
        return result(dict(content=[dict(type='text',text=json.dumps(dict(mock=True,hardware_writes_enabled=False,data=data),allow_nan=False))]))
    return dict(jsonrpc='2.0',id=key,error=dict(code=-32601,message='Method not available; no control tools exist'))

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--fixture',type=Path);a=p.parse_args()
    fixture={'status':{'mode':'read_only_mock'},'setup_summary':{'status':'unverified'}}
    if a.fixture:
        if a.fixture.stat().st_size>100000:p.error('Fixture exceeds 100 KB')
        fixture=json.loads(a.fixture.read_text())
        if not isinstance(fixture,dict) or set(fixture)-{'status','setup_summary'}:p.error('Use a sanitized object containing status/setup_summary only')
    while line:=sys.stdin.readline(10001):
        try:
            if len(line)>10000:raise ValueError('Message exceeds 10 KB')
            message=json.loads(line)
            if not isinstance(message,dict) or message.get('jsonrpc')!='2.0':raise ValueError('Invalid JSON-RPC request')
            response=dispatch(message,fixture)
        except (ValueError,TypeError) as e:response=dict(jsonrpc='2.0',id=None,error=dict(code=-32700,message=str(e)))
        if response is not None:print(json.dumps(response,allow_nan=False),flush=True)
if __name__=='__main__':main()
