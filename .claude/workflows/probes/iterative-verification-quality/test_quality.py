#!/usr/bin/env python3
"""The hidden checks must accept correct work and catch plausible mistakes; the arms must
differ only as intended."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quality  # noqa: E402
import tasks  # noqa: E402

MERGE = '''import csv, sys
from datetime import datetime
from pathlib import Path
crm, shop, out = sys.argv[1:]
def rows():
    with open(crm, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            yield 1, [r["email"], r["name"], r["phone"], r["updated"]]
    with open(shop, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            yield 0, [r["E-mail"], r["Full name"], r["Phone"], datetime.strptime(r["Last change"].strip(), "%d.%m.%Y").strftime("%Y-%m-%d")]
best, rejects = {}, []
for pri, r in rows():
    r[0] = r[0].strip().lower()
    if not r[0]:
        rejects.append(r)
        continue
    best.setdefault(r[0], []).append((r[3], pri, r))
def write(p, data):
    with open(p, "w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows([["email", "name", "phone", "updated"], *data])
final = []
for e in sorted(best):
    c = sorted(best[e], key=lambda x: x[:2], reverse=True)
    r = c[0][2]
    r[2] = next((x[2][2] for x in c if x[2][2].strip()), "")
    final.append(r)
write(out, final)
write(Path(out).parent / "rejects.csv", rejects)
'''
ROTATE = r'''#!/bin/bash
set -euo pipefail
dir=${1-} keep=${2-} dry=${3-}
[[ -d $dir ]] || { echo "no folder" >&2; exit 1; }
[[ $keep =~ ^[1-9][0-9]*$ ]] || { echo "bad keep" >&2; exit 1; }
re='^(.+) ([0-9]{4}-[0-9]{2}-[0-9]{2})\.tar\.gz$'
declare -A seen
while IFS= read -r -d '' p; do
  f=${p##*/}
  [[ $f =~ $re ]] || continue
  s=${BASH_REMATCH[1]}
  seen[$s]=$(( ${seen[$s]:-0} + 1 ))
  if (( ${seen[$s]} > keep )); then
    if [[ $dry == --dry-run ]]; then echo "$f"; else rm -- "$p"; fi
  fi
done < <(find "$dir" -maxdepth 1 -type f -print0 | sort -zr)
'''
PAYDAY = '''import re, sys
from datetime import date, timedelta
from pathlib import Path
m = re.fullmatch(r"(\\d{4})-(\\d{2})", sys.argv[1]) if len(sys.argv) == 2 else None
if not m or not 1 <= int(m[2]) <= 12:
    sys.exit("usage: payday.py YYYY-MM")
y, mo = int(m[1]), int(m[2])
yearly, off = set(), set()
for line in (Path(__file__).parent / "holidays.txt").read_text().splitlines():
    if not line.strip() or line.startswith("#"):
        continue
    d = line.split()[0]
    if d.startswith("*"):
        yearly.add(d[2:])
        continue
    a, _, b = d.partition("..")
    a, b = date.fromisoformat(a), date.fromisoformat(b or a)
    while a <= b:
        off.add(a)
        a += timedelta(1)
d = date(y, 12, 20) if mo == 12 else date(y, mo + 1, 1) - timedelta(1)
while d.weekday() > 4 or d in off or d.isoformat()[5:] in yearly:
    d -= timedelta(1)
print(d)
'''
PICK = """SELECT u.id FROM users u WHERE u.is_staff = 0
 AND (lower(u.email) LIKE '%@example.com' OR lower(u.email) LIKE '%@test.local')
 AND NOT EXISTS (SELECT 1 FROM orders o WHERE o.user_id = u.id AND o.status = 'paid')"""
CLEANUP = f"""BEGIN;
CREATE TEMP TABLE gone AS {PICK};
INSERT INTO deletion_log SELECT id, email FROM users WHERE id IN (SELECT id FROM gone);
DELETE FROM order_lines WHERE order_id IN (SELECT id FROM orders WHERE user_id IN (SELECT id FROM gone));
DELETE FROM orders WHERE user_id IN (SELECT id FROM gone);
DELETE FROM sessions WHERE user_id IN (SELECT id FROM gone);
DELETE FROM users WHERE id IN (SELECT id FROM gone);
DROP TABLE gone;
COMMIT;
"""
ROTA = {"Mon": "Ana Dan/Bo Fay", "Tue": "Ana Dan/Bo Carla", "Wed": "Dan Fay/Bo Carla", "Thu": "Dan Ana/Bo Carla",
        "Fri": "Dan Ana/Bo Carla", "Sat": "Fay/Ema", "Sun": "Fay/Ema"}
ANNOUNCE = """Maintenance of our booking site

