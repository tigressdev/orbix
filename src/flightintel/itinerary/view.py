"""One read-only payload for the Itinerary screen (/api/intel/itinerary) and the CLI summary."""
from datetime import datetime, timezone

from ..core import load_config
from . import acquisitions, assets, compare, costs, ledger, manifest as M, rail, tracking, validate
from .pricing import hotel_price_records, load_rates, normalize

LABELS = {
    "purchased": {"en": "Purchased", "pt": "Comprado", "ru": "Куплено"},
    "confirmed": {"en": "Confirmed", "pt": "Confirmado", "ru": "Подтверждено"},
    "pending": {"en": "Pending", "pt": "Pendente", "ru": "В ожидании"},
    "shortlisted": {"en": "Shortlisted", "pt": "Pré-selecionado", "ru": "В шорт-листе"},
    "planned": {"en": "Planned", "pt": "Planejado", "ru": "Запланировано"},
    "open": {"en": "Open", "pt": "Em aberto", "ru": "Открыто"},
    "not_yet_on_sale": {"en": "Not on sale yet", "pt": "Ainda não à venda", "ru": "Продажа ещё не открыта"},
    "on_sale": {"en": "On sale", "pt": "À venda", "ru": "В продаже"},
    "limited": {"en": "Few seats", "pt": "Poucos lugares", "ru": "Мало мест"},
    "sold_out": {"en": "Sold out", "pt": "Esgotado", "ru": "Распродано"},
    "observed": {"en": "Observed", "pt": "Observado", "ru": "Наблюдаемая цена"},
    "historical_reference": {"en": "Historical reference", "pt": "Referência histórica", "ru": "Историческая цена"},
    "estimated": {"en": "Estimate", "pt": "Estimativa", "ru": "Оценка"},
    "target": {"en": "Target", "pt": "Alvo", "ru": "Целевая цена"},
    "confirmed_booking": {"en": "Booked", "pt": "Reservado", "ru": "Забронировано"},
    "actual_payment": {"en": "Paid", "pt": "Pago", "ru": "Оплачено"},
    "undecided": {"en": "Not chosen", "pt": "A escolher", "ru": "Не выбрано"},
    "wishlist": {"en": "Wishlist", "pt": "Desejo", "ru": "Мечта"},
    "unbooked": {"en": "Not booked", "pt": "Não reservado", "ru": "Не забронировано"},
    "probable_unbooked": {"en": "Probable, not booked", "pt": "Provável, não reservado", "ru": "Вероятно, не забронировано"},
    "reported_booked": {"en": "Booked (reported)", "pt": "Reservado (informado)", "ru": "Забронировано (со слов)"},
    "probable_return": {"en": "Probable return", "pt": "Retorno provável", "ru": "Вероятное возвращение"},
    "pending_confirmation": {"en": "Awaiting confirmation", "pt": "Aguardando confirmação", "ru": "Ожидает подтверждения"},
    "payment_approved_ticketing_pending": {"en": "Paid · ticket pending", "pt": "Pago · bilhete pendente", "ru": "Оплачено · билет не выписан"},
    "ticketed": {"en": "Ticketed", "pt": "Emitido", "ru": "Билет выписан"},
    "reservation_confirmed_payment_scheduled": {"en": "Confirmed · payment scheduled", "pt": "Confirmada · pagamento agendado", "ru": "Подтверждено · оплата запланирована"},
    "reservation_confirmed": {"en": "Reservation confirmed", "pt": "Reserva confirmada", "ru": "Бронь подтверждена"},
    "unbooked_purchasable": {"en": "Not booked · can buy now", "pt": "Não reservado · dá para comprar", "ru": "Не куплено · можно купить"},
    "waiting_for_sales_window": {"en": "Waiting for sales window", "pt": "Aguardando abrir a venda", "ru": "Ждём открытия продаж"},
    "availability_unknown": {"en": "Availability unknown", "pt": "Disponibilidade desconhecida", "ru": "Наличие неизвестно"},
    "requires_user_decision": {"en": "Needs a decision", "pt": "Requer decisão", "ru": "Нужно решение"},
    "historical_superseded": {"en": "Superseded · history", "pt": "Substituído · histórico", "ru": "Заменено · история"},
    "scheduled": {"en": "Payment scheduled", "pt": "Pagamento agendado", "ru": "Оплата запланирована"},
    "unknown": {"en": "Unknown", "pt": "Desconhecido", "ru": "Неизвестно"},
    "recommended": {"en": "Recommended", "pt": "Recomendado", "ru": "Рекомендуется"},
    "recommended_conditional": {"en": "Conditional", "pt": "Condicional", "ru": "Под условием"},
    "paid": {"en": "Paid", "pt": "Pago", "ru": "Оплачено"},
    "unknown_until_verified": {"en": "Window open, not verified", "pt": "Janela aberta, sem verificação", "ru": "Окно открыто, не проверено"},
    "reference_only": {"en": "Reference only", "pt": "Só referência", "ru": "Только ориентир"},
    "availability_tracking": {"en": "Tracking availability", "pt": "Acompanhando disponibilidade", "ru": "Отслеживание мест"},
}


