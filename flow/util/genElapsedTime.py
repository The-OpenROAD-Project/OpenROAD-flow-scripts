#!/usr/bin/env python3

import argparse
import hashlib
import pathlib
import os
import re
import sys

# Primary data artifacts first, then derived artifacts and SDC.
RESULT_EXTS = [".v", ".rtlil", ".odb", ".def", ".spef", ".gds", ".sdc"]

# Match anywhere in the line so RUN_CMD prefixes are ignored; hours are
# optional and fractional seconds are kept only for the CPU/elapsed ratio.
ELAPSED_RE = re.compile(r"Elapsed time: (?:(\d+):)?(\d+):(\d+)(\.\d+)?\[h:\]min:sec")

CPU_RE = re.compile(r"CPU time: user (\d+(?:\.\d+)?) sys (\d+(?:\.\d+)?)")


def get_hashes(f):
    """Return [(ext, sha1), ...] for every result file alongside log
    `f` whose extension is in RESULT_EXTS.  A yosys stage typically
    produces both `.v` and `.sdc`; a floorplan/route stage produces
    `.odb` (and often `.sdc`); the canonicalize stage produces
    `.rtlil`.  Hashing each separately makes "the netlist changed"
    distinguishable from "the SDC changed" in the elapsed-time table
    used to triage divergent local vs CI builds.

    Falls back to a single ("", "N/A") entry when no result file
    exists so the caller always emits at least one row per stage.
    """
    results = []
    for ext in RESULT_EXTS:
        result_file = pathlib.Path(
            str(f).replace("logs/", "results/").replace(".log", ext)
        )
        if result_file.exists():
            hasher = hashlib.sha1()
            with open(result_file, "rb") as rf:
                while True:
                    chunk = rf.read(16 * 1024 * 1024)
                    if not chunk:
                        break
                    hasher.update(chunk)
            results.append((ext, hasher.hexdigest()))
    if not results:
        results.append(("", "N/A"))
    return results


def print_log_dir_times(logdir, args):
    first = True
    totalElapsed = 0
    totalCpu = 0.0
    # Elapsed time of only the steps that report CPU time, so the total
    # CPU/elapsed ratio isn't diluted by steps without it.
    totalCpuElapsed = 0.0
    total_max_memory = 0
    if not args.match:
        print(logdir)

    for f in sorted(pathlib.Path(logdir).glob("**/*.log")):
        # kepler-formal's own logs; its timing is in ${step}_lec/_sec.log
        if any(x in str(f) for x in ["eqy_output", "_lec_check", "_sec_check"]):
            continue
        stem = os.path.splitext(os.path.basename(str(f)))[0]
        if args.match and args.match != stem:
            continue
        with open(str(f)) as logfile:
            found = False
            for line in logfile:
                elapsedTime = None
                elapsedFraction = 0.0
                cpuTime = None
                peak_memory = None

                if "Elapsed time" in line:
                    found = True
                    timeMatch = ELAPSED_RE.search(line)
                    if timeMatch:
                        hours, minutes, seconds, fraction = timeMatch.groups()
                        if fraction:
                            elapsedFraction = float(fraction)
                        elapsedTime = int(minutes) * 60 + int(seconds)
                        if hours is not None:
                            elapsedTime += int(hours) * 3600
                    else:
                        print(
                            "Elapsed time not understood in", str(line), file=sys.stderr
                        )
                    cpuMatch = CPU_RE.search(line)
                    if cpuMatch:
                        cpuTime = float(cpuMatch.group(1)) + float(cpuMatch.group(2))
                    peak_memory = int(
                        int(line.split("Peak memory: ")[1].split("KB")[0]) / 1024
                    )
                    break

            hashes = get_hashes(f)

            if not found:
                print("No elapsed time found in", str(f), file=sys.stderr)
                continue

        if elapsedTime is not None and peak_memory is not None:
            if first and not args.noHeader:
                print_header()
                first = False
            stage_first = True
            for ext, h in hashes:
                if stage_first:
                    if cpuTime is None:
                        cpu = "N/A"
                    else:
                        cpu = round(cpuTime)
                    ratio = cpu_ratio(cpuTime, elapsedTime + elapsedFraction)
                    print_row(stem, ext, elapsedTime, cpu, ratio, peak_memory, h[0:10])
                else:
                    print_row(stem, ext, "", "", "", "", h[0:10])
                stage_first = False
        # LEC/SEC run inside another step (e.g. 6_report), which already
        # counts their time.
        nested = stem.endswith(("_lec", "_sec"))
        if elapsedTime is not None and not nested:
            totalElapsed += elapsedTime
        if cpuTime is not None and elapsedTime is not None and not nested:
            totalCpu += cpuTime
            totalCpuElapsed += elapsedTime + elapsedFraction
        if peak_memory is not None:
            total_max_memory = max(total_max_memory, int(peak_memory))

    if totalElapsed != 0 and not args.match:
        print_row(
            "Total",
            "",
            totalElapsed,
            round(totalCpu),
            cpu_ratio(totalCpu, totalCpuElapsed),
            total_max_memory,
            "",
        )


def cpu_ratio(cpu, elapsed):
    """CPU time over elapsed time: roughly the number of busy threads."""
    if cpu is None or not elapsed:
        return "N/A"
    return "%.2f" % (cpu / elapsed)


def print_header():
    """Print the column headers, split over two lines to keep the
    columns narrow."""
    print_row("Log", "Ext", "Elapsed", "CPU", "CPU/", "Peak Mem", "sha1sum")
    print_row("", "", "s", "s", "Elapsed", "MB", "[0:10)")


def print_row(log, ext, elapsed, cpu, ratio, memory, sha):
    fmt = "%-22s %-6s %8s %8s %8s %8s %s"
    row = fmt % (log, ext, elapsed, cpu, ratio, memory, sha)
    print(row.rstrip())


def scan_logs(args):
    parser = argparse.ArgumentParser(
        description="Print elapsed time for every step in the flow"
    )
    parser.add_argument(
        "--match",
        help="Match this string in the log file names",
    )
    parser.add_argument(
        "--logDir", "-d", required=True, nargs="+", help="Log files directories"
    )
    parser.add_argument("--noHeader", action="store_true", help="Skip the header")
    args = parser.parse_args(args)

    if not args.logDir:
        print("[ERROR] Please add a logDir" "-d/--logDir.", file=sys.stderr)
        parser.print_help()
        sys.exit(1)

    for log_dir in args.logDir:
        print_log_dir_times(log_dir, args)


if __name__ == "__main__":
    scan_logs(sys.argv[1:])
