import json
import threading
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import pytest
from hearing.service import MeasurementState,make_server
from integrations.sq5_offline_lab import rehearsal_report,validate_patch

@pytest.mark.parametrize('scenario,code',[('clipping','CLIPPING_PATTERN'),('hum','HUM_PATTERN'),('low_signal','VERY_QUIET'),('silence','NO_SIGNAL')])
def test_problem_cases_have_measured_evidence(scenario,code):
    r=rehearsal_report(scenario=scenario)
    assert code in [a['code'] for a in r['diagnostics']['alerts']]
    assert r['physical_writes_enabled'] is False
    assert all(a['evidence'] for a in r['diagnostics']['alerts'])

@pytest.mark.parametrize('profile',[[],{},None,True])
def test_malformed_profile_is_clear_validation_failure(profile):
    with pytest.raises(ValueError):validate_patch([dict(usb_input=1,source='A',profile=profile)])

def test_actual_authenticated_lab_isolated_from_capture_and_mixer():
    state=MeasurementState('demo_replay');server=make_server(state,port=0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
    def get(path):
        with urlopen(base+path) as r:return json.load(r)
    def post(body,token):
        request=Request(base+'/api/offline-lab',data=json.dumps(body).encode(),headers={'Origin':base,'Content-Type':'application/json','X-SoundPilot-Token':token})
        with urlopen(request) as r:return json.load(r)
    try:
        before=get('/api/simulation');capture=get('/api/state');token=before['csrf_token']
        with pytest.raises(HTTPError) as denied:post({'scenario':'baseline'},'bad')
        assert denied.value.code==403
        for body in [{'scenario':'invented'},{'scenario':'baseline','hardware_writes_enabled':True},{'scenario':[]}]:
            with pytest.raises(HTTPError) as invalid:post(body,token)
            assert invalid.value.code==400
        report=post({'scenario':'clipping'},token)
        assert report['input_kind']=='simulated' and not report['connected_to_mixer']
        assert get('/api/simulation')==before
        assert get('/api/state')['sequence']==capture['sequence']
        with urlopen(base+'/offline-lab.js') as response:assert response.status==200
    finally:server.shutdown();server.server_close();thread.join()
