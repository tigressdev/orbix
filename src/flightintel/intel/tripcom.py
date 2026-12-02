"""Trip.com URL builder (Flight + Hotel packages and one-way flight lists). Only parameters observed in real Trip.com URLs
are emitted; city/hotel codes are a VERIFIED table (never guessed). Opaque `listFilters` tokens are mapped only where their
meaning was confirmed by toggling the filter in the UI (see VERIFIED_FILTERS[...]["verified"])."""
from urllib.parse import urlencode

# hCity = Trip.com hotel-city id. Source of each entry is recorded; add new ones only after reading them from the UI.
HOTEL_CITY = {
    "BUD": {"hCity": 637, "name": "Budapest", "source": "user seed URL 2026-12-01"},
    "BJS": {"hCity": 1, "name": "Beijing", "source": "visual check 2026-12-01: package list showed Beijing hotels (Wangfujing, Qianmen)"},
}
# flight city codes accepted by /packages/list (aCityCode/dCityCode) and /flights/ (dcity/acity), observed in URLs
FLIGHT_CITY = {"MAD": "madrid", "BUD": "budapest", "BJS": "beijing", "SHA": "shanghai", "MOW": "moscow"}

VERIFIED_FILTERS = {
    "breakfast": {"token": "5~1*5*1", "verified": True, "how": "removing it in the UI removed 'Breakfast included' chip"},
    "spa": {"token": "3~65*3*65", "verified": True, "how": "clicking 'Spa' appended this token to the URL"},
    "seed_29": {"token": "29~1*29*1~1*2", "verified": False, "how": "present in seed URL; meaning not confirmed (probably flight-side)"},
}


class UnknownCode(ValueError):
    pass


def package_url(origin, dest, depart, check_in, check_out, *, filters=("seed_29", "breakfast"), curr="BRL", locale="en-XX",
                adults=1, rooms=1, include_baggage=True):
    """Flight + Hotel list URL. NOTE (observed): for MAD->BUD the page ignored oDate and opened with 1 night; nights had to be
    set in the hotel date box. For BUD->BJS (check_in = day after departure) the 3 nights were honored. Always verify 'Hotel (N nights)'."""
    if dest not in HOTEL_CITY:
        raise UnknownCode(f"hCity for {dest} not verified; read it from the Trip.com UI first")
    for c in (origin, dest):
        if c not in FLIGHT_CITY:
            raise UnknownCode(f"flight city code {c} not in verified table")
    q = {"adult": adults, "child": 0, "infants": 0, "aCityCode": dest, "dCityCode": origin, "tripWay": "one-way", "classType": "ys",
         "dDate": depart, "hCity": HOTEL_CITY[dest]["hCity"], "iDate": check_in, "oDate": check_out, "room": rooms,
         "sourceFrom": "IBUHome", "destinationName": HOTEL_CITY[dest]["name"], "isOversea": "false",
         "listFilters": ",".join(VERIFIED_FILTERS[f]["token"] for f in filters), "locale": locale, "curr": curr,
         "includeBaggage": str(include_baggage).lower()}
    return "https://www.trip.com/packages/list?" + urlencode(q, safe="")


def flights_url(origin, dest, date, *, curr="BRL", locale="en-XX", checked_baggage=True):
    for c in (origin, dest):
        if c not in FLIGHT_CITY:
            raise UnknownCode(f"flight city code {c} not in verified table")
    slug = f"{FLIGHT_CITY[origin]}-to-{FLIGHT_CITY[dest]}"
    q = {"flighttype": "OW", "dcity": origin, "acity": dest, "ddate": date, "quantity": 1, "class": "ys",
         "includeCheckedBaggage": str(checked_baggage).lower(), "locale": locale, "curr": curr}
    return f"https://www.trip.com/flights/{slug}/tickets-{origin}-{dest}?" + urlencode(q)


# Browser-collection queue for a hub (executed by a human or an authorized browser agent; nothing is scraped here).
HUB_PLANS = {
    "BUD": [("package", "MAD", "BUD", "2027-02-12", "2027-02-12", "2027-02-14"),
            ("package", "BUD", "BJS", "2027-02-13", "2027-02-14", "2027-02-17"),
            ("package", "BUD", "BJS", "2027-02-14", "2027-02-15", "2027-02-18"),
            ("flight", "BUD", "BJS", "2027-02-13"), ("flight", "BUD", "BJS", "2027-02-14")],
    "SHA": [("flight", "SHA", "MOW", "2027-03-15"), ("flight", "SHA", "MOW", "2027-03-16")],
}


def hub_queue(hub, currencies=("BRL",)):
    out = []
    for step in HUB_PLANS.get(hub, []):
        for cur in currencies:
            if step[0] == "package":
                _, o, d, dep, ci, co = step
                url = package_url(o, d, dep, ci, co, curr=cur)
                check = f"page must say 'Hotel ({_nights(ci, co)} nights)'; select preferred flight via 'View more flights'"
            else:
                _, o, d, dep = step
                url = flights_url(o, d, dep, curr=cur)
                check = "wait for 'Showing N of N flights'"
            out.append({"kind": step[0], "route": f"{step[1]}-{step[2]}", "date": step[3], "currency": cur, "url": url, "accept_when": check})
    return out


def _nights(ci, co):
    from datetime import date
    return (date.fromisoformat(co) - date.fromisoformat(ci)).days