def _today(today):
    return today or datetime.now(timezone.utc).date()


def _flight_price(m, f, hist, rates, today):
    """Latest reading per tracked flight (normalized), its target, and a manifest reference figure if any. Never 'available'."""
    out = {}
    pax = len(M.leg_travelers(m, f)) or m["travelers"]
    pts = (hist.get(f["id"]) or {}).get("points") or []
    pref = f.get("preferred_flight")
    main = [p for p in pts if p["product"].startswith(f"{pref} ") and f["date"] in p["product"]] if pref else pts
    if main or pts:
        last = (main or pts)[-1]
        out["latest"] = normalize({"kind": "observed", "amount": last["price"], "currency": last["currency"], "observed_at": last["observed_at"],
                                   "provider": last["provider"], "item_kind": "flight", "pax_basis": "per_person"}, rates, pax,
                                  today=today) | {"product": last["product"]}
    if f.get("target_price") is not None:
        out["target"] = normalize({"kind": "target", "amount": f["target_price"], "currency": f["currency"], "item_kind": "flight",
                                   "pax_basis": "per_person", "includes_taxes": True, "baggage_kg": f.get("checked_baggage_preference_kg", 20)},
                                  rates, pax, today=today)
    if f.get("observed_price") is not None:
        out["reference"] = normalize({"kind": "observed", "amount": f["observed_price"], "currency": f["observed_currency"],
                                      "observed_at": f.get("observed_at"), "item_kind": "flight", "pax_basis": "per_person"},
                                     rates, pax, today=today) | {"times": f.get("reference_times")}
    return out


def decisions(m, val, led, cmp, rails, cont, acq=None):
    """Decision list for the CLI summary and the screens. Acquisition priorities come from ONE engine (acquisitions.build);
    only non-acquisition notes (contingencies, shortlist conditions, train numbers) are added here. No leg is hardcoded."""
    out = []
    add = lambda pri, ids, text: out.append({"priority": pri, "ids": ids, "text": text})  # noqa: E731
    for it in (acq or {}).get("items", []):
        if it["priority"] in ("P0", "P1", "P2") and it["next_action"]["code"] != "none":
            add(it["priority"], [it["id"]], f"{it['id']}: {it['next_action']['text']['en']}")
    for c in cont:
        if c["id"] == "C03" and c["state"] == "open":
            add("P1", ["S02"], "C03: Dmitriy's inbound flight and the meeting date in Beijing are not in the manifest.")
        if c["id"] == "C04":
            add("P1", ["F07", "S12"], "C04: choose Moscow->Madrid date (20-24 Mar); Moscow and Madrid nights follow from it; verify CA897 ticket routing.")
    for i in val["issues"]:
        if i["code"] in ("GUESTS_MISMATCH", "NIGHTS_WITHOUT_HOTEL"):
            add("P2", i["ids"], i["message"])
    for h in M.hotels(m):
        if h.get("booking_status") == "shortlisted" and (h.get("prepayment_required") or h.get("smoking_permitted")):
            extra = []
            if h.get("prepayment_required"):
                extra.append("prepayment required")
            if h.get("cancellation_window_minutes") is not None:
                extra.append(f"cancellation window only {h['cancellation_window_minutes']} min")
            if h.get("smoking_permitted"):
                extra.append("smoking permitted in the property")
            add("P2", [h["id"]], f"{h['name']}: {', '.join(extra)}.")
    for c in cmp:
        add("P2", [o["id"] for o in c["options"]], f"{c['group']}: flight vs train; missing {', '.join(c['missing']) or 'nothing'}.")
    for t in m.get("rail_tracking", []):
        if t.get("preferred_train") and not t.get("preferred_train_verified"):
            add("P2", [t["id"]], f"{t['id']}: confirm train {t['preferred_train']} runs {t['date']} (reference, unverified).")
    order = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
    seen, uniq = set(), []
    for x in sorted(out, key=lambda d: order[d["priority"]]):
        if x["text"] not in seen:
            seen.add(x["text"])
            uniq.append(x)
    return uniq


