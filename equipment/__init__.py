"""Equipment catalog and venue inventory validation; no hardware writes."""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path(__file__).parent


def load_catalog(path=ROOT / 'catalog.json'):
    obj = json.loads(Path(path).read_text(encoding='utf-8'))
    if obj.get('schema') != 'soundpilot.equipment.catalog.v1':
        raise ValueError('Unknown equipment catalog schema')
    ids = [item['id'] for item in obj['models']]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate catalog model ids')
    return obj


def load_venue(path, catalog=None):
    obj = json.loads(Path(path).read_text(encoding='utf-8'))
    if obj.get('schema') != 'soundpilot.venue.v1':
        raise ValueError('Unknown venue schema')
    catalog = catalog or load_catalog()
    known = {x['id'] for x in catalog['models']}
    devices = obj.get('devices', [])
    names = [d['id'] for d in devices]
    if not all(isinstance(name,str) and name.strip() for name in names) or len(names)!=len(set(names)):
        raise ValueError('Each installed device requires a distinct nonempty id')
    if any(d.get('catalog_id') not in known for d in devices):
        raise ValueError('Unknown catalog model: add an explicit unverified model entry first')
    if obj.get('mixer_device_id') is not None and obj['mixer_device_id'] not in names:
        raise ValueError('Selected mixer not found in installed devices')
    for link in obj.get('connections',[]):
        if link.get('from_device') not in names or link.get('to_device') not in names:
            raise ValueError('Connection references unknown equipment')
        if not link.get('verified',False) and link.get('control_enabled',False):
            raise ValueError('Cannot enable controls over unverified connections')
    if obj.get('automation',{}).get('hardware_writes_enabled'):
        raise ValueError('Hardware writes disabled in this development release')
    return obj


def capability_report(venue, catalog=None):
    catalog=catalog or load_catalog()
    mapping={m['id']:m for m in catalog['models']}
    return [{'device_id':d['id'], 'name':mapping[d['catalog_id']]['brand']+' '+mapping[d['catalog_id']]['model'],
             'status':mapping[d['catalog_id']]['integration_status'],
             'hardware_verified':d.get('verified_on_site') is True,
             'allow_hardware_writes':False} for d in venue['devices']]
