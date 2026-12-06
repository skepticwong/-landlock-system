# backend/utils/valuation.py
"""
LandLock Estimate: what a plot is likely worth, from prices only LandLock
has, i.e. completed (witnessed and registered) sales of plots nearby.

How it works
  1. Comparable sales: completed sale transfers of other plots in the same
     district in the last COMPARABLE_YEARS years, with a known size.
  2. Each sale becomes a price per square metre. Sales in the same village
     count 3 times, the same traditional authority 2 times, and sales from
     longer ago count a little less.
  3. Estimate = weighted median price per m2 x this plot's size. The range is
     the weighted 25th to 75th percentile (at least +/- 10%).
  4. With fewer than MIN_SALES sales, asking prices of plots on sale now are
     used as well, and the estimate is marked "low" confidence.

The estimate is a guide for buyers and sellers, never an official valuation.
"""
from datetime import datetime

from utils import settings
from utils.geo import centroid, distance_m, plot_area_m2

COMPARABLE_YEARS = 3  # default; the live value is the estimate_years setting
MIN_SALES = 3  # default; the live value is the estimate_min_sales setting
GOOD_SALES = 5
NEARBY_SALES_LIMIT = 6
LISTED_STATUSES = ("approved", "verified", "approve")


def _parse_date(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "")[:19])
    except ValueError:
        return None


def _weighted_quantile(pairs, q):
    """pairs = [(value, weight)]; q in 0..1."""
    pairs = sorted(pairs)
    total = sum(w for _, w in pairs)
    if not total:
        return None
    running = 0.0
    for value, weight in pairs:
        running += weight
        if running >= q * total:
            return value
    return pairs[-1][0]


def _round_money(value):
    """3 significant figures, so an estimate never looks more exact than it is."""
    if not value:
        return value
    digits = len(str(int(value))) - 3
    step = 10 ** max(digits, 3)
    return int(round(value / step) * step)


def _sales(conn, plot):
    """Completed sale transfers of other plots in the same district."""
    now = datetime.now()
    since = now.replace(year=now.year - settings.get("estimate_years"), day=min(now.day, 28)).isoformat()
    return conn.execute(
        "SELECT t.id, t.amount, COALESCE(t.updated_at, t.created_at) AS sold_at, p.id AS plot_id, "
        "p.district, p.traditional_authority, p.village, p.points, p.area, p.estimated_size, p.size_unit, "
        "p.land_use "
        "FROM transactions t JOIN plots p ON p.id = t.plot_id "
        "WHERE t.status = 'completed' AND lower(COALESCE(t.transaction_type, 'sale')) = 'sale' "
        "AND t.amount > 0 AND t.plot_id != ? AND lower(p.district) = lower(?) "
        "AND COALESCE(t.updated_at, t.created_at) >= ? "
        "ORDER BY sold_at DESC",
        (plot["id"], plot.get("district") or "", since),
    ).fetchall()


def _asking(conn, plot):
    """Plots on sale now in the same district (used only when sales are few)."""
    return conn.execute(
        "SELECT l.asking_price AS amount, l.created_at AS sold_at, p.id AS plot_id, p.district, "
        "p.traditional_authority, p.village, p.points, p.area, p.estimated_size, p.size_unit "
        "FROM land_listings l JOIN plots p ON p.id = l.plot_id "
        "WHERE l.status = 'active' AND l.listing_type = 'sale' AND l.asking_price > 0 "
        "AND l.plot_id != ? AND lower(p.district) = lower(?) "
        f"AND p.status IN {LISTED_STATUSES}",
        (plot["id"], plot.get("district") or ""),
    ).fetchall()


