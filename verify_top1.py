"""
Verify mutation_01_01 (Top1, IR=2.114) — extract actual predictions + stock positions.
Uses the exact workspace and Qlib recorder artifacts.
"""
import multiprocessing
multiprocessing.set_start_method('fork', force=True)

import os, sys, warnings
warnings.filterwarnings('ignore')
os.environ['OMP_NUM_THREADS'] = '1'

# Must change to workspace dir so Qlib finds mlruns
ws = '/Users/hanguyen/AlphaAgent/QuantaAlpha-main/git_ignore_folder/RD-Agent_workspace/7179daecdc024a23b751c9ce08a55126'
os.chdir(ws)

import qlib
from qlib.config import REG_CN
qlib.init(provider_uri=os.path.expanduser("~/.qlib/qlib_data/vn_data"), region=REG_CN)

import pandas as pd
import numpy as np
from qlib.workflow import R

# Find the latest recorder
experiments = R.list_experiments()
latest_recorder = None
for experiment in experiments:
    recorders = R.list_recorders(experiment_name=experiment)
    for recorder_id in recorders:
        if recorder_id is not None:
            recorder = R.get_recorder(recorder_id=recorder_id, experiment_name=experiment)
            end_time = recorder.info.get("end_time")
            if end_time is not None:
                if latest_recorder is None or end_time > latest_recorder.info["end_time"]:
                    latest_recorder = recorder

if latest_recorder is None:
    print("No recorder found!")
    sys.exit(1)

print(f"Recorder: {latest_recorder.info['id']}")
print(f"Artifacts: {latest_recorder.list_artifacts()}")

# Load prediction (signal)
try:
    pred = latest_recorder.load_object("pred.pkl")
    print(f"\npred.pkl: type={type(pred).__name__}")
    if hasattr(pred, 'shape'):
        print(f"  shape={pred.shape}")
    if hasattr(pred, 'index'):
        print(f"  index names={pred.index.names}")
        print(f"  date range: {pred.index.get_level_values(0).min()} to {pred.index.get_level_values(0).max()}")
        if pred.index.nlevels > 1:
            print(f"  instruments: {pred.index.get_level_values(1).nunique()}")
    print(f"  sample:\n{pred.head(10)}")
except Exception as e:
    print(f"pred.pkl not found: {e}")

# Load indicator report (has stock-level positions)
for artifact_name in ['portfolio_analysis/indicator_normal_1day.pkl',
                       'portfolio_analysis/indicators_normal_1day.pkl',
                       'portfolio_analysis/report_normal_1day.pkl']:
    try:
        data = latest_recorder.load_object(artifact_name)
        print(f"\n{artifact_name}: type={type(data).__name__}")
        if isinstance(data, dict):
            print(f"  keys: {list(data.keys())[:10]}")
            for k, v in list(data.items())[:3]:
                print(f"  {k}: {type(v).__name__}")
                if isinstance(v, pd.DataFrame):
                    print(f"    shape={v.shape}, cols={v.columns.tolist()[:10]}")
                    print(f"    sample:\n{v.head(3)}")
                elif isinstance(v, pd.Series):
                    print(f"    shape={v.shape}")
                    print(f"    sample:\n{v.head(3)}")
        elif isinstance(data, pd.DataFrame):
            print(f"  shape={data.shape}, cols={data.columns.tolist()[:10]}")
            print(f"  sample:\n{data.head(3)}")
    except Exception as e:
        print(f"{artifact_name}: {e}")

# Try sig_analysis artifacts
for name in ['sig_analysis/ic.pkl', 'sig_analysis/ric.pkl']:
    try:
        data = latest_recorder.load_object(name)
        print(f"\n{name}: type={type(data).__name__}, shape={data.shape if hasattr(data, 'shape') else 'N/A'}")
    except:
        pass
