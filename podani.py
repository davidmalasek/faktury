"""Přehled o příjmech a výdajích OSVČ pro ČSSZ jako XML (e-podání). Faktury soubor jen připraví,
uživatel ho sám odešle (viz docs/podani-navrh.md). Řádky formuláře se počítají podle Zadání pro
programátory od ČSSZ, XML se skládá jen přes xml.etree.ElementTree.

Každý rok vychází nové schéma (OSVC25, OSVC26…). Tabulka CSSZ_FORMS drží, co se mezi roky mění:
jmenný prostor, rozhodnou částku, minima a stropy a lhůty. Rok, který v ní není, ještě nevyšel."""
import re
import xml.etree.ElementTree as ET
from datetime import date

import dane
import db

# Hodnoty z Zadání pro programátory a Pokynů k vyplnění (cssz.gov.cz → Definice e-Podání OSVČ).
# min_main/min_side = nejnižší měsíční vyměřovací základ za rok výkonu, max_vz = roční strop;
# adv_* = rozmezí (nejméně, nejvíc) pro zálohy na příští rok (ř. 35 a 36);
# due = „Měl podat na OSSZ“: bez přiznání, s přiznáním podaným elektronicky po 1. 4., s přiznáním jinak.
CSSZ_FORMS = {
    2025: {
        "ns": "http://schemas.cssz.cz/OSVC2025", "limit": 111736, "min_main": 16295, "min_side": 5122, "max_vz": 2234736,
        "adv_vz_main": (19587, 195868), "adv_dp_main": (5720, 57194), "adv_vz_side": (5387, 195868), "adv_dp_side": (1574, 57194),
        "due": {"bez": "2026-07-31", "elektronicky": "2026-06-02", "jinak": "2026-05-04"},
    },
    2026: {
        "ns": "http://schemas.cssz.cz/OSVC2026", "limit": 117521, "min_main": 17139, "min_side": 5387, "max_vz": 2350416,
        "adv_vz_main": (18083, 206652), "adv_dp_main": (5281, 60343), "adv_vz_side": (5683, 206652), "adv_dp_side": (1660, 60343),
        "due": {"bez": "2027-08-02", "elektronicky": "2027-06-03", "jinak": "2027-05-03"},
    },
}
DP_RATE = 292  # pojistné na důchodové pojištění: 29,2 % (v tisícinách)
VZ_RATE = 55   # vyměřovací základ: 55 % daňového základu
TAX_RETURN_MIN = 50000  # do těchto příjmů (a bez jiných příjmů) se přiznání nepodává; stejně jako v app.js
DATA_BOX_CSSZ = "5ffu6xk"  # datová schránka ČSSZ pro e-Podání
INFO_URL = "https://www.cssz.gov.cz/web/cz/prehled-o-prijmech-a-vydajich"
MONTHS = tuple(f"m{i}" for i in range(1, 14))  # m13 = celý rok („1–12“)


# ---------- výpočet řádků ----------

