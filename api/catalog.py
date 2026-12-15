import os
from decimal import Decimal
import requests

base = os.environ["GESTO_BASE"].rstrip("/")
if not base.startswith("https://"):
    raise ValueError("HTTPS required")

def read(path, **params):
    r = requests.get(base + path, params=params, timeout=(5, 20), allow_redirects=False,
                     headers={"X-API-Key": os.environ["GESTO_API_KEY"]})
    if r.status_code != 200:
        raise RuntimeError(r.status_code, r.headers.get("X-Request-ID"))
    return r.json()

me = read("/me/")
company = me["company"]
if (company["company_id"] != int(os.environ["GESTO_COMPANY_ID"])
        or company["db_source"] != os.environ["GESTO_DB_SOURCE"]
        or "catalog:read" not in me["scopes"]):
    raise RuntimeError("Unexpected tenant or scope")
pos = int(os.environ["GESTO_POS_ID"])
if not any(p["id"] == pos for p in read("/locations/")["poses"]):
    raise RuntimeError("POS unavailable")
cursor = 0
while True:
    page = read(f"/poses/{pos}/products/", after=cursor)
    for p in page["items"]:
        if p["active"] and p["price"] is not None:
            print(p["id"], Decimal(p["price"]))
    if page["next"] is None:
        break
    if page["next"] <= cursor:
        raise RuntimeError("Invalid cursor")
    cursor = page["next"]
