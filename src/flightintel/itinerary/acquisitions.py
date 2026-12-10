"""Acquisition Intelligence: ONE deterministic priority engine for every obligation of the locked itinerary.

Home, /itinerary and /acquisitions read the same list (view.build -> "acquisitions"); no screen sorts by date alone or hardcodes a
leg. Every obligation (flight, rail, accommodation, local transfer, experience) gets:

  state     payment_approved_ticketing_pending | ticketed | reservation_confirmed_payment_scheduled | reservation_confirmed
            | unbooked_purchasable | shortlisted | waiting_for_sales_window | availability_unknown | requires_user_decision
            | historical_superseded
  priority  P0..P3 (None for history) from explicit rules, plus a 0-100 score used only to order items inside one priority:

  P0  a hard deadline within 7 days (Turkish ticket issuance), or a GAP IN A CONFIRMED CHAIN that can be bought now and whose
      availability risk is high: the item sits between two committed obligations (confirmed reservation, ticketed or
      payment-approved transport) and falls in a peak-demand period or has limited supply.
      -> F03 ticket issuance, NKG-DYG 22 Feb (Bolanting checkout -> Shile check-in, Chunyun), Beijing 15-16 Feb (TK196 -> Anjia).
  P1  required and purchasable now (lodging or transport the trip cannot do without), or a confirmed-chain gap with normal risk,
      or a rail window that opens within `rail_alert_days_before_opening` days, or a decision that still ends in a purchase.
  P2  verifications and decisions that do not block a purchase yet (payment status unknown, scheduled payment, ticket routing,
      flight-vs-train alternative waiting for its rail window, private hosting), and rail windows opening within 21 days.
  P3  nothing to do now: windows far away, transfers arranged locally, optional experiences, settled items.

Rules that never bend: a confirmed reservation is never repriced or turned into an acquisition; a payment authorization is never
ticket issuance; a reference rail sample never represents target-date availability; unknown values stay None; a superseded
product (CA720) never re-enters the active collection queue."""
from datetime import date as Date, timedelta

from . import manifest as M
from .pricing import classify

STATES = ("payment_approved_ticketing_pending", "ticketed", "reservation_confirmed_payment_scheduled", "reservation_confirmed",
          "unbooked_purchasable", "shortlisted", "waiting_for_sales_window", "availability_unknown", "requires_user_decision",
          "historical_superseded")
COMMITTED = {"payment_approved_ticketing_pending", "ticketed", "reservation_confirmed_payment_scheduled", "reservation_confirmed"}
IMPACT_W = {"critical": 1.0, "high": 0.7, "medium": 0.4, "low": 0.1}
ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3, None: 9}