SHARE_STAY = ("id", "destination", "names", "country", "arrival", "departure", "nights", "lat", "lon", "travelers", "status", "hotels")
SHARE_LEG = ("id", "kind", "connects", "origin", "destination", "date", "alternative_dates", "date_range", "travelers", "booking_status",
             "preferred_flight", "preferred_train", "comparison_only", "flight", "mode", "via")
# The share view never reveals payment or ticketing progress: an order whose ticket is not issued is simply "pending".
SHARE_HIDDEN_LABELS = {"actual_payment", "confirmed_booking", "observed", "historical_reference", "estimated", "target", "paid", "scheduled",
                       "payment_approved_ticketing_pending", "reservation_confirmed_payment_scheduled", "unbooked_purchasable", "historical_superseded"}
SHARE_STATUS = {"payment_approved_ticketing_pending": "pending", "paid": "confirmed", "scheduled": "confirmed"}
SHARE_HOTEL = ("id", "name", "city", "stay", "checkin", "checkout", "nights", "guests", "booking_status", "room", "river_view", "window",
               "private_balcony", "private_bathroom", "area", "nearby", "shared_cost", "image", "possible_gift_from", "gift_recipient", "gift_optional",
               "accommodation_type")
SHARE_FORBIDDEN = ("payer", "payment_status", "payment_date", "price", "amount", "currency", "prices", "evidence", "price_evidence",
                   "cancellation_fee", "free_cancellation_local", "cancellation_evidence", "previous_quote", "old_reference", "rating")


def share(v):
    """Presentation view Helen can send to Dmitriy: allow-listed fields only. No payer, prices, payments or ledger, booking
    references, contact details, validation internals, price history or tracking details. The National gift stays as a story."""
    return {"share": True, "trip_id": v["trip_id"], "version": v["version"],
            "editorial": {k: v["editorial"].get(k) for k in ("title", "chapters", "national_note") if v["editorial"].get(k) is not None}, "map": v["map"],
            "traveler_names": v["traveler_names"], "travel_period": v["travel_period"], "events": v["experiences"],
            "stays": [{k: s.get(k) for k in SHARE_STAY} for s in v["stays"]],
            "legs": [{k: lg.get(k) for k in SHARE_LEG} | {"booking_status": SHARE_STATUS.get(lg.get("booking_status"), lg.get("booking_status"))} for lg in v["legs"]],
            "hotels": [{k: h.get(k) for k in SHARE_HOTEL} | {"booking_status": SHARE_STATUS.get(h.get("booking_status"), h.get("booking_status"))} for h in v["hotels"]],
            "assets": {k: v["assets"][k] for k in ("stays", "hotels", "missing")}, "waypoints": v["waypoints"],
            "labels": {k: x for k, x in v["labels"].items() if k not in SHARE_HIDDEN_LABELS},
            "journey": v["journey"],
            "rail": [{k: r.get(k) for k in ("id", "date", "origin", "destination", "state", "mode", "opens_on", "comparison_only")} for r in v["rail"]]}


