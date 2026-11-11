"""Thread-safe virtual SQ-5 workspace. No hardware adapter or network transport."""
import secrets
import threading

from hearing.sq5 import template
from .simulator import VirtualSQ5, CommandError


class SimulationSession:
    def __init__(self):
        profile = template()
        # Synthetic mapping only. It is never loaded into or exported as a physical patch.
        for row, name in zip(profile['patch'], ['Vocal', 'Bass', 'Keys', 'Drums']):
            row.update(label=f'{name} (virtual)', source=f'virtual:{name.lower()}',
                       tap='simulation_only', verified=True)
        profile['verification'] = 'partial'
        self.mixer = VirtualSQ5(profile)
        self.lock = threading.RLock()
        self.pending = None

    def state(self):
        with self.lock:
            return dict(simulation_only=True, hardware_writes_enabled=False,
                        revision=self.mixer.revision, stopped=self.mixer.stopped,
                        channels=[self.mixer.read_channel(c) for c in self.mixer.channels],
                        pending=self.pending, snapshots=list(self.mixer._snapshots),
                        audit=self.mixer.audit[-200:])

    def command(self, body):
        if not isinstance(body, dict): raise CommandError('Expected a JSON object')
        action = body.get('action')
        fields = {'arm': {'authorized'}, 'stop': set(),
                  'plan': {'channel', 'delta_db', 'expected_revision'},
                  'apply': {'plan_id', 'confirm'}, 'snapshot': set(),
                  'restore': {'snapshot_id', 'expected_revision', 'confirm'}}
        if not isinstance(action, str) or action not in fields:
            raise CommandError('Unsupported simulation action')
        if set(body) != fields[action] | {'action'}:
            raise CommandError('Unexpected or missing command fields')
        with self.lock:
            if action == 'stop':
                self.mixer.stop(); self.pending = None
            elif action == 'arm':
                self.mixer.arm(authorized=body['authorized']); self.pending = None
            elif action == 'plan':
                self.pending = None
                plan = self.mixer.plan_fader_delta(body['channel'], body['delta_db'],
                                                   expected_revision=body['expected_revision'])
                self.pending = dict(id=secrets.token_urlsafe(18), plan=plan)
            elif action == 'apply':
                if not self.pending or body['plan_id'] != self.pending['id']:
                    raise CommandError('Proposal expired; generate a new plan')
                self.mixer.apply(self.pending['plan'], confirm=body['confirm'])
                self.pending = None
            elif action == 'snapshot':
                if len(self.mixer._snapshots) >= 20:
                    raise CommandError('Session snapshot limit reached (20); export audit before restarting')
                self.mixer.snapshot()
            else:
                if type(body['expected_revision']) is not int or body['expected_revision'] != self.mixer.revision:
                    raise CommandError('Stale state revision; refresh before restoring')
                if not isinstance(body['snapshot_id'], str): raise CommandError('Invalid snapshot ID')
                self.mixer.restore(body['snapshot_id'], confirm=body['confirm'])
                self.pending = None
            self.mixer.audit[:] = self.mixer.audit[-200:]
            return self.state()