def _up(numerator, denominator=1):
    """Celé koruny nahoru (výpočet jen v celých číslech, takže bez chyb zaokrouhlení)."""
    return -(-numerator // denominator)


def _between(value, bounds):
    return min(max(value, bounds[0]), bounds[1])


def rows(form, base, months, side, paid_advances=0):
    """Řádky přehledu pro jednu činnost (jen hlavní, nebo jen vedlejší) po celé měsíce `months`, bez odčitatelných měsíců.
    `base` je ř. 20 v celých korunách. Vrací slovník podle jmen prvků v XML a „dp“ = vzniká účast na důchodovém pojištění."""
    limit = form["limit"] - _up(form["limit"], 12) * (12 - months)  # rozhodná částka se krátí za měsíce bez činnosti
    dp = not side or base >= limit
    r = {"pri": base, "mesc": months, "mesv": months, "mesp": _up(base, months), "dp": dp}
    if not dp:  # vedlejší činnost pod rozhodnou částkou: ř. 25 až 34 jsou nuly
        return {**r, "vvz": 0, "mvz": 0, "uvz": 0, "vzsu": 0, "vzsvc": 0, "poj": 0, "slev": 0, "pojposlev": 0,
                "zal": 0, "ned": 0, "vz": None, "dpz": None}
    computed = _up(base * VZ_RATE, 100)
    minimum = (form["min_side"] if side else form["min_main"]) * months
    determined = min(max(computed, minimum), form["max_vz"])  # ř. 27 = ř. 28 (víc dobrovolně nejde odhadnout)
    insurance = _up(determined * DP_RATE, 1000)
    suffix = "side" if side else "main"
    monthly = _between(_up(base * VZ_RATE, 100 * months), form[f"adv_vz_{suffix}"])
    return {**r, "vvz": computed, "mvz": determined, "uvz": determined, "vzsu": determined, "vzsvc": determined,
            "poj": insurance, "slev": 0, "pojposlev": insurance, "zal": paid_advances, "ned": insurance - paid_advances,
            "vz": monthly, "dpz": _between(_up(monthly * DP_RATE, 1000), form[f"adv_dp_{suffix}"])}


# ---------- údaje z Nastavení ----------

def split_name(full):
    """„Ing. Jan Karel Novák“ → (titul, jméno, příjmení). Poslední slovo je příjmení, slova s tečkou jsou tituly."""
    words = full.replace(",", " ").split()
    titles = [w for w in words if "." in w]
    names = [w for w in words if "." not in w]
    if len(names) < 2:
        raise ValueError("Jméno v Nastavení zadej včetně příjmení (třeba Jan Novák).")
    return " ".join(titles), " ".join(names[:-1]), names[-1]


def split_street(street):
    """„Heydukova 1868/28“ → („Heydukova“, „1868/28“). Obec bez ulic („Lhota 12“) má za ulici název části obce."""
    m = re.fullmatch(r"\s*(.*?)\s*(\d+[A-Za-z]?(?:\s*/\s*\d+[A-Za-z]?)?)\s*", street or "")
    if not m:
        raise ValueError("V adrese v Nastavení chybí číslo domu (třeba Heydukova 1868/28).")
    return m.group(1), re.sub(r"\s", "", m.group(2))


def _phone(value):
    digits = re.sub(r"[^\d+]", "", value or "")
    return re.sub(r"^(\+|00)420", "", digits)


def _person(settings):
    """Údaje o osobě z Nastavení pro XML. Chybějící povinné údaje se ohlásí všechny najednou."""
    missing = [label for key, label in (("name", "jméno"), ("street", "ulice a číslo"), ("city", "město"), ("zip", "PSČ"),
                                        ("birth_number", "rodné číslo"), ("ossz", "kód OSSZ")) if not settings.get(key)]
    if missing:
        raise ValueError(f"V Nastavení → Údaje pro podání doplň: {', '.join(missing)}.")
    title, first, last = split_name(settings["name"])
    street, number = split_street(settings["street"])
    return {"tit": title, "fir": first, "sur": last, "str": street, "num": number,
            "pnu": re.sub(r"\s", "", settings["zip"]), "cit": settings["city"],
            "bno": re.sub(r"\D", "", settings["birth_number"]), "den": db.birth_date(settings["birth_number"])}


# ---------- XML ----------

def _add(parent, tag, text=None, **attrs):
    element = ET.SubElement(parent, tag, {k: "" if v is None else str(v) for k, v in attrs.items()})
    if text is not None:
        element.text = str(text)
    return element


def _months(parent, tag, months, extra=()):
    """Políčka měsíců: celý rok je jedno políčko „1–12“ (m13), jinak se označí jednotlivé měsíce."""
    element = _add(parent, tag)
    marked = {"m13"} if months and len(months) == 12 else {f"m{m}" for m in months}
    for name in MONTHS:
        _add(element, name, "A" if name in marked else None)
    for name, value in extra:
        _add(element, name, value)
    return element


def build_xml(form, person, settings, r, months, side, filing, version="", today=None):
    """XML přehledu podle schématu OSVC (jmenný prostor je v `form`). `r` jsou řádky z rows()."""
    today = today or date.today()
    root = ET.Element("OSVC", {"xmlns": form["ns"], "version": "1.0"})
    _add(root, "VENDOR", productName="Faktury", productVersion=version)
    p = _add(root, "prehledosvc", vsdp=settings.get("vs_osvc"), **{"for": "prehledosvc"}, dep=settings["ossz"],
             rok=r["rok"], typ="N", dat="")
    client = _add(p, "client")
    _add(client, "name", fir=person["fir"], sur=person["sur"], tit=person["tit"])
    _add(client, "birth", bno=person["bno"], den=person["den"])
    _add(client, "adr", cit=person["cit"], cnt="CZ", num=person["num"], pnu=person["pnu"], str=person["str"])
    _add(client, "idds", settings.get("data_box"))
    _add(client, "email", settings.get("email"))
    _add(client, "tel", _phone(settings.get("phone")))
    _add(client, "druc", "V" if side else "H")
    reasons = (("zam", "A" if settings.get("side_reason") == "zamestnani" else None),
               ("duchod", None), ("pdite", None), ("ppm", None), ("pece", None),
               ("ndite", "A" if settings.get("side_reason") == "student" else None))
    _months(client, "hlavc", [] if side else months)
    _months(client, "vedc", months if side else [], reasons)
    _months(client, "narok", [])
    _months(client, "sleva", [])

    pvv = _add(p, "pvv", pri=r["pri"])

    def pair(tag, value):
        _add(pvv, tag, **{"h": "" if side or value is None else value, "v": value if side and value is not None else ""})

    pair("mesc", r["mesc"])
    pair("mesv", r["mesv"])
    _add(pvv, "mesp", r["mesp"])
    pair("rdza", None)
    pair("vvz", r["vvz"])
    pair("dvz", None)
    for tag in ("mvz", "uvz"):
        _add(pvv, tag, r[tag])
    _add(pvv, "vzza")
    for tag in ("vzsu", "vzsvc", "poj", "slev", "pojposlev", "zal", "ned"):
        _add(pvv, tag, r[tag])
    _add(p, "prihldp")
    _add(p, "zal", ved=("V" if side else "H") if r["dp"] else "", pau="", vzpm="", duch="", vz=r["vz"], dp=r["dpz"], np="")
    pre = _add(p, "pre", vra="", kam="")
    _add(pre, "rok")
    _add(pre, "iban")
    _add(pre, "bs", pu="", cu="", kb="", ss="", vs="")
    _add(pre, "adr", str="", num="", pnu="", cit="", cnt="")
    prizn = _add(p, "prizn")
    _add(prizn, "pau")
    _add(prizn, "pov", "A" if filing else "N")
    _add(prizn, "elektr", "A" if filing else "N")
    _add(prizn, "por", "N")
    _add(prizn, "meldat", form["due"]["elektronicky" if filing else "bez"])
    _add(p, "opr", datopr="", duvod="")
    spo = _add(p, "spo", bno="", den="")
    _add(spo, "name", sur="", fir="", tit="")
    _add(spo, "adr", str="", num="", pnu="", cit="", cnt="")
    _add(p, "dat", dre=today.isoformat())
    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


# ---------- přehled pro ČSSZ ----------

LINES = (  # (jméno prvku, číslo řádku, popis) – co ukazuje náhled před stažením
    ("pri", "20", "Daňový základ"), ("mesc", "21", "Měsíce podnikání"), ("mesp", "23", "Průměrný měsíční základ"),
    ("vvz", "25", "Vypočtený vyměřovací základ"), ("mvz", "27", "Minimální vyměřovací základ"),
    ("uvz", "28", "Určený vyměřovací základ"), ("poj", "32.1", "Pojistné na důchodové pojištění"),
    ("zal", "33", "Zaplacené zálohy"), ("ned", "34", "Doplatek"),
    ("vz", "35", "Měsíční vyměřovací základ pro zálohy"), ("dpz", "36", "Měsíční záloha"),
)


def cssz(data, year, version="", today=None):
    """Přehled pro ČSSZ za rok: {"rok", "soubor", "xml", "radky", "kontrola"}. Když něco chybí nebo formulář
    na ten rok ještě nevyšel, vyhodí ValueError s větou pro uživatele."""
    year = int(year)
    form = CSSZ_FORMS.get(year)
    if not form:
        if year > max(CSSZ_FORMS):
            raise ValueError(f"Formulář přehledu pro ČSSZ za rok {year} ještě nevyšel. ČSSZ ho zveřejňuje obvykle v prosinci nebo v lednu.")
        raise ValueError(f"Přehled pro ČSSZ umí Faktury za roky {min(CSSZ_FORMS)} až {max(CSSZ_FORMS)}.")
    settings = db.get_settings(data)
    side = bool(settings["side_activity"])
    person = _person(settings)
    if side and not settings["side_reason"]:
        raise ValueError("V Nastavení → Údaje pro podání vyber důvod vedlejší činnosti (studium, nebo zaměstnání).")
    months = dane.activity_months(settings, year)
    if not months:
        raise ValueError(f"Podle Nastavení jsi v roce {year} nepodnikal(a). Zkontroluj v Údajích pro podání, od kdy do kdy podnikáš.")
    base = dane.tax_base(data, year)
    if base["actual_expenses"]:
        raise ValueError("Při skutečných výdajích appka základ daně nezná, protože výdaje nevede. Přehled vyplň v ePortálu ČSSZ.")
    filing = base["income"] > TAX_RETURN_MIN
    r = {**rows(form, base["base"], len(months), side), "rok": year}
    xml = build_xml(form, person, settings, r, months, side, filing, version, today)
    return {"rok": year, "soubor": f"Prehled-CSSZ-{year}.xml", "xml": xml, "radky": _lines(r),
            "kontrola": _checks(form, settings, person, base, r, months, side, filing)}


def _lines(r):
    return [{"radek": number, "popis": label, "hodnota": r[key]} for key, number, label in LINES if r.get(key) is not None]


def _checks(form, settings, person, base, r, months, side, filing):
    """Krátký seznam toho, co má uživatel před odesláním zkontrolovat."""
    money = lambda n: f"{n:,}".replace(",", " ") + " Kč"  # noqa: E731
    notes = [f"Příjmy {money(base['income'])} a výdajový paušál {base['rate']} % (ř. 20 = {money(r['pri'])}) jsou jen z Faktur. "
             "Jiné příjmy z podnikání tam nejsou."]
    notes.append(f"Měsíců podnikání je {len(months)} (ř. 21). Měsíce s nemocenskou nebo mateřskou appka neodečítá.")
    if side and not r["dp"]:
        limit = form["limit"] - _up(form["limit"], 12) * (12 - len(months))
        notes.append(f"Základ je pod rozhodnou částkou {money(limit)}, takže sociální pojištění nevzniká a ř. 25 až 34 jsou nuly.")
    elif r["ned"] > 0:
        notes.append(f"Doplatek pojistného {money(r['ned'])} (ř. 34) zaplať do 8 dnů po podání přehledu. "
                     "Zaplacené zálohy na důchodové pojištění (ř. 33) appka nezná, je tam 0.")
    notes.append(f"Ř. 39 (povinnost podat přiznání) je nastavená na {'ano' if filing else 'ne'} podle příjmů"
                 f"{', ř. 40 počítá s elektronickým podáním po 1. dubnu' if filing else ''}. Když máš jiné příjmy, ověř to.")
    if side:
        notes.append("Důvod vedlejší činnosti doložíš ČSSZ nejpozději do konce měsíce po podání přehledu.")
    notes.append(f"Jméno je rozdělené na {person['fir']} (jméno) a {person['sur']} (příjmení), adresa na ulici „{person['str']}“ "
                 f"a číslo {person['num']}.")
    return notes
