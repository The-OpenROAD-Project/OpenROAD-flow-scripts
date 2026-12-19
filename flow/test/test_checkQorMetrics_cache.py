#!/usr/bin/env python3
"""Tests for the offline cache in util/checkQorMetrics.py.

The QoR dashboard is replaced by a stub at the HTTP boundary
(urllib.request.urlopen), so these tests need no network and no flow run.
An offline check must never reach that boundary.
"""

import errno
import io
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path
import urllib.error
from unittest.mock import patch

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "util"))

import checkQorMetrics
import qorCache

COMMIT = "0123456789abcdef0123456789abcdef01234567"
BASE_COMMIT = "fedcba9876543210fedcba9876543210fedcba98"


class FakeResponse:
    """The part of an HTTP response that post_check reads."""

    def __init__(self, body):
        self._body = json.dumps(body).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def rule(name, base, limit, comparison, mode="Padding", source="rule_config"):
    """One per-metric entry as the dashboard sends it."""
    return {
        "metricName": name,
        "status": "pass",
        "baseValue": base,
        "targetValue": base,
        "thresholdValue": limit,
        "thresholdPct": 10,
        "deltaPct": 0.0,
        "comparisonType": comparison,
        "mode": mode,
        "ruleSource": source,
    }


AREA = "finish__design__instance__area"
SLACK = "finish__timing__setup__ws"
DRC = "detailedroute__route__drc_errors"

REPLY = {
    "status": "pass",
    "baselineStrategy": "latest-master-local",
    "baselinePipeline": "nightly",
    "baseBuildId": 42,
    "baseCommitSha": BASE_COMMIT,
    "totals": {"passed": 3, "failed": 0, "missingFromBaseline": 1},
    "metrics": [
        rule(AREA, 1000, 1100, "LowerIsBetter"),
        rule(SLACK, -0.5, -0.8, "Timing", mode="PeriodPadding"),
        rule(DRC, 0, 0, "LowerIsBetter", mode="Direct"),
        {
            "metricName": "finish__power__total",
            "targetValue": 1.0,
            "status": "missing_from_baseline",
            "ruleSource": "none",
        },
    ],
}


