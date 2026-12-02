"""Small geometry helpers for plot boundaries.

Boundaries are stored as a list of {"lat": .., "lng": ..} points (older rows
may hold [lat, lng] pairs). Areas are approximate: the polygon is projected
onto a flat plane around its own centre, which is accurate to well under 1%
for plots of a few hectares.
"""
import json
import math

EARTH_RADIUS_M = 6371008.8

# Multipliers that turn a declared size into square metres.
_UNIT_TO_M2 = {
    "sqmeters": 1.0,
    "m2": 1.0,
    "acres": 4046.8564224,
    "hectares": 10000.0,
    "ha": 10000.0,
}


def parse_points(points):
    """Return the boundary as a list of (lat, lng) floats, or [] if unusable."""
    if isinstance(points, str):
        try:
            points = json.loads(points)
        except (TypeError, ValueError):
            return []
    if not isinstance(points, list):
        return []
    result = []
    for point in points:
        try:
            if isinstance(point, dict):
                lat, lng = float(point["lat"]), float(point["lng"])
            else:
                lat, lng = float(point[0]), float(point[1])
        except (KeyError, IndexError, TypeError, ValueError):
            return []
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            return []
        result.append((lat, lng))
    return result


def centroid(points):
    """Average of the boundary points, as {"lat", "lng"}, or None."""
    pts = parse_points(points)
    if not pts:
        return None
    return {
        "lat": sum(p[0] for p in pts) / len(pts),
        "lng": sum(p[1] for p in pts) / len(pts),
    }


def polygon_area_m2(points):
    """Approximate area enclosed by the boundary, in square metres."""
    pts = parse_points(points)
    if len(pts) < 3:
        return None
    lat0 = math.radians(sum(p[0] for p in pts) / len(pts))
    xy = [
        (math.radians(lng) * EARTH_RADIUS_M * math.cos(lat0), math.radians(lat) * EARTH_RADIUS_M)
        for lat, lng in pts
    ]
    twice_area = 0.0
    for (x1, y1), (x2, y2) in zip(xy, xy[1:] + xy[:1]):
        twice_area += x1 * y2 - x2 * y1
    area = abs(twice_area) / 2.0
    return area or None


def plot_area_m2(plot):
    """Best available area for a plot: stored area, declared size, then the drawn boundary."""
    try:
        stored = float(plot.get("area") or 0)
    except (TypeError, ValueError):
        stored = 0
    if stored > 0:
        return stored
    unit = (plot.get("size_unit") or "").strip().lower()
    if unit in _UNIT_TO_M2:
        try:
            declared = float(str(plot.get("estimated_size") or "").replace(",", ""))
        except ValueError:
            declared = 0
        if declared > 0:
            return declared * _UNIT_TO_M2[unit]
    return polygon_area_m2(plot.get("points"))


def distance_m(a, b):
    """Great-circle distance between two {"lat", "lng"} points, in metres."""
    lat1, lat2 = math.radians(a["lat"]), math.radians(b["lat"])
    dlat = lat2 - lat1
    dlng = math.radians(b["lng"] - a["lng"])
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))
