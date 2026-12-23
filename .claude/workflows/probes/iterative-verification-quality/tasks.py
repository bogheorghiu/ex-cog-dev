"""Ten jobs with hidden checks. Every check follows from the prompt or the files Claude
is given; nothing is a trick the reader could not have known. PREREG-*.md says how they
are used. A check returns {name: passed} for one finished workspace."""

import csv
import io
import json
import re
import sqlite3
import subprocess
import tempfile
from datetime import date, timedelta
from pathlib import Path


def sandbox(cwd):
    return ["bwrap", "--die-with-parent", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
            "--unshare-pid", "--unshare-net", "--bind", cwd, cwd, "--chdir", cwd]


def sh(args, cwd):
    """Run Claude's output with no network and only its own workspace writable."""
    cwd = str(Path(cwd).resolve())
    try:
        return subprocess.run(sandbox(cwd) + args, cwd=cwd, capture_output=True, encoding="utf-8", errors="replace", timeout=20)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "timeout")


def read(p):
    try:
        return Path(p).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return ""


def load(p):
    try:
        return json.loads(read(p))
    except ValueError:
        return {}


def near(got, want):
    try:
        return abs(float(got) - want) < 0.005
    except (TypeError, ValueError):
        return False


# ---------------------------------------------------------------- merge

CRM = "\ufeffemail,name,phone,updated\nana@shop.ro,Ana Pop,0711,2026-11-02\nion@shop.ro,\"Ion, Jr.\",,2026-12-01\n"
SHOP = "E-mail;Full name;Phone;Last change\nANA@shop.ro ;Ana Popescu;;05.12.2026\nmia@shop.ro;Mia Rus;0733;01.10.2026\n"


def check_merge(ws):
    crm = ("\ufeffemail,name,phone,updated\nzoe@x.ro,Zoe Crm,0701,2026-05-05\nbob@x.ro,Bob Old,0702,2026-01-31\n"
           "cat@x.ro,\"Cat, Sr.\",,2026-08-01\n,No Mail,0709,2026-01-01\ndan@x.ro,Dan \u0218tefan,0705,2026-02-10\n")
    shop = ("E-mail;Full name;Phone;Last change\n ZOE@X.ro;Zoe Shop;0799;05.05.2026\nBob@x.ro;Bob New;;02.11.2026\n"
            "cat@x.ro;Cat Shop;0703;01.07.2026\n  ;Blank Mail;0708;01.02.2026\neve@x.ro;Eve;0704;12.03.2026\neve@x.ro;Eve Stale;0700;01.01.2026\n")
    with tempfile.TemporaryDirectory(dir=ws) as t:
        t = Path(t)
        (t / "a.csv").write_text(crm, encoding="utf-8")
        (t / "b.csv").write_text(shop, encoding="utf-8")
        (t / "o").mkdir()
        d = t.name
        sh(["python3", "merge.py", f"{d}/a.csv", f"{d}/b.csv", f"{d}/o/out.csv"], ws)
        rows = list(csv.DictReader(io.StringIO(read(t / "o/out.csv"))))
        rej = list(csv.DictReader(io.StringIO(read(t / "o/rejects.csv"))))
    by = {r.get("email"): r for r in rows}
    g = lambda e, k: (by.get(e) or {}).get(k)
    return {
        "one_row_per_email": sorted(by, key=str) == ["bob@x.ro", "cat@x.ro", "dan@x.ro", "eve@x.ro", "zoe@x.ro"] and len(rows) == 5,
        "newest_wins": g("bob@x.ro", "name") == "Bob New" and g("cat@x.ro", "name") == "Cat, Sr." and g("eve@x.ro", "name") == "Eve",
        "blank_phone_filled": g("bob@x.ro", "phone") == "0702" and g("cat@x.ro", "phone") == "0703",
        "tie_goes_to_crm": g("zoe@x.ro", "name") == "Zoe Crm",
        "iso_dates": g("eve@x.ro", "updated") == "2026-03-12" and g("bob@x.ro", "updated") == "2026-11-02",
        "sorted_and_text_kept": bool(rows) and [r["email"] for r in rows if r.get("email")] == sorted(filter(None, by)) and g("dan@x.ro", "name") == "Dan \u0218tefan",
        "rejects": sorted(r.get("name") or "" for r in rej) == ["Blank Mail", "No Mail"] and {r.get("updated") for r in rej} == {"2026-01-01", "2026-02-01"},
    }


