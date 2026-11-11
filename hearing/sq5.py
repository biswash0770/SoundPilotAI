"""SQ-5 integration primitives: operator-verified USB patch + strictly passive MIDI TCP observer.

No mixer-change commands or even MIDI queries are sent in this module.
A successful TCP connect is not proof the console is an SQ-5, or that state is complete.
"""
from __future__ import annotations
import ipaddress
import json
from pathlib import Path
import socket
import time

MIDI_TCP_PORT = 51325
SAMPLE_RATES = (48000, 96000)


def template():
    """Blank verified-by-operator map; intentionally DO NOT assume console's live patch."""
    return {
        'schema': 'soundpilot.sq5.patch.v1', 'mixer': 'Allen & Heath SQ-5',
        'verification': 'unverified', 'sample_rate_hz': 96000,
        'usb_input_channels': 32,
        'notes': 'USB output channels FROM SQ to computer; NOT SQ USB inputs for playback. Edit according to the SQ I/O > USB patch screen. A preamp tie line differs from a post-processing direct out.',
        'patch': [
            {'usb_channel': i, 'label': f'Unverified USB {i}',
             'source': None, 'tap': None, 'verified': False}
            for i in range(1, 33)
        ]
    }


def validate_profile(p):
    if p.get('schema') != 'soundpilot.sq5.patch.v1' or p.get('mixer') != 'Allen & Heath SQ-5':
        raise ValueError('Not an SQ-5 patch profile')
    if p.get('sample_rate_hz') not in SAMPLE_RATES:
        raise ValueError('SQ-5 USB sample rate must be 48000 or 96000')
    if p.get('usb_input_channels') != 32:
        raise ValueError('SQ-5 USB capture mapping must describe 32 incoming computer channels')
    records = p.get('patch')
    if not isinstance(records, list) or len(records) != 32:
        raise ValueError('Patch must contain exactly 32 channel descriptions')
    seen = set()
    for item in records:
        ch = item.get('usb_channel')
        if not isinstance(ch, int) or isinstance(ch, bool) or not 1 <= ch <= 32 or ch in seen:
            raise ValueError('Invalid or repeated USB channel number')
        seen.add(ch)
        if not isinstance(item.get('label'), str) or not item['label'].strip():
            raise ValueError('Every channel needs a nonempty display label')
        if item.get('verified') is not True and item.get('verified') is not False:
            raise ValueError('verified must be a boolean')
        if item['verified'] and (not item.get('source') or not item.get('tap')):
            raise ValueError('Verified channels require recorded source and tap')
    if seen != set(range(1,33)):
        raise ValueError('Missing USB channels')
    if p.get('verification') not in ('unverified', 'partial', 'operator_verified'):
        raise ValueError('Invalid verification label')
    if p['verification'] == 'operator_verified' and not all(x['verified'] for x in records):
        raise ValueError('Cannot claim all verified when a channel is unverified')
    return p


def load_profile(path):
    return validate_profile(json.loads(Path(path).read_text(encoding='utf-8')))


def labels_for(profile, channels):
    if not 1 <= channels <= 32: raise ValueError('SQ-5 supports at most 32 USB capture channels')
    indexed = {x['usb_channel']: x for x in profile['patch']}
    return [indexed[i]['label'] if indexed[i]['verified'] else f'UNVERIFIED USB {i}' for i in range(1, channels+1)]


def observed_tcp(host, *, duration=5.0, timeout=2.0, max_bytes=65536):
    """Connect TCP and read bytes only; never send a MIDI get/query or write.

    This can reveal unsolicited traffic, but cannot create a full console snapshot.
    Does not try to parse arbitrary TCP packets as aligned MIDI messages.
    """
    if duration <= 0 or duration > 120: raise ValueError('Duration must be 0 < seconds <= 120')
    if not 0 < max_bytes <= 1000000: raise ValueError('Invalid byte cap')
    try:
        ip = ipaddress.ip_address(host)
        if not ip.is_private: raise ValueError('Only private LAN mixer addresses are allowed')
    except ValueError as exc:
        raise ValueError('Enter a numeric private LAN IP address for the SQ-5') from exc
    report = {'target': str(ip), 'port': MIDI_TCP_PORT, 'mode': 'passive_read_only',
              'commands_sent': 0, 'connected': False, 'bytes_received': 0,
              'raw_preview_hex': '', 'verified_mixer_identity': False,
              'full_mixer_state_available': False}
    with socket.create_connection((str(ip), MIDI_TCP_PORT), timeout=timeout) as conn:
        report['connected'] = True
        conn.settimeout(0.2)
        stop = time.monotonic() + duration
        preview = bytearray()
        while time.monotonic() < stop and report['bytes_received'] < max_bytes:
            try: chunk = conn.recv(min(4096, max_bytes-report['bytes_received']))
            except socket.timeout: continue
            if not chunk: break
            report['bytes_received'] += len(chunk)
            if len(preview) < 128: preview.extend(chunk[:128-len(preview)])
        report['raw_preview_hex'] = preview.hex(' ')
    report['note'] = ('TCP connectivity does not authenticate the device or query current settings. '
                      'No received bytes may be normal; this observer cannot infer routing, mutes, or levels.')
    return report
