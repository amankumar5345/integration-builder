"""Turn synced users into license-optimisation insights (CloudEagle's core value)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

PRIVILEGED = {"owner", "admin", "primary_owner", "super_admin", "billing_admin"}


def _dt(v):
    if not v:
        return None
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def compute(users: list[dict], inactive_days: int = 30, seat_cost_month: float = 12.0) -> dict:
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=inactive_days)
    rows, by_role = [], {}
    has_usage = any(u.get("usage_events_30d") is not None or u.get("last_active_at") for u in users)
    for u in users:
        last = _dt(u.get("last_active_at"))
        events = u.get("usage_events_30d")
        if not has_usage:
            state = "unknown"
        elif (events is not None and events > 0 and inactive_days >= 30) or (last and last >= cutoff):
            state = "active"
        else:
            state = "inactive"
        role = (u.get("role") or "member").lower()
        rec = "keep"
        if state == "inactive":
            rec = "review" if role in PRIVILEGED else "reclaim"
        days_idle = (now - last).days if last else None
        rows.append({**u, "state": state, "recommendation": rec, "days_idle": days_idle})
        r = by_role.setdefault(role, {"role": role, "total": 0, "inactive": 0})
        r["total"] += 1
        r["inactive"] += state == "inactive"
    inactive = [r for r in rows if r["state"] == "inactive"]
    reclaim = [r for r in inactive if r["recommendation"] == "reclaim"]
    rows.sort(key=lambda r: (r["state"] != "inactive", r["recommendation"] != "reclaim", -(r["days_idle"] or 10**6)))
    return {
        "total_seats": len(users),
        "active": sum(1 for r in rows if r["state"] == "active"),
        "inactive": len(inactive),
        "reclaimable": len(reclaim),
        "needs_review": len(inactive) - len(reclaim),
        "utilization_pct": round(100 * (len(users) - len(inactive)) / len(users), 1) if users and has_usage else None,
        "monthly_savings": round(len(reclaim) * seat_cost_month, 2),
        "annual_savings": round(len(reclaim) * seat_cost_month * 12, 2),
        "has_usage": has_usage,
        "inactive_days": inactive_days,
        "seat_cost_month": seat_cost_month,
        "by_role": sorted(by_role.values(), key=lambda r: -r["total"]),
        "users": rows,
    }