def _weight(plot, comp, now):
    same_village = (plot.get("village") or "").strip().lower() == (comp.get("village") or "").strip().lower() != ""
    same_ta = (plot.get("traditional_authority") or "").strip().lower() == \
        (comp.get("traditional_authority") or "").strip().lower() != ""
    weight = 3.0 if same_village else 2.0 if same_ta else 1.0
    when = _parse_date(comp.get("sold_at"))
    if when:
        years = max(0.0, (now - when).days / 365.0)
        weight *= max(0.4, 1.0 - 0.2 * years)  # older sales count less
    return weight, same_ta


def estimate_plot(conn, plot):
    """{"value", "low", "high", "per_m2", "confidence", "basis", "sales_used", ...}
    or {"value": None, "reason": ...} when there is not enough to go on."""
    area = plot_area_m2(plot)
    if not area:
        return {"value": None, "reason": "no_size"}
    now = datetime.now()

    def per_m2(rows, kind):
        out = []
        for row in rows:
            comp_area = plot_area_m2(row)
            if not comp_area:
                continue
            weight, same_ta = _weight(plot, row, now)
            out.append({"ppm": float(row["amount"]) / comp_area, "w": weight * (1.0 if kind == "sale" else 0.6),
                        "same_ta": same_ta, "kind": kind})
        return out

    min_sales = settings.get("estimate_min_sales")
    sales = per_m2(_sales(conn, plot), "sale")
    comps = list(sales)
    basis = "sales"
    if len(sales) < min_sales:
        comps += per_m2(_asking(conn, plot), "asking")
        basis = "sales_and_asking" if sales else "asking"
    if len(comps) < min_sales:
        return {"value": None, "reason": "few_sales", "sales_used": len(sales)}

    pairs = [(c["ppm"], c["w"]) for c in comps]
    mid = _weighted_quantile(pairs, 0.5)
    low = min(_weighted_quantile(pairs, 0.25), mid * 0.9)
    high = max(_weighted_quantile(pairs, 0.75), mid * 1.1)
    same_ta_sales = sum(1 for c in sales if c["same_ta"])
    confidence = "high" if same_ta_sales >= GOOD_SALES else "medium" if len(sales) >= min_sales else "low"
    return {
        "value": _round_money(mid * area),
        "low": _round_money(low * area),
        "high": _round_money(high * area),
        "per_m2": round(mid),
        "area_m2": round(area),
        "confidence": confidence,
        "basis": basis,
        "sales_used": len(sales),
        "asking_used": len(comps) - len(sales),
    }


def nearby_sales(conn, plot, limit=NEARBY_SALES_LIMIT):
    """Recent completed sales of other plots in the district, newest first.
    No names: only where, how big, the price and when."""
    here = centroid(plot.get("points"))
    out = []
    for row in _sales(conn, plot)[:limit]:
        area = plot_area_m2(row)
        there = centroid(row.get("points"))
        out.append({
            "plot_id": row["plot_id"],
            "place": ", ".join(p for p in (row.get("village"), row.get("traditional_authority")) if p) or row.get("district"),
            "area_m2": round(area) if area else None,
            "price": row["amount"],
            "per_m2": round(float(row["amount"]) / area) if area else None,
            "sold_at": row["sold_at"],
            "distance_m": round(distance_m(here, there)) if (here and there) else None,
        })
    return out


def listing_stats(conn, listing):
    """Days on LandLock and price drops for the active listing."""
    if not listing:
        return None
    started = _parse_date(listing.get("created_at"))
    changes = conn.execute(
        "SELECT old_price, new_price FROM listing_price_changes WHERE listing_id = ? ORDER BY created_at",
        (listing["id"],),
    ).fetchall()
    drops = [c for c in changes if (c.get("new_price") or 0) < (c.get("old_price") or 0)]
    first_price = changes[0]["old_price"] if changes else listing.get("asking_price")
    return {
        "days_listed": max(0, (datetime.now() - started).days) if started else None,
        "price_drops": len(drops),
        "first_price": first_price,
        "dropped_by": (first_price - listing["asking_price"]) if (first_price and listing.get("asking_price")
                                                                  and first_price > listing["asking_price"]) else 0,
    }