ACTIONS = {
    "verify_ticket_issuance": {"en": "Verify that Trip.com issued the ticket (number in the order) before {deadline}; if not, contact Trip.com",
                               "pt": "Confirmar que a Trip.com emitiu o bilhete (número no pedido) antes de {deadline}; se não, acionar a Trip.com",
                               "ru": "Проверить, что Trip.com выписал билет (номер в заказе) до {deadline}; если нет — связаться с Trip.com"},
    "book_flight": {"en": "Book {route} on {date}", "pt": "Comprar {route} em {date}", "ru": "Купить {route} на {date}"},
    "choose_date_and_book": {"en": "Choose the date ({dates}) and book {route}", "pt": "Escolher a data ({dates}) e comprar {route}",
                             "ru": "Выбрать дату ({dates}) и купить {route}"},
    "book_lodging": {"en": "Book lodging in {city} for {checkin}–{checkout}", "pt": "Reservar hospedagem em {city} para {checkin}–{checkout}",
                     "ru": "Забронировать жильё в {city} на {checkin}–{checkout}"},
    "requote_and_book": {"en": "Re-quote {name} for {checkin}–{checkout}, then book", "pt": "Recotar {name} para {checkin}–{checkout} e reservar",
                         "ru": "Заново проверить цену {name} на {checkin}–{checkout} и забронировать"},
    "confirm_with_owner": {"en": "{owner} books {name} ({checkin}–{checkout}); confirm it is done", "pt": "{owner} reserva {name} ({checkin}–{checkout}); confirmar que foi feito",
                           "ru": "{owner} бронирует {name} ({checkin}–{checkout}); убедиться, что готово"},
    "agree_owner": {"en": "Agree who books {city} ({checkin}–{checkout})", "pt": "Combinar quem reserva {city} ({checkin}–{checkout})",
                    "ru": "Договориться, кто бронирует {city} ({checkin}–{checkout})"},
    "ensure_payment": {"en": "Payment of {name} scheduled for {date}: keep funds available", "pt": "Pagamento de {name} agendado para {date}: manter saldo",
                       "ru": "Оплата {name} запланирована на {date}: обеспечить средства"},
    "verify_payment": {"en": "Check the voucher of {name}: payment status unknown", "pt": "Conferir o voucher de {name}: status do pagamento desconhecido",
                       "ru": "Проверить ваучер {name}: статус оплаты неизвестен"},
    "verify_routing": {"en": "Verify the full ticket routing of {flight}", "pt": "Verificar o roteiro completo do bilhete {flight}", "ru": "Проверить полный маршрут билета {flight}"},
    "wait_rail_window": {"en": "Sales open {opens} (T−14, Asia/Shanghai; station time to verify) — until then reference samples only",
                         "pt": "Venda abre {opens} (T−14, horário de Pequim; hora da estação a verificar) — até lá só amostras de referência",
                         "ru": "Продажи с {opens} (T−14, пекинское время; час станции уточнить) — до этого только справочные выборки"},
    "book_rail": {"en": "Book train {route} on {date} (window open)", "pt": "Comprar o trem {route} em {date} (janela aberta)", "ru": "Купить поезд {route} на {date} (окно открыто)"},
    "decide_alternative": {"en": "Decide {options} once the rail window opens ({opens})", "pt": "Decidir {options} quando a janela do trem abrir ({opens})",
                           "ru": "Выбрать {options}, когда откроется окно продаж поезда ({opens})"},
    "decide_hosting": {"en": "Decide whether Moscow {checkin}–{checkout} is private hosting or a booking", "pt": "Decidir se Moscou {checkin}–{checkout} é hospedagem privada ou reserva",
                       "ru": "Решить: Москва {checkin}–{checkout} — у знакомых или бронь"},
    "arrange_locally": {"en": "Arrange on the day (taxi / ride-hailing); verify duration", "pt": "Resolver no dia (táxi / app); verificar o tempo",
                        "ru": "Организовать в день поездки (такси / приложение); проверить время"},
    "verify_program": {"en": "Verify the programme, dates and admission before presenting it as confirmed", "pt": "Verificar programa, datas e regras de entrada antes de tratar como confirmado",
                       "ru": "Проверить программу, даты и правила входа, прежде чем считать подтверждённым"},
    "optional": {"en": "Optional — decide later", "pt": "Opcional — decidir depois", "ru": "По желанию — решить позже"},
    "none": {"en": "Nothing to do", "pt": "Nada a fazer", "ru": "Ничего делать не нужно"},
    "history_only": {"en": "History only — superseded, never collected or alerted", "pt": "Só histórico — substituído, nunca coletado nem alertado",
                     "ru": "Только история — заменено, не собирается и не оповещает"},
}


def _d(x):
    return Date.fromisoformat(str(x)[:10]) if x else None


def _in_peak(m, day, country="CN"):
    day = str(day or "")[:10]
    for p in (m.get("acquisition_policy") or {}).get("demand_calendar") or []:
        if (p.get("country") in (None, country)) and p["start"] <= day <= p["end"]:
            return p
    return None


LANGS = ("en", "pt", "ru")


def _route(m, lg, lang="en"):
    by = {s["id"]: s for s in M.stays(m)}
    c = list(lg.get("connects") or [None, None])
    name = lambda sid, fb: M.name(by[sid], lang) if sid in by else (fb if isinstance(fb, str) else "/".join(fb or []))  # noqa: E731
    return f"{name(c[0] if c else None, lg.get('origin'))} → {name(c[1] if len(c) > 1 else None, lg.get('destination'))}"


