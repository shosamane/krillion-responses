# Krillion response distributions

Independent snapshots of the aggregate response counts published by [Krillion](https://krillion.io/). Contains game spoilers. No individual play histories are collected.

[Browse the data](data/) and download one ZIP per game day. If several files cover the same date, choose the latest Eastern timestamp. **Never add snapshots together.** Each contains cumulative counts through the source timestamp.

The first snapshot, December 15, 2026 at 11:27:06 a.m. Eastern, is a daytime baseline. It contains 38,113 prompt–answer pairs, including 5,660 with count one, across 27,827,110 recorded submissions.

## Files inside each archive

- `answers.csv` contains one row per returned answer per prompt. The key within a snapshot is (date, prompt_id, answer). Fields include dive number, prompt text, count, prompt_total, share and as_of. Share equals count divided by the sum of counts returned for that prompt. Import answer text as strings to preserve spelling and numeric labels.
- `today.json` and `popularity.json` preserve the question and count responses from the game's /api/today and dated /api/answer-popularity feeds.
- `manifest.json` records source URLs, Eastern snapshot time, per-question totals, and SHA-256 hashes. Retrieval time may be null for an imported capture.

## Coverage

The workflow targets 11:25 and 11:55 p.m. New York time. Delays, access restrictions and outages can leave gaps. Check the source timestamp before comparing days. Counts describe reported submissions and cannot establish unique player counts, rejected guesses, original spellings or final totals. No rarity tiers are inferred.

## Read the latest available snapshot for each day

Run from the repository root with Python 3.11+.

```python
import csv, io, zipfile
from pathlib import Path

latest = {p.name.split('_')[1]: p for p in sorted(Path('data').glob('krillion_*_ET.zip'))}
for day, path in latest.items():
    with zipfile.ZipFile(path) as z, z.open('answers.csv') as raw:
        rows = csv.DictReader(io.TextIOWrapper(raw, encoding='utf-8', newline=''))
        print(day, sum(int(row['count']) for row in rows))
```

To rebuild from saved data, pass a text file containing compact today JSON on the first line and compact popularity JSON on the second to `python3 krillion.py YYYY-MM-DD snapshot.txt` in an empty directory with the script. Use live collection only where permitted. The collector rejects duplicate keys, wrong dates, missing prompt maps and invalid counts, then checks every exported answer and count against the JSON.