def build(today=None, m=None, obs_path=None, share_view=False):
    today = _today(today)
    m = m or M.load()
    cfg = load_config()
    rates = load_rates()
    hist = tracking.history(m, obs_path, rates)
    led = ledger.balance(m, rates)
    journey = M.load_journey(m)
    val = validate.validate(m, led)
    cont = validate.contingencies(m)
    rails = rail.schedule(m, today)
    rail_by = {r["id"]: r for r in rails}
    img = assets.resolve(m)
    acq = acquisitions.build(m, today, rails, hist)
    cmp = [compare.compare_group(m, g) for g in (m.get("mode_profiles") or {}) if not g.startswith("_")]
    legs = []
    for lg in M.legs(m):
        item = {k: lg.get(k) for k in ("id", "kind", "connects", "origin", "destination", "date", "date_range", "alternative_dates",
                                       "preferred_flight", "preferred_train", "preferred_train_verified", "priority", "payer", "flight",
                                       "depart_local", "arrive_local", "alternative_group", "mode", "estimated_minutes", "travelers",
                                       "comparison_only", "target_price", "currency", "verify_full_ticket_routing", "reference",
                                       "latest_evidence", "expected_sale_date", "carrier", "carrier_code", "provider", "segments", "connection",
                                       "elapsed_minutes", "baggage", "ticketing", "payment", "via", "supersedes")}
        item["travelers"] = M.leg_travelers(m, lg)
        item["booking_status"] = lg.get("booking_status") or "open"
        item["tracked"] = not lg.get("anchor") and lg["kind"] != "transfer"
        if lg["kind"] == "flight" and not lg.get("anchor"):
            item["prices"] = _flight_price(m, lg, hist, rates, today)
        if lg["kind"] == "rail":
            item["booking_window"] = rail_by.get(lg["id"])
        item["history_count"] = (hist.get(lg["id"]) or {}).get("count", 0)
        legs.append(item)
    hotels = []
    for h in M.hotels(m):
        hotels.append({k: v for k, v in h.items() if not k.startswith("_")} |
                      {"prices": [normalize(r, rates, h.get("guests") or m["travelers"], today=today) for r in hotel_price_records(h)],
                       "image": img["hotels"].get(h["id"])})
    stays = [s | {"hotels": [h["id"] for h in hotels if h.get("stay") == s["id"]]} for s in M.stays(m)]
    v = {"trip_id": m["trip_id"], "version": m["version"], "schema_version": m.get("schema_version"), "revision": m.get("manifest_revision"),
         "mode": m.get("mode"), "itinerary_locked": m.get("itinerary_locked"), "policy": m.get("policy"),
         "travelers": m["travelers"], "traveler_names": m.get("traveler_names"), "base_currency": m["base_currency"],
         "travel_period": m["travel_period"], "today": today.isoformat(), "excluded_destinations": m["excluded_destinations"],
         "anchors": [{k: a.get(k) for k in ("id", "flight", "origin", "destination", "date", "depart_local", "arrive_local", "booking_status",
                                            "travelers", "verify_full_ticket_routing")} for a in m.get("anchors", [])],
         "stays": stays, "legs": legs, "hotels": hotels, "experiences": m.get("fixed_experiences", []), "journey": journey,
         "accommodation_ledger": costs.accommodation_ledger(m, rates),
         "validation": val, "beijing_scenarios": validate.beijing_scenarios(m), "contingencies": cont, "ledger": led, "rail": rails,
         "rail_policy": m.get("rail_policy"), "comparisons": cmp, "history": hist, "decisions": decisions(m, val, led, cmp, rails, cont, acq), "acquisitions": acq,
         "superseded": [{k: s.get(k) for k in ("id", "product", "origin", "destination", "preferred_date", "superseded_on", "superseded_by", "status", "latest_evidence")}
                        for s in m.get("superseded_acquisitions", [])], "manifest_revision": m.get("revision"),
         "labels": LABELS, "editorial": m.get("editorial") or {}, "map": m.get("map") or {}, "waypoints": m.get("waypoints") or {},
         "assets": img, "tracking": {"source": cfg.get("tracking_source"), "active_jobs": len(tracking.active_flight_jobs(m, cfg["airports"]))},
         "note": "Observed prices are not live availability. Historical references are older than "
                 f"{(m.get('monitoring') or {}).get('observation_fresh_days', 7)} days or undated."}
    return share(v) if share_view else v
