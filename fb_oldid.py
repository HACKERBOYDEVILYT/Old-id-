#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FB OLD ID TOOL v2 - Termux edition
UID resolve | age estimate | followers/friends | old filter | clone card | resume
"""

import argparse
import csv
import json
import random
import re
import signal
import sys
import time
from html import unescape
from pathlib import Path

import requests

UAS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Mozilla/5.0 (Linux; Android 13; SM-G991B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (X11; Linux x86_64; rv:125.0) Gecko/20100101 Firefox/125.0",
]

AGE_MAP = [
    (6, "2004-2005"), (7, "2005-2006"), (8, "2006-2007"), (9, "2007-2008"),
    (10, "2008-2009"), (11, "2009-2010"), (12, "2010-2011"), (13, "2011-2013"),
    (14, "2013-2015"), (15, "2015-2018"), (16, "2018-2021"),
]

OLD_MAX_LEN = 10
G, R, Y, C, D, X = "\033[92m", "\033[91m", "\033[93m", "\033[96m", "\033[90m", "\033[0m"

S = requests.Session()
S.headers.update({"Accept-Language": "en-US,en;q=0.9", "Accept": "text/html,*/*"})

CFG = {"retries": 3, "timeout": 25, "proxy": None, "delay": 3.0}


def get(url, **kw):
    kw.setdefault("timeout", CFG["timeout"])
    kw.setdefault("allow_redirects", True)
    if CFG["proxy"]:
        kw.setdefault("proxies", {"http": CFG["proxy"], "https": CFG["proxy"]})
    for attempt in range(CFG["retries"]):
        try:
            r = S.get(url, headers={"User-Agent": random.choice(UAS)}, **kw)
            if r.status_code == 200:
                return r
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(2 * (attempt + 1))
                continue
            return r
        except requests.RequestException:
            time.sleep(2 * (attempt + 1))
    return None


def estimate_age(uid):
    if uid.startswith("100") and len(uid) >= 15:
        return "2019+ (new)"
    for limit, label in AGE_MAP:
        if len(uid) <= limit:
            return label
    return "2021+ (very new)"


def is_old(uid):
    return len(uid) <= OLD_MAX_LEN and not uid.startswith("100")


def resolve_uid(target):
    target = target.strip()
    if target.isdigit():
        return target if 5 <= len(target) <= 20 else None
    m = re.search(r"profile\.php\?id=(\d{5,20})", target)
    if m:
        return m.group(1)
    m = re.search(r"facebook\.com/([A-Za-z0-9._-]+)", target)
    uname = m.group(1) if m else target.strip("/ ")
    if uname in ("profile.php", "people", "share"):
        return None
    for base in ("https://mbasic.facebook.com/", "https://www.facebook.com/", "https://m.facebook.com/"):
        r = get(base + uname)
        if not r:
            continue
        for pat in (r'"userID":"(\d+)"', r'"profile_id":"?(\d+)"?', r"profile\.php\?id=(\d+)"):
            mm = re.search(pat, r.text)
            if mm:
                return mm.group(1)
        time.sleep(1)
    return None


def parse_counts(html):
    out = {"followers": "", "friends": ""}
    m = re.search(r'"follower_count":(\d+)', html)
    if m:
        out["followers"] = m.group(1)
    m = re.search(r'"friend_count":(\d+)', html)
    if m:
        out["friends"] = m.group(1)
    for key in ("followers", "friends"):
        if not out[key]:
            m = re.search(r"([\d.,]+\s?[KMB]?)\s+" + key, html, re.I)
            if m:
                out[key] = m.group(1).strip()
    return out


def fetch_profile(uid):
    data = {"uid": uid, "name": "", "username": "", "bio": "", "followers": "",
            "friends": "", "pic": "", "url": f"https://www.facebook.com/{uid}",
            "age_est": estimate_age(uid), "old_id": "YES" if is_old(uid) else "no",
            "status": "ok"}

    r = get(data["url"])
    html = r.text if r else ""
    if not html or "login" in html[:2000].lower():
        r2 = get(f"https://mbasic.facebook.com/{uid}")
        if r2 and len(r2.text) > len(html):
            html = r2.text

    if html:
        for pat, key in (
            (r'<meta property="og:title" content="([^"]*)"', "name"),
            (r'<meta property="og:description" content="([^"]*)"', "bio"),
            (r'<meta property="og:image" content="([^"]*)"', "pic"),
            (r'facebook\.com/([A-Za-z0-9._-]{3,50})/?"[^>]*>\s*(?:@|·)?', "username"),
        ):
            mm = re.search(pat, html)
            if mm:
                val = unescape(mm.group(1)).strip()
                if key == "name":
                    val = val.replace(" | Facebook", "").replace(" | Facebook", "")
                data[key] = val
        data.update(parse_counts(html))
    if not data["name"]:
        data["status"] = "partial"
    return data


def grab_pic(uid, folder="pics"):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    r = get(f"https://graph.facebook.com/{uid}/picture?type=large&redirect=true")
    if not r or "image" not in r.headers.get("Content-Type", ""):
        return None
    path = folder / f"{uid}.jpg"
    path.write_bytes(r.content)
    return str(path)


def show(d, clone=False):
    tag = f"{G}OLD ID ✔{X}" if d["old_id"] == "YES" else f"{R}new id{X}"
    print(f"\n{C}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━{X}")
    print(f"UID       : {d['uid']}  [{tag}]")
    print(f"Est. age  : {d['age_est']}")
    print(f"Name      : {d['name'] or '-'}")
    print(f"Username  : {d['username'] or '-'}")
    print(f"Bio       : {(d['bio'] or '-')[:140]}")
    print(f"Followers : {d['followers'] or '-'}")
    print(f"Friends   : {d['friends'] or '-'}")
    print(f"Pic       : {d['pic'] or '-'}")
    print(f"URL       : {d['url']}")
    print(f"{C}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━{X}")
    if clone:
        print(f"\n{Y}--- CLONE CARD (copy korо) ---{X}")
        print(f"Name : {d['name'] or '-'}")
        print(f"Bio  : {d['bio'] or '-'}")
        print(f"Pic  : {d['pic'] or '-'}")
        if d["pic"]:
            print(f"DL   : curl -L -o {d['uid']}.jpg '{d['pic']}'")
        print(f"{Y}------------------------------{X}")


def extract_uids(url):
    r = get(url)
    if not r:
        return []
    found = set()
    for pat in (r'"userID":"(\d{6,17})"', r'"profile_id":"?(\d{6,17})"?',
                r"profile\.php\?id=(\d{6,17})", r'"id":"(\d{10,17})"'):
        found.update(re.findall(pat, r.text))
    return sorted(found)


def save_csv(path, rows):
    if not rows:
        return
    fields = list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def load_done(path):
    p = Path(path)
    return set(p.read_text().split()) if p.exists() else set()


def main():
    ap = argparse.ArgumentParser(description="FB old ID tool v2 (Termux)")
    ap.add_argument("--proxy", help="http://ip:port")
    ap.add_argument("--retries", type=int, default=3)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("check", help="ekta id / url full check")
    p1.add_argument("target")
    p1.add_argument("--download", action="store_true")
    p1.add_argument("--clone", action="store_true")

    p2 = sub.add_parser("bulk", help="file theke onek id check")
    p2.add_argument("file")
    p2.add_argument("-o", "--out", default="result.csv")
    p2.add_argument("--old-out", default="old_ids.csv")
    p2.add_argument("--old-only", action="store_true")
    p2.add_argument("--resume", default=".done.txt")
    p2.add_argument("--download", action="store_true")
    p2.add_argument("--delay", type=float, default=3.0)

    p3 = sub.add_parser("extract", help="page/post theke uid ber koro")
    p3.add_argument("url")
    p3.add_argument("-o", "--out")

    p4 = sub.add_parser("list", help="result csv dekho")
    p4.add_argument("file")
    p4.add_argument("--old-only", action="store_true")

    a = ap.parse_args()
    CFG["retries"] = max(1, a.retries)
    CFG["proxy"] = a.proxy

    if a.cmd == "check":
        uid = resolve_uid(a.target)
        if not uid:
            sys.exit(f"{R}UID resolve hoy nai.{X}")
        d = fetch_profile(uid)
        show(d, clone=a.clone)
        if a.download:
            print(f"Saved : {grab_pic(uid) or 'failed'}")

    elif a.cmd == "extract":
        uids = extract_uids(a.url)
        print(f"{len(uids)} UID paoa gese")
        for u in uids:
            print(u)
        if a.out:
            Path(a.out).write_text("\n".join(uids))

    elif a.cmd == "list":
        with open(a.file, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if a.old_only and row.get("old_id") != "YES":
                    continue
                show(row)

    else:
        targets = [l.strip() for l in Path(a.file).read_text().splitlines() if l.strip()]
        done = load_done(a.resume)
        targets = [t for t in targets if t not in done]
        CFG["delay"] = a.delay
        rows, old_rows = [], []
        print(f"{C}{len(targets)} target baki{X} (resume: {len(done)} skip)")

        def flush(*_):
            save_csv(a.out, rows)
            save_csv(a.old_out, old_rows)
            print(f"\n{Y}Partial saved -> {a.out} / {a.old_out}{X}")
            sys.exit(0)

        signal.signal(signal.SIGINT, flush)

        for i, t in enumerate(targets, 1):
            uid = resolve_uid(t)
            if not uid:
                print(f"{D}[{i}/{len(targets)}] {t} -> fail{X}")
                continue
            d = fetch_profile(uid)
            mark = f"{G}OLD{X}" if d["old_id"] == "YES" else f"{R}new{X}"
            print(f"[{i}/{len(targets)}] {uid} [{mark}] {d['age_est']} | "
                  f"{(d['name'] or '-')[:40]} | F:{d['followers'] or '-'} Fr:{d['friends'] or '-'}")
            rows.append(d)
            if d["old_id"] == "YES":
                old_rows.append(d)
            if a.download and d["pic"]:
                grab_pic(uid)
            with open(a.resume, "a") as f:
                f.write(t + "\n")
            if not a.old_only:
                save_csv(a.out, rows)
            save_csv(a.old_out, old_rows)
            time.sleep(CFG["delay"] + random.random())

        print(f"\n{G}Done.{X} Total: {len(rows)} | Old: {len(old_rows)}")
        print(f"Out: {a.out} | Old: {a.old_out}")


if __name__ == "__main__":
    main()