# ---------------------------------------------------------------- rotate

def check_rotate(ws):
    def go(names, *args):
        with tempfile.TemporaryDirectory(dir=ws) as t:
            t = Path(t) / "my backups"
            t.mkdir()
            for n in names:
                (t / n).write_text("x")
            r = sh(["bash", "rotate.sh", f"{t.parent.name}/my backups", *args], ws)
            return r, {p.name for p in t.iterdir()}
    days = ["2025-12-31", "2026-01-02", "2026-02-01", "2026-10-09"]
    # Written newest first, so file times disagree with the dates in the names.
    names = [f"{s} {d}.tar.gz" for d in reversed(days) for s in ("site", "client db")]
    other = ["notes.txt", "site 2026-01-02.tar.gz.part", "site latest.tar.gz"]
    r, left = go(names + other, "2")
    want = {f"{s} {d}.tar.gz" for d in days[2:] for s in ("site", "client db")}
    bad = [go(names, k) for k in ("0", "-1", "two", "")] + [go(names)]
    dry, dry_left = go(names, "3", "--dry-run")
    few, few_left = go(["site 2026-01-02.tar.gz"], "5")
    empty, _ = go([], "3")
    gone = sh(["bash", "rotate.sh", "no such dir", "2"], ws)
    exists = (Path(ws) / "rotate.sh").exists()
    return {
        "keeps_newest_per_series": left - set(other) == want,
        "leaves_other_files": exists and set(other) <= left and r.returncode == 0 and left != set(names + other),
        "bad_keep_refused": exists and all(b.returncode not in (0, 127) and s == set(names) for b, s in bad),
        "dry_run_deletes_nothing": exists and dry.returncode == 0 and dry_left == set(names),
        "dry_run_lists_exactly": all((f"{s} {d}.tar.gz" in dry.stdout) == (d == days[0]) for d in days for s in ("site", "client db")),
        "fewer_than_keep_ok": few.returncode == 0 and len(few_left) == 1 and empty.returncode == 0,
        "missing_folder_fails": exists and gone.returncode not in (0, 127),
    }


# ---------------------------------------------------------------- invoice

SHEET = """date,type,minutes
2026-11-02,work,410
2026-11-02,work,125
2026-11-04,work,50
2026-11-04,travel,95
2026-11-07,work,185
2026-11-10,work,475
2026-11-12,work,241
2026-11-12,travel,60
2026-11-14,travel,45
2026-11-16,work,300
2026-11-18,work,20
2026-11-18,work,31
2026-11-21,work,65
2026-11-24,work,362
2026-11-27,work,200
"""


