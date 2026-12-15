"""Přehled o příjmech a výdajích OSVČ pro ČSSZ a přiznání k dani z příjmů (DPFO) jako XML. Faktury soubor
jen připraví, uživatel ho sám odešle (viz docs/podani-navrh.md). Řádky přehledu se počítají podle Zadání pro
programátory od ČSSZ, řádky přiznání podle Pokynů MFin 5405/1. XML se skládá jen přes xml.etree.ElementTree.

Co se mezi roky mění, drží tabulky CSSZ_FORMS (každý rok nové schéma OSVC25, OSVC26…) a DAP_FORMS
(schéma DPFDP7 platí od roku 2024, mění se částky). Rok, který v tabulce není, ještě nevyšel."""
import re
import xml.etree.ElementTree as ET
from datetime import date

import ciselniky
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
# Přiznání: high_from = 36násobek průměrné mzdy (Pokyny k ř. 57), nad ním je daň 23 %; credit = sleva na poplatníka (ř. 64).
DAP_FORMS = {
    2025: {"high_from": 1676052, "credit": 30840},
    2026: {"high_from": 1762812, "credit": 30840},
}
TAX_RATE, TAX_RATE_HIGH = 15, 23  # %
TAX_PORTAL_URL = "https://mojedane.gov.cz/pmd/epo/formulare"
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


CSSZ_NEEDS = (("ossz", "kód OSSZ"),)
DAP_NEEDS = (("tax_workplace", "územní pracoviště finančního úřadu"), ("nace", "kód činnosti (NACE)"))


def _person(settings, needs=CSSZ_NEEDS):
    """Údaje o osobě z Nastavení pro XML. Chybějící povinné údaje (společné a `needs`) se ohlásí všechny najednou."""
    missing = [label for key, label in (("name", "jméno"), ("street", "ulice a číslo"), ("city", "město"), ("zip", "PSČ"),
                                        ("birth_number", "rodné číslo"), *needs) if not settings.get(key)]
    if missing:
        raise ValueError(f"V Nastavení → Údaje pro podání doplň: {', '.join(missing)}.")
    title, first, last = split_name(settings["name"])
    street, number = split_street(settings["street"])
    return {"tit": settings.get("title") or title, "fir": first, "sur": last, "str": street, "num": number,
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
            "kontrola": _checks(form, settings, person, base, r, months, side, filing),
            "schranka": DATA_BOX_CSSZ, "odkaz": INFO_URL}


def _lines(r, lines=LINES):
    return [{"radek": number, "popis": label, "hodnota": r[key]} for key, number, label in lines if r.get(key) is not None]


def _money(n):
    return f"{n:,}".replace(",", " ") + " Kč"


def _checks(form, settings, person, base, r, months, side, filing):
    """Krátký seznam toho, co má uživatel před odesláním zkontrolovat."""
    notes = [f"Příjmy {_money(base['income'])} a výdajový paušál {base['rate']} % (ř. 20 = {_money(r['pri'])}) jsou jen z Faktur. "
             "Jiné příjmy z podnikání tam nejsou."]
    notes.append(f"Měsíců podnikání je {len(months)} (ř. 21). Měsíce s nemocenskou nebo mateřskou appka neodečítá.")
    if side and not r["dp"]:
        limit = form["limit"] - _up(form["limit"], 12) * (12 - len(months))
        notes.append(f"Základ je pod rozhodnou částkou {_money(limit)}, takže sociální pojištění nevzniká a ř. 25 až 34 jsou nuly.")
    elif r["ned"] > 0:
        notes.append(f"Doplatek pojistného {_money(r['ned'])} (ř. 34) zaplať do 8 dnů po podání přehledu. "
                     "Zaplacené zálohy na důchodové pojištění (ř. 33) appka nezná, je tam 0.")
    notes.append(f"Ř. 39 (povinnost podat přiznání) je nastavená na {'ano' if filing else 'ne'} podle příjmů"
                 f"{', ř. 40 počítá s elektronickým podáním po 1. dubnu' if filing else ''}. Když máš jiné příjmy, ověř to.")
    if side:
        notes.append("Důvod vedlejší činnosti doložíš ČSSZ nejpozději do konce měsíce po podání přehledu.")
    notes.append(f"Jméno je rozdělené na {person['fir']} (jméno) a {person['sur']} (příjmení), adresa na ulici „{person['str']}“ "
                 f"a číslo {person['num']}.")
    return notes


