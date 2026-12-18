#!/usr/bin/env python3
"""Bounded HTTP prober for recon: one request per host, hard timeouts, no redirect chasing loops.

Reads a file of bare hostnames (one per line), issues a single GET per host over https,
records status, final URL after a bounded number of redirects, server header, title,
and a small set of interesting headers. Prints JSON lines to stdout.

Usage: python3 bughunter/tools/probe_hosts.py <hostfile> [--timeout 6] [--workers 8]
"""
import json
import re
import sys
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

TITLE_RE = re.compile(rb"<title[^>]*>(.*?)</title>", re.I | re.S)
INTERESTING = [
    "server", "x-powered-by", "location", "content-type", "via", "x-cache",
    "cf-ray", "x-aspnet-version", "x-generator", "x-drupal-cache",
    "x-sharepointhealthscore", "microsoftsharepointteamservices", "x-frame-options",
    "strict-transport-security", "access-control-allow-origin",
]


def probe(host, timeout):
    out = {"host": host, "url": f"https://{host}/", "status": None, "error": None}
    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0 (compatible; recon-probe/1.0)"
    retry = Retry(total=0)
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.mount("http://", HTTPAdapter(max_retries=retry))
    try:
        r = s.get(out["url"], timeout=(timeout, timeout), allow_redirects=True, stream=True)
        out["status"] = r.status_code
        out["final_url"] = r.url
        out["redirects"] = len(r.history)
        hdrs = {}
        for k in INTERESTING:
            v = r.headers.get(k)
            if v:
                hdrs[k] = v[:200]
        out["headers"] = hdrs
        chunk = b""
        for part in r.iter_content(8192):
            chunk += part
            if len(chunk) > 60000:
                break
        m = TITLE_RE.search(chunk)
        if m:
            out["title"] = m.group(1).decode("utf-8", "replace").strip()[:160]
        out["body_len_sample"] = len(chunk)
        r.close()
    except requests.exceptions.SSLError as e:
        out["error"] = "ssl:" + str(e)[:120]
    except requests.exceptions.ConnectTimeout:
        out["error"] = "connect_timeout"
    except requests.exceptions.ReadTimeout:
        out["error"] = "read_timeout"
    except requests.exceptions.TooManyRedirects:
        out["error"] = "too_many_redirects"
    except Exception as e:  # noqa: BLE001
        out["error"] = type(e).__name__ + ":" + str(e)[:120]
    finally:
        s.close()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("hostfile")
    ap.add_argument("--timeout", type=float, default=6.0)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", default=None, help="write JSONL here instead of stdout")
    a = ap.parse_args()

    hosts = [h.strip() for h in open(a.hostfile, encoding="utf-8-sig") if h.strip()]
    hosts = [h for h in hosts if not h.startswith("#")]
    results = []
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(probe, h, a.timeout): h for h in hosts}
        for f in as_completed(futs):
            try:
                results.append(f.result())
            except Exception as e:  # noqa: BLE001
                results.append({"host": futs[f], "error": type(e).__name__})
    results.sort(key=lambda x: x.get("host", ""))
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            for r in results:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"wrote {len(results)} results to {a.out}")
    else:
        for r in results:
            print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
