"""Deterministic image registry (frontend/public/images/orbix/assets.json, from ORBIX_image_kit_2027) linked to the manifest.

Scenic images match stays by the registry's `destination` (role hero = chapter image, secondary = gallery, concept_only = shown
only with an explicit caveat). Hotel images are mapped by hotel id in the repo overlay. Every image carries its `kind` so the UI can
tell a generated illustration from a listing photo, localized alt text (en/pt/ru), its intrinsic size and a responsive variant.
No image is generated here; `derived/` files are crops/resizes of registry files."""
import json
from pathlib import Path

from . import manifest as M

LISTING = ("user_supplied_listing_crop", "user_supplied_listing")


def _registry(m):
    a = m.get("assets") or {}
    p = M.ROOT / a.get("registry", "frontend/public/images/orbix/assets.json")
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"assets": [], "public_base": "/images/orbix/"}


def _rel(path):
    """'public/images/orbix/scenic/x.webp' -> 'scenic/x.webp'."""
    return path.split("images/orbix/", 1)[-1]


def _file(m, rel):
    a = m.get("assets") or {}
    return M.ROOT / a.get("public_dir", "frontend/public") / "images" / "orbix" / rel


def _image(m, reg, rel, by_rel):
    a = m.get("assets") or {}
    base = reg.get("public_base", "/images/orbix/")
    src = by_rel.get(rel)
    derived = next((x for x in a.get("derived", []) if x["path"] == rel), None)
    if src is None and derived:
        src = dict(by_rel.get(derived["from"]) or {}, derived_from=derived["from"], derivation=derived["reason"])
    if src is None:
        return None
    alt = (a.get("alt") or {}).get(rel) or {}
    small = rel[:-5] + a.get("responsive_suffix", ".720.webp")
    out = {"rel": rel, "src": base + rel, "kind": src.get("kind"), "role": src.get("role"), "note": src.get("note"),
           "width": src.get("width"), "height": src.get("height"), "destination": src.get("destination"),
           "alt": {M.LOCALES.get(k, k): v for k, v in alt.items()}, "listing": src.get("kind") in LISTING,
           "generated": src.get("kind") == "generated_illustration"}
    if derived:
        out |= {"derived_from": derived["from"], "derivation": derived["reason"]}
        cw, ch = derived["crop"][2] - derived["crop"][0], derived["crop"][3] - derived["crop"][1]
        out |= {"width": cw, "height": ch}
    if _file(m, small).exists():
        out["srcset"] = f"{base}{small} 720w, {base}{rel} {out['width']}w"
    return out


def resolve(m):
    """{stays: {S..: {hero, gallery[], concept}}, hotels: {H_..: image}, missing[], privacy}."""
    reg = _registry(m)
    by_rel = {_rel(x["path"]): x for x in reg.get("assets", [])}
    ov = m.get("assets") or {}
    stays = {}
    for s in M.stays(m):
        mine = [r for r, x in by_rel.items() if x.get("destination") == s["destination"] and not M.is_excluded(m, x.get("destination"))]
        hero = next((r for r in mine if by_rel[r].get("role") == "hero"), None)
        concept = next((r for r in mine if by_rel[r].get("role") == "concept_only"), None)
        gallery = [r for r in mine if by_rel[r].get("role") == "secondary"]
        o = (ov.get("stay_overrides") or {}).get(s["id"])
        if o:
            hero = o["hero"]
        stays[s["id"]] = {"hero": _image(m, reg, hero, by_rel) if hero else None,
                          "gallery": [_image(m, reg, r, by_rel) for r in gallery if r != (ov.get("hotels") or {}).get("H_MOSCOW_NATIONAL")],
                          "concept": _image(m, reg, concept, by_rel) if concept else None,
                          "hero_override_reason": o.get("reason") if o else None}
    hotels = {hid: _image(m, reg, rel, by_rel) for hid, rel in (ov.get("hotels") or {}).items()}
    return {"stays": stays, "hotels": hotels, "missing": reg.get("missing", []), "privacy": reg.get("privacy"),
            "registry_trip": reg.get("trip_id")}


def check(m):
    """Problems with the registry/mapping: missing files, unknown destinations or hotel ids, excluded destinations, missing alt."""
    reg = _registry(m)
    ov = m.get("assets") or {}
    out = []
    dests = {s["destination"] for s in M.stays(m)}
    hotel_ids = {h["id"] for h in M.hotels(m)}
    if reg.get("trip_id") != m["trip_id"]:
        out.append(f"registry trip_id {reg.get('trip_id')!r} != manifest {m['trip_id']!r}")
    rels = [_rel(x["path"]) for x in reg.get("assets", [])] + [x["path"] for x in ov.get("derived", [])]
    for x in reg.get("assets", []):
        if x.get("destination") not in dests:
            out.append(f"{x['path']}: destination {x.get('destination')!r} is not a stay")
        if M.is_excluded(m, x.get("destination")):
            out.append(f"{x['path']}: excluded destination")
        if x.get("kind") not in ("generated_illustration",) + LISTING:
            out.append(f"{x['path']}: unknown kind {x.get('kind')!r}")
    for rel in rels:
        if not _file(m, rel).exists():
            out.append(f"missing file images/orbix/{rel}")
        if rel not in (ov.get("alt") or {}) and rel not in {"hotels/elaine-savile.webp", "hotels/xipa.webp"}:
            out.append(f"{rel}: no localized alt text")
        for loc in ("pt-BR", "ru-RU", "en"):
            if rel in (ov.get("alt") or {}) and not ov["alt"][rel].get(loc):
                out.append(f"{rel}: alt missing {loc}")
    for hid, rel in (ov.get("hotels") or {}).items():
        if hid not in hotel_ids:
            out.append(f"hotel mapping {hid} is not a hotel id")
        if rel not in rels:
            out.append(f"hotel {hid} -> {rel} not in registry")
    for sid, o in (ov.get("stay_overrides") or {}).items():
        if o["hero"] not in rels:
            out.append(f"stay override {sid} -> {o['hero']} not in registry")
    return out