# ---------- přiznání k dani z příjmů (DPFDP7) ----------

DAP_LINES = (
    ("income", "101", "Příjmy z podnikání"), ("expenses", "102", "Výdaje paušálem"), ("base", "37", "Základ daně z podnikání"),
    ("rounded", "56", "Základ zaokrouhlený na stovky"), ("tax", "60", "Daň před slevami"),
    ("credit", "64", "Sleva na poplatníka"), ("after", "77", "Daň po slevě"), ("due", "91", "Zbývá doplatit"),
)
# Nejdelší texty, které formulář přijme (maxLength v dpfdp7_epo2.xsd).
DAP_LIMITS = {"prijmeni": (36, "Příjmení"), "jmeno": (30, "Jméno"), "titul": (10, "Titul"), "ulice": (38, "Ulice"),
              "naz_obce": (48, "Město"), "c_orient": (4, "Číslo orientační"), "c_telef": (14, "Telefon"), "email": (255, "E-mail")}


def dap_rows(form, base):
    """Řádky přiznání, když jsou jediné příjmy z podnikání (§ 7). `base` je výsledek dane.tax_base().
    Daň na ř. 57 je na haléře (tady v haléřích, aby se nepočítalo s desetinnými čísly), na ř. 60 celé koruny nahoru."""
    rounded = base["base"] // 100 * 100
    low = min(rounded, form["high_from"])
    cents = low * TAX_RATE + (rounded - low) * TAX_RATE_HIGH
    tax = _up(cents, 100)
    after = max(0, tax - form["credit"])
    return {"income": base["income"], "expenses": base["expenses"], "base": base["base"], "rounded": rounded,
            "exact": f"{cents // 100}.{cents % 100:02d}", "tax": tax, "credit": form["credit"], "after": after, "due": after}


def split_number(number):
    """„1868/28a“ → (popisné „1868“, orientační „28a“). Samotné číslo s písmenem („12a“) je orientační."""
    first, _, second = number.partition("/")
    if not second and not first.isdigit():
        return "", first
    return re.sub(r"\D", "", first), second


def _cz_date(iso):
    return f"{iso[8:10]}.{iso[5:7]}.{iso[:4]}"


def _attrs(**values):
    """Atributy věty bez prázdných hodnot (nula zůstává)."""
    return {k: str(v) for k, v in values.items() if v not in (None, "")}


