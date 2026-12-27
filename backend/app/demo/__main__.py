"""Print the synthetic dataset as JSON. See fixtures/synthetic/README.md."""

import argparse
import sys
from datetime import date

from app.demo.generator import DEFAULT_COUNT, DEFAULT_SEED, generate_dataset

parser = argparse.ArgumentParser(prog="python -m app.demo")
parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
parser.add_argument("--date", type=date.fromisoformat, default=date(2026, 12, 27))
parser.add_argument("--count", type=int, default=DEFAULT_COUNT)
args = parser.parse_args()
dataset = generate_dataset(args.seed, args.date, args.count)
sys.stdout.write(dataset.model_dump_json(indent=2) + "\n")
