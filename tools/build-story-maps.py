#!/usr/bin/env python3
"""Draw the story-page maps as static SVG files from the one places dataset.

Reads data/story-maps.json (which places each map shows) and data/places.json
(where they are, and how sure we are). Writes images/maps/<id>.svg.
Coastlines and rivers come from the family-site engine's fallback map files.

    python3 tools/build-story-maps.py \
        --land ../family-site-engine/engine/map-styles/fallback-land.geojson \
        --rivers ../family-site-engine/engine/map-styles/fallback-rivers.geojson

Never edit the SVGs by hand: change the places dataset or the map spec and
run this again. Living people are never pinned: a point whose personIds are
all living is refused.
"""
import argparse, json, math, os, sys
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RANK = {"confirmed": 3, "probable": 2}
STATUS_WORD = {"documented": "Documented", "probable": "Probable", "lead": "Lead", "context": "Context"}
INK, MUTED, ACCENT, PROB, LEAD, LAND, SEA, COAST, RIVER = "#1a1a2e", "#6b5537", "#1a5c2a", "#8a6410", "#8b2020", "#f3ead8", "#e7eef0", "#c9b48f", "#9fbfcf"


def haversine_km(a, b):
    r = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def status_for(place, person_ids, living):
    if not person_ids:
        return "context"
    best = 0
    for ev in place.get("events", []):
        if set(ev.get("personIds", [])) & set(person_ids):
            best = max(best, RANK.get(ev.get("confidence"), 1))
    if best == 0:
        raise SystemExit("%s has no event for %s in data/places.json" % (place["id"], ", ".join(person_ids)))
    return {3: "documented", 2: "probable", 1: "lead"}[best]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--land", required=True)
    ap.add_argument("--rivers", required=True)
    ap.add_argument("--check", action="store_true", help="fail if a committed SVG differs from a fresh one")
    a = ap.parse_args()
    from shapely.geometry import shape, box
    places = {p["id"]: p for p in json.load(open(os.path.join(ROOT, "data/places.json")))["places"]}
    people = json.load(open(os.path.join(ROOT, "data/people.json")))["people"]
    living = {p["id"] for p in people if p.get("isLiving")}
    spec = json.load(open(os.path.join(ROOT, "data/story-maps.json")))
    land = [shape(f["geometry"]) for f in json.load(open(a.land))["features"]]
    rivers = [shape(f["geometry"]) for f in json.load(open(a.rivers))["features"]]
    out_dir = os.path.join(ROOT, "images/maps")
    os.makedirs(out_dir, exist_ok=True)
    changed = []
    for m in spec["maps"]:
        lon0, lat0, lon1, lat1 = m["bbox"]
        W, pad = m["width"], 12
        k = math.cos(math.radians((lat0 + lat1) / 2))
        sx = (W - 2 * pad) / ((lon1 - lon0) * k)
        H = int(round((lat1 - lat0) * sx + 2 * pad)) + 40
        P = lambda lon, lat: (pad + (lon - lon0) * k * sx, pad + (lat1 - lat) * sx)
        tol = (lon1 - lon0) / 350.0
        clip = box(lon0, lat0, lon1, lat1)
        parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" role="img" aria-labelledby="t-%s d-%s" class="story-map" font-family="EB Garamond, Georgia, serif">' % (W, H, m["id"], m["id"])]
        desc = []
        pts = {}
        for pt in m["points"]:
            pl = places[pt["placeId"]]
            if pt.get("personIds") and set(pt["personIds"]) <= living:
                raise SystemExit("refusing to pin living people at " + pl["id"])
            st = status_for(pl, pt.get("personIds", []), living)
            pts[pl["id"]] = (P(pl["lng"], pl["lat"]), st, pl, pt)
            desc.append("%s (%s)%s" % (pt["label"], STATUS_WORD[st].lower(), (": " + pt["sub"]) if pt.get("sub") else ""))
        parts.append('<title id="t-%s">%s</title>' % (m["id"], escape(m["title"])))
        parts.append('<desc id="d-%s">%s. Drawn from the family places dataset.</desc>' % (m["id"], escape("; ".join(desc))))
        parts.append('<rect x="0" y="0" width="%d" height="%d" fill="%s"/>' % (W, H - 40, SEA if m.get("land") else LAND))
        if m.get("land"):
            d = []
            for g in land:
                if not g.intersects(clip):
                    continue
                c = g.intersection(clip).simplify(tol)
                polys = [c] if c.geom_type == "Polygon" else [p for p in getattr(c, "geoms", []) if p.geom_type == "Polygon"]
                for p in polys:
                    if p.area < tol * tol * 3:
                        continue
                    d.append("M" + "L".join("%.1f %.1f" % P(x, y) for x, y in p.exterior.coords) + "Z")
            parts.append('<path d="%s" fill="%s" stroke="%s" stroke-width="0.8"/>' % (" ".join(d), LAND, COAST))
        if m.get("rivers"):
            d = []
            for g in rivers:
                if not g.intersects(clip):
                    continue
                c = g.intersection(clip)
                ls = [c] if c.geom_type == "LineString" else [l for l in getattr(c, "geoms", []) if l.geom_type == "LineString"]
                for l in ls:
                    d.append("M" + "L".join("%.1f %.1f" % P(x, y) for x, y in l.coords))
            if d:
                parts.append('<path d="%s" fill="none" stroke="%s" stroke-width="3" stroke-linecap="round"/>' % (" ".join(d), RIVER))
        for r in m.get("routes", []):
            (x0, y0), _, _, _ = pts[r["from"]]
            (x1, y1), _, _, _ = pts[r["to"]]
            via = [P(lo, la) for lo, la in r.get("via", [])]
            seq = [(x0, y0)] + via + [(x1, y1)]
            dash = {"documented": "", "probable": ' stroke-dasharray="7 5"', "illustrative": ' stroke-dasharray="7 5"', "unrecorded": ' stroke-dasharray="1.5 5"'}[r["kind"]]
            col = ACCENT if r["kind"] in ("documented", "probable", "illustrative") else MUTED
            path = "M" + " L".join("%.1f %.1f" % q for q in seq)
            parts.append('<path class="route route-%s" d="%s" fill="none" stroke="%s" stroke-width="2.2" stroke-linecap="round"%s pathLength="1000"/>' % (r["kind"], path, col, dash))
            if len(seq) == 2:
                mid = ((seq[0][0] + seq[1][0]) / 2, (seq[0][1] + seq[1][1]) / 2)
            else:
                mid = seq[len(seq) // 2]
            if r.get("labelShift"):
                mid = (mid[0] + r["labelShift"][0], mid[1] + r["labelShift"][1])
            parts.append('<text x="%.1f" y="%.1f" font-size="12" font-style="italic" fill="%s" text-anchor="middle" stroke="#fff" stroke-width="3" paint-order="stroke">%s</text>' % (mid[0], mid[1] - 8, MUTED, escape(r["label"])))
        for pair in m.get("distances", []):
            p0, p1 = places[pair[0]], places[pair[1]]
            km = haversine_km((p0["lat"], p0["lng"]), (p1["lat"], p1["lng"]))
            (x0, y0) = pts[pair[0]][0]
            (x1, y1) = pts[pair[1]][0]
            parts.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="1" stroke-dasharray="2 3"/>' % (x0, y0, x1, y1, MUTED))
            label = ("about %d km" % round(km)) if km >= 10 else ("about %.1f km" % km)
            sh = pair[2] if len(pair) > 2 else [4, 14]
            parts.append('<text x="%.1f" y="%.1f" font-size="12" fill="%s" text-anchor="middle" stroke="#fff" stroke-width="3" paint-order="stroke">%s</text>' % ((x0 + x1) / 2 + sh[0], (y0 + y1) / 2 + sh[1], MUTED, label))
        for pid, ((x, y), st, pl, pt) in pts.items():
            if st == "documented":
                parts.append('<circle cx="%.1f" cy="%.1f" r="6.5" fill="%s" stroke="#fff" stroke-width="1.5"/>' % (x, y, ACCENT))
            elif st == "probable":
                parts.append('<circle cx="%.1f" cy="%.1f" r="6.5" fill="#fff" stroke="%s" stroke-width="3"/>' % (x, y, PROB))
            elif st == "lead":
                parts.append('<circle cx="%.1f" cy="%.1f" r="6.5" fill="#fff" stroke="%s" stroke-width="2" stroke-dasharray="3 2"/>' % (x, y, LEAD))
            else:
                parts.append('<circle cx="%.1f" cy="%.1f" r="4" fill="%s"/>' % (x, y, MUTED))
            tx, ty, anc = x + pt.get("dx", 10), y + pt.get("dy", 4), pt.get("anchor", "start")
            parts.append('<text x="%.1f" y="%.1f" font-size="15" font-weight="600" fill="%s" text-anchor="%s" stroke="#fff" stroke-width="3.5" paint-order="stroke">%s</text>' % (tx, ty, INK, anc, escape(pt["label"])))
            if pt.get("sub"):
                parts.append('<text x="%.1f" y="%.1f" font-size="12" fill="%s" text-anchor="%s" stroke="#fff" stroke-width="3" paint-order="stroke">%s</text>' % (tx, ty + 14, MUTED, anc, escape(pt["sub"] + ("" if st in ("documented", "context") else " (" + STATUS_WORD[st].lower() + ")"))))
        # legend
        ly = H - 22
        items = [("documented", "Documented place"), ("probable", "Probable"), ("context", "Context")]
        lx = 14
        for st, lab in items:
            if st == "documented":
                parts.append('<circle cx="%d" cy="%d" r="5.5" fill="%s"/>' % (lx, ly, ACCENT))
            elif st == "probable":
                parts.append('<circle cx="%d" cy="%d" r="5.5" fill="#fff" stroke="%s" stroke-width="2.5"/>' % (lx, ly, PROB))
            else:
                parts.append('<circle cx="%d" cy="%d" r="3.5" fill="%s"/>' % (lx, ly, MUTED))
            parts.append('<text x="%d" y="%d" font-size="12.5" fill="%s">%s</text>' % (lx + 10, ly + 4, INK, lab))
            lx += 26 + 7 * len(lab)
        if m.get("routes"):
            parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" stroke-width="2.2" stroke-dasharray="7 5"/>' % (lx, ly, lx + 26, ly, ACCENT))
            parts.append('<text x="%d" y="%d" font-size="12.5" fill="%s">approximate</text>' % (lx + 32, ly + 4, INK))
            lx += 120
            parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" stroke-width="2.2" stroke-dasharray="1.5 5" stroke-linecap="round"/>' % (lx, ly, lx + 26, ly, MUTED))
            parts.append('<text x="%d" y="%d" font-size="12.5" fill="%s">not recorded</text>' % (lx + 32, ly + 4, INK))
        parts.append("</svg>")
        svg = "\n".join(parts) + "\n"
        dest = os.path.join(out_dir, m["id"] + ".svg")
        old = open(dest).read() if os.path.exists(dest) else None
        if old != svg:
            changed.append(m["id"])
            if not a.check:
                open(dest, "w").write(svg)
        print("%s: %d points, %d routes, %dx%d" % (m["id"], len(pts), len(m.get("routes", [])), W, H))
    if a.check and changed:
        print("out of date: " + ", ".join(changed))
        sys.exit(1)


if __name__ == "__main__":
    main()
