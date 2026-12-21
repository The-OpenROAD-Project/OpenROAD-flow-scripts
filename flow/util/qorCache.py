"""Saves QoR dashboard limits and replays them without a network connection."""

import json
import math
import os
import time

# Bump when the cache file layout changes, so an old cache is rejected rather
# than misread.
CACHE_FORMAT = 1
# The per-metric reply fields that describe the rule, not the run that was sent.
CACHED_RULE_FIELDS = (
    "metricName",
    "baseValue",
    "thresholdValue",
    "thresholdPct",
    "comparisonType",
    "mode",
    "ruleSource",
)


class CacheError(Exception):
    """A cache file is unreadable or not in the expected format."""


def cache_path(cache_dir, platform, design, variant):
    return os.path.join(cache_dir, platform, design, f"{variant}.json")


def cache_record(result, endpoint, job_name):
    """Builds the cache file content from one judged run."""
    response = result["response"]
    return {
        "format": CACHE_FORMAT,
        "savedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "endpoint": endpoint,
        "jobName": job_name,
        "baseBuildId": response.get("baseBuildId"),
        "baseCommitSha": response.get("baseCommitSha"),
        "baselineStrategy": response.get("baselineStrategy"),
        "baselinePipeline": response.get("baselinePipeline"),
        # The dashboard sends rules only for the metrics it receives, so the
        # cache cannot judge a metric this request left out.
        "sentMetrics": result["sent_metrics"],
        "rules": [
            {field: metric.get(field) for field in CACHED_RULE_FIELDS}
            for metric in response.get("metrics", [])
        ],
    }


def write_json_atomically(path, content):
    """Writes content to path so that a failed write leaves the old file whole.

    A full disk would otherwise leave a truncated cache that the next offline
    check rejects. The temporary name includes the process ID, so two saves
    of the same run cannot write to one file.
    """
    temp_path = f"{path}.{os.getpid()}.tmp"
    try:
        with open(temp_path, "w", encoding="utf-8") as temp_file:
            json.dump(content, temp_file, indent=2)
            temp_file.write("\n")
        os.replace(temp_path, path)
    finally:
        # After the replace there is no temporary file. A failed cleanup must
        # not hide the error that stopped the write.
        try:
            os.unlink(temp_path)
        except OSError:
            pass


def save_cache(results, cache_dir, endpoint, job_name):
    """Writes one cache file per run the dashboard judged.

    Returns (report_lines, ok). Only a pass or fail reply is saved. Any other
    run keeps the file an earlier save left, so an outage, a missing API key,
    or a wrong job name does not replace a good cache with an empty one.
    """
    lines, ok, saved = [], True, 0
    for result in results:
        identity = f"{result['platform']}/{result['design']}/{result['variant']}"
        if result["status"] not in ("pass", "fail"):
            reason = result["error"] or f"the dashboard answered {result['status']}"
            lines.append(f"[WARN] {identity}: not cached: {reason}")
            continue
        record = cache_record(result, endpoint, job_name)
        try:
            check_cache_record(record)
            check_unruled_metrics(result["response"])
        except CacheError as error:
            # A nightly pass compares nothing, so there is nothing to save. Any
            # other reply the cache cannot use means this script is out of date
            # with the dashboard, so the save fails.
            if (
                result["status"] == "pass"
                and record["baseBuildId"] is None
                and record["baselineStrategy"] == "nightly-accepted"
                and not record["rules"]
            ):
                lines.append(f"[WARN] {identity}: not cached: {error}")
            else:
                lines.append(f"[ERROR] {identity}: not cached: {error}")
                ok = False
            continue
        path = cache_path(
            cache_dir, result["platform"], result["design"], result["variant"]
        )
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            write_json_atomically(path, record)
            saved += 1
        except OSError as error:
            lines.append(f"[ERROR] {identity}: could not save {path}: {error}")
            ok = False
    lines.append(f"[INFO] Saved {saved} cache file(s) under {cache_dir}")
    return lines, ok


