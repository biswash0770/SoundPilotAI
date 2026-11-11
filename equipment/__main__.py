"""Print configured equipment and conservative integration support."""
import argparse, json
from . import load_catalog, load_venue, capability_report

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--venue',default='equipment/example-venue.json')
    p.add_argument('--catalog',action='store_true')
    a=p.parse_args()
    cat=load_catalog()
    if a.catalog:
        print(json.dumps(cat['models'],indent=2))
    else:
        print(json.dumps(capability_report(load_venue(a.venue,cat),cat),indent=2))
if __name__=='__main__':main()
