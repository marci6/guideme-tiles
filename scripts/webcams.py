#!/usr/bin/env python3
"""Public webcams over the app's area, from the Windy Webcams API (v3).

Writes a GeoJSON of points with, per webcam: id, title, city, country,
the current-image URL (imgproxy.windy.com, stable, no key in it), the
windy.com page and the day timelapse player. The app shows them on the
map and loads the current image straight from Windy; the key stays here.

    WINDY_API_KEY=... python webcams.py --out webcams/webcams.geojson

Webcams provided by windy.com (attribution and link required).
"""

import argparse
import json
import os
import sys
import time
import urllib.request

API = "https://api.windy.com/webcams/api/v3/webcams"
# Valle d'Aosta with the French massifs and the Valais near the border:
# north, east, south, west (Windy's order).
DEFAULT_BBOX = (46.4, 8.3, 45.2, 6.3)
PAGE = 50  # the API's largest page


def get(url, key):
    req = urllib.request.Request(url, headers={"x-windy-api-key": key})
    for k in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as ex:  # noqa: BLE001 - retried, then raised
            if k == 3:
                raise
            print("retry", ex, file=sys.stderr)
            time.sleep(5 * (k + 1))


def fetch(bbox, key):
    n, e, s, w = bbox
    out, offset = [], 0
    while True:
        url = (
            f"{API}?bbox={n},{e},{s},{w}&limit={PAGE}&offset={offset}"
            "&include=location,images,urls,player"
        )
        j = get(url, key)
        cams = j.get("webcams", [])
        out += cams
        print(f"{len(out)}/{j.get('total')}", file=sys.stderr)
        offset += PAGE
        if not cams or offset >= j.get("total", 0) or offset >= 1000:
            return out


def feature(w):
    loc = w["location"]
    cur = w.get("images", {}).get("current", {})
    return {
        "type": "Feature",
        "geometry": {
            "type": "Point",
            "coordinates": [round(loc["longitude"], 5), round(loc["latitude"], 5)],
        },
        "properties": {
            "id": w["webcamId"],
            "title": w["title"],
            "city": loc.get("city"),
            "country": loc.get("country_code"),
            "preview": cur.get("preview"),
            "page": (w.get("urls") or {}).get("detail"),
            "player": (w.get("player") or {}).get("day"),
        },
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--bbox", type=float, nargs=4, default=DEFAULT_BBOX, help="N E S W")
    a = ap.parse_args()
    key = os.environ.get("WINDY_API_KEY")
    if not key:
        sys.exit("WINDY_API_KEY is not set")
    cams = [w for w in fetch(a.bbox, key) if w.get("status") == "active"]
    seen, feats = set(), []
    for w in cams:
        if w["webcamId"] in seen or not w.get("images"):
            continue
        seen.add(w["webcamId"])
        feats.append(feature(w))
    feats.sort(key=lambda f: f["properties"]["id"])
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(
            {
                "type": "FeatureCollection",
                "attribution": "Webcams provided by windy.com",
                "updated": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime()),
                "features": feats,
            },
            f,
            ensure_ascii=False,
            separators=(",", ":"),
        )
    print(len(feats), "webcams", file=sys.stderr)


if __name__ == "__main__":
    main()