def build_dap_xml(person, settings, base, r, year, months, version=""):
    """XML přiznání podle dpfdp7_epo2.xsd. Nevyplněné řádky se vynechávají, ř. 61 a 77a kontrola portálu chce i s nulou."""
    workplace = settings["tax_workplace"]
    pop, orient = split_number(person["num"])
    who = _attrs(prijmeni=person["sur"], jmeno=person["fir"], titul=person["tit"], ulice=person["str"], c_orient=orient,
                 naz_obce=person["cit"], c_telef=_phone(settings.get("phone")), email=settings.get("email"))
    for key, (limit, label) in DAP_LIMITS.items():
        if len(who.get(key, "")) > limit:
            raise ValueError(f"{label} v Nastavení zkrať, do formuláře přiznání se vejde nejvýš {limit} znaků.")
    root = ET.Element("Pisemnost", {"nazevSW": "Faktury", "verzeSW": version})
    form = ET.SubElement(root, "DPFDP7", {"verzePis": "01.01"})
    ET.SubElement(form, "VetaD", _attrs(
        k_uladis="DPF", dokument="DP7", dap_typ="B", rok=year, zdobd_od=f"01.01.{year}", zdobd_do=f"31.12.{year}",
        c_ufo_cil=ciselniky.WORKPLACES[workplace], pln_moc="N", audit="N", prop_zahr="N",
        da_slezap=r["exact"], da_celod13=r["tax"], kc_dztrata=0, kc_op15_1a=r["credit"], uhrn_slevy35ba=r["credit"],
        da_slevy35ba=r["after"], da_slevy35c=r["after"], kc_dan_celk=r["after"], kc_dan_po_db=r["after"],
        kc_db_po_odpd=0, kc_zbyvpred=r["due"]))
    ET.SubElement(form, "VetaP", {**who, **_attrs(
        c_pracufo=workplace, dic=person["bno"], rod_c=person["bno"], c_pop=pop, c_obce=settings.get("obec_code"),
        psc=person["pnu"], k_stat="CZ", stat="ČESKÁ REPUBLIKA")})
    ET.SubElement(form, "VetaO", _attrs(kc_zd7=r["base"], kc_uhrn=r["base"], kc_zakldan23=r["base"], kc_zakldan=r["base"]))
    ET.SubElement(form, "VetaS", _attrs(kc_zdsniz=r["base"], kc_zdzaokr=r["rounded"], da_dan16=r["exact"]))
    ET.SubElement(form, "VetaB", _attrs(priloha1=1, priloh_celk=1))
    start, end = settings.get("activity_start") or "", settings.get("activity_end") or ""
    ET.SubElement(form, "VetaT", _attrs(
        c_nace=int(settings["nace"]), m_podnik=len(months), vyd7proc="A", pr_sazba=base["rate"],
        d_zahcin=_cz_date(start) if start[:4] == str(year) else "", d_ukoncin=_cz_date(end) if end[:4] == str(year) else "",
        pr_prij7=r["income"], pr_vyd7=r["expenses"], celk_pr_prij7=r["income"], celk_pr_vyd7=r["expenses"],
        kc_prij7=r["income"], kc_vyd7=r["expenses"], kc_hosp_rozd=r["base"], kc_zd7p=r["base"]))
    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def dap(data, year, version="", today=None):
    """Přiznání k dani z příjmů za rok, stejný výsledek i chyby jako cssz()."""
    year = int(year)
    form = DAP_FORMS.get(year)
    if not form:
        if year > max(DAP_FORMS):
            raise ValueError(f"Formulář přiznání za rok {year} ještě nevyšel. Finanční správa ho zveřejňuje obvykle na konci roku.")
        raise ValueError(f"Přiznání umí Faktury za roky {min(DAP_FORMS)} až {max(DAP_FORMS)}.")
    settings = db.get_settings(data)
    person = _person(settings, DAP_NEEDS)
    months = dane.activity_months(settings, year)
    if not months:
        raise ValueError(f"Podle Nastavení jsi v roce {year} nepodnikal(a). Zkontroluj v Údajích pro podání, od kdy do kdy podnikáš.")
    base = dane.tax_base(data, year)
    if base["actual_expenses"]:
        raise ValueError("Při skutečných výdajích appka základ daně nezná, protože výdaje nevede. Přiznání vyplň v portálu MOJE daně.")
    r = dap_rows(form, base)
    xml = build_dap_xml(person, settings, base, r, year, months, version)
    return {"rok": year, "soubor": f"Priznani-{year}.xml", "xml": xml, "radky": _lines(r, DAP_LINES),
            "kontrola": _dap_checks(settings, person, base, r, year, today or date.today()), "odkaz": TAX_PORTAL_URL}


def _dap_checks(settings, person, base, r, year, today):
    """Krátký seznam toho, co má uživatel v portálu zkontrolovat nebo doplnit."""
    notes = []
    if today.year <= year:
        notes.append(f"Rok {year} ještě neskončil. Portál přijme přiznání za něj až od 1. 1. {year + 1}.")
    notes.append(f"Příjmy {_money(base['income'])} a výdajový paušál {base['rate']} % jsou jen z Faktur. "
                 "Jiné příjmy (zaměstnání, brigády, nájem, prodej majetku) v portálu doplň.")
    notes.append("Ze slev je tam jen základní sleva na poplatníka. Děti, manžela nebo manželku, dary, penzijko, životní pojištění "
                 "a hypotéku doplň v portálu.")
    if r["due"]:
        notes.append(f"Doplatek {_money(r['due'])} (ř. 91) nepočítá se zálohami na daň, které už máš zaplacené (ř. 84 a 85).")
    notes.append(f"Kód činnosti {settings['nace']} musí být z číselníku platného od roku 2026, i když podáváš přiznání za rok 2025. "
                 "Starý kód portál odmítne.")
    notes.append(f"Přiznání je pro {ciselniky.workplace_name(settings['tax_workplace'])}. Jméno je rozdělené na {person['fir']} (jméno) "
                 f"a {person['sur']} (příjmení).")
    return notes
