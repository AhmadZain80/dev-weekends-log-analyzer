import argparse
import json
import random
import time
from datetime import datetime, timedelta

METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]
PATHS = [
    "/api/users",
    "/api/users/12",
    "/api/login",
    "/api/orders",
    "/api/orders/42",
    "/health",
    "/",
]
STATUS_CODES = [200, 201, 204, 301, 400, 401, 403, 404, 500, 502, 503]
USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
    "curl/8.0.1",
    "PostmanRuntime/7.32.3",
    "okhttp/4.11.0",
]
REFERRERS = [
    "https://example.com/home",
    "https://example.com/login",
    "https://example.com/products?id=42",
]


def random_ip():
    return ".".join(str(random.randint(1, 254)) for _ in range(4))


def random_timestamp(base_dt):
    delta = timedelta(seconds=random.randint(-3600, 3600))
    return base_dt + delta


def format_timestamp(dt, style):
    if style == "iso":
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    if style == "slash":
        return dt.strftime("%Y/%m/%d %H:%M:%S")
    if style == "dash":
        return dt.strftime("%d-%b-%Y %H:%M:%S")
    if style == "epoch":
        return str(int(dt.timestamp()))
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def format_response_time(ms, style):
    if style == "ms":
        return f"{int(ms)}ms"
    if style == "s":
        return f"{ms / 1000:.3f}s"
    if style == "bare":
        return str(int(ms))
    return f"{int(ms)}ms"


def build_log_line(base_dt):
    dt = random_timestamp(base_dt)
    ip = random_ip()
    method = random.choice(METHODS)
    path = random.choice(PATHS)
    status = random.choice(STATUS_CODES)
    rt_ms = max(1, int(random.gauss(120, 80)))

    ts_style = random.choices(["iso", "slash", "dash", "epoch"], [70, 10, 10, 10])[0]
    rt_style = random.choices(["ms", "s", "bare"], [70, 15, 15])[0]

    ts = format_timestamp(dt, ts_style)
    rt = format_response_time(rt_ms, rt_style)

    base = f"{ts} {ip} {method} {path} {status} {rt}"

    # Add extra fields sometimes
    if random.random() < 0.2:
        ua = random.choice(USER_AGENTS)
        ref = random.choice(REFERRERS)
        base = f"{base} \"{ua}\" \"{ref}\""

    # Missing status occasionally
    if random.random() < 0.05:
        base = f"{ts} {ip} {method} {path} {rt}"

    # Status replaced with '-'
    if random.random() < 0.05:
        base = f"{ts} {ip} {method} {path} - {rt}"

    return base


def build_json_line(base_dt):
    dt = random_timestamp(base_dt)
    payload = {
        "timestamp": format_timestamp(dt, random.choice(["iso", "slash", "dash", "epoch"])),
        "ip": random_ip(),
        "method": random.choice(METHODS),
        "path": random.choice(PATHS),
        "status": random.choice(STATUS_CODES),
        "response_time": format_response_time(max(1, int(random.gauss(120, 80))), random.choice(["ms", "s", "bare"])),
    }
    return json.dumps(payload)


def build_malformed_line():
    options = [
        "",
        "incomplete line without enough fields",
        "2024-03-15T14:23:01Z GET /api/users",
        "Traceback (most recent call last):",
        "  File \"app.py\", line 10, in <module>",
    ]
    return random.choice(options)


def generate_log(output_path, lines):
    random.seed(42)
    base_dt = datetime.utcnow()

    with open(output_path, "w", encoding="utf-8") as handle:
        for _ in range(lines):
            roll = random.random()
            if roll < 0.05:
                line = build_malformed_line()
            elif roll < 0.10:
                line = build_json_line(base_dt)
            else:
                line = build_log_line(base_dt)
            handle.write(line + "\n")


def main():
    parser = argparse.ArgumentParser(description="Generate synthetic log data for the analyzer.")
    parser.add_argument("--output", required=True, help="Path to write the generated log file.")
    parser.add_argument("--lines", type=int, default=10000, help="Number of lines to generate.")
    args = parser.parse_args()

    generate_log(args.output, args.lines)
    print(f"Wrote {args.lines} lines to {args.output}")


if __name__ == "__main__":
    main()
