"""Emit a synthetic JUnit result to exercise the evidence CLI. No Android runs."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--report", required=True, type=Path)
args = parser.parse_args()
args.report.parent.mkdir(parents=True, exist_ok=True)
args.report.write_text(
    '<testsuite tests="1" failures="0" errors="0">'
    '<testcase classname="DemoSearchTest" name="backKeepsQuery"/>'
    '</testsuite>\n', encoding="utf-8")
print("Synthetic fixture completed. No Android behavior was tested.")
