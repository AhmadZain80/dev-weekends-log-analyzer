# ANSWERS

## How to run
- Install Python 3.9+.
- Generate a sample log file:
  - `python scripts/generate_log.py --output sample.log --lines 10000`
- Run the analyzer:
  - `python src/log_analyzer.py --input sample.log`

## Stack choice
I picked a Python CLI because it is available on most systems, good for text parsing, and quick to iterate on for a log-processing task. A worse choice here would be a heavy web framework because it adds setup and runtime overhead without helping the core requirement of parsing huge, messy text files.

## One real edge case
The analyzer handles log lines where the status code is missing but the response time is still present (for example: `... /api/users 142ms`). This is handled in `src/log_analyzer.py` around lines 141-158 where the parser detects a response-time token and treats the status as missing. Without this, those lines would be marked malformed and their response times would be dropped from the slow-request and endpoint statistics.

## AI usage
- Tool: GitHub Copilot (GPT-5.2-Codex). Asked it to design the parsing approach, generate the CLI/report structure, and draft the generator script and README.
- Change made: The initial AI draft treated any missing status as a malformed line. I changed the parser to detect response-time tokens in the status position and recover the line so it still contributes to metrics.

## Honest gap
The report uses averages and max values only. With an extra day I would add percentile latency (p95/p99) using a streaming quantile estimator and expose it in the report for more realistic performance insight.