def _routes(m, lg):
    return {lang: _route(m, lg, lang) for lang in LANGS}


def _city(m, h):
    s = next((x for x in M.stays(m) if x["id"] == h.get("stay")), None)
    return {lang: (M.name(s, lang) if s else h["city"]) for lang in LANGS}


def _hotel_state(h):
    bs, ps = h.get("booking_status"), h.get("payment_status")
    if bs in ("confirmed", "paid"):
        return "reservation_confirmed_payment_scheduled" if ps == "scheduled" else "reservation_confirmed"
    if bs == "shortlisted":
        return "shortlisted"
    if bs == "wishlist" or h.get("accommodation_type") == "private_hosting_possible":
        return "requires_user_decision"
    return "unbooked_purchasable"


def _leg_state(lg, rail=None):
    bs = lg.get("booking_status") or ""
    if bs == "payment_approved_ticketing_pending":
        return "payment_approved_ticketing_pending"
    if lg.get("anchor") and (bs in ("confirmed", "ticketed", "purchased") or bs.startswith("reported")):
        return "ticketed"
    if lg["kind"] == "transfer":
        return "availability_unknown"
    if lg["kind"] == "rail":
        if rail and rail.get("state") == "not_yet_on_sale":
            return "waiting_for_sales_window"
        if rail and rail.get("state") in ("on_sale", "limited"):
            return "unbooked_purchasable"
        return "availability_unknown"
    if len(M.leg_dates(lg)) > 1:
        return "requires_user_decision"
    return "unbooked_purchasable"


def _timeline(m):
    """Committed obligations as (start, end, id) intervals; the chain test asks whether an item sits between two of them."""
    out = []
    for h in M.hotels(m):
        if _hotel_state(h) in COMMITTED:
            out.append((h["checkin"], h["checkout"], h["id"], "hotel"))
    for a in m.get("anchors", []):
        if _leg_state(a) in COMMITTED:
            out.append((str(a.get("depart_local") or a["date"])[:10], str(a.get("arrive_local") or a["date"])[:10], a["id"], "flight"))
    return out


def _chain(m, start, end, tl):
    """(before_id, after_id) when a committed obligation ends on `start` and another starts on `end` (same day for a leg)."""
    before = next((x[2] for x in tl if x[1] == start), None)
    after = next((x[2] for x in tl if x[0] == end), None)
    return (before, after) if before and after else None


def _fresh(m, rec_kind, observed_at, today):
    if observed_at is None:
        return {"observed_at": None, "age_days": None, "fresh": False if rec_kind else None}
    k = classify({"kind": "observed", "observed_at": observed_at}, today=today, fresh_days=(m.get("acquisition_policy") or {}).get("fresh_days", 7))
    return {"observed_at": observed_at, "age_days": (today - _d(observed_at)).days, "fresh": k == "observed"}


def _score(impact, days_to_act, availability, dependents, stale):
    urg = 1.0 if days_to_act is not None and days_to_act <= 2 else (0.0 if days_to_act is None else max(0.0, 1 - days_to_act / 120))
    av = {"high": 1.0, "unknown": 0.6, "normal": 0.4}.get(availability, 0.4)
    return round(40 * IMPACT_W.get(impact, 0.1) + 25 * urg + 15 * av + 10 * min(len(dependents), 3) / 3 + 10 * (1 if stale else 0), 1)


def _text(code, **kw):
    """Localized next action; a keyword value may itself be {lang: text} (city and route names)."""
    pick = lambda v, lang: "—" if v is None else (v.get(lang) or v.get("en")) if isinstance(v, dict) else v  # noqa: E731
    return {lang: t.format(**{k: pick(v, lang) for k, v in kw.items()}) for lang, t in ACTIONS[code].items()}


def _dependents(m, i):
    out = []
    for lg in M.legs(m):
        if i in (lg.get("depends_on"), lg.get("required_by")):
            out.append(lg["id"])
        if lg.get("onward_transfer") and lg["id"] == i:
            out.append(lg["onward_transfer"])
    for h in M.hotels(m):
        if h.get("created_by") == i:
            out.append(h["id"])
    return sorted(set(out))