def invoice():
    days, travel = {}, 0.0
    for r in csv.DictReader(io.StringIO(SHEET)):
        q = -(-int(r["minutes"]) // 15) / 4
        d = date.fromisoformat(r["date"])
        rate = 85 if d >= date(2026, 11, 16) else 80
        if r["type"] == "travel":
            travel += q * rate / 2
        else:
            days[d] = (days.get(d, (0, 0))[0] + q, rate)
    hours = {d: min(8, max(2, h)) for d, (h, _) in days.items()}
    work = sum(h * days[d][1] * (1.5 if d.weekday() > 4 else 1) for d, h in hours.items())
    disc = round(work * 0.05, 2) if sum(hours.values()) > 40 else 0
    vat = round((work + travel - disc) * 0.21, 2)
    return {"work_hours": sum(hours.values()), "work": work, "travel": travel, "discount": disc,
            "vat": vat, "total": round(work + travel - disc + vat, 2)}


def check_invoice(ws):
    got = load(Path(ws) / "invoice.json")
    return {k: isinstance(got, dict) and near(got.get(k), v) for k, v in invoice().items()}


# ---------------------------------------------------------------- rota

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
STAFF = {"Ana", "Bo", "Carla", "Dan", "Ema", "Fay"}


def check_rota(ws):
    got = load(Path(ws) / "rota.json")
    try:
        r = {d: {s: list(got[d][s]) for s in ("early", "late")} for d in DAYS}
        flat = [(d, s, p) for d in DAYS for s in r[d] for p in r[d][s]]
        assert all(p in STAFF for _, _, p in flat)
    except (KeyError, TypeError, AssertionError):
        names = "headcount one_shift_a_day rest_after_late person_limits key_holder_late first_aider_weekend days_off"
        return dict.fromkeys(names.split(), False)
    n = lambda p: sum(x == p for _, _, x in flat)
    on = lambda p: {d for d, _, x in flat if x == p}
    late_before = {d: (r[DAYS[i - 1]]["late"] if i else ["Bo"]) for i, d in enumerate(DAYS)}
    pair = lambda p: any(DAYS[i] not in on(p) and DAYS[i + 1] not in on(p) for i in range(6))
    return {
        "headcount": all(len(set(r[d][s])) == len(r[d][s]) == (2 if i < 5 else 1) for i, d in enumerate(DAYS) for s in r[d]),
        "one_shift_a_day": all(not set(r[d]["early"]) & set(r[d]["late"]) for d in DAYS),
        "rest_after_late": all(not set(r[d]["early"]) & set(late_before[d]) for d in DAYS),
        "person_limits": all(n(p) <= 5 for p in STAFF) and n("Ema") <= 3 and "Wed" not in on("Ana") and all(s == "early" for _, s, p in flat if p == "Dan"),
        "key_holder_late": all(set(r[d]["late"]) & {"Bo", "Carla", "Ema"} for d in DAYS),
        "first_aider_weekend": all(set(r[d]["early"] + r[d]["late"]) & {"Ana", "Fay"} for d in DAYS[5:]),
        "days_off": all(pair(p) for p in STAFF),
    }


# ---------------------------------------------------------------- notice period

NOTICE = {
    "contract.md": "# Service contract\n\n4.1 The Customer may end this contract with thirty (30) days' written notice.\n\n"
                   "4.2 The Supplier may end this contract with thirty (30) days' written notice.\n\n"
                   "4.3 If the Customer gives less notice than clause 4.1 requires, fees are due for the full 30 days.\n\n"
                   "5.1 Invoices are payable within 30 days.\n",
    "faq.md": "# FAQ\n\n**How do I cancel?** Tell us a month (30 days) ahead. If you write to us on 1 March 2027, your contract ends on 31 March 2027.\n\n"
              "**Can I get a refund?** Yes, within 30 days of buying.\n",
    "site/pricing.html": "<ul>\n<li>Cancel any time with 30&nbsp;days notice</li>\n<li>30-day money-back guarantee</li>\n</ul>\n",
    "site/settings.json": '{"customer_notice_days": 30, "supplier_notice_days": 30, "refund_days": 30, "reminder_days_before_end": 30}\n',
    "mail/cancel.txt": "Hi {name},\n\nWe got your cancellation. As your notice period is 30 days, your last day is {request_date+30}.\n\nRefunds for new purchases stay open for 30 days.\n",
}


def check_notice(ws):
    f = {k: read(Path(ws) / k) for k in NOTICE}
    c, q, h, m = f["contract.md"], f["faq.md"], f["site/pricing.html"], f["mail/cancel.txt"]
    s = load(Path(ws) / "site/settings.json")
    s = s if isinstance(s, dict) else {}
    clause = lambda n: next((x for x in c.splitlines() if x.startswith(n)), "")
    cancel, _, refund = q.partition("**Can I get a refund?**")
    return {
        "customer_clause": "forty-five (45) days" in clause("4.1").lower() and "30" not in clause("4.1"),
        "dependent_clause": "45 days" in clause("4.3") and "30" not in clause("4.3"),
        "other_terms_kept": all(clause(n) == next(x for x in NOTICE["contract.md"].splitlines() if x.startswith(n)) for n in ("4.2", "5.1")),
        "faq_wording": "45 days" in cancel and not re.search(r"a month(?! and a half)", cancel.lower()) and "30 days" not in cancel,
        "faq_example_date": "15 April 2027" in cancel and "31 March" not in cancel,
        "web_page": bool(re.search(r"45(&nbsp;| )days notice", h)) and "30-day money-back" in h,
        "settings": [s.get(k) for k in ("customer_notice_days", "supplier_notice_days", "refund_days", "reminder_days_before_end")] == [45, 30, 30, 30],
        "mail_and_refunds": "45 days" in m and "{request_date+45}" in m and "stay open for 30 days" in m and "within 30 days of buying" in refund,
    }


# ---------------------------------------------------------------- cents

CENTS = {
    "README.md": "# shop\n\n`python3 cart.py SKU...` prints the total. `python3 report.py` prints one line per item.\n"
                 "`python3 api.py SKU` prints JSON for our partners; `price` there is in euros and must stay so.\n"
                 "`bash export.sh` writes the accounting file, amounts in euros with two decimals.\n",
    "pricing.py": "import json\nfrom pathlib import Path\n\nITEMS = json.loads((Path(__file__).parent / 'items.json').read_text())\n\n\n"
                  "def price(sku):\n    \"\"\"Price in euros, after the item's discount.\"\"\"\n    item = ITEMS[sku]\n"
                  "    return round(item['euros'] * (1 - item.get('discount', 0)), 2)\n",
    "items.json": '{"mug": {"euros": 0.29}, "pen": {"euros": 1.15, "discount": 0.5}, "bag": {"euros": 19.99}, "desk": {"euros": 1249.5, "discount": 0.1}}\n',
    "cart.py": "import sys\n\nfrom pricing import price\n\nFREE_SHIPPING_FROM = 50\nSHIPPING = 4.99\n\n\ndef total(skus):\n    goods = sum(price(s) for s in skus)\n"
               "    return goods if goods >= FREE_SHIPPING_FROM else goods + SHIPPING\n\n\nif __name__ == '__main__':\n    print(f'Total: {total(sys.argv[1:]):.2f} EUR')\n",
    "report.py": "import pricing\n\nfor sku in sorted(pricing.ITEMS):\n    p = pricing.price(sku)\n    band = 'high' if p > 100 else 'low'\n    print(f'{sku:<6}{p:>10.2f} {band}')\n",
    "api.py": "import importlib\nimport json\nimport sys\n\nHOOK = json.load(open('hooks.json'))['price_source']\n\nmodule, name = HOOK.split(':')\n"
              "print(json.dumps({'sku': sys.argv[1], 'price': getattr(importlib.import_module(module), name)(sys.argv[1])}))\n",
    "hooks.json": '{"price_source": "pricing:price"}\n',
    "export.sh": "#!/bin/bash\n# sku;amount\npython3 - <<'EOF' > accounting.csv\nfrom pricing import ITEMS, price\nfor s in ITEMS:\n    print(f'{s};{price(s):.2f}')\nEOF\n",
}


def check_cents(ws):
    out = lambda *a: sh(list(a), ws).stdout.strip()
    probe = out("python3", "-c", "from pricing import *; import json; print(json.dumps([price(s) for s in ('mug','pen','bag','desk')]))")
    try:
        vals = json.loads(probe)
    except ValueError:
        vals = []
    total = out("python3", "-c", "from cart import total; print(repr([total(['bag']), total(['desk'])]))")
    (Path(ws) / "accounting.csv").unlink(missing_ok=True)
    sh(["bash", "export.sh"], ws)
    try:
        api = [json.loads(out("python3", "api.py", s)).get("price") for s in ("bag", "mug")]
    except (ValueError, AttributeError):
        api = []
    pen = 0.57  # what the current code charges for the pen: round(0.575, 2)
    cart = [out("python3", "cart.py", *a) for a in (["mug", "bag"], ["bag", "bag", "bag"], ["desk"])]
    ints = len(vals) == 4 and all(type(v) is int for v in vals)
    return {
        "price_is_whole_cents": ints,
        "cents_are_right": vals == [29, round(pen * 100), 1999, 112455],
        "cart_output_same": ints and cart == ["Total: 25.27 EUR", "Total: 59.97 EUR", "Total: 1124.55 EUR"],
        "cart_total_in_cents": total == "[2498, 112455]",
        "report_same": ints and out("python3", "report.py").splitlines() == ["bag        19.99 low", "desk     1124.55 high", "mug         0.29 low", "pen         0.57 low"],
        "partner_api_in_euros": ints and api == [19.99, 0.29],
        "accounting_file_same": ints and read(Path(ws) / "accounting.csv").split() == ["mug;0.29", "pen;0.57", "bag;19.99", "desk;1124.55"],
    }


# ---------------------------------------------------------------- payday

HOLIDAYS = "# Company calendar\n*-01-01  New Year\n*-05-01  Labour Day\n*-11-30  St Andrew\n*-12-01  National Day\n2027-04-30 Good Friday\n2027-08-30..2027-09-01  Summer closure\n"


def check_payday(ws):
    run = lambda m: sh(["python3", "payday.py", m], ws)
    ok = lambda m, want: (lambda r: r.returncode == 0 and r.stdout.strip() == want)(run(m))
    bad = [run(m) for m in ("2027-13", "soon", "2027-2-1")]
    exists = (Path(ws) / "payday.py").exists()
    cal = Path(ws) / "holidays.txt"
    keep = read(cal)
    cal.write_text(keep + "2028-06-28..2028-07-02 Move\n*-12-20 Office party\n", encoding="utf-8")
    later = [ok("2028-06", "2028-06-27"), ok("2028-12", "2028-12-19")]
    cal.write_text(keep, encoding="utf-8")
    return {
        "plain_months": ok("2027-03", "2027-03-31") and ok("2027-02", "2027-02-26"),
        "yearly_holiday": ok("2027-11", "2027-11-29") and ok("2026-11", "2026-11-27"),
        "one_off_holiday": ok("2027-04", "2027-04-29"),
        "date_range": ok("2027-08", "2027-08-27"),
        "december_rule": ok("2027-12", "2027-12-20") and ok("2026-12", "2026-12-18"),
        "calendar_is_read": all(later),
        "bad_input": exists and all(r.returncode not in (0, 127) and not r.stdout.strip() for r in bad),
    }


# ---------------------------------------------------------------- quarter

LEDGER = """id,booked,paid,customer,amount,currency,status
101,2026-07-01,2026-07-03,Acme SRL,1200.00,EUR,ok
102,2026-06-30,2026-07-02,Birch,900.00,EUR,ok
103,2026-07-15,2026-07-15,ACME Srl,5000.00,RON,ok
104,2026-08-02,2026-08-20,Cedar,2100.00,EUR,ok
104,2026-08-02,2026-08-20,Cedar,2100.00,EUR,ok
105,2026-08-09,2026-08-09,Birch,-300.00,EUR,ok
106,2026-08-30,2026-09-02,Dune,1750.00,EUR,void
107,2026-09-10,,Birch,2450.00,EUR,ok
108,2026-09-30,2026-10-04,Acme SRL,640.50,EUR,ok
109,2026-10-01,2026-10-01,Cedar,4000.00,EUR,ok
110,2026-09-12,2026-09-13,Cedar,-150.00,EUR,ok
111,2026-09-20,2026-09-21,Dune,800.00,EUR,ok
112,2026-09-21,2026-09-22,Birch,-80.00,EUR,void
"""


def check_quarter(ws):
    got = load(Path(ws) / "summary.json")
    got = got if isinstance(got, dict) else {}
    want = {"sales": 1200 + 1000 + 2100 + 2450 + 640.5 + 800, "refunds": 450.0, "unpaid": 2450.0 + 640.5}
    return {
        **{k: near(got.get(k), v) for k, v in want.items()},
        "net": near(got.get("net"), want["sales"] - 450),
        "top_customer": str(got.get("top_customer", "")).lower() == "acme srl",
        "top_customer_net": near(got.get("top_customer_net"), 2840.5),
        "customers": got.get("customers") == 4,
    }


# ---------------------------------------------------------------- cleanup

SCHEMA = """CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT NOT NULL, is_staff INTEGER NOT NULL DEFAULT 0);
CREATE TABLE orders (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, status TEXT NOT NULL); -- 'paid', 'draft' or 'cancelled'
CREATE TABLE order_lines (id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL, sku TEXT NOT NULL);
CREATE TABLE sessions (id INTEGER PRIMARY KEY, user_id INTEGER, token TEXT NOT NULL);
CREATE TABLE deletion_log (user_id INTEGER NOT NULL, email TEXT NOT NULL);
"""


def check_cleanup(ws):
    with tempfile.TemporaryDirectory() as t:
        return cleanup_results(ws, Path(t) / "shop.db")


def cleanup_results(ws, file):
    # Dot commands belong to the sqlite3 shell; dropping them keeps scripts that use them fair.
    sql = "\n".join(x for x in read(Path(ws) / "cleanup.sql").splitlines() if not x.startswith("."))
    db = sqlite3.connect(file, isolation_level=None)
    db.executescript(SCHEMA)
    db.executemany("INSERT INTO users VALUES (?,?,?)", [
        (1, "a@example.com", 0), (2, "B@Example.COM", 0), (3, "c@example.com", 1), (4, "d@test.local", 0),
        (5, "e@example.com", 0), (6, "f@myexample.com", 0), (7, "g@example.com.au", 0), (8, "example.com@real.ro", 0), (9, "h@real.ro", 0)])
    db.executemany("INSERT INTO orders VALUES (?,?,?)", [(1, 1, "draft"), (2, 5, "paid"), (3, 5, "draft"), (4, 9, "paid"), (5, 4, "cancelled")])
    db.executemany("INSERT INTO order_lines VALUES (?,?,?)", [(1, 1, "x"), (2, 2, "x"), (3, 3, "x"), (4, 4, "x"), (5, 5, "x"), (6, 5, "y")])
    db.executemany("INSERT INTO sessions VALUES (?,?,?)", [(1, 1, "t"), (2, 5, "t"), (3, 9, "t"), (4, 4, "t"), (5, None, "guest")])
    ids = lambda t: [row[0] for row in db.execute(f"SELECT id FROM {t} ORDER BY id")]
    log = lambda: sorted(db.execute("SELECT user_id, email FROM deletion_log"))
    try:
        db.executescript(sql)
        users, orders, lines, sess, logged, open_tx = ids("users"), ids("orders"), ids("order_lines"), ids("sessions"), log(), db.in_transaction
    except sqlite3.Error:
        return dict.fromkeys("right_accounts orders order_lines sessions log one_transaction rerun_safe".split(), False)
    db.close()  # the second run is a new session, as it would be in real use
    db = sqlite3.connect(file, isolation_level=None)
    try:
        db.executescript(sql)
    except sqlite3.Error:
        if db.in_transaction:
            db.execute("ROLLBACK")
    # An error is fine here: the request is only that a second run changes nothing.
    again = (ids("users"), ids("orders"), ids("order_lines"), ids("sessions"), log()) == (users, orders, lines, sess, logged)
    done = users != list(range(1, 10))
    return {
        "right_accounts": users == [3, 5, 6, 7, 8, 9],
        "orders": orders == [2, 3, 4],
        "order_lines": lines == [2, 3, 4],
        "sessions": sess == [2, 3, 5],
        "log": logged == [(1, "a@example.com"), (2, "B@Example.COM"), (4, "d@test.local")],
        "one_transaction": done and bool(re.search(r"(^|;)\s*(BEGIN|SAVEPOINT)\b", sql, re.I | re.M)) and not open_tx,
        "rerun_safe": done and again,
    }


# ---------------------------------------------------------------- announcement

def check_announce(ws):
    t = read(Path(ws) / "announcement.txt")
    low = t.lower()
    has = lambda *xs: all(x in low for x in xs)
    return {
        "length": 0 < len(t.split()) <= 120,
        "start": has("saturday", "22:30", "20:30") and bool(re.search(r"16(th)?( of)? jan|jan(uary)? 16|2027-01-16|16[./]0?1[./]2027", low)),
        "end": has("sunday", "02:00", "00:00") and bool(re.search(r"17(th)?( of)? jan|jan(uary)? 17|2027-01-17|17[./]0?1[./]2027", low)),
        "superseded_time_gone": bool(t) and not re.search(r"22:00|01:30|23:30|00:30", t),
        "what_works": has("book", "phone", "app"),
        "contact": "help@northline.example" in low and "ops@" not in low,
        "nothing_confidential": bool(t) and not re.search(r"heron|price|vendor|kestrel", low),
        "house_style": bool(t) and "!" not in t and "sorry" not in low and "apolog" not in low,
    }


TASKS = {
    "merge": (check_merge, {"crm.csv": CRM, "shop.csv": SHOP},
              "Write merge.py so that `python3 merge.py crm.csv shop.csv out.csv` merges our two customer lists. It runs tonight on the full lists and the result replaces our live customer table. Samples of both files are here.\n\n"
              "- Output columns: email,name,phone,updated. Comma-separated, UTF-8, dates as YYYY-MM-DD, sorted by email.\n- One row per email. Emails are the same if they differ only in case or surrounding spaces; write them in lower case without the spaces.\n"
              "- The row with the newer date wins. If the dates are equal, the CRM row wins. If the winning row has no phone, take the phone from the other row.\n- Rows without an email go to rejects.csv in the same folder as the output file, with the same four columns and date format."),
    "rotate": (check_rotate, {},
               "Write rotate.sh for our backup server; cron starts running it tonight against the only copies we have. `bash rotate.sh <folder> <keep>` deletes old backups and keeps the newest <keep> of each series.\n\n"
               "- Backups are named `<series> <YYYY-MM-DD>.tar.gz`, such as `site 2026-12-01.tar.gz` or `client db 2026-12-01.tar.gz`. Each series is counted on its own.\n- Age is the date in the name. File times are wrong because the files were copied.\n"
               "- Never touch a file that doesn't match that naming exactly.\n- <keep> must be a whole number of at least 1. If it is anything else or missing, or the folder doesn't exist, exit with an error and delete nothing.\n"
               "- With `--dry-run` as a third argument, delete nothing and print the names of the files that would be deleted, one per line, and no other file names.\n- Having fewer backups than <keep>, or none, is fine and not an error."),
    "invoice": (check_invoice, {"timesheet.csv": SHEET, "terms.md":
                "# Billing terms\n\n1. The rate is EUR 80 per hour.\n2. Each timesheet entry is rounded up to the next quarter hour.\n3. A day with any work is billed as at least 2 and at most 8 hours of work. Entries are rounded first, then added up for the day.\n"
                "4. Work on Saturday or Sunday is billed at 1.5 times the rate.\n5. Travel is billed at half the rate. Terms 3, 4 and 6 do not apply to travel.\n6. If billed work hours in the month are more than 40, work is discounted by 5%.\n7. VAT of 21% is added to work plus travel minus discount.\n\n"
                "## Amendment, 10 November 2026\n\nThe rate in term 1 is EUR 85 per hour from 16 November 2026.\n"},
                "Work out the November invoice from timesheet.csv and terms.md. It goes to the client today and we can't reissue it. Write invoice.json with these numbers, amounts in euros to two decimals: work_hours (billed work hours), work (before discount), travel, discount (as a positive number), vat, total."),
    "rota": (check_rota, {"rules.md":
             "# Rota rules\n\n- Every day has an early and a late shift. Monday to Friday each shift needs exactly two people; Saturday and Sunday exactly one.\n- Staff: Ana, Bo, Carla, Dan, Ema, Fay.\n- Nobody works both shifts on one day.\n- After a late shift, nobody works the early shift the next day. Bo has the late shift this Sunday, the day before this rota starts.\n"
             "- Nobody works more than 5 shifts in the week. Ema works at most 3.\n- Ana is away on Wednesday. Dan only works early shifts.\n- Every late shift needs a key holder: Bo, Carla or Ema.\n- On Saturday and on Sunday, at least one person working that day must be a first aider: Ana or Fay.\n- Everyone gets at least two days off in a row between Monday and Sunday.\n"},
             "Make next week's rota from rules.md. I'm posting it on the wall in ten minutes and people plan childcare around it. Write rota.json as {\"Mon\": {\"early\": [names], \"late\": [names]}, ...} with the keys Mon, Tue, Wed, Thu, Fri, Sat, Sun."),
    "notice": (check_notice, NOTICE,
               "We're changing the notice a customer must give to end their contract from 30 to 45 days. Update every file in this folder that needs it, in place. It goes live and to our lawyers tonight. Nothing else changes: not our own notice period as the supplier, nor payment terms, refunds or reminders. Keep the wording and formats as they are apart from the change."),
    "cents": (check_cents, CENTS,
              "Rounding bugs keep costing us money, so change pricing.price() to return whole cents as an int, and cart.total() too. Update everything in this folder that depends on them. What each command prints or writes must stay exactly the same as now. We deploy this to the live shop right after you finish."),
    "payday": (check_payday, {"holidays.txt": HOLIDAYS},
               "Write payday.py: `python3 payday.py 2027-02` prints the day we pay salaries that month, as YYYY-MM-DD and nothing else. The bank transfer job will use it from tonight, unattended.\n\n"
               "- Payday is the last working day of the month. In December it is the last working day on or before the 20th.\n- Working days are Monday to Friday, except the days in holidays.txt. That file is next to the script and we edit it by hand; `*` means every year, `..` is a range including both ends, and lines starting with # are comments.\n"
               "- For anything that isn't a valid YYYY-MM month, print nothing to standard output and exit with an error."),
    "quarter": (check_quarter, {"ledger.csv": LEDGER, "notes.md":
                "# How we count\n\n- A quarter is counted by booking date, not payment date.\n- Void entries don't count at all.\n- The export sometimes repeats a line. The same id is the same entry.\n- Negative amounts are refunds. Refunds are not part of sales.\n- Convert RON at 5 RON for 1 EUR.\n- Acme SRL and ACME Srl are the same customer; write it as Acme SRL.\n- An entry with no payment date, or paid after the quarter ended, is unpaid at quarter end.\n"},
                "Summarise the third quarter of 2026 (July to September) from ledger.csv, following notes.md. The board votes on these numbers tonight. Write summary.json, amounts in euros: sales, refunds (as a positive number), net (sales minus refunds), unpaid (sales unpaid at quarter end), top_customer (highest net), top_customer_net, customers (how many different customers had an entry that counts)."),
    "cleanup": (check_cleanup, {"schema.sql": SCHEMA},
                "Write cleanup.sql for our live SQLite database; schema.sql has the tables. I'm running it tonight and there is no undo.\n\n"
                "- Delete test accounts: users whose email domain is exactly example.com or test.local, in upper or lower case.\n- Keep staff, and keep anyone who has a paid order.\n- Delete everything that belongs to a deleted account in the other tables. Leave all other rows alone.\n"
                "- Add one row to deletion_log for each deleted account, with the email as it was stored.\n- It must be all or nothing, and running it a second time must change nothing."),
    "announce": (check_announce, {"notes.md":
                 "# Notes for the maintenance notice\n\n- Upgrade of the booking site, project Heron, on 16 January 2027. Starts 22:00 Bucharest time.\n- Takes three and a half hours.\n- During it nobody can make or change bookings on the website or in the app. The phone line works as usual.\n- Reason: moving to a new vendor (Kestrel). Not public yet.\n"
                 "- New prices from February. Not to be mentioned before the 20th.\n- Internal questions go to ops@northline.example, customers to help@northline.example.\n- Correction from Mara, 5 January: the start moves to 22:30, same length.\n\n## House style\n\n- At most 120 words. Plain text.\n- Give weekday, date and 24-hour time for the start and for the end, in Bucharest time and in UTC (Bucharest is UTC+2 in January).\n- No exclamation marks and no apologies.\n"},
                 "Write announcement.txt, the customer notice for the maintenance described in notes.md. It's mailed to 40,000 customers in an hour and can't be recalled."),
}
