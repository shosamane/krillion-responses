"""Validate and publish a single cumulative snapshot. Requires a disposable CI checkout."""
import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zipfile import ZipFile
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def inspect_zip(source, day):
    with ZipFile(source) as z:
        names = {"today.json", "popularity.json", "answers.csv"}
        require(sorted(z.namelist()) == sorted(names | {"manifest.json"}), "wrong ZIP members")
        meta = json.loads(z.read("manifest.json"))
        for name in names:
            require(hashlib.sha256(z.read(name)).hexdigest() == meta["sha256"][name], "bad checksum")
        game = json.loads(z.read("today.json"))
        counts = json.loads(z.read("popularity.json"))
    require(set(game) == {"date", "dayNumber", "prompts", "resetsAt"} and
            set(counts) == {"date", "asOf", "prompts"}, "unexpected source fields")
    stamp = datetime.fromisoformat(counts["asOf"])
    require(stamp.tzinfo and stamp == datetime.fromisoformat(meta["as_of_et"]), "invalid timestamp")
    stamp = stamp.astimezone(ET)
    require(game["date"] == counts["date"] == day == stamp.date().isoformat(), "wrong day")
    require(len(game["prompts"]) == 7 and all(
        set(q) == {"id", "text"} and isinstance(q["text"], str) and q["text"].strip()
        for q in game["prompts"]), "unexpected question format")
    ids = {f"p{i}" for i in range(1, 8)}
    require({q["id"] for q in game["prompts"]} == set(counts["prompts"]) == ids, "missing prompt")
    totals = {}
    for key, values in counts["prompts"].items():
        require(values and all(type(v) is int and v >= 0 for v in values.values()), "invalid count")
        totals[key] = sum(values.values())
        require(totals[key] > 0 and meta["prompts"][key] ==
                [len(values), totals[key], list(values.values()).count(1)], "incorrect totals")
    return stamp, game["dayNumber"], totals


def newer(candidate, previous):
    stamp, dive, totals = candidate
    old, old_dive, old_totals = previous
    require(dive == old_dive, "dive number changed")
    if stamp <= old:
        return False
    require(all(totals[k] >= n for k, n in old_totals.items()), "prompt totals regressed")
    return True


def fresh(stamp, now):
    return -60 <= (now - stamp).total_seconds() <= 600


def delay(now):
    target = now.replace(hour=23, minute=55, second=5, microsecond=0)
    return max(0, (target - now).total_seconds()) if now.hour == 23 and now.minute >= 15 else 0


def git(*args, data=None):
    return subprocess.check_output(["git", *args], input=data).strip()


def publish(path, day):
    import io
    candidate = inspect_zip(path, day)
    require(fresh(candidate[0], datetime.now(ET)), "stale or future feed")
    target = f"data/krillion_{day}.zip"
    for attempt in range(3):
        try:
            git("fetch", "--quiet", "origin", "refs/heads/main")
            head = git("rev-parse", "FETCH_HEAD").decode()
            if git("ls-tree", head, "--", target):
                raw = subprocess.check_output(["git", "show", f"{head}:{target}"])
                previous = inspect_zip(io.BytesIO(raw), day)
                if not newer(candidate, previous):
                    print("The published file is already as recent or newer.")
                    return
            git("read-tree", head)
            blob = git("hash-object", "-w", str(path)).decode()
            git("update-index", "--add", "--cacheinfo", "100644", blob, target)
            tree = git("write-tree").decode()
            commit = git("commit-tree", tree, "-p", head, "-m",
                         f"Archive {day} counts as of {candidate[0]:%H:%M:%S} ET").decode()
            git("push", "origin", f"{commit}:refs/heads/main")
            print("Published", candidate[0], blob)
            return
        except subprocess.CalledProcessError:
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))


def capture(day):
    from tempfile import TemporaryDirectory
    for attempt in range(3):
        if datetime.now(ET).date().isoformat() != day:
            raise RuntimeError("Game date changed before capture")
        try:
            with TemporaryDirectory() as tmp:
                subprocess.run([sys.executable, str(Path("krillion.py").resolve()), day],
                               cwd=tmp, check=True, timeout=55)
                path, = Path(tmp).glob("krillion_*.zip")
                publish(path, day)
                return
        except (subprocess.SubprocessError, ValueError) as error:
            print(f"Attempt {attempt + 1} failed: {error}", flush=True)
            if attempt == 2:
                raise
            time.sleep(8 * (attempt + 1))


if __name__ == "__main__":
    now = datetime.now(ET)
    day = now.date().isoformat()
    wait = delay(now)
    if wait:
        try:
            capture(day)
        except Exception as exc:
            print(f"::warning::Preliminary capture failed. Retrying at target time. {exc}")
        remaining = (now + timedelta(seconds=wait) - datetime.now(ET)).total_seconds()
        time.sleep(max(0, remaining))
    capture(day)
