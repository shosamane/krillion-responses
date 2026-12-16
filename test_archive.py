import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zipfile import BadZipFile
import publish as p

ROOT = Path(__file__).resolve().parent
DAY = "2026-12-16"
NOW = datetime(2026, 12, 16, 23, 55, tzinfo=p.ET)
GAME = dict(date=DAY, dayNumber=154, resetsAt="2026-12-17T05:00:00Z",
            prompts=[dict(id=f"p{i}", text=f"Q{i}") for i in range(1, 8)])
DATA = dict(date=DAY, asOf=NOW.isoformat(),
            prompts={q["id"]: {"Zürich, 🐳": 1, "001": 0, "A": 12} for q in GAME["prompts"]})


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)

    def build(self, data=DATA, fail=False):
        Path("input.txt").write_text(json.dumps(GAME) + "\n" + json.dumps(data))
        result = subprocess.run([sys.executable, str(ROOT / "krillion.py"), DAY, "input.txt"],
                                capture_output=True)
        self.assertEqual(result.returncode != 0, fail, result.stderr)
        if not fail:
            return next(Path.cwd().glob("krillion_*.zip"))

    def test_roundtrip_and_damage(self):
        path = self.build()
        self.assertEqual(p.inspect_zip(path, DAY)[2]["p1"], 13)
        with self.assertRaises(ValueError):
            p.inspect_zip(path, "2026-12-17")
        path.write_bytes(path.read_bytes()[:-24])
        with self.assertRaises(BadZipFile):
            p.inspect_zip(path, DAY)

    def test_bad_feeds(self):
        for value in [True, -1, None, 1.2, "10"]:
            bad = copy.deepcopy(DATA)
            bad["prompts"]["p1"]["A"] = value
            self.build(bad, True)
        self.build(dict(DATA, prompts={}), True)
        self.build(dict(DATA, date="2026-12-17"), True)
        self.build(dict(DATA, asOf="2026-12-17T05:01:00Z"), True)
        self.assertFalse(list(Path.cwd().glob("*.zip")))

    def test_window(self):
        for month in [7, 12]:
            t = NOW.replace(month=month, minute=23)
            self.assertEqual(p.delay(t), 32 * 60 + 5)
            self.assertEqual(p.delay(t.replace(minute=59)), 0)
            self.assertEqual(p.delay(t.replace(hour=10, minute=41)), 0)
        self.assertFalse(p.fresh(NOW - timedelta(minutes=11), NOW))
        self.assertFalse(p.fresh(NOW + timedelta(minutes=2), NOW))

    def test_midnight(self):
        with patch.object(p, "datetime", wraps=datetime) as clock, patch.object(p.subprocess, "run") as run:
            clock.now.return_value = NOW + timedelta(minutes=6)
            with self.assertRaises(RuntimeError):
                p.capture(DAY)
            run.assert_not_called()

    def test_regression(self):
        with self.assertRaises(ValueError):
            p.newer((NOW, 1, {"p1": 4}), (NOW - timedelta(seconds=1), 1, {"p1": 5}))

    def test_safe_push(self):
        path = self.build()
        env = dict(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                   GIT_AUTHOR_NAME="Test", GIT_COMMITTER_NAME="Test",
                   GIT_AUTHOR_EMAIL="test@example.invalid", GIT_COMMITTER_EMAIL="test@example.invalid")
        with patch.dict(os.environ, env), patch.object(p, "datetime", wraps=datetime) as clock:
            clock.now.return_value = NOW
            p.git("init", "-q", "--bare", "remote")
            p.git("init", "-q", "-b", "main", "client")
            os.chdir("client")
            p.git("remote", "add", "origin", str(Path("../remote").resolve()))
            Path("keep").write_text("unchanged")
            p.git("add", "keep")
            p.git("commit", "-qm", "start")
            p.git("push", "-q", "origin", "main")
            p.publish(path, DAY)
            later = self.build(dict(DATA, asOf=(NOW + timedelta(seconds=15)).isoformat()))
            real_git = p.git
            failures = []
            def race(*args, **kwargs):
                if args[0] == "push" and not failures:
                    failures.append(True)
                    raise subprocess.CalledProcessError(1, "git push")
                return real_git(*args, **kwargs)
            with patch.object(p, "git", race), patch.object(p.time, "sleep"):
                p.publish(later, DAY)
            self.assertEqual(len(failures), 1)
            p.publish(path, DAY)
            self.assertEqual(p.git("ls-tree", "-r", "--name-only", "origin/main").splitlines(),
                             [b"data/krillion_2026-12-16.zip", b"keep"])
            self.assertEqual(p.git("rev-parse", "origin/main:data/krillion_2026-12-16.zip"),
                             p.git("hash-object", str(later)))
