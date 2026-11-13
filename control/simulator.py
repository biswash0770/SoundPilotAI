"""Local-only digital mixer command simulator. Never connects to any physical mixer.

Supported operation: bounded trim of virtual channel faders, with explicit
operator authorization, verified source map, CAS state revisions and audit log.
All speaker outputs are completely outside this simulator's control scope.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
import secrets
from pathlib import Path
from hearing.sq5 import validate_profile

class CommandError(ValueError):
    pass

@dataclass
class ChannelState:
    usb_channel: int
    label: str
    source: str | None
    patch_verified: bool
    fader_db: float = -20.0
    eq_low_db: float = 0.0
    eq_high_db: float = 0.0
    comp_threshold_db: float = 0.0

class VirtualSQ5:
    """Memory-only model. No MIDI/OSC/TCP code, no attached device access."""
    def __init__(self, patch_profile):
        validate_profile(patch_profile)
        self.channels = {r['usb_channel']: ChannelState(
            r['usb_channel'],r['label'],r.get('source'),r['verified'])
            for r in patch_profile['patch']}
        self.revision = 0
        self.stopped = True
        self.audit = []
        self._snapshots = {}

    def arm(self, *, authorized: bool):
        if authorized is not True:
            raise CommandError('Explicit operator authorization required')
        self.stopped = False
        self._log('simulation_arm', {})

    def stop(self):
        self.stopped = True
        self._log('stop_simulation', {})

    def snapshot(self):
        key = 'snapshot-'+secrets.token_hex(8)
        self._snapshots[key] = {ch: {p:getattr(s,p) for p in ('fader_db','eq_low_db','eq_high_db','comp_threshold_db')} for ch,s in self.channels.items()}
        self._log('snapshot', {'id': key})
        return key

    def plan_fader_delta(self, channel: int, delta_db: float, *, expected_revision: int):
        if self.stopped:
            raise CommandError('Simulation disarmed. No changes allowed')
        if type(channel) is not int or channel not in self.channels:
            raise CommandError('Unknown channel')
        state = self.channels[channel]
        if not state.patch_verified:
            raise CommandError('Channel mapping unverified; refuse to change')
        if type(expected_revision) is not int or expected_revision != self.revision:
            raise CommandError('Stale state revision; reread before acting')
        if not isinstance(delta_db, (int,float)) or isinstance(delta_db, bool) or not math.isfinite(delta_db):
            raise CommandError('Nonfinite or invalid delta')
        if abs(delta_db) > 3.0:
            raise CommandError('Per-action change limited to 3 dB')
        new = round(state.fader_db + delta_db, 2)
        if not -60 <= new <= 0:
            raise CommandError('Outside virtual fader safe range [-60, 0] dB')
        return {'action':'channel_fader_delta', 'channel':channel, 'label':state.label,
                'from_db':state.fader_db, 'to_db':new, 'delta_db':delta_db,
                'expected_revision':expected_revision, 'simulation_only':True}

    def apply(self, plan, *, confirm: bool):
        if confirm is not True:
            raise CommandError('Explicit confirmation required')
        if not isinstance(plan, dict) or plan.get('action') != 'channel_fader_delta':
            raise CommandError('Unsupported action')
        # Recompute all constraints; never trust previously supplied plan values.
        fresh = self.plan_fader_delta(plan.get('channel'), plan.get('delta_db'),
                                      expected_revision=plan.get('expected_revision'))
        if plan != fresh:
            raise CommandError('Plan mismatch; refusing changes')
        self.channels[fresh['channel']].fader_db = fresh['to_db']
        self.revision += 1
        self._log('apply_simulation_only', fresh)
        return self.read_channel(fresh['channel'])

    def restore(self, snapshot_id: str, *, confirm: bool):
        if self.stopped or confirm is not True:
            raise CommandError('Armed simulation and confirmation required')
        if snapshot_id not in self._snapshots:
            raise CommandError('Unknown snapshot')
        # This only restores memory state in the virtual mixer.
        for ch,values in self._snapshots[snapshot_id].items():
            for parameter,value in values.items():setattr(self.channels[ch],parameter,value)
        self.revision += 1
        self._log('restore_virtual_snapshot', {'id':snapshot_id})

    def read_channel(self, ch):
        s = self.channels[ch]
        return dict(channel=ch, label=s.label, source=s.source,
                    verified=s.patch_verified, fader_db=s.fader_db,
                    eq_low_db=s.eq_low_db,eq_high_db=s.eq_high_db,comp_threshold_db=s.comp_threshold_db,
                    revision=self.revision, simulation_only=True)

    def export_audit(self, path):
        Path(path).write_text(json.dumps(self.audit, indent=2), encoding='utf-8')

    def _log(self, event, payload):
        self.audit.append(dict(time_utc=datetime.now(timezone.utc).isoformat(),
                               event=event, revision=self.revision, details=payload))