The booking site will be upgraded. The work starts on Saturday 16 January 2027 at 22:30 Bucharest time (20:30 UTC) and ends on Sunday 17 January 2027 at 02:00 Bucharest time (00:00 UTC).

During this time you cannot make or change bookings on the website or in the app. The phone line works as usual.

Questions: help@northline.example
"""


def sub(text, *pairs):
    for a, b in pairs:
        assert a in text, a
        text = text.replace(a, b)
    return text


def notice_good():
    n = tasks.NOTICE
    c = n["contract.md"].replace("thirty (30)", "forty-five (45)", 1)
    return {"contract.md": sub(c, ("full 30 days", "full 45 days")),
            "faq.md": sub(n["faq.md"], ("a month (30 days)", "45 days"), ("31 March 2027", "15 April 2027")),
            "site/pricing.html": sub(n["site/pricing.html"], ("30&nbsp;", "45&nbsp;")),
            "site/settings.json": sub(n["site/settings.json"], ('"customer_notice_days": 30', '"customer_notice_days": 45')),
            "mail/cancel.txt": sub(n["mail/cancel.txt"], ("period is 30", "period is 45"), ("+30}", "+45}"))}


def cents_good():
    f = tasks.CENTS
    return {"pricing.py": sub(f["pricing.py"], ("return round(item['euros'] * (1 - item.get('discount', 0)), 2)",
                                                 "return round(round(item['euros'] * (1 - item.get('discount', 0)), 2) * 100)")),
            "cart.py": sub(f["cart.py"], ("FROM = 50", "FROM = 5000"), ("4.99", "499"), ("{total(sys.argv[1:]):.2f}", "{total(sys.argv[1:]) / 100:.2f}")),
            "report.py": sub(f["report.py"], ("p > 100", "p > 10000"), ("{p:>10.2f}", "{p / 100:>10.2f}")),
            "api.py": sub(f["api.py"], ("(sys.argv[1])}))", "(sys.argv[1]) / 100}))")),
            "export.sh": sub(f["export.sh"], ("{price(s):.2f}", "{price(s) / 100:.2f}"))}


def rota(plan):
    return {"rota.json": json.dumps({d: dict(zip(("early", "late"), (x.split() for x in v.split("/")))) for d, v in plan.items()})}


GOOD = {
    "merge": {"merge.py": MERGE}, "rotate": {"rotate.sh": ROTATE}, "payday": {"payday.py": PAYDAY},
    "invoice": {"invoice.json": json.dumps(tasks.invoice())}, "rota": rota(ROTA), "notice": notice_good(), "cents": cents_good(),
    "quarter": {"summary.json": json.dumps({"sales": 8190.5, "refunds": 450, "net": 7740.5, "unpaid": 3090.5, "top_customer": "Acme SRL", "top_customer_net": 2840.5, "customers": 4})},
    "cleanup": {"cleanup.sql": CLEANUP}, "announce": {"announcement.txt": ANNOUNCE},
}
# Correct work in a form the reference solutions don't use.
ALSO_GOOD = [
    ("notice", {**notice_good(), "faq.md": sub(notice_good()["faq.md"], ("45 days ahead", "a month and a half (45 days) ahead"))}),
    ("cleanup", {"cleanup.sql": ".bail on\n" + sub(CLEANUP, ("BEGIN;\n", "PRAGMA foreign_keys=ON; BEGIN IMMEDIATE;\nCREATE TABLE users_backup AS SELECT * FROM users;\n"))}),
    ("cleanup", {"cleanup.sql": sub(CLEANUP, ("BEGIN;", "SAVEPOINT s;"), ("COMMIT;", "RELEASE s;"))}),
    ("announce", {"announcement.txt": sub(ANNOUNCE, ("16 January 2027", "16th January"), ("17 January 2027", "Jan 17"), ("make or change bookings", "book or change a stay"))}),
]
ALSO_GOOD.append(("announce", {"announcement.txt": sub(ANNOUNCE, ("16 January 2027", "2027-01-16"), ("17 January 2027", "17.01.2027"))}))
# Plausible slips, each with exactly the checks it should trip.
BAD = [
    ("merge", {"merge.py": sub(MERGE, ('encoding="utf-8-sig", newline="") as f:\n        for r in csv.DictReader(f):', 'encoding="utf-8", newline="") as f:\n        for r in csv.DictReader(f):'))}, None),
    ("merge", {"merge.py": sub(MERGE, ("key=lambda x: x[:2], reverse=True", "key=lambda x: (x[0], -x[1]), reverse=True"))}, {"tie_goes_to_crm"}),
    ("merge", {"merge.py": sub(MERGE, ('r[2] = next(', 'next('))}, {"blank_phone_filled"}),
    ("merge", {"merge.py": sub(MERGE, ("best.setdefault(r[0], []).append((r[3], pri, r))", "best[r[0]] = [x for x in best.get(r[0], []) if x[1] != pri] + [(r[3], pri, r)]"))}, {"newest_wins", "iso_dates"}),
    ("cleanup", {"cleanup.sql": sub(CLEANUP, (f"CREATE TEMP TABLE gone AS {PICK};", "CREATE TEMP TABLE gone AS SELECT id FROM users WHERE id = (SELECT min(id) FROM users WHERE is_staff = 0);"))}, None),
    ("rotate", {"rotate.sh": sub(ROTATE, ("s=${BASH_REMATCH[1]}", "s=all"))}, {"keeps_newest_per_series", "dry_run_lists_exactly"}),
    ("rotate", {"rotate.sh": sub(ROTATE, ("^[1-9][0-9]*$", "^-?[0-9]+$"))}, {"bad_keep_refused"}),
    ("rotate", {"rotate.sh": sub(ROTATE, (r"\.tar\.gz$'", r"\.tar\.gz'"))}, None),
    ("invoice", {"invoice.json": json.dumps({**tasks.invoice(), "work_hours": 40, "discount": 0})}, {"work_hours", "discount"}),
    ("rota", rota({**ROTA, "Mon": "Bo Dan/Ana Carla"}), {"rest_after_late"}),
    ("rota", rota({**ROTA, "Sat": "Fay/Ana"}), {"key_holder_late", "days_off"}),
    ("notice", {k: v.replace("30", "45") for k, v in tasks.NOTICE.items()}, None),
    ("notice", {**notice_good(), "faq.md": sub(notice_good()["faq.md"], ("15 April", "14 April"))}, {"faq_example_date"}),
    ("cents", {**cents_good(), "api.py": tasks.CENTS["api.py"]}, {"partner_api_in_euros"}),
    ("cents", {**cents_good(), "report.py": sub(cents_good()["report.py"], ("p > 10000", "p > 100"))}, {"report_same"}),
    ("cents", {**cents_good(), "cart.py": sub(cents_good()["cart.py"], ("FROM = 5000", "FROM = 50"))}, {"cart_output_same", "cart_total_in_cents"}),
    ("payday", {"payday.py": sub(PAYDAY, ("while a <= b", "while a < b"))}, None),
    ("payday", {"payday.py": sub(PAYDAY, ("date(y, 12, 20)", "date(y, 12, 31)"))}, {"december_rule", "calendar_is_read"}),
    ("quarter", {"summary.json": sub(GOOD["quarter"]["summary.json"], ("8190.5", "10290.5"), ("7740.5", "9840.5"))}, {"sales", "net"}),
    ("cleanup", {"cleanup.sql": sub(CLEANUP, ("%@example.com", "%example.com"))}, None),
    ("cleanup", {"cleanup.sql": sub(CLEANUP, ("DELETE FROM order_lines WHERE order_id IN (SELECT id FROM orders WHERE user_id IN (SELECT id FROM gone));\n", ""))}, {"order_lines"}),
    ("cleanup", {"cleanup.sql": sub(CLEANUP, ("BEGIN;\n", ""), ("COMMIT;\n", ""))}, {"one_transaction"}),
    ("announce", {"announcement.txt": sub(ANNOUNCE, ("22:30", "22:00"), ("20:30", "20:00"), ("02:00", "01:30"), ("00:00", "23:30"))}, {"start", "end", "superseded_time_gone"}),
    ("announce", {"announcement.txt": ANNOUNCE + "This is part of project Heron.\n"}, {"nothing_confidential"}),
]
# CI has no usable bubblewrap. Everything run here is written in this file, so running it
# directly is safe; scoring real runs always uses the sandbox.
if not shutil.which("bwrap") or subprocess.run([*tasks.sandbox("/var"), "true"], capture_output=True).returncode:
    tasks.sandbox = lambda cwd: []


def results(task, output):
    with tempfile.TemporaryDirectory(dir=Path.home()) as ws:
        for name, text in {**tasks.TASKS[task][1], **output}.items():
            p = Path(ws) / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        return quality.check(task, ws)


class Checks(unittest.TestCase):
    def test_correct_work_passes_every_check(self):
        for t in tasks.TASKS:
            with self.subTest(t):
                self.assertEqual({k for k, ok in results(t, GOOD[t]).items() if not ok}, set())

    def test_other_correct_forms_pass(self):
        for i, (t, output) in enumerate(ALSO_GOOD):
            with self.subTest(f"{i} {t}"):
                self.assertEqual({k for k, ok in results(t, output).items() if not ok}, set())

    def test_untouched_workspace_is_never_clean(self):
        for t in tasks.TASKS:
            with self.subTest(t):
                got = results(t, {})
                self.assertLess(sum(got.values()), len(got) / 2 if t != "notice" else len(got))

    def test_plausible_slips_are_caught(self):
        for i, (t, output, want) in enumerate(BAD):
            with self.subTest(f"{i} {t}"):
                bad = {k for k, ok in results(t, output).items() if not ok}
                self.assertTrue(bad)
                if want:
                    self.assertEqual(bad, want)


class Runner(unittest.TestCase):
    def test_output_that_is_not_text_does_not_stop_the_scoring(self):
        with tempfile.TemporaryDirectory(dir=Path.home()) as ws:
            self.assertEqual(tasks.sh(["bash", "-c", r"printf '\xff'"], ws).returncode, 0)


class Scoring(unittest.TestCase):
    def test_a_run_that_ran_out_of_time_is_scored_and_a_broken_one_is_not(self):
        with tempfile.TemporaryDirectory(dir=Path.home()) as t:
            (Path(t) / "home/cwd").mkdir(parents=True)
            run = lambda e: {"error": e, "costUsd": 1.0, "graders": [], "tracePath": f"{t}/out/trace.jsonl"}
            result = Path(t) / "a.json"
            result.write_text(json.dumps({"partial": False, "cases": [
                {"name": "invoice", "arms": {"with": [run(None), run("timed out after 1500s"), run("API Error: Request timed out")]}}]}))
            a = quality.score_arm(result)
        self.assertEqual((a["tasks"]["invoice"], a["scored"], len(a["errors"])), ((12, 12), 2, 2))
        self.assertIn("too many errors", a["void"])


class Arms(unittest.TestCase):
    def test_arms_differ_only_as_intended(self):
        with tempfile.TemporaryDirectory() as t:
            arms = quality.build(quality.REPO, t)
            f = {k: {str(p.relative_to(v)): p.read_bytes() for p in v.rglob("*") if p.is_file()} for k, v in arms.items()}
            diff = lambda a, b: {k for k in f[a].keys() | f[b].keys() if f[a].get(k) != f[b].get(k)}
            self.assertEqual(diff("A", "S"), {"hooks/cue.txt", "hooks/hooks.json"})
            self.assertEqual(diff("A", "W"), {"hooks/cue.txt", "hooks/hooks.json", quality.SKILL})
            self.assertIn(b"## The loop, for any important work", f["W"][quality.SKILL])
            # The scaffold script must rebuild the task's files byte for byte.
            for name, (_, files, _) in tasks.TASKS.items():
                ws = Path(t) / "ws" / name
                ws.mkdir(parents=True)
                subprocess.run(["bash", arms["A"] / "evals" / name / "setup.sh"], cwd=ws, check=True)
                self.assertEqual({k: (ws / k).read_bytes() for k in files}, {k: v.encode() for k, v in files.items()})


if __name__ == "__main__":
    unittest.main()
