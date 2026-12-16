"""Ski touring itineraries from Camptocamp.org for the app's area.

Camptocamp content is CC BY-SA 3.0: the output keeps each route's id and
link, and must be shared under the same licence with attribution.

Steps:
  1. list every ski touring route in the area's bounding box (API pages);
  2. keep the routes whose point lies inside the bulletin zones;
  3. fetch the line of each route that has one (one request per second);
  4. write a GeoJSON (lines where known, points otherwise) and a meta file.

A previous output can be passed with --previous: routes whose version did
not change are not fetched again (weekly updates stay light).

Usage:
  python c2c_routes.py --zones ../app/assets/regions/IT-23_micro-regions.geojson \
      ../app/assets/regions/FR_alps.geojson --out ../tiles/routes
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.camptocamp.org"
UA = "guideme-ski-touring-app (personal, weekly sync)"
R = 6378137.0


def merc(lon: float, lat: float) -> tuple[float, float]:
    return lon * math.pi / 180 * R, R * math.log(math.tan(math.pi / 4 + lat * math.pi / 360))


def unmerc(x: float, y: float) -> tuple[float, float]:
    return x / R * 180 / math.pi, (2 * math.atan(math.exp(y / R)) - math.pi / 2) * 180 / math.pi


def get(url: str, tries: int = 4):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except (urllib.error.URLError, TimeoutError) as e:
            if k == tries - 1:
                raise
            print(f"  retry after {e}", flush=True)
            time.sleep(5 * (k + 1))


def load_zones(paths: list[Path]):
    polys = []  # list of (zone_id, [rings in lon/lat])
    for p in paths:
        for f in json.loads(p.read_text())["features"]:
            if f["properties"].get("end_date") is not None:
                continue
            g = f["geometry"]
            parts = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
            for poly in parts:
                polys.append((f["properties"]["id"], poly))
    return polys


def inside(lon: float, lat: float, rings) -> bool:
    def in_ring(ring):
        c = False
        j = len(ring) - 1
        for i in range(len(ring)):
            xi, yi = ring[i][0], ring[i][1]
            xj, yj = ring[j][0], ring[j][1]
            if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
                c = not c
            j = i
        return c
    return in_ring(rings[0]) and not any(in_ring(h) for h in rings[1:])


def zone_of(lon, lat, polys):
    for zid, rings in polys:
        if inside(lon, lat, rings):
            return zid
    return None


def simplify(pts, tol):
    """Douglas-Peucker on planar points."""
    if len(pts) <= 2:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = pts[a]
        bx, by = pts[b]
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        best, idx = 0.0, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            t = 0 if l2 == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / l2))
            d = math.hypot(px - (ax + t * dx), py - (ay + t * dy))
            if d > best:
                best, idx = d, i
        if idx >= 0 and best > tol:
            keep[idx] = True
            stack += [(a, idx), (idx, b)]
    return [p for p, k in zip(pts, keep) if k]


def title(doc) -> tuple[str, str]:
    locs = {l["lang"]: l for l in doc.get("locales", [])}
    for lang in ("it", "fr", "en", "de"):
        if lang in locs:
            return locs[lang].get("title_prefix") or "", locs[lang].get("title") or ""
    l = next(iter(locs.values()), {})
    return l.get("title_prefix") or "", l.get("title") or ""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zones", nargs="+", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--previous", type=Path, help="earlier routes.geojson to reuse lines from")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between detail requests")
    ap.add_argument("--max-details", type=int, default=100000)
    args = ap.parse_args()

    polys = load_zones(args.zones)
    xs = [c[0] for _, rings in polys for c in rings[0]]
    ys = [c[1] for _, rings in polys for c in rings[0]]
    x0, y0 = merc(min(xs), min(ys))
    x1, y1 = merc(max(xs), max(ys))
    bbox = f"{x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f}"

    # 1-2. List and keep the routes inside the zones.
    docs = []
    offset = 0
    while True:
        page = get(f"{API}/routes?act=skitouring&bbox={bbox}&limit=100&offset={offset}&pl=it")
        batch = page["documents"]
        for d in batch:
            geom = json.loads(d["geometry"]["geom"]) if d.get("geometry") and d["geometry"].get("geom") else None
            if not geom:
                continue
            lon, lat = unmerc(*geom["coordinates"][:2])
            z = zone_of(lon, lat, polys)
            if z:
                d["_point"] = (lon, lat)
                d["_zone"] = z
                docs.append(d)
        offset += len(batch)
        print(f"listed {offset}/{page['total']}, kept {len(docs)}", flush=True)
        if not batch or offset >= page["total"]:
            break
        time.sleep(0.3)

    previous = {}
    if args.previous and args.previous.exists():
        for f in json.loads(args.previous.read_text())["features"]:
            previous[f["properties"]["id"]] = f

    # 3. Lines.
    features = []
    fetched = 0
    for n, d in enumerate(docs):
        rid = d["document_id"]
        prefix, name = title(d)
        props = {
            "id": rid,
            "v": d.get("version"),
            "title": name,
            "prefix": prefix,
            "zone": d["_zone"],
            "eMin": d.get("elevation_min"),
            "eMax": d.get("elevation_max"),
            "up": d.get("height_diff_up"),
            "ski": d.get("ski_rating"),
            "exp": d.get("ski_exposition"),
            "lab": d.get("labande_global_rating"),
            "or": d.get("orientations") or [],
            "q": d.get("quality"),
        }
        geometry = {"type": "Point", "coordinates": [round(d["_point"][0], 5), round(d["_point"][1], 5)]}
        old = previous.get(rid)
        if old and old["properties"].get("v") == props["v"]:
            geometry = old["geometry"]
        elif d["geometry"].get("has_geom_detail") and fetched < args.max_details:
            try:
                full = get(f"{API}/routes/{rid}")
                gd = full.get("geometry", {}).get("geom_detail")
                if gd:
                    g = json.loads(gd)
                    lines = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
                    out = []
                    for line in lines:
                        pts = simplify([(c[0], c[1]) for c in line], 12.0)
                        out.append([[round(v, 5) for v in unmerc(x, y)] for x, y in pts])
                    geometry = ({"type": "LineString", "coordinates": out[0]} if len(out) == 1
                                else {"type": "MultiLineString", "coordinates": out})
            except Exception as e:  # keep the point
                print(f"  route {rid}: {e}", flush=True)
            fetched += 1
            time.sleep(args.delay)
        features.append({"type": "Feature", "properties": props, "geometry": geometry})
        if (n + 1) % 100 == 0:
            print(f"routes {n + 1}/{len(docs)} (fetched {fetched})", flush=True)

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "routes.geojson").write_text(json.dumps(
        {"type": "FeatureCollection", "features": features}, ensure_ascii=False, separators=(",", ":")))
    lines = sum(1 for f in features if f["geometry"]["type"] != "Point")
    meta = {
        "format": "guideme-routes-v1",
        "count": len(features),
        "withLine": lines,
        "updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"),
        "source": "camptocamp.org",
        "license": "CC BY-SA 3.0 (https://creativecommons.org/licenses/by-sa/3.0/); "
                   "each route: https://www.camptocamp.org/routes/{id}",
    }
    (args.out / "routes.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
