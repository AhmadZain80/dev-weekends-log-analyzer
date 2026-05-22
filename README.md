# Log Analyzer

A CLI tool that analyzes mixed-format server logs and produces a summary report that is resilient to malformed lines and format changes.

## Requirements
- Python 3.9+

## How to run
1) Generate a sample log file:

```bash
python scripts/generate_log.py --output sample.log --lines 10000
```

2) Analyze the log:

```bash
python src/log_analyzer.py --input sample.log
```

Optional flags:
- `--top 10` to control top-N endpoint lists
- `--slow 10` to control the slowest request list
