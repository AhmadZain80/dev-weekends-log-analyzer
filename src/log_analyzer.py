import argparse
import json
import shlex
from collections import Counter
from datetime import datetime, timezone
import heapq


TIME_FORMATS = [
    "%Y/%m/%d %H:%M:%S",
    "%d-%b-%Y %H:%M:%S",
]


def parse_timestamp(value):
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None

    if value.isdigit() and len(value) >= 10:
        try:
            return datetime.fromtimestamp(int(value), tz=timezone.utc)
        except ValueError:
            return None

    if "T" in value and value.endswith("Z"):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None

    for fmt in TIME_FORMATS:
        try:
            dt = datetime.strptime(value, fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    return None


def looks_like_response_time(token):
    if token is None:
        return False
    token = token.strip()
    if token.endswith("ms") or token.endswith("s"):
        return True
    try:
        float(token)
        return True
    except ValueError:
        return False


def parse_response_time(token):
    if token is None:
        return None
    token = token.strip()
    if token.endswith("ms"):
        try:
            return float(token[:-2])
        except ValueError:
            return None
    if token.endswith("s"):
        try:
            return float(token[:-1]) * 1000
        except ValueError:
            return None
    try:
        return float(token)
    except ValueError:
        return None


def parse_json_line(line):
    try:
        payload = json.loads(line)
    except json.JSONDecodeError:
        return None

    timestamp = payload.get("timestamp") or payload.get("time")
    ip = payload.get("ip")
    method = payload.get("method")
    path = payload.get("path")
    status = payload.get("status")
    response_time = payload.get("response_time") or payload.get("latency") or payload.get("duration")

    if response_time is not None and not isinstance(response_time, str):
        response_time = str(response_time)

    return {
        "timestamp": timestamp,
        "ip": ip,
        "method": method,
        "path": path,
        "status": status,
        "response_time": response_time,
        "extra_fields": 0,
        "format": "json",
    }


def parse_text_line(line):
    tokens = shlex.split(line)
    if len(tokens) < 4:
        return None

    idx = 0
    ts_token = tokens[0]
    if ts_token.isdigit() and len(ts_token) >= 10:
        timestamp = ts_token
        idx = 1
    elif "T" in ts_token and ts_token.endswith("Z"):
        timestamp = ts_token
        idx = 1
    elif len(tokens) > 1 and ":" in tokens[1]:
        timestamp = f"{tokens[0]} {tokens[1]}"
        idx = 2
    else:
        timestamp = ts_token
        idx = 1

    if len(tokens) <= idx + 2:
        return None

    ip = tokens[idx]
    method = tokens[idx + 1]
    path = tokens[idx + 2]

    status_token = tokens[idx + 3] if len(tokens) > idx + 3 else None
    response_token = tokens[idx + 4] if len(tokens) > idx + 4 else None

    extra_start = idx + 5
    missing_status = False

    if status_token is None:
        return None

    if response_token is None and looks_like_response_time(status_token):
        missing_status = True
        response_token = status_token
        status_token = None
        extra_start = idx + 4

    if status_token == "-":
        missing_status = True
        status_token = None

    if response_token is None:
        return None

    if status_token is not None and looks_like_response_time(status_token) and response_token is not None:
        missing_status = True
        response_token = status_token
        status_token = None
        extra_start = idx + 4

    extra_fields = max(0, len(tokens) - extra_start)

    return {
        "timestamp": timestamp,
        "ip": ip,
        "method": method,
        "path": path,
        "status": status_token,
        "response_time": response_token,
        "extra_fields": extra_fields,
        "missing_status": missing_status,
        "format": "text",
    }


def parse_line(line):
    stripped = line.strip()
    if not stripped:
        return {"blank": True}

    if stripped.startswith("{"):
        json_line = parse_json_line(stripped)
        if json_line is None:
            return None
        return json_line

    return parse_text_line(stripped)


def update_time_range(time_value, current_range):
    if time_value is None:
        return current_range
    if current_range[0] is None or time_value < current_range[0]:
        current_range[0] = time_value
    if current_range[1] is None or time_value > current_range[1]:
        current_range[1] = time_value
    return current_range


def analyze_log(path, top_n, slow_n):
    totals = Counter()
    status_counts = Counter()
    method_counts = Counter()
    endpoint_counts = Counter()
    endpoint_latency = {}
    slowest_requests = []
    time_range = [None, None]
    malformed_samples = []

    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            totals["lines"] += 1
            parsed = parse_line(line)

            if parsed is None:
                totals["malformed"] += 1
                if len(malformed_samples) < 5:
                    malformed_samples.append(line.strip()[:200])
                continue

            if parsed.get("blank"):
                totals["blank"] += 1
                continue

            totals["parsed"] += 1

            if parsed.get("format") == "json":
                totals["json"] += 1

            if parsed.get("extra_fields", 0) > 0:
                totals["extra_fields"] += 1

            if parsed.get("missing_status"):
                totals["missing_status"] += 1

            timestamp = parse_timestamp(parsed.get("timestamp"))
            if timestamp is None:
                totals["bad_timestamp"] += 1
            else:
                update_time_range(timestamp, time_range)

            response_ms = parse_response_time(parsed.get("response_time"))
            if response_ms is None:
                totals["bad_response_time"] += 1
                continue

            method = parsed.get("method") or "?"
            path_value = parsed.get("path") or "?"
            ip = parsed.get("ip") or "?"

            status = parsed.get("status")
            if status is None:
                status_label = "missing"
            else:
                try:
                    status_label = str(int(status))
                except ValueError:
                    status_label = "invalid"
                    totals["bad_status"] += 1

            status_counts[status_label] += 1
            method_counts[method] += 1
            endpoint_counts[path_value] += 1

            stats = endpoint_latency.setdefault(path_value, {"count": 0, "total": 0.0, "max": 0.0})
            stats["count"] += 1
            stats["total"] += response_ms
            stats["max"] = max(stats["max"], response_ms)

            slow_entry = (response_ms, method, path_value, status_label, ip, parsed.get("timestamp"))
            if len(slowest_requests) < slow_n:
                heapq.heappush(slowest_requests, slow_entry)
            else:
                heapq.heappushpop(slowest_requests, slow_entry)

    return {
        "totals": totals,
        "status_counts": status_counts,
        "method_counts": method_counts,
        "endpoint_counts": endpoint_counts,
        "endpoint_latency": endpoint_latency,
        "slowest_requests": sorted(slowest_requests, key=lambda item: item[0], reverse=True),
        "time_range": time_range,
        "malformed_samples": malformed_samples,
    }


def format_time_range(time_range):
    start, end = time_range
    if start is None or end is None:
        return "unknown"
    return f"{start.isoformat()} -> {end.isoformat()}"


def print_report(results, top_n, slow_n):
    totals = results["totals"]
    print("Log Summary")
    print("-----------")
    print(f"Lines read: {totals['lines']}")
    print(f"Parsed lines: {totals['parsed']}")
    print(f"Malformed lines: {totals['malformed']}")
    print(f"Blank lines: {totals['blank']}")
    print(f"JSON lines: {totals['json']}")
    print(f"Lines with extra fields: {totals['extra_fields']}")
    print(f"Missing status lines: {totals['missing_status']}")
    print(f"Bad timestamps: {totals['bad_timestamp']}")
    print(f"Bad response times: {totals['bad_response_time']}")
    print(f"Bad status values: {totals['bad_status']}")
    print(f"Time range: {format_time_range(results['time_range'])}")

    if results["malformed_samples"]:
        print("\nMalformed samples (first 5):")
        for sample in results["malformed_samples"]:
            print(f"  - {sample}")

    print("\nStatus codes:")
    for status, count in results["status_counts"].most_common():
        print(f"  {status:>7} : {count}")

    print("\nHTTP methods:")
    for method, count in results["method_counts"].most_common():
        print(f"  {method:>7} : {count}")

    print(f"\nTop {top_n} endpoints by count:")
    for path_value, count in results["endpoint_counts"].most_common(top_n):
        print(f"  {path_value:<30} {count}")

    print(f"\nTop {top_n} endpoints by average response time:")
    averages = []
    for path_value, stats in results["endpoint_latency"].items():
        avg = stats["total"] / stats["count"]
        averages.append((avg, path_value, stats["count"], stats["max"]))
    for avg, path_value, count, max_val in sorted(averages, reverse=True)[:top_n]:
        print(f"  {path_value:<30} avg={avg:.1f}ms max={max_val:.1f}ms count={count}")

    print(f"\nTop {slow_n} slowest requests:")
    for ms, method, path_value, status, ip, timestamp in results["slowest_requests"]:
        print(f"  {ms:>8.1f}ms {status:>7} {method:<6} {path_value:<24} {ip:<15} {timestamp}")


def main():
    parser = argparse.ArgumentParser(description="Analyze mixed-format server log files.")
    parser.add_argument("--input", required=True, help="Path to the log file to analyze.")
    parser.add_argument("--top", type=int, default=10, help="Top N endpoints to display.")
    parser.add_argument("--slow", type=int, default=10, help="Top N slowest requests to display.")
    args = parser.parse_args()

    results = analyze_log(args.input, args.top, args.slow)
    print_report(results, args.top, args.slow)


if __name__ == "__main__":
    main()
