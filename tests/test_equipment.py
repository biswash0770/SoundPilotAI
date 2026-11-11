import copy
import unittest
from equipment import load_catalog,load_venue,capability_report

class EquipmentTests(unittest.TestCase):
    def setUp(self):
        self.catalog=load_catalog()
        self.venue=load_venue('equipment/example-venue.json',self.catalog)
    def test_unique_catalog_ids(self):
        self.assertGreaterEqual(len(self.catalog['models']),20)
    def test_sq5_read_only(self):
        r=capability_report(self.venue,self.catalog)[0]
        self.assertEqual(r['status'],'read_only_development')
        self.assertFalse(r['allow_hardware_writes'])
    def test_reject_hardware_write(self):
        import tempfile,json,os
        p=copy.deepcopy(self.venue);p['automation']['hardware_writes_enabled']=True
        with tempfile.NamedTemporaryFile('w',suffix='.json',delete=False) as f:
            json.dump(p,f); name=f.name
        try:
            with self.assertRaises(ValueError):load_venue(name,self.catalog)
        finally:os.unlink(name)
    def test_reject_unverified_connection_control(self):
        import tempfile,json,os
        p=copy.deepcopy(self.venue)
        p['connections']=[{'from_device':'mixer-01','to_device':'mixer-01','verified':False,'control_enabled':True}]
        with tempfile.NamedTemporaryFile('w',suffix='.json',delete=False) as f:
            json.dump(p,f); name=f.name
        try:
            with self.assertRaises(ValueError):load_venue(name,self.catalog)
        finally:os.unlink(name)
