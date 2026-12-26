import unittest,hashlib
from pathlib import Path
from continuity.temporal_evidence import qualify_workflow_closure, process_with_temporal_evidence
from continuity.schema import validate_events, load_saint_jude
import pandas as pd

class TemporalExtensionTests(unittest.TestCase):
    def test_vendor_unchanged_and_closure_unknown(self):
        root=Path(__file__).resolve().parents[1]
        self.assertEqual(hashlib.sha256((root/"vendor/saint_jude/jude_core.py").read_bytes()).hexdigest(),"a5d9e764d1bf759cc166c6eb77ebbaa3d661aa1c88c67d5c1f99d99027c0920c")
        self.assertEqual(qualify_workflow_closure([0,1],[0,1],None,1),"unknown")
    def test_observation_gap(self):
        core,_=load_saint_jude()
        rows=[]
        for h in range(12):
            if h==9:continue
            rows.append(dict(case_id="synthetic",timestamp=f"2020-01-01T{h:02}:00:00",event_type="note",effort_points=10,uncertainty_points=2,po_flag=0,nc_flag=0,tc_flag=0,ld_flag=0,qw_flag=0,free_text="catalog review"))
        t,_=process_with_temporal_evidence(core,validate_events(pd.DataFrame(rows)),core.JudeConfig())
        self.assertEqual(t.loc[t.bin_start.dt.hour==9,"trajectory_state"].iloc[0],"unknown_gap")
        self.assertTrue((t.closure_state=="unknown").all())