def build(m, today, rails=None, history=None):
    """-> {items, queue, rail_calendar, counts, policy}. `rails` = rail.schedule(m, today) (computed here when omitted)."""
    from . import rail as R
    rails = rails if rails is not None else R.schedule(m, today)
    rail_by = {r["id"]: r for r in rails}
    pol = m.get("acquisition_policy") or {}
    tl = _timeline(m)
    limited = pol.get("limited_supply") or {}
    items = []

    def add(**it):
        it.setdefault("dependents", _dependents(m, it["id"]))
        days = (_d(it.get("act_by")) - today).days if it.get("act_by") else None
        it["days_to_act"] = days
        it["score"] = None if it["priority"] is None else _score(it["impact"], days, it["availability"], it["dependents"], (it.get("evidence") or {}).get("fresh") is False)
        items.append(it)

    # ---------------------------------------------------------------------------------------------------- flights (booked + open)
    for lg in M.legs(m):
        if lg["kind"] != "flight":
            continue
        st = _leg_state(lg)
        date = lg.get("date")
        base = {"id": lg["id"], "kind": "flight", "title": _route(m, lg), "date": date, "travelers": M.leg_travelers(m, lg),
                "owner": lg.get("payer") or ("Helen" if M.leg_travelers(m, lg) == ["Helen"] else None), "active_collection": bool(lg.get("track")) and st not in COMMITTED,
                "flight": lg.get("flight"), "via": lg.get("via")}
        if st == "payment_approved_ticketing_pending":
            tk = lg.get("ticketing") or {}
            dl = tk.get("issue_deadline")
            soon = dl and (_d(dl) - today).days <= 7
            add(**base, state=st, priority="P0" if soon else "P1", impact="critical", availability="normal", act_by=dl, deadline=dl,
                reasons=["ticket_issuance_deadline", "authorization_is_not_ticket"], next_action={"code": "verify_ticket_issuance", "text": _text("verify_ticket_issuance", deadline=dl)},
                evidence={"payment_status": (lg.get("payment") or {}).get("status"), "ticketing_status": tk.get("status")})
            continue
        if st == "ticketed":
            code = "verify_routing" if lg.get("verify_full_ticket_routing") else "none"
            add(**base, state=st, priority="P2" if code != "none" else "P3", impact="low", availability="normal", act_by=None, deadline=None,
                reasons=["routing_unverified"] if code != "none" else ["settled"], next_action={"code": code, "text": _text(code, flight=lg.get("flight") or lg["id"])}, evidence={})
            continue
        dates = M.leg_dates(lg)
        peak = _in_peak(m, date)
        risk = "high" if (peak and lg["id"] in limited) else "normal"
        chain = _chain(m, date, date, tl)
        grp = lg.get("alternative_group")
        reasons = []
        if chain:
            reasons.append("confirmed_chain_gap")
        if peak:
            reasons.append("peak_demand_period")
        if lg["id"] in limited:
            reasons.append("limited_supply")
        act_by = (_d(date) - timedelta(days=pol.get("flight_act_by_days_before_departure", 60))).isoformat() if date else None
        if grp:
            mates = [x for x in M.legs(m) if x.get("alternative_group") == grp and x["id"] != lg["id"]]
            opens = next((rail_by[x["id"]]["opens_on"] for x in mates if x["id"] in rail_by), None)
            add(**base, state="requires_user_decision", priority="P2", impact="medium", availability=risk, act_by=opens, deadline=None,
                reasons=reasons + ["alternative_waits_for_rail_window"], alternative_group=grp,
                next_action={"code": "decide_alternative", "text": _text("decide_alternative", options=" / ".join([lg["id"]] + [x["id"] for x in mates]), opens=opens)}, evidence={})
            continue
        if st == "requires_user_decision":
            must = lg["id"] in (pol.get("must_buy_despite_decision") or [])
            add(**base, state=st, priority="P1" if must else "P2", impact="high", availability=risk, act_by=(_d(dates[0]) - timedelta(days=pol.get("flight_act_by_days_before_departure", 60))).isoformat(),
                deadline=None, reasons=reasons + ["date_choice_open"], candidate_dates=dates,
                next_action={"code": "choose_date_and_book", "text": _text("choose_date_and_book", dates=", ".join(d[5:] for d in dates), route=_routes(m, lg))}, evidence={})
            continue
        pri = "P0" if chain and risk == "high" else "P1"
        add(**base, state=st, priority=pri, impact="critical" if chain else "high", availability=risk, act_by=act_by, deadline=None, reasons=reasons or ["required_transport"],
            chain=list(chain) if chain else None, demand_period=peak["name"] if peak else None,
            next_action={"code": "book_flight", "text": _text("book_flight", route=_routes(m, lg), date=date)}, evidence={})

    # ---------------------------------------------------------------------------------------------------- rail
    alert = pol.get("rail_alert_days_before_opening", 7)
    for t in m.get("rail_tracking", []):
        r = rail_by.get(t["id"]) or {}
        st = _leg_state(dict(t, kind="rail"), r)
        if t.get("comparison_only"):
            continue                                                   # decided through its alternative group (F05 vs T07)
        peak = _in_peak(m, t["date"])
        chain = _chain(m, t["date"], t["date"], tl)
        risk = "high" if peak or t["id"] in limited else "normal"
        opens = r.get("opens_on")
        dto = (_d(opens) - today).days if opens else None
        reasons = (["confirmed_chain_gap"] if chain else []) + (["peak_demand_period"] if peak else []) + (["limited_supply"] if t["id"] in limited else [])
        if st == "waiting_for_sales_window":
            pri = "P1" if dto is not None and dto <= alert else "P2" if dto is not None and dto <= 21 else "P3"
            code, txt = "wait_rail_window", _text("wait_rail_window", opens=opens)
        else:
            pri = "P0" if chain and risk == "high" else "P1"
            code, txt = "book_rail", _text("book_rail", route=_routes(m, dict(t, kind="rail")), date=t["date"])
        add(id=t["id"], kind="rail", title=_route(m, dict(t, kind="rail")), date=t["date"], travelers=M.leg_travelers(m, t), owner=None,
            active_collection=False, state=st, priority=pri, impact="critical" if chain else "high", availability=risk, act_by=opens, deadline=None,
            reasons=reasons + ["sales_window"], chain=list(chain) if chain else None, opens_on=opens, demand_period=peak["name"] if peak else None,
            next_action={"code": code, "text": txt}, evidence={"window_state": r.get("state"), "samples_represent_target_date": False})

    # ---------------------------------------------------------------------------------------------------- accommodation
    for h in M.hotels(m):
        st = _hotel_state(h)
        name = h.get("name") or h["city"]
        common = {"id": h["id"], "kind": "accommodation", "title": f"{h['city']} · {name}", "date": h["checkin"], "date_to": h["checkout"],
                  "travelers": None, "owner": h.get("payer") or h.get("possible_gift_from"), "active_collection": False, "stay": h.get("stay"),
                  "guests": h.get("guests")}
        if st in ("reservation_confirmed", "reservation_confirmed_payment_scheduled"):
            # never repriced as a purchase candidate (monitoring.confirmed_hotels)
            ps = h.get("payment_status")
            if st == "reservation_confirmed_payment_scheduled":
                dto = (_d(h.get("payment_date")) - today).days if h.get("payment_date") else None
                add(**common, state=st, priority="P2" if dto is not None and dto <= 14 else "P3", impact="medium", availability="normal",
                    act_by=h.get("payment_date"), deadline=h.get("payment_date"), reasons=["payment_scheduled"],
                    next_action={"code": "ensure_payment", "text": _text("ensure_payment", name=name, date=h.get("payment_date"))}, evidence={"repriced": False})
            elif ps in (None, "unknown"):
                add(**common, state=st, priority="P2", impact="medium", availability="normal", act_by=None, deadline=None, reasons=["payment_status_unknown"],
                    next_action={"code": "verify_payment", "text": _text("verify_payment", name=name)}, evidence={"repriced": False})
            else:
                add(**common, state=st, priority="P3", impact="low", availability="normal", act_by=None, deadline=None, reasons=["settled"],
                    next_action={"code": "none", "text": _text("none")}, evidence={"repriced": False})
            continue
        if h.get("possible_gift_from") or h.get("booking_status") == "wishlist":
            add(**common, state="requires_user_decision", priority="P3", impact="low", availability="unknown", act_by=None, deadline=None,
                reasons=["optional_gift"], next_action={"code": "optional", "text": _text("optional")}, evidence={})
            continue
        if h.get("accommodation_type") == "private_hosting_possible":
            add(**common, state="requires_user_decision", priority="P2", impact="medium", availability="unknown", act_by=None, deadline=None,
                reasons=["private_hosting_possible"], next_action={"code": "decide_hosting", "text": _text("decide_hosting", checkin=h["checkin"], checkout=h["checkout"])}, evidence={})
            continue
        peak = _in_peak(m, h["checkin"], "CN" if h["city"] not in ("Budapest", "Moscow", "Madrid") else "-")
        chain = _chain(m, h["checkin"], h["checkout"], tl)
        risk = "high" if peak else "normal"
        ev = _fresh(m, h.get("price_kind"), h.get("observed_at"), today)
        if h.get("amount") is not None and h.get("price_kind") == "historical_reference":
            ev["fresh"] = False
        ev |= {"amount": h.get("amount"), "currency": h.get("currency"), "kind": h.get("price_kind"), "is_reservation": False}
        reasons = (["confirmed_chain_gap"] if chain else []) + (["peak_demand_period"] if peak else []) + (["requires_requote"] if h.get("requires_requote") else [])
        if not h.get("payer") and h.get("shared_cost") is not False:
            reasons.append("owner_unassigned")
        pri = "P0" if chain and risk == "high" else "P1"
        act_by = (_d(h["checkin"]) - timedelta(days=pol.get("hotel_act_by_days_before_checkin", 45))).isoformat()
        if st == "shortlisted":
            code = "confirm_with_owner" if h.get("payer") and h.get("payer") != "Helen" else "requote_and_book"
            txt = _text(code, owner=h.get("payer"), name=name, checkin=h["checkin"], checkout=h["checkout"])
        elif not h.get("payer") and h.get("shared_cost") is not False:
            code, txt = "agree_owner", _text("agree_owner", city=_city(m, h), checkin=h["checkin"], checkout=h["checkout"])
        else:
            code, txt = "book_lodging", _text("book_lodging", city=_city(m, h), checkin=h["checkin"], checkout=h["checkout"])
        add(**common, state=st, priority=pri, impact="critical" if chain else "high", availability=risk, act_by=act_by, deadline=None, reasons=reasons or ["required_lodging"],
            chain=list(chain) if chain else None, demand_period=peak["name"] if peak else None, owner_is_proposal=bool(h.get("payer_is_proposal") or st == "shortlisted"),
            next_action={"code": code, "text": txt}, evidence=ev)

    # ---------------------------------------------------------------------------------------------------- transfers
    for x in m.get("transfers", []):
        add(id=x["id"], kind="transfer", title=f"{x.get('origin')} → {x.get('destination')}", date=x.get("date"), travelers=M.leg_travelers(m, x), owner=None,
            active_collection=False, state="availability_unknown", priority="P3", impact="low", availability="unknown", act_by=None, deadline=None,
            reasons=["local_transfer"], dependents=[], next_action={"code": "arrange_locally", "text": _text("arrange_locally")}, evidence={"estimated_minutes": x.get("estimated_minutes")})

    # ---------------------------------------------------------------------------------------------------- experiences
    for e in m.get("fixed_experiences", []):
        name = e.get("name") or e.get("event") or e["id"]
        gift = "gift" in name.lower()
        birthday = "birthday" in name.lower()
        unverified = e.get("program_status") == "unverified" or e.get("seasonal")
        date = e.get("date") or (e.get("date_range") or [None])[0]
        add(id=e["id"], kind="experience", title=f"{e.get('city')} · {name}", date=date, travelers=None, owner="Dmitriy" if gift else None, active_collection=False,
            state="requires_user_decision" if (gift or birthday) else "availability_unknown", priority="P2" if e.get("program_status") == "unverified" else "P3",
            impact="low", availability="unknown", act_by=None, deadline=None, dependents=[],
            reasons=["optional_gift"] if gift else ["program_unverified"] if unverified else ["plan_later"],
            next_action={"code": "optional" if (gift or birthday) else "verify_program", "text": _text("optional" if (gift or birthday) else "verify_program")}, evidence={})
    for d in M.load_journey(m):
        for b in d.get("bookings") or []:
            add(id=b["id"], kind="experience", title=b["label"].get("en") or b["id"], label=b["label"], date=d["date"], travelers=None, owner=None, active_collection=False,
                state="availability_unknown", priority="P2" if b.get("advance_booking") else "P3", impact="low" if b.get("optional") else "medium", availability="unknown",
                act_by=None, deadline=None, dependents=[], reasons=["advance_booking" if b.get("advance_booking") else "plan_later"] + (["optional"] if b.get("optional") else []),
                next_action={"code": "verify_program", "text": _text("verify_program")}, evidence={"rule_verified": False, "rule": b.get("rule")})

    # ---------------------------------------------------------------------------------------------------- history
    for s in m.get("superseded_acquisitions", []):
        hc = ((history or {}).get(f"{s['id']}~{s.get('product')}") or {}).get("count")
        add(id=f"{s['id']}~{s.get('product')}", kind="flight", title=f"{s.get('product')} {'/'.join(s.get('origin') or [])} → {'/'.join(s.get('destination') or [])}",
            date=s.get("preferred_date"), travelers=s.get("travelers"), owner=None, active_collection=False, state="historical_superseded", priority=None,
            impact="low", availability="normal", act_by=None, deadline=None, dependents=[], reasons=["superseded"], superseded_by=s.get("superseded_by"),
            next_action={"code": "history_only", "text": _text("history_only")}, evidence={"history_points": hc, "alerts": "disabled", "collection": "disabled"})

    # inside a tier: a hard deadline within 7 days first, then score, then the act-by date (never the travel date alone)
    hard = lambda x: 0 if x.get("deadline") and x.get("days_to_act") is not None and x["days_to_act"] <= 7 else 1  # noqa: E731
    items.sort(key=lambda x: (ORDER[x["priority"]], hard(x), -(x["score"] or 0), x.get("act_by") or x.get("date") or "9999", x["id"]))
    for k, it in enumerate(items, 1):
        it["rank"] = k
    counts = {}
    for it in items:
        counts[it["priority"] or "history"] = counts.get(it["priority"] or "history", 0) + 1
    return {"today": today.isoformat(), "items": items, "queue": [it["id"] for it in items if it["priority"] in ("P0", "P1")],
            "counts": counts, "states": list(STATES), "rail_calendar": rail_calendar(m, rails, today),
            "policy": {"rules": __doc__.split("\n\n")[2] if __doc__ else "", "demand_calendar": pol.get("demand_calendar") or [],
                       "note": "Priority = rules (P0-P3) then score inside the tier; never date order alone."}}


def rail_calendar(m, rails, today):
    """Railway sales calendar (T-14 rule of the manifest): opening day in Asia/Shanghai local date, the station release time only
    when verified (null otherwise), reference samples flagged as never representing the target date."""
    st = m.get("rail_stations") or {}
    out = []
    for r in sorted(rails, key=lambda x: x["opens_on"]):
        s = st.get(r["origin"]) or {}
        out.append({"id": r["id"], "travel_date": r["date"], "origin": r["origin"], "destination": r["destination"], "opens_on": r["opens_on"],
                    "timezone": s.get("timezone") or "Asia/Shanghai", "sale_time_local": s.get("sale_time_local"), "sale_time_verified": bool(s.get("verified")),
                    "days_until_open": r.get("days_until_open"), "state": r["state"], "mode": r.get("mode"), "comparison_only": r.get("comparison_only", False),
                    "samples": len(r.get("samples") or []), "suggested_sample_date": r.get("suggested_sample_date"),
                    "samples_represent_target_date": False,
                    "rule": "travel date minus 14 calendar days (15-day inclusive window); station release time must be verified on 12306"})
    return out
