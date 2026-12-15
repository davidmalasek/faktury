"""Připomínka daňového přiznání a společný základ pro podání: lhůta je daná zákonem a platí každý rok stejně:
do 1. 4., elektronicky do 1. 5. (OSVČ má datovou schránku, takže podává elektronicky).
Když konec lhůty připadne na víkend nebo svátek, posune se na nejbližší pracovní den.
Dílčí základ daně § 7 a měsíce podnikání počítá jen tenhle soubor, aby vyšly v celých korunách
stejně v přehledu ČSSZ i v přiznání."""
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

import db

# Státní svátky s pevným datem; Velký pátek a Velikonoční pondělí se počítají.
HOLIDAYS = ((1, 1), (5, 1), (5, 8), (7, 5), (7, 6), (9, 28), (10, 28), (11, 17), (12, 24), (12, 25), (12, 26))
SHOW_AFTER_DUE = 60  # neodkliknutá připomínka zmizí 60 dní po termínu
EXPENSE_CAPS = {80: 1_600_000, 60: 1_200_000, 40: 800_000}  # strop paušálních výdajů za rok (stejně jako v app.js)


def easter(year):
    """Velikonoční neděle (gregoriánský kalendář)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7  # noqa: E741
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


def is_workday(d):
    if d.weekday() >= 5 or (d.month, d.day) in HOLIDAYS:
        return False
    sunday = easter(d.year)
    return d not in (sunday - timedelta(days=2), sunday + timedelta(days=1))


def workday(d):
    """Konec lhůty: když připadne na víkend nebo svátek, je jím nejbližší další pracovní den."""
    while not is_workday(d):
        d += timedelta(days=1)
    return d


def deadline(year):
    """Lhůta pro daňové přiznání za rok `year`: (na papíře, elektronicky). Ve stejné lhůtě se platí daň."""
    return workday(date(year + 1, 4, 1)), workday(date(year + 1, 5, 1))


def _active(data, year):
    """Podnikal jsem v roce `year`? (Je v něm faktura nebo příjem bez faktury.)"""
    y = str(year)
    return any(inv["status"] != "cancelled" and (inv["issue_date"].startswith(y) or (inv.get("paid_date") or "").startswith(y))
               for inv in data["invoices"]) or any(i["date"].startswith(y) for i in data["incomes"])


def tax_return(data, today=None):
    """Připomínka přiznání za minulý rok. Je na řadě (season) od 1. 1. nejdéle 60 dní po termínu,
    a jen když uživatel v tom roce podnikal. Ukazuje se, dokud ji neodklikne (v nastavení tax_return_filed = rok);
    mimo tuhle dobu v Nastavení zaškrtávátko není."""
    today = today or date.today()
    year = today.year - 1
    paper, due = deadline(year)
    filed = db.get_settings(data)["tax_return_filed"] == year
    season = today <= due + timedelta(days=SHOW_AFTER_DUE) and _active(data, year)
    return {"year": year, "paper": paper.isoformat(), "due": due.isoformat(), "filed": filed,
            "season": season, "show": season and not filed}


# ---------- základ pro podání ----------

def _whole(d):
    """Na celé koruny, od půlky nahoru."""
    return int(Decimal(d).quantize(Decimal(1), ROUND_HALF_UP))


def activity_months(settings, year):
    """Měsíce roku `year` (čísla 1 až 12), ve kterých podnikám. Bez dat v nastavení je to celý rok.
    Stejně počítá activityMonths v app.js."""
    start, end, y = settings.get("activity_start") or "", settings.get("activity_end") or "", str(year)
    if start[:4] > y or (end and end[:4] < y):
        return []
    first = int(start[5:7]) if start[:4] == y else 1
    last = int(end[5:7]) if end[:4] == y else 12
    return list(range(first, last + 1))


def received(data, year):
    """Příjmy za rok podle data přijetí platby: zaplacené faktury a zálohy, u konečné faktury jen zbytek po
    zálohách, a příjmy bez faktury. Stejně jako receivedIn v app.js."""
    y = str(year)
    paid = (Decimal(str(db.to_pay(inv))) for inv in data["invoices"]
            if inv["status"] == "paid" and (inv.get("paid_date") or "").startswith(y))
    other = (Decimal(str(i["amount"])) for i in data["incomes"] if i["date"].startswith(y))
    return sum(paid, Decimal(0)) + sum(other, Decimal(0))


def tax_base(data, year):
    """Dílčí základ daně z podnikání (§ 7) za rok v celých korunách: příjmy zaokrouhlené na koruny minus výdaje.
    Platí pro přehled ČSSZ (ř. 20) i přiznání (ř. 37). Výdaje jsou paušál (nejvýš strop). Při skutečných výdajích
    je `actual_expenses` pravda a základ se z příjmů nedá určit, protože appka výdaje nezná (base je pak None)."""
    rate = int(db.get_settings(data)["expense_rate"])
    income = _whole(received(data, year))
    if not rate:
        return {"income": income, "rate": 0, "expenses": None, "base": None, "actual_expenses": True}
    expenses = _whole(min(Decimal(income) * rate / 100, Decimal(EXPENSE_CAPS[rate])))
    return {"income": income, "rate": rate, "expenses": expenses, "base": max(0, income - expenses), "actual_expenses": False}
