"""Inventory option headings from the public O-2018.09 VCS help transcript.

Usage: python scripts/audit_command_catalog.py <plain-text-transcript>
The CSV describes parser coverage, not verified semantic compatibility.
"""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from pathlib import Path
import re


def classify(signature: str) -> tuple[str, str]:
    token = signature.split()[0]
    base = re.split(r"[=\[]", token)[0]
    if token.startswith(("+define+", "+incdir+")):
        return "PARTIAL", "Implemented subset; compiler/preprocessor conformance not established"
    if token == "+vcs+lic+wait":
        return "IGNORED", "Explicit no-op in IGNORED_FLAGS"
    if token.startswith("+"):
        return "PLUSARG_ONLY", "Stored as a user plusarg; requested tool behavior is not implemented"
    if base in ("-assert", "-debug_pp", "-debug_all", "-full64", "-kdb", "-Mupdate", "-ntb", "-ucli", "-sverilog"):
        return "IGNORED", "Bare token ignored; arguments/suboptions are not implemented"
    if base == "-P":
        return "CONFLICT", "VCS PLI table option is repurposed for a parameter assignment"
    if base in ("-f", "-F", "-l", "-o", "-R", "-timescale", "-vcd", "-gui", "-i", "-h"):
        return "PARTIAL", {
            "-f": "Filelist supported with different tokenization/path behavior",
            "-F": "Treated identically to -f",
            "-l": "Batch log exists; desktop output goes to its separate console",
            "-o": "Names launcher/snapshot, not a native compiled design",
            "-R": "Compile then run subset",
            "-timescale": "Unit multiplier, per-scope timing and precision not implemented correctly",
            "-vcd": "Minimal VCD writer, not complete dump task semantics",
            "-gui": "Native custom debugger, not full DVE/Verdi behavior",
            "-i": "Regex dumpfile extraction instead of UCLI/Tcl execution",
            "-h": "Help exists; documented -help alias not implemented",
        }[base]
    return "UNSUPPORTED", "No matching tool option handler"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transcript", type=Path)
    parser.add_argument("--output", type=Path, default=Path("docs/audit/command_catalog.csv"))
    args = parser.parse_args()
    rows = []
    section = ""
    for line in args.transcript.read_text(encoding="utf-8").splitlines():
        if line in ("Compile-Time Options", "Runtime Options",
                    "Options for Specifying How VCS Writes the VPD File",
                    "Options For Calling The vcd2vpd and vpd2vcd Utilities",
                    "Environment Variables"):
            section = line
        if section == "Environment Variables":
            break
        if section and re.match(r"^[+-][A-Za-z]", line):
            status, evidence = classify(line)
            rows.append(dict(section=section, signature=line, status=status, evidence=evidence))
    if not rows:
        raise ValueError("No option headings found; verify input transcript format")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=("section", "signature", "status", "evidence"))
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} option headings catalogued: {dict(Counter(row['status'] for row in rows))}")


if __name__ == "__main__":
    main()