class CacheTest(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        self.cache_dir = os.path.join(self.tmp_dir.name, "cache")
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for name in [name for name in os.environ if name.startswith("DASHBOARD_")]:
            del os.environ[name]
        sleep = patch.object(checkQorMetrics.time, "sleep")
        sleep.start()
        self.addCleanup(sleep.stop)
        checkQorMetrics.local_merge_base.cache_clear()
        self.addCleanup(checkQorMetrics.local_merge_base.cache_clear)
        # git and the sweep log use the current directory. An empty directory
        # outside any repository keeps this checkout out of both.
        previous = os.getcwd()
        os.chdir(self.tmp_dir.name)
        self.addCleanup(os.chdir, previous)

    def write_metadata(self, **metrics):
        values = {AREA: 1050, SLACK: -0.6, DRC: 0, "finish__power__total": 1.0}
        values.update(metrics)
        values = {name: value for name, value in values.items() if value is not None}
        values["run__flow__scripts_commit"] = COMMIT
        path = os.path.join(self.tmp_dir.name, "metadata.json")
        with open(path, "w", encoding="utf-8") as metadata_file:
            json.dump(values, metadata_file)
        return path

    def run_check(
        self, extra_args, metadata=None, reply=REPLY, error=None, *, sweep=False
    ):
        """Returns (exit_status, report_lines, requests_sent)."""
        requests = []

        def urlopen(request, timeout=None):
            requests.append(request)
            if error is not None:
                raise error
            return FakeResponse(reply)

        argv = list(extra_args)
        if not sweep:
            metadata = metadata or self.write_metadata()
            argv = ["-m", metadata, "-p", "asap7", "-d", "gcd"] + argv
        with patch.object(
            checkQorMetrics.urllib.request, "urlopen", side_effect=urlopen
        ), patch("sys.stdout", new_callable=io.StringIO) as stdout:
            status = checkQorMetrics.run_check(argv)
        return status, stdout.getvalue().splitlines(), requests

    def cache_file(self):
        return os.path.join(self.cache_dir, "asap7", "gcd", "base.json")

    def save(self):
        status, lines, _ = self.run_check(["--save-cache", self.cache_dir])
        self.assertEqual(status, 0, lines)

    def test_save_keeps_only_rule_fields(self):
        self.save()
        with open(self.cache_file(), encoding="utf-8") as cache_file:
            cache = json.load(cache_file)
        self.assertEqual(cache["format"], qorCache.CACHE_FORMAT)
        self.assertEqual(cache["baseBuildId"], 42)
        self.assertEqual(cache["baseCommitSha"], BASE_COMMIT)
        self.assertEqual(len(cache["rules"]), 4)
        for saved in cache["rules"]:
            self.assertNotIn("targetValue", saved)
            self.assertNotIn("status", saved)

    def test_offline_pass_sends_nothing(self):
        self.save()
        status, lines, requests = self.run_check(["--offline-cache", self.cache_dir])
        self.assertEqual(status, 0, lines)
        self.assertEqual(requests, [])
        self.assertEqual(lines[-1], "QoR check: PASS")
        self.assertTrue(any("The dashboard was not contacted" in l for l in lines))
        self.assertTrue(any("latest-master-local, cached " in l for l in lines))
        self.assertTrue(any(l.endswith(", nightly)") for l in lines), lines)
        self.assertTrue(any("3 passed, 0 failed, 1 missing" in l for l in lines))

    def test_offline_delta_from_a_zero_baseline(self):
        self.save()
        args = ["--offline-cache", self.cache_dir, "--verbose"]
        for current, expected_delta in ((0, "+0.00"), (1, "n/a")):
            with self.subTest(current=current):
                metadata = self.write_metadata(**{DRC: current})
                _, lines, requests = self.run_check(args, metadata=metadata)
                self.assertEqual(requests, [])
                row = next(line for line in lines if line.startswith(f"| {DRC} "))
                self.assertEqual(row.split("|")[-2].strip(), expected_delta)

    def test_offline_fail_on_each_operator(self):
        self.save()
        cases = {
            AREA: 1101,  # LowerIsBetter padding: <= 1100
            SLACK: -0.81,  # PeriodPadding: >= -0.8, whatever the rule says
            DRC: 1,  # Direct LowerIsBetter: <= baseline
        }
        for name, value in cases.items():
            with self.subTest(metric=name):
                metadata = self.write_metadata(**{name: value})
                status, lines, _ = self.run_check(
                    ["--offline-cache", self.cache_dir], metadata=metadata
                )
                self.assertEqual(status, 1, lines)
                self.assertEqual(lines[-1], "QoR check: FAIL")
                self.assertTrue(any(l.startswith(f"| {name}") for l in lines))

    def test_offline_limit_is_inclusive(self):
        self.save()
        metadata = self.write_metadata(**{AREA: 1100, SLACK: -0.8})
        status, lines, _ = self.run_check(
            ["--offline-cache", self.cache_dir], metadata=metadata
        )
        self.assertEqual(status, 0, lines)

    def test_offline_equal_rule_needs_the_exact_value(self):
        # Direct Equal and Direct Timing rules compare ==: any change fails.
        count = "floorplan__design__io__count"
        for comparison in ("Equal", "Timing"):
            reply = dict(
                REPLY,
                metrics=[*REPLY["metrics"], rule(count, 5, 5, comparison, "Direct")],
            )
            status, lines, _ = self.run_check(
                ["--save-cache", self.cache_dir],
                metadata=self.write_metadata(**{count: 5}),
                reply=reply,
            )
            self.assertEqual(status, 0, lines)
            for value, verdict in ((5, "PASS"), (4, "FAIL"), (6, "FAIL")):
                with self.subTest(comparison=comparison, value=value):
                    _, lines, requests = self.run_check(
                        ["--offline-cache", self.cache_dir],
                        metadata=self.write_metadata(**{count: value}),
                    )
                    self.assertEqual(requests, [])
                    self.assertEqual(lines[-1], f"QoR check: {verdict}", lines)

    def test_env_var_selects_offline(self):
        self.save()
        os.environ["DASHBOARD_OFFLINE_CACHE"] = self.cache_dir
        status, lines, requests = self.run_check([])
        self.assertEqual(status, 0, lines)
        self.assertEqual(requests, [])

    def test_no_cache_file_is_no_baseline(self):
        os.makedirs(self.cache_dir)
        status, lines, _ = self.run_check(["--offline-cache", self.cache_dir])
        self.assertEqual(status, 0, lines)
        self.assertEqual(lines[-1], "QoR check: INCONCLUSIVE")
        status, _, _ = self.run_check(["--offline-cache", self.cache_dir, "--strict"])
        self.assertEqual(status, 2)

    def test_unjudged_reply_keeps_the_previous_cache(self):
        # A missing API key or a wrong job name gets such a reply for a design
        # that has a real baseline.
        self.save()
        replies = (
            {"status": "no_baseline", "baselineStrategy": "none", "metrics": []},
            dict(REPLY, status="inconclusive", metrics=[]),
        )
        for reply in replies:
            with self.subTest(status=reply["status"]):
                status, lines, _ = self.run_check(
                    ["--save-cache", self.cache_dir], reply=reply
                )
                self.assertEqual(status, 0, lines)
                self.assertIn(
                    f"[WARN] asap7/gcd/base: not cached: the dashboard answered "
                    f"{reply['status']}",
                    lines,
                )
                with open(self.cache_file(), encoding="utf-8") as cache_file:
                    self.assertEqual(len(json.load(cache_file)["rules"]), 4)

    def test_unsent_metric_is_skipped(self):
        self.save()
        metadata = self.write_metadata(**{DRC: None})
        status, lines, _ = self.run_check(
            ["--offline-cache", self.cache_dir], metadata=metadata
        )
        self.assertEqual(status, 0, lines)
        self.assertTrue(any("2 passed, 0 failed, 1 missing" in l for l in lines))

    def test_metric_unsent_at_save_is_not_passed(self):
        # The slack was -inf at save time, so it was left out of the request and
        # the dashboard sent no rule for it. Online, a later finite slack is
        # judged. Offline, the cache cannot judge it, so the run must not PASS.
        reply = dict(
            REPLY, metrics=[m for m in REPLY["metrics"] if m["metricName"] != SLACK]
        )
        metadata = self.write_metadata(**{SLACK: float("-inf")})
        status, lines, _ = self.run_check(
            ["--save-cache", self.cache_dir], metadata=metadata, reply=reply
        )
        self.assertEqual(status, 0, lines)
        later = self.write_metadata(**{SLACK: -5.0})
        status, lines, _ = self.run_check(
            ["--offline-cache", self.cache_dir, "--strict", "--verbose"],
            metadata=later,
        )
        self.assertEqual(status, 2, lines)
        self.assertEqual(lines[-1], "QoR check: INCONCLUSIVE")
        self.assertTrue(
            any(
                l.startswith("[WARN] The cache cannot judge") and SLACK in l
                for l in lines
            ),
            lines,
        )
        self.assertFalse(any("The cache holds no rule" in l for l in lines))
        # A failed rule still fails the run.
        failing = self.write_metadata(**{SLACK: -5.0, AREA: 2000})
        status, lines, _ = self.run_check(
            ["--offline-cache", self.cache_dir], metadata=failing
        )
        self.assertEqual(status, 1, lines)
        self.assertEqual(lines[-1], "QoR check: FAIL")
        self.assertTrue(
            any(
                l.startswith("[WARN] The cache cannot judge 1 metric(s)") for l in lines
            ),
            lines,
        )

    def test_offline_inconclusive_names_the_cache(self):
        self.save()
        metadata = self.write_metadata(**{AREA: None, SLACK: None, DRC: None})
        status, lines, _ = self.run_check(
            ["--offline-cache", self.cache_dir], metadata=metadata
        )
        self.assertEqual(status, 0, lines)
        self.assertEqual(lines[-1], "QoR check: INCONCLUSIVE")
        self.assertTrue(any("The cache holds no rule" in l for l in lines))
        self.assertFalse(any("DASHBOARD_API_KEY" in l for l in lines))

    def test_non_finite_metrics_are_left_out_as_online(self):
        # Online, non-finite values are left out of the request and the rest
        # is judged. Offline must judge the same metrics.
        self.save()
        metadata = self.write_metadata(**{AREA: float("nan"), SLACK: float("-inf")})
        status, lines, requests = self.run_check(
            ["--offline-cache", self.cache_dir, "--strict"], metadata=metadata
        )
        self.assertEqual(requests, [])
        self.assertEqual(status, 0, lines)
        self.assertEqual(lines[-1], "QoR check: PASS")
        self.assertIn(f"[WARN] Left out 2 non-finite metric(s): {AREA}, {SLACK}", lines)
        self.assertTrue(any("1 passed, 0 failed, 1 missing" in l for l in lines))

    def test_only_non_finite_metrics_is_error_offline(self):
        self.save()
        metadata = self.write_metadata(
            **{
                AREA: float("nan"),
                SLACK: float("inf"),
                DRC: float("nan"),
                "finish__power__total": float("-inf"),
            }
        )
        status, lines, requests = self.run_check(
            ["--offline-cache", self.cache_dir], metadata=metadata
        )
        self.assertEqual(requests, [])
        self.assertEqual(status, 1, lines)
        self.assertEqual(lines[-1], "QoR check: ERROR")
        self.assertTrue(any("no finite numeric metrics" in l for l in lines))

    def test_unusable_cache_is_error(self):
        os.makedirs(os.path.dirname(self.cache_file()))
        contents = {
            "not JSON": "{not json",
            "an old format": json.dumps({"format": 0, "rules": []}),
            # Python 3.11 and later refuse to parse an integer this long.
            "an oversized integer": '{"format": ' + "1" * 5000 + "}",
        }
        for reason, content in contents.items():
            with self.subTest(reason=reason):
                with open(self.cache_file(), "w", encoding="utf-8") as cache_file:
                    cache_file.write(content)
                status, lines, _ = self.run_check(["--offline-cache", self.cache_dir])
                self.assertEqual(status, 1, lines)
                self.assertEqual(lines[-1], "QoR check: ERROR")
                self.assertTrue(any("Save the cache again" in l for l in lines))
                if reason != "an old format" and sys.version_info >= (3, 11):
                    self.assertTrue(any(" is damaged: " in l for l in lines), lines)

    def test_too_deeply_nested_cache_is_error(self):
        # Only some Python versions raise RecursionError for a deeply nested
        # file, so the test makes the decoder raise it.
        self.save()
        real_load = qorCache.json.load

        def load(cache_file, **kwargs):
            if cache_file.name == self.cache_file():
                raise RecursionError("maximum recursion depth exceeded")
            return real_load(cache_file, **kwargs)

        with patch.object(qorCache.json, "load", side_effect=load):
            status, lines, _ = self.run_check(["--offline-cache", self.cache_dir])
        self.assertEqual(status, 1, lines)
        self.assertEqual(lines[-1], "QoR check: ERROR")
        self.assertTrue(any("Save the cache again" in l for l in lines))

    def test_malformed_cache_is_error(self):
        # A save writes only a judged reply, so each of these is a damaged file.
        # Each must give ERROR for its run, not a verdict or a crash.
        def drop_saved_at(cache):
            del cache["savedAt"]

        def drop_area_base(cache):
            # A rule with a limit but no baseline value is not an absent metric.
            cache["rules"][0]["baseValue"] = None

        def clear_active_rule(cache):
            cache["rules"][0].update(baseValue=None, thresholdValue=None)

        def keep_only_missing_rule(cache):
            cache["rules"] = cache["rules"][-1:]

        def unknown_direct_direction(cache):
            cache["rules"][2]["comparisonType"] = None

        def unknown_period_fallback_mode(cache):
            cache["rules"][1].update(mode="Other", ruleSource="rule_config_no_period")

        def drop_rule_field(cache):
            del cache["rules"][0]["mode"]

        def list_comparison_type(cache):
            cache["rules"][0]["comparisonType"] = ["LowerIsBetter"]

        def oversized_limit(cache):
            cache["rules"][0]["thresholdValue"] = 10**400

        changes = (
            {"format": True},
            {"format": 1.0},
            {"baseBuildId": None},
            {"baseBuildId": "42"},
            {"baseCommitSha": 123},
            {"baselineStrategy": ["latest-master"]},
            {"rules": {}},
            {"rules": []},
            {"rules": [[]]},
            {"sentMetrics": None},
            drop_saved_at,
            drop_area_base,
            clear_active_rule,
            keep_only_missing_rule,
            unknown_direct_direction,
            unknown_period_fallback_mode,
            drop_rule_field,
            list_comparison_type,
            oversized_limit,
        )
        for change in changes:
            with self.subTest(change=getattr(change, "__name__", change)):
                self.save()
                with open(self.cache_file(), encoding="utf-8") as cache_file:
                    cache = json.load(cache_file)
                if callable(change):
                    change(cache)
                else:
                    cache.update(change)
                with open(self.cache_file(), "w", encoding="utf-8") as cache_file:
                    json.dump(cache, cache_file)
                metadata = self.write_metadata(**{AREA: 2000})
                status, lines, _ = self.run_check(
                    ["--offline-cache", self.cache_dir], metadata=metadata
                )
                self.assertEqual(status, 1, lines)
                self.assertEqual(lines[-1], "QoR check: ERROR")
                self.assertTrue(any("Save the cache again" in l for l in lines))

    def test_unreadable_cache_entry_is_error(self):
        # Only a missing file means no cache. Here the entry is a directory.
        os.makedirs(self.cache_file())
        status, lines, _ = self.run_check(["--offline-cache", self.cache_dir])
        self.assertEqual(status, 1, lines)
        self.assertEqual(lines[-1], "QoR check: ERROR")

    def test_invalid_cached_number_is_error(self):
        # A NaN limit compares false both ways, so it would pass any run.
        for field, value in (
            ("thresholdValue", float("nan")),
            ("thresholdValue", float("inf")),
            ("thresholdValue", "1100"),
            ("baseValue", True),
        ):
            with self.subTest(field=field, value=value):
                self.save()
                with open(self.cache_file(), encoding="utf-8") as cache_file:
                    cache = json.load(cache_file)
                cache["rules"][0][field] = value
                with open(self.cache_file(), "w", encoding="utf-8") as cache_file:
                    json.dump(cache, cache_file)
                metadata = self.write_metadata(**{AREA: 5000})
                status, lines, _ = self.run_check(
                    ["--offline-cache", self.cache_dir, "--strict"],
                    metadata=metadata,
                )
                self.assertEqual(status, 1, lines)
                self.assertEqual(lines[-1], "QoR check: ERROR")

    def test_failed_refresh_keeps_the_previous_cache(self):
        self.save()

        def partial_dump(content, cache_file, **kwargs):
            cache_file.write('{"format": 1, "rul')
            raise OSError(errno.ENOSPC, "No space left on device")

        metadata = self.write_metadata()
        with patch.object(qorCache.json, "dump", side_effect=partial_dump):
            status, lines, _ = self.run_check(
                ["--save-cache", self.cache_dir], metadata=metadata
            )
        self.assertEqual(status, 1, lines)
        self.assertTrue(any("No space left on device" in l for l in lines))
        self.assertEqual(os.listdir(os.path.dirname(self.cache_file())), ["base.json"])
        status, lines, _ = self.run_check(["--offline-cache", self.cache_dir])
        self.assertEqual(status, 0, lines)
        self.assertEqual(lines[-1], "QoR check: PASS")

    def test_nightly_pass_keeps_the_previous_cache(self):
        # A nightly run passes with no baseline build: nothing was compared, so
        # there is nothing to save, and that is not a failure.
        self.save()
        reply = dict(
            REPLY,
            baseBuildId=None,
            baseCommitSha=None,
            baselineStrategy="nightly-accepted",
            metrics=[],
        )
        status, lines, _ = self.run_check(["--save-cache", self.cache_dir], reply=reply)
        self.assertEqual(status, 0, lines)
        self.assertTrue(
            any(
                l.startswith("[WARN] asap7/gcd/base: not cached: no baseline build")
                for l in lines
            ),
            lines,
        )
        with open(self.cache_file(), encoding="utf-8") as cache_file:
            self.assertEqual(json.load(cache_file)["baseBuildId"], 42)

    def test_unusable_reply_fails_the_save(self):
        # A judged reply with a rule this script cannot replay, for example a
        # new dashboard mode, means the cache would hide that rule offline. The
        # save fails and keeps the earlier file.
        self.save()
        cache_file = Path(self.cache_file())
        previous = cache_file.read_bytes()
        replies = {
            "unknown rule": dict(REPLY, metrics=[rule(AREA, 1000, 1100, None)]),
            "a list as comparisonType": dict(
                REPLY, metrics=[rule(AREA, 1000, 1100, ["LowerIsBetter"])]
            ),
            "an oversized limit": dict(
                REPLY, metrics=[rule(AREA, 1000, 10**400, "LowerIsBetter")]
            ),
            "empty metrics": dict(REPLY, metrics=[]),
            "unjudged metrics": dict(REPLY, metrics=REPLY["metrics"][-1:]),
            "no baseline ID for a comparison": dict(REPLY, baseBuildId=None),
            "no baseline ID for a failed comparison": dict(
                REPLY, status="fail", baseBuildId=None
            ),
        }
        for reason, reply in replies.items():
            with self.subTest(reason=reason):
                status, lines, _ = self.run_check(
                    ["--save-cache", self.cache_dir], reply=reply
                )
                self.assertEqual(status, 1, lines)
                self.assertTrue(
                    any(
                        l.startswith("[ERROR] asap7/gcd/base: not cached: ")
                        for l in lines
                    ),
                    lines,
                )
                self.assertEqual(cache_file.read_bytes(), previous)

    def test_judged_metric_without_a_rule_fails_the_save(self):
        # The cache keeps no per-metric status, and replay reports a metric
        # with no baseline value and no limit as missing from the baseline. A
        # failed metric in that form would replay as PASS, so the save fails
        # and keeps the earlier file.
        self.save()
        cache_file = Path(self.cache_file())
        previous = cache_file.read_bytes()
        for verdict in ("pass", "fail"):
            for source in (None, "none"):
                unruled = {
                    "metricName": AREA,
                    "status": verdict,
                    "baseValue": None,
                    "targetValue": 1050,
                    "thresholdValue": None,
                    "thresholdPct": None,
                    "deltaPct": None,
                    "comparisonType": None,
                    "mode": None,
                    "ruleSource": source,
                }
                reply = dict(
                    REPLY, status=verdict, metrics=[unruled, *REPLY["metrics"][1:]]
                )
                with self.subTest(verdict=verdict, source=source):
                    status, lines, _ = self.run_check(
                        ["--save-cache", self.cache_dir], reply=reply
                    )
                    self.assertEqual(status, 1, lines)
                    self.assertIn(
                        f"[ERROR] asap7/gcd/base: not cached: {AREA} is"
                        f" {verdict!r} with no baseline value or limit",
                        lines,
                    )
                    self.assertEqual(cache_file.read_bytes(), previous)

    def test_outage_keeps_the_previous_cache(self):
        self.save()
        status, lines, _ = self.run_check(
            ["--save-cache", self.cache_dir],
            error=urllib.error.URLError("offline"),
        )
        self.assertEqual(status, 0, lines)
        self.assertTrue(any("not cached: <urlopen error offline>" in l for l in lines))
        with open(self.cache_file(), encoding="utf-8") as cache_file:
            self.assertEqual(json.load(cache_file)["baseBuildId"], 42)

    def test_failed_save_exits_1(self):
        with open(self.cache_dir, "w", encoding="utf-8") as blocker:
            blocker.write("a file where the directory should be")
        status, lines, _ = self.run_check(["--save-cache", self.cache_dir])
        self.assertEqual(status, 1, lines)
        self.assertEqual(lines[-1], "QoR check: PASS")

    def test_offline_resolves_no_baseline(self):
        # The cache fixes the baseline. A local merge base lookup would only
        # add git calls and could reject a run the cache can judge.
        self.save()
        os.environ["DASHBOARD_MERGE_BASE"] = "upstream/master"
        with patch.object(
            checkQorMetrics,
            "local_merge_base",
            side_effect=AssertionError("merge base looked up offline"),
        ), patch.object(
            checkQorMetrics,
            "default_merge_base_ref",
            side_effect=AssertionError("merge base ref resolved offline"),
        ):
            for extra in ([], ["--merge-base", "origin/master"]):
                with self.subTest(args=extra):
                    status, lines, _ = self.run_check(
                        ["--offline-cache", self.cache_dir] + extra
                    )
                    self.assertEqual(status, 0, lines)
                    self.assertFalse(any("merge base" in l for l in lines), lines)
                    self.assertFalse(
                        any("default pipelines" in l for l in lines), lines
                    )

    def test_offline_ignores_the_job_name(self):
        # CI often exports DASHBOARD_JOB_NAME. Offline, the cache fixes the
        # baseline, so no branch is looked up and no pipeline is named.
        self.save()
        os.environ["DASHBOARD_BRANCH"] = "feature-branch"
        with patch.object(
            checkQorMetrics,
            "current_branch",
            side_effect=AssertionError("branch looked up offline"),
        ):
            for job in ("", "ORFS-Nightly"):
                with self.subTest(job=job), patch.dict(
                    os.environ, {"DASHBOARD_JOB_NAME": job}
                ):
                    status, lines, _ = self.run_check(
                        ["--offline-cache", self.cache_dir]
                    )
                    self.assertEqual(status, 0, lines)
                    self.assertNotIn("--branch", "\n".join(lines))
                    self.assertNotIn("ORFS-Nightly", "\n".join(lines))

    def test_offline_only_checks_metrics_matching_the_prefix(self):
        self.save()
        metadata = self.write_metadata(**{AREA: 2000})
        status, lines, requests = self.run_check(
            ["--offline-cache", self.cache_dir, "--only-prefix", "detailedroute__"],
            metadata=metadata,
        )
        self.assertEqual(requests, [])
        self.assertEqual(status, 0, lines)
        self.assertEqual(lines[-1], "QoR check: PASS")
        self.assertTrue(any("1 passed, 0 failed, 0 missing" in line for line in lines))

    def test_cache_options_use_the_environment_unless_the_cli_overrides_it(self):
        other_dir = Path(self.tmp_dir.name) / "other-cache"
        with patch.dict(os.environ, {"DASHBOARD_SAVE_CACHE": self.cache_dir}):
            status, lines, _ = self.run_check([])
            self.assertEqual(status, 0, lines)
            self.assertTrue(Path(self.cache_file()).is_file())
        with patch.dict(os.environ, {"DASHBOARD_SAVE_CACHE": str(other_dir)}):
            self.save()
        self.assertFalse(other_dir.exists())
        with patch.dict(os.environ, {"DASHBOARD_OFFLINE_CACHE": str(other_dir)}):
            status, lines, requests = self.run_check(
                ["--offline-cache", self.cache_dir]
            )
        self.assertEqual(status, 0, lines)
        self.assertEqual(lines[-1], "QoR check: PASS")
        self.assertEqual(requests, [])

    def test_empty_cache_environment_uses_the_online_check_without_saving(self):
        with patch.dict(
            os.environ, {"DASHBOARD_OFFLINE_CACHE": "", "DASHBOARD_SAVE_CACHE": ""}
        ):
            status, lines, requests = self.run_check([])
        self.assertEqual(status, 0, lines)
        self.assertEqual(len(requests), 1)
        self.assertFalse(any("cache" in line for line in lines), lines)

    def test_sweep_saves_and_replays_two_runs(self):
        metadata = Path(self.write_metadata()).read_text(encoding="utf-8")
        for design in ("gcd", "aes"):
            path = Path("reports", "asap7", design, "base", "metadata.json")
            path.parent.mkdir(parents=True)
            path.write_text(metadata, encoding="utf-8")
        status, lines, requests = self.run_check(
            ["--save-cache", self.cache_dir], sweep=True
        )
        self.assertEqual(status, 0, lines)
        self.assertEqual(len(requests), 2)
        status, lines, requests = self.run_check(
            ["--offline-cache", self.cache_dir], sweep=True
        )
        self.assertEqual(status, 0, lines)
        self.assertEqual(requests, [])
        log = Path(checkQorMetrics.LOG_FILENAME).read_text(encoding="utf-8")
        self.assertIn("asap7/aes/base: PASS", log)
        self.assertIn("asap7/gcd/base: PASS", log)
        self.assertEqual(log.splitlines()[-1], "QoR check: PASS")

    def test_a_failed_online_check_still_saves_the_rules(self):
        metadata = self.write_metadata(**{AREA: 2000})
        reply = dict(
            REPLY,
            status="fail",
            totals={"passed": 2, "failed": 1, "missingFromBaseline": 1},
            metrics=[
                dict(REPLY["metrics"][0], status="fail", targetValue=2000),
                *REPLY["metrics"][1:],
            ],
        )
        status, lines, _ = self.run_check(
            ["--save-cache", self.cache_dir], metadata=metadata, reply=reply
        )
        self.assertEqual(status, 1, lines)
        self.assertEqual(lines[-1], "QoR check: FAIL")
        status, lines, requests = self.run_check(
            ["--offline-cache", self.cache_dir], metadata=metadata
        )
        self.assertEqual(requests, [])
        self.assertEqual(status, 1, lines)
        self.assertEqual(lines[-1], "QoR check: FAIL")

    def test_missing_cache_dir_exits_1(self):
        status, lines, requests = self.run_check(["--offline-cache", self.cache_dir])
        self.assertEqual(status, 1, lines)
        self.assertEqual(requests, [])

    def test_missing_cache_dir_replaces_a_stale_sweep_log(self):
        metadata = os.path.join("reports", "asap7", "gcd", "base", "metadata.json")
        os.makedirs(os.path.dirname(metadata))
        with open(metadata, "w", encoding="utf-8") as metadata_file:
            json.dump({AREA: 1050, "run__flow__scripts_commit": COMMIT}, metadata_file)
        with open(checkQorMetrics.LOG_FILENAME, "w", encoding="utf-8") as log_file:
            log_file.write("QoR check: PASS\n")
        with patch("sys.stdout", new_callable=io.StringIO):
            status = checkQorMetrics.run_check(["--offline-cache", self.cache_dir])
        self.assertEqual(status, 1)
        with open(checkQorMetrics.LOG_FILENAME, encoding="utf-8") as log_file:
            log = log_file.read()
        self.assertIn("No cache directory", log)
        self.assertNotIn("QoR check: PASS", log)

    def test_conflicting_options(self):
        for extra in (
            ["--offline-cache", "a", "--save-cache", "b"],
            ["--offline-cache", "a", "--base-commit", BASE_COMMIT],
            ["--save-cache", "a", "--only-prefix", "synth__"],
            ["--offline-cache", "a", "--beta"],
            ["--offline-cache", "a", "--api-url", "https://example.invalid"],
            # An empty value, such as an unset shell variable, must not fall
            # back to an online check.
            ["--offline-cache", ""],
            ["--save-cache", ""],
        ):
            with self.subTest(args=extra):
                with patch("sys.stderr", new_callable=io.StringIO):
                    with self.assertRaises(SystemExit):
                        self.run_check(extra)

    def test_offline_conflict_names_the_environment_variable(self):
        for name, value in (
            ("DASHBOARD_BASE_COMMIT", BASE_COMMIT),
            ("DASHBOARD_API_URL", "https://example.invalid"),
            ("DASHBOARD_SAVE_CACHE", self.cache_dir),
        ):
            with self.subTest(name=name), patch.dict(
                os.environ, {name: value, "DASHBOARD_OFFLINE_CACHE": self.cache_dir}
            ), patch("sys.stderr", new_callable=io.StringIO) as stderr:
                with self.assertRaises(SystemExit) as error:
                    self.run_check([])
                self.assertEqual(error.exception.code, 2)
                self.assertIn(name, stderr.getvalue().splitlines()[-1])


class CachedOperatorTest(unittest.TestCase):
    """The operator table from palantir Services/Threshold.cs."""

    def test_operator_table(self):
        cases = [
            ("Padding", "LowerIsBetter", "rule_config", "<="),
            ("Padding", "HigherIsBetter", "rule_config", ">="),
            ("Padding", "Timing", "rule_config", ">="),
            ("Padding", "Equal", "rule_config", "=="),
            ("PeriodPadding", "Timing", "rule_config", ">="),
            ("PeriodPadding", "LowerIsBetter", "rule_config", ">="),
            ("Padding", "LowerIsBetter", "rule_config_no_period", ">="),
            ("Metric", "HigherIsBetter", "rule_config", "<="),
            ("Padding", "HigherIsBetter", "rule_config_no_reference", ">="),
            ("Direct", "LowerIsBetter", "rule_config", "<="),
            ("Direct", "HigherIsBetter", "rule_config", ">="),
            ("Direct", "Timing", "rule_config", "=="),
            ("Direct", "Equal", "rule_config", "=="),
        ]
        for mode, comparison, source, expected in cases:
            with self.subTest(mode=mode, comparison=comparison, source=source):
                saved = rule("m", 1, 1, comparison, mode=mode, source=source)
                self.assertEqual(qorCache.cached_operator(saved), expected)

    def test_unknown_rule_raises(self):
        for mode, comparison in (("Padding", None), ("Other", "LowerIsBetter")):
            with self.subTest(mode=mode, comparison=comparison):
                saved = rule("m", 1, 1, comparison, mode=mode)
                with self.assertRaises(qorCache.CacheError):
                    qorCache.cached_operator(saved)


class WriteJsonAtomicallyTest(unittest.TestCase):
    def test_failed_cleanup_keeps_the_write_error(self):
        # The report must name the full disk, not the failed cleanup after it.
        def full_disk(content, cache_file, **kwargs):
            raise OSError(errno.ENOSPC, "No space left on device")

        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "base.json")
            with patch.object(
                qorCache.json, "dump", side_effect=full_disk
            ), patch.object(
                qorCache.os, "unlink", side_effect=PermissionError("denied")
            ), self.assertRaises(
                OSError
            ) as raised:
                qorCache.write_json_atomically(path, {})
        self.assertEqual(raised.exception.errno, errno.ENOSPC)


class JudgeCachedRuleTest(unittest.TestCase):
    """deltaPct as the dashboard computes it: (target - base) / |base| * 100."""

    def delta(self, base, target):
        saved = rule("m", base, base, "LowerIsBetter")
        return qorCache.judge_cached_rule(saved, target)["deltaPct"]

    def test_negative_baseline_keeps_the_sign_of_the_change(self):
        # A worse slack (-0.5 to -0.6) is a negative change, as on the dashboard.
        self.assertAlmostEqual(self.delta(-0.5, -0.6), -20.0)
        self.assertAlmostEqual(self.delta(-0.5, -0.4), 20.0)

    def test_positive_baseline(self):
        self.assertAlmostEqual(self.delta(1000, 1100), 10.0)

    def test_unchanged_negative_baseline_is_positive_zero(self):
        delta = self.delta(-0.5, -0.5)
        self.assertEqual(delta, 0.0)
        self.assertEqual(math.copysign(1, delta), 1)

    def test_zero_baseline_has_no_delta(self):
        self.assertIsNone(self.delta(0, 5))


if __name__ == "__main__":
    unittest.main()
