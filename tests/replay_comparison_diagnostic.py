"""Replay the previous diagnostic in its normal arm on a frozen commit."""
import argparse
import importlib.util
from pathlib import Path
import subprocess

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--original-checkout', type=Path, required=True)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.original_checkout.resolve()
    harness_path = root / 'research/rc046_20261211/recommendation_oracle_experiment.py'
    spec = importlib.util.spec_from_file_location('recommendation_oracle_experiment', harness_path)
    harness = importlib.util.module_from_spec(spec)
    import sys
    sys.modules[spec.name] = harness
    spec.loader.exec_module(harness)
    harness.TARGET = subprocess.check_output(
        ['git','rev-parse',args.commit],cwd=root,text=True).strip()
    harness.run(args.output.resolve(),('A',),tuple(harness.CASES))