def cached_operator(rule):
    """Rebuilds the operator the dashboard applied for a saved rule.

    The reply names the applied mode but the rule's own comparisonType, so the
    operator follows palantir Services/Threshold.cs: PeriodPadding and its
    no-period fallback compare >=, Metric compares <=, and Direct compares ==
    for anything but a lower- or higher-is-better rule.
    """
    mode, direction = rule["mode"], rule["comparisonType"]
    if mode == "PeriodPadding" or (
        mode == "Padding" and rule["ruleSource"] == "rule_config_no_period"
    ):
        return ">="
    if mode == "Metric":
        return "<="
    if mode == "Direct":
        direct = {
            "LowerIsBetter": "<=",
            "HigherIsBetter": ">=",
            "Timing": "==",
            "Equal": "==",
        }
        if direction in direct:
            return direct[direction]
    padding = {
        "LowerIsBetter": "<=",
        "HigherIsBetter": ">=",
        "Timing": ">=",
        "Equal": "==",
    }
    if mode == "Padding" and direction in padding:
        return padding[direction]
    raise CacheError(f"unknown rule {mode!r}/{direction!r} for {rule['metricName']}")


def is_text_or_none(value):
    return value is None or isinstance(value, str)


def is_finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:  # an int too large for a float
        return False


def check_rule(rule):
    """Raises CacheError unless judge_cached_rule can use the saved rule.

    The dashboard sends a metric that the baseline build lacks with no baseline
    value and no limit. Any other rule needs both as finite numbers: json.load
    accepts NaN, and every comparison with NaN is false, so a NaN limit would
    pass any run.
    """
    if not isinstance(rule, dict) or any(f not in rule for f in CACHED_RULE_FIELDS):
        raise CacheError(f"incomplete rule {rule!r}")
    name = rule["metricName"]
    if not isinstance(name, str):
        raise CacheError(f"a rule has the metric name {name!r}")
    for field in ("mode", "comparisonType", "ruleSource"):
        if not is_text_or_none(rule[field]):
            raise CacheError(f"{field} of {name} is {rule[field]!r}")
    if rule["baseValue"] is None and rule["thresholdValue"] is None:
        if (
            rule["mode"] is None
            and rule["comparisonType"] is None
            and rule["ruleSource"] in (None, "none")
        ):
            return
        raise CacheError(f"rule for {name} has no baseline value or limit")
    for field in ("baseValue", "thresholdValue"):
        if not is_finite_number(rule[field]):
            raise CacheError(f"{field} of {name} is {rule[field]!r}")
    cached_operator(rule)


# The fields a cache record must have, and the test each value must pass. The
# report formats these values, so a wrong type would stop the whole sweep.
CACHE_FIELDS = {
    "baseBuildId": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "baseCommitSha": is_text_or_none,
    "baselineStrategy": is_text_or_none,
    "baselinePipeline": is_text_or_none,
    "savedAt": is_text_or_none,
    "sentMetrics": lambda value: isinstance(value, list)
    and all(isinstance(name, str) for name in value),
    "rules": lambda value: isinstance(value, list),
}


def check_cache_record(cache):
    """Raises CacheError unless replay_cache can use the cache record.

    save_cache checks a record before it writes it, so a reply that the cache
    cannot use keeps the earlier file. load_cache checks it again, because the
    file can change after the save.
    """
    if (
        not isinstance(cache, dict)
        or type(cache.get("format")) is not int
        or cache["format"] != CACHE_FORMAT
    ):
        raise CacheError(f"not a format {CACHE_FORMAT} cache record")
    # A nightly run passes with no baseline build: nothing was compared.
    if cache.get("baseBuildId") is None:
        raise CacheError(
            f"no baseline build (strategy {cache.get('baselineStrategy')!r})"
        )
    for field, valid in CACHE_FIELDS.items():
        if field not in cache or not valid(cache[field]):
            raise CacheError(f"unusable {field}: {cache.get(field)!r}")
    for rule in cache["rules"]:
        check_rule(rule)
    if not any(rule["baseValue"] is not None for rule in cache["rules"]):
        raise CacheError("no rules with a baseline value and limit")


def check_unruled_metrics(response):
    """Raises CacheError if a reply metric with no rule was judged.

    The cache keeps no per-metric status, and replay reports a rule with no
    baseline value and no limit as missing from the baseline. A metric in that
    form that the dashboard passed or failed would replay with another status,
    so a failed metric would pass offline.
    """
    for metric in response.get("metrics", []):
        if (
            metric.get("baseValue") is None
            and metric.get("thresholdValue") is None
            and metric.get("status") != "missing_from_baseline"
        ):
            raise CacheError(
                f"{metric.get('metricName')} is {metric.get('status')!r}"
                " with no baseline value or limit"
            )


