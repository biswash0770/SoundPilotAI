import hashlib
import json
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from functools import partial
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import numpy as np
import pytest

from hearing.service import ROOT, MeasurementState, make_server, ui_origin


@pytest.mark.parametrize('origin', [
    'https://attacker.example', 'http://192.168.1.5:5500', 'http://127.0.0.1:5500/',
    'null', '*', 'http://localhost:5500/path', 'http://user@localhost:5500',
    'http://localhost:5500?query=yes', 'http://localhost:5500#fragment',
])
def test_only_exact_explicit_loopback_ui_origins_are_accepted(origin):
    with pytest.raises(ValueError): ui_origin(origin)


def test_default_entrypoint_and_preserved_original_tools():
    assert b'url=app.html' in (ROOT/'index.html').read_bytes()
    original = (ROOT/'original-tools.html').read_bytes()
    assert hashlib.sha1(b'blob '+str(len(original)).encode()+b'\0'+original).hexdigest() == 'd368d6591b6fe07f14cdbbb7e1c6e8f2748ee556'


def test_two_origin_live_server_flow_with_preflight_and_guarded_virtual_changes():
    class StaticHandler(SimpleHTTPRequestHandler):
        def log_message(self, *_): pass
    static = ThreadingHTTPServer(('127.0.0.1',0), partial(StaticHandler,directory=str(ROOT)))
    ui = f'http://127.0.0.1:{static.server_port}'
    measurements = MeasurementState('demo_replay');measurements.publish(np.zeros((256,4)),48000)
    backend = make_server(measurements, port=0, ui_origins=[ui])
    api = f'http://127.0.0.1:{backend.server_port}'
    threads = [threading.Thread(target=s.serve_forever,daemon=True) for s in (static,backend)]
    for t in threads:t.start()
    try:
        with urlopen(ui+'/index.html') as r: assert b'url=app.html' in r.read()
        with urlopen(ui+'/app.html') as r:
            page = r.read();assert b'connection.js' in page and b'Mixer Control' in page
        for asset,mime in [('console.css','text/css'),('console-view.js','text/javascript'),('assets/fonts/Inter-400.ttf','font/ttf'),('assets/design/status-readonly.svg','image/svg+xml')]:
            with urlopen(api+'/'+asset) as response:
                assert response.headers['Content-Type'].startswith(mime)
                assert response.read()==(ROOT/asset).read_bytes()
        with pytest.raises(HTTPError) as rejected_asset:
            urlopen(api+'/assets/fonts/../../launcher.py')
        assert rejected_asset.value.code==404
        with urlopen(Request(api+'/api/state',headers={'Origin':ui,'Sec-Fetch-Site':'cross-site'})) as r:
            assert r.headers['Access-Control-Allow-Origin']==ui
            assert r.headers['Vary']=='Origin'
            assert len(json.load(r)['measurement']['channels'])==4
        with urlopen(Request(api+'/api/simulation',headers={'Origin':ui})) as r:
            token=json.load(r)['csrf_token']
        headers={'Origin':ui,'Access-Control-Request-Method':'POST',
                 'Access-Control-Request-Headers':'content-type,x-soundpilot-token'}
        with urlopen(Request(api+'/api/simulation',headers=headers,method='OPTIONS')) as r:
            assert r.status==204 and r.headers['Access-Control-Allow-Origin']==ui
            assert r.headers['Access-Control-Allow-Methods']=='POST'
            assert not r.headers.get('Access-Control-Allow-Credentials')
        request=Request(api+'/api/simulation',data=json.dumps({'action':'arm','authorized':True}).encode(),
                        headers={'Origin':ui,'Content-Type':'application/json','X-SoundPilot-Token':token})
        with urlopen(request) as r:
            s=json.load(r);assert not s['stopped'] and not s['hardware_writes_enabled']
        with pytest.raises(HTTPError) as error:
            urlopen(Request(api+'/api/state',headers={'Origin':'http://localhost:12345'}))
        assert error.value.code==403 and not error.value.headers.get('Access-Control-Allow-Origin')
        bad=dict(headers,**{'Access-Control-Request-Headers':'authorization'})
        with pytest.raises(HTTPError) as error:
            urlopen(Request(api+'/api/simulation',headers=bad,method='OPTIONS'))
        assert error.value.code==403
    finally:
        for s in (static,backend):s.shutdown();s.server_close()
        for t in threads:t.join(timeout=2)
