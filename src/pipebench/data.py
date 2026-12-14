"""Thirty multi-part tasks over small made-up documents. Ground truth is computed by the same code that writes the documents.

Five templates, six seeded instances of each. Instances 0 and 1 of every template are dev, 2 to 5 are test.
"""
import random

QIDS = ("q1", "q2", "q3", "q4")


def _task(tid, docs, qa):
    return {
        "id": tid,
        "split": "dev" if int(tid.rsplit("-", 1)[1]) < 2 else "test",
        "docs": docs,
        "questions": {q: text for q, (text, _) in zip(QIDS, qa)},
        "answers": {q: str(ans) for q, (_, ans) in zip(QIDS, qa)},
    }


def _unique_max(values):
    top = max(values.values())
    return [k for k, v in values.items() if v == top]


def orders(tid, rng):
    items = ["Anchor bolt kit", "Brass hinge", "Cable drum", "Drill stand", "Edge trimmer", "Flux tin"]
    while True:
        price = {i: rng.randrange(6, 40) for i in items}
        changed = rng.sample(items, 2)
        new = {i: price[i] + rng.randrange(3, 12) for i in changed}
        day = rng.randrange(10, 18)
        lines = []
        for n in range(6):
            lines.append((f"ORD-{301 + n}", rng.choice(items), rng.randrange(2, 26), rng.randrange(3, 29)))
        lines[0] = (lines[0][0], changed[0], rng.randrange(11, 26), day + rng.randrange(1, 9))
        lines[1] = (lines[1][0], changed[0], rng.randrange(2, 26), day - rng.randrange(1, 7))

        def value(line):
            _, item, qty, when = line
            unit = new[item] if item in new and when >= day else price[item]
            gross = unit * qty
            return gross - (qty * 2 if qty > 10 else 0)

        totals = {x[0]: value(x) for x in lines}
        if len(_unique_max(totals)) == 1:
            break
    docs = {
        "price_list": "Price list (price per unit, in credits)\n" + "\n".join(f"- {i}: {p}" for i, p in price.items()),
        "price_notice": f"Price notice\nFor orders dated on or after day {day} of the month, these unit prices replace the price list:\n"
        + "\n".join(f"- {i}: {p}" for i, p in new.items()),
        "order_book": "Order book (this month)\n" + "\n".join(f"- {o}: {q} x {i}, dated day {d}" for o, i, q, d in lines),
        "discount_rule": "Discount rule\nAn order line of more than 10 units gets 2 credits off every unit. Lines of 10 units or fewer get no discount.",
    }
    qa = [
        ("What is the final value in credits of order ORD-301, after price changes and discounts?", totals["ORD-301"]),
        ("What is the final value in credits of order ORD-302, after price changes and discounts?", totals["ORD-302"]),
        ("Which order has the highest final value? Give the order number.", _unique_max(totals)[0]),
        ("How many orders in the order book qualify for the discount?", sum(x[2] > 10 for x in lines)),
    ]
    return _task(tid, docs, qa)


def fleet(tid, rng):
    names = ["Ash", "Birch", "Cedar", "Dogwood", "Elm", "Fir", "Gorse", "Hazel"]
    depots = ["Northgate", "Southfield"]
    while True:
        rows = [(v, depots[i % 2], rng.randrange(8, 30) * 50, rng.randrange(20, 190) * 100) for i, v in enumerate(names)]
        limit = rng.randrange(10, 14) * 1000
        off = rng.sample(names, 2)
        back = off[1]
        due = [v for v, _, _, km in rows if km > limit]
        usable = {v: (d, cap) for v, d, cap, km in rows if km <= limit and (v not in off or v == back)}
        north = sum(c for d, c in usable.values() if d == "Northgate")
        south = {v: c for v, (d, c) in usable.items() if d == "Southfield"}
        if 1 <= len(due) <= 6 and south and len(_unique_max(south)) == 1:
            break
    docs = {
        "vehicle_register": "Vehicle register\n" + "\n".join(f"- {v}: depot {d}, capacity {c} kg, {k} km since last service" for v, d, c, k in rows),
        "workshop_log": f"Workshop log\nMonday: {off[0]} and {off[1]} taken off the road for repairs.\nThursday: {back} repaired and returned to the road.",
        "service_policy": f"Service policy\nA vehicle with more than {limit} km since its last service is due for service and must not be used until serviced.",
    }
    qa = [
        ("How many vehicles are due for service?", len(due)),
        ("What is the total capacity in kg of the usable vehicles at Northgate on Friday?", north),
        ("Which usable vehicle at Southfield has the largest capacity on Friday?", _unique_max(south)[0]),
        ("How many vehicles in the whole fleet are usable on Friday?", len(usable)),
    ]
    return _task(tid, docs, qa)


