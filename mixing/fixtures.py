"""Generate an explicitly synthetic labeled benchmark without playing audio."""
import argparse
import json
from pathlib import Path
from hearing.fixtures import write_fixtures

EXPECTED={
    'clean':['SUSTAINED_TONE'],
    'silence':['NO_SIGNAL'],
    'clipped':['CLIPPING_PATTERN','SUSTAINED_TONE'],
    'hum50':['HUM_PATTERN','LOW_FREQUENCY_DOMINANCE','SUSTAINED_TONE'],
    'hum60':['HUM_PATTERN','LOW_FREQUENCY_DOMINANCE','SUSTAINED_TONE'],
    'noise':['NOISE_LIKE'],
    'feedback_like':['SUSTAINED_TONE','POSSIBLE_FEEDBACK'],
    'low_band':['LOW_FREQUENCY_DOMINANCE','SUSTAINED_TONE'],
    'harsh_band':['POSSIBLE_HARSHNESS'],
}

def generate(directory):
    root=Path(directory)
    if root.exists():raise FileExistsError('Choose a new fixture directory; existing files are preserved')
    write_fixtures(root)
    manifest=dict(schema='soundpilot.diagnostic-evaluation.v1',cases=[dict(id=name,path=name+'.wav',profile='unknown',origin='synthetic',expected_codes=codes) for name,codes in EXPECTED.items()])
    with (root/'manifest.json').open('x') as f:json.dump(manifest,f,indent=2)
    return root/'manifest.json'

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',required=True,type=Path);a=p.parse_args()
    try:print(generate(a.output))
    except (ValueError,OSError) as e:p.error(str(e))
if __name__=='__main__':main()
