import json
import socket
import threading
import pytest
from hearing.sq5 import template,validate_profile,labels_for,observed_tcp


def test_template_all_unverified():
    p=validate_profile(template())
    assert len(p['patch'])==32
    assert labels_for(p,2)==['UNVERIFIED USB 1','UNVERIFIED USB 2']


def test_verified_patch_label_requires_source_and_tap():
    p=template();p['patch'][0]['verified']=True
    with pytest.raises(ValueError): validate_profile(p)
    p['patch'][0].update(source='Local In 1',tap='post_preamp_tie_line',label='Lead Vocal')
    validate_profile(p)
    assert labels_for(p,2)==['Lead Vocal','UNVERIFIED USB 2']


def test_cannot_claim_verified_all_with_missing():
    p=template();p['verification']='operator_verified'
    with pytest.raises(ValueError): validate_profile(p)


def test_reject_duplicate_channels():
    p=template();p['patch'][1]['usb_channel']=1
    with pytest.raises(ValueError): validate_profile(p)


def test_private_network_only():
    with pytest.raises(ValueError): observed_tcp('8.8.8.8')
    with pytest.raises(ValueError): observed_tcp('some-host.invalid')


def test_receive_only_socket(monkeypatch):
    class FakeSocket:
        def __init__(self):self.sent=[];self.n=0
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def settimeout(self,t):pass
        def recv(self,n):
            self.n+=1
            return b'\xb0\x63\x00' if self.n==1 else b''
        def send(self,*args):raise AssertionError('must not transmit')
        def sendall(self,*args):raise AssertionError('must not transmit')
    monkeypatch.setattr(socket,'create_connection',lambda *args,**kw: FakeSocket())
    report=observed_tcp('192.168.1.50', duration=.1)
    assert report['commands_sent']==0 and report['bytes_received']==3
    assert not report['full_mixer_state_available']
