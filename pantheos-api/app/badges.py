"""Public README badges: rolling DAU and MAU per site, as shields.io endpoint JSON.

* GPUFindr counts every browser visitor in ``web_hits``.
* gh-stats counts visitors who ran the app (fetched its JS bundle), which
  leaves out crawlers and link previewers that only fetch ``/``.

Only totals leave this module; no usernames or visitor ids.
"""
from sqlalchemy import func

from .models import WebHit

DAY = 86400
RAN_APP = {"gpufindr": None, "ghstats": "/assets/%.js"}


def _count(session, site, since):
    q = session.query(func.count(func.distinct(WebHit.visitor))).filter(
        WebHit.site == site, WebHit.ts > since, WebHit.status < 400)
    if RAN_APP[site]:
        q = q.filter(WebHit.path.like(RAN_APP[site]))
    return q.scalar()


def _short(n):
    return f"{n / 1000:.1f}k".replace(".0k", "k") if n >= 1000 else str(n)


def badge(session, site, now):
    dau, mau = _count(session, site, now - DAY), _count(session, site, now - 30 * DAY)
    return {"schemaVersion": 1, "label": "users", "message": f"{_short(dau)} DAU · {_short(mau)} MAU",
            "color": "2f81f7", "cacheSeconds": 600}
