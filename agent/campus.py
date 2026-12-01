"""Read public event listings directly from NC State Get Involved."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import requests

ZONE = ZoneInfo("America/New_York")
SITE = "https://getinvolved.ncsu.edu"


def search_events(query, start, end):
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if not 0 <= (last - first).days <= 366:
        raise ValueError("Select a date range of up to one year.")
    lower = datetime.combine(first, time.min, ZONE)
    upper = datetime.combine(last + timedelta(days=1), time.min, ZONE)
    params = {"endsAfter":lower.isoformat(), "startsBefore":upper.isoformat(),
              "orderByField":"startsOn", "orderByDirection":"ascending", "take":100}
    terms = query.strip().casefold().split()
    results = {}
    for page in range(20):
        params["skip"] = page * params["take"]
        try:
            response = requests.get(SITE + "/api/discovery/event/search", params=params, timeout=(5, 12))
            response.raise_for_status()
            data = response.json()
            rows = data["value"]
        except (requests.RequestException, KeyError, ValueError):
            raise ValueError("Get Involved is unavailable. Please try again.") from None
        for row in rows:
            uid = str(row["id"])
            if not uid.isdigit(): continue
            text = " ".join([row.get(k) or "" for k in ("name","location","organizationName","description")] +
                            (row.get("categoryNames") or [])).casefold()
            begins, ends = (datetime.fromisoformat(row[k]).astimezone(ZONE) for k in ("startsOn","endsOn"))
            if ends < lower or begins >= upper or not all(t in text for t in terms): continue
            results[uid] = {"id":"G"+uid, "title":row["name"].strip(), "start":begins.isoformat(),
                            "end":ends.isoformat(),"location":row.get("location") or "",
                            "organization":row.get("organizationName") or "", "url":SITE+"/event/"+uid,
                            "description":(row.get("description") or "")[:3500]}
        if len(rows) < params["take"] or params["skip"]+len(rows) >= data.get("@odata.count", float("inf")): break
    return sorted(results.values(), key=lambda event: (event["start"],event["id"]))