def rooms(tid, rng):
    halls = ["Juniper", "Kestrel", "Linden", "Marlow", "Nettle"]
    groups = ["Chess club", "Choir", "Drama group", "Film society", "Garden circle", "Knitting guild"]
    while True:
        cap = {h: rng.randrange(3, 15) * 5 for h in halls}
        fee = {h: rng.randrange(8, 30) for h in halls}
        book = [(g, rng.choice(halls), rng.randrange(8, 60), rng.randrange(1, 5)) for g in groups]
        cancelled, moved = rng.sample(groups, 2)
        target = rng.choice([h for h in halls if h != dict((b[0], b[1]) for b in book)[moved]])
        live = [(g, target if g == moved else h, n, hrs) for g, h, n, hrs in book if g != cancelled]
        cost = {g: fee[h] * hrs for g, h, n, hrs in live}
        over = [g for g, h, n, _ in live if n > cap[h]]
        if 1 <= len(over) <= 3 and len(_unique_max(cost)) == 1:
            break
    moved_hours = next(hrs for g, _, _, hrs in live if g == moved)
    docs = {
        "room_guide": "Room guide\n" + "\n".join(f"- {h} room: holds {cap[h]} people, fee {fee[h]} credits per hour" for h in halls),
        "booking_sheet": "Booking sheet for Saturday\n" + "\n".join(f"- {g}: {h} room, {n} people, {t} hour(s)" for g, h, n, t in book),
        "change_messages": f"Messages received after the booking sheet was made\n- The {cancelled} has cancelled.\n"
        f"- The {moved} has moved to the {target} room (same time and numbers).",
    }
    qa = [
        (f"After all changes, what fee in credits does the {moved} pay?", fee[target] * moved_hours),
        ("After all changes, how many bookings have more people than the room holds?", len(over)),
        ("After all changes, what is the total fee in credits from all bookings?", sum(cost.values())),
        ("After all changes, which group pays the highest fee?", _unique_max(cost)[0]),
    ]
    return _task(tid, docs, qa)


def expenses(tid, rng):
    teams = ["Orbit", "Pioneer", "Quartz"]
    cats = ["travel", "software", "catering"]
    while True:
        cap = {"travel": rng.randrange(12, 26) * 10, "software": rng.randrange(8, 20) * 10, "catering": rng.randrange(4, 12) * 10}
        claims = [(f"C{n + 1}", rng.choice(teams), rng.choice(cats), rng.randrange(3, 32) * 10, rng.random() < 0.8) for n in range(9)]
        paid = {c: (min(a, cap[k]) if r else 0) for c, _, k, a, r in claims}
        per = {t: sum(paid[c] for c, team, *_ in claims if team == t) for t in teams}
        rejected = sum(not r for *_, r in claims)
        capped = sum(r and a > cap[k] for _, _, k, a, r in claims)
        if len(_unique_max(per)) == 1 and rejected and capped and per["Orbit"]:
            break
    docs = {
        "claims": "Expense claims\n"
        + "\n".join(f"- {c}: team {t}, {k}, {a} credits, receipt {'attached' if r else 'missing'}" for c, t, k, a, r in claims),
        "limits": "Payment limits (per claim)\n" + "\n".join(f"- {k}: at most {v} credits" for k, v in cap.items()),
        "rules": "Payment rules\nA claim with a missing receipt is rejected and nothing is paid. A claim above its limit is paid at the limit.",
    }
    qa = [
        ("What total amount in credits is paid to team Orbit?", per["Orbit"]),
        ("Which team is paid the most in total? Give the team name.", _unique_max(per)[0]),
        ("How many claims are rejected?", rejected),
        ("How many accepted claims are reduced because they are above the limit?", capped),
    ]
    return _task(tid, docs, qa)


def greenhouse(tid, rng):
    bays = ["B1", "B2", "B3", "B4", "B5", "B6"]
    crops = ["basil", "lettuce", "pepper"]
    while True:
        crop = {b: rng.choice(crops) for b in bays}
        low = {c: rng.randrange(14, 19) for c in crops}
        high = {c: low[c] + rng.randrange(6, 10) for c in crops}
        raw = {b: [rng.randrange(11, 30) for _ in range(3)] for b in bays}
        faulty, offset = rng.choice(bays), rng.choice([-3, -2, 2, 3])
        true = {b: [x + offset for x in v] if b == faulty else v for b, v in raw.items()}
        hot = {b: sum(x > high[crop[b]] for x in v) for b, v in true.items()}
        out = [b for b, v in true.items() if any(x < low[crop[b]] or x > high[crop[b]] for x in v)]
        peak = {b: max(v) for b, v in true.items()}
        if len(_unique_max(peak)) == 1 and 1 <= len(out) <= 5:
            break
    docs = {
        "planting_plan": "Planting plan\n" + "\n".join(f"- bay {b}: {c}" for b, c in crop.items()),
        "crop_ranges": "Temperature ranges (degrees, inclusive)\n" + "\n".join(f"- {c}: {low[c]} to {high[c]}" for c in crops),
        "readings": "Sensor readings (morning, noon, evening)\n" + "\n".join(f"- bay {b}: {', '.join(map(str, v))}" for b, v in raw.items()),
        "calibration_note": f"Calibration note\nThe sensor in bay {faulty} was found to read {abs(offset)} degrees "
        f"{'too low' if offset > 0 else 'too high'}. Correct all of its readings before using them.",
    }
    qa = [
        (f"What is the corrected noon temperature in bay {faulty}?", true[faulty][1]),
        ("How many bays had at least one corrected reading outside the range for their crop?", len(out)),
        ("Which bay had the highest single corrected reading? Give the bay code.", _unique_max(peak)[0]),
        ("Across all bays, how many corrected readings were above the range for their crop?", sum(hot.values())),
    ]
    return _task(tid, docs, qa)


TEMPLATES = (orders, fleet, rooms, expenses, greenhouse)


def build_tasks():
    return [t(f"{t.__name__}-{i}", random.Random(f"{t.__name__}-{i}")) for t in TEMPLATES for i in range(6)]