def judge_cached_rule(rule, target):
    """Returns the dashboard's per-metric result for a rule that check_rule accepts."""
    if rule["baseValue"] is None:
        return {
            "metricName": rule["metricName"],
            "targetValue": target,
            "status": "missing_from_baseline",
            "ruleSource": "none",
        }
    # Floats, not the dashboard's decimals: the online path parses the reply as
    # float, so the saved limit already has float precision. The verdicts can
    # differ only for a target within one float step of the limit.
    base, limit = rule["baseValue"], rule["thresholdValue"]
    operator = cached_operator(rule)
    if operator == "<=":
        violated = target > limit
    elif operator == ">=":
        violated = target < limit
    else:
        violated = target != limit
    # The dashboard divides by |base|, so the sign follows the change.
    if base == 0:
        delta = 0.0 if target == 0 else None
    else:
        delta = (target - base) / abs(base) * 100
    return {
        **rule,
        "targetValue": target,
        "deltaPct": delta,
        "status": "fail" if violated else "pass",
    }


def load_cache(path):
    """Returns the saved reply at path, None if there is none, or raises CacheError.

    Only a missing file means no cache. A file that cannot be read, or that
    check_cache_record rejects, is damaged. It is not a design without a
    baseline.
    """
    try:
        with open(path, encoding="utf-8") as cache_file:
            cache = json.load(cache_file)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise CacheError(f"could not read {path}: {error}") from error
    # json.JSONDecodeError is a ValueError. The decoder also raises a plain
    # ValueError for an integer that is too long, and RecursionError for
    # nesting that is too deep.
    except (UnicodeError, ValueError, RecursionError) as error:
        raise CacheError(
            f"{path} is damaged: {error}. Save the cache again."
        ) from error
    try:
        check_cache_record(cache)
    except CacheError as error:
        raise CacheError(f"{path}: {error}. Save the cache again.") from error
    return cache


def replay_cache(cache_dir, payload):
    """Judges a check payload against a saved reply, as the dashboard would.

    Returns (reply, error_message) like post_check, with the reply in the
    dashboard's format, so the report and the exit status are the same as
    online. Raises CacheError for an unusable file.
    """
    # load_metadata already left out NaN and Infinity, for both paths, so
    # every target here is finite.
    targets = payload["Metrics"]

    path = cache_path(
        cache_dir,
        payload["PlatformName"],
        payload["DesignName"],
        payload["VariantName"],
    )
    cache = load_cache(path)
    if cache is None:
        reply = {"status": "no_baseline", "baselineStrategy": f"no cache file {path}"}
        return reply, None

    # The dashboard reports only the metrics it was sent, so a saved rule for a
    # metric this run does not have is skipped, not reported as missing.
    metrics = [
        judge_cached_rule(rule, targets[rule["metricName"]])
        for rule in cache["rules"]
        if rule["metricName"] in targets
    ]

    # A metric the saved request left out, for example one that was not finite
    # then, has no saved rule, but the dashboard can have one. So a run that
    # would pass is inconclusive until the cache is saved again.
    sent = set(cache["sentMetrics"])
    unjudged = sorted(name for name in targets if name not in sent)
    statuses = [metric["status"] for metric in metrics]
    if "fail" in statuses:
        status = "fail"
    elif "pass" in statuses and not unjudged:
        status = "pass"
    else:
        status = "inconclusive"
    return {
        "status": status,
        "offline": True,
        "unjudged": unjudged,
        "baselineStrategy": (
            f"{cache['baselineStrategy'] or 'none'}, cached {cache['savedAt'] or '?'}"
        ),
        "baselinePipeline": cache["baselinePipeline"],
        "baseBuildId": cache["baseBuildId"],
        "baseCommitSha": cache["baseCommitSha"],
        "totals": {
            "passed": statuses.count("pass"),
            "failed": statuses.count("fail"),
            "missingFromBaseline": statuses.count("missing_from_baseline"),
        },
        "metrics": metrics,
    }, None
