"""Testy přehledu pro ČSSZ a přiznání k dani z příjmů (podani.py). Ve tests/fixtures jsou schémata a vzorová XML:
OSVC25 a OSVC26 od ČSSZ (cssz.gov.cz → Definice e-Podání OSVČ), DPFDP7.xsd od Finanční správy a DPFDP7-vzor.xml, což je
soubor pro datovou schránku stažený z formuláře na mojedane.gov.cz se smyšlenými údaji, když jeho kontrola nehlásila chyby.
Validátor XSD ve standardní knihovně není, proto je tu malá vlastní kontrola: jména a pořadí prvků, povinné prvky
a atributy a u atributů vzory (pattern), délka textu a počet číslic."""
import re
import sys
import unittest
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ciselniky  # noqa: E402
import dane  # noqa: E402
import db  # noqa: E402
import podani  # noqa: E402
from test_app import TempData  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
XS = "{http://www.w3.org/2001/XMLSchema}"
TODAY = date(2027, 1, 20)
# Údaje do Nastavení; rodné číslo a jméno jsou smyšlené (z ukázky ČSSZ).
PERSON = {"name": "Ing. Jan Karel Novák", "street": "Heydukova 1868/28", "city": "Litoměřice", "zip": "412 01",
          "birth_number": "7203212676", "ossz": "122", "vs_osvc": "5557446701", "data_box": "rsscfmb",
          "email": "jan@example.cz", "phone": "+420 777 777 777"}


def local(tag):
    return tag.rsplit("}", 1)[-1]


def validate(xml, xsd_name):
    """Seznam chyb XML proti schématu (prázdný = v pořádku)."""
    xsd = ET.parse(FIXTURES / xsd_name).getroot()
    types = {t.get("name"): t for t in xsd.findall(XS + "complexType")}
    simple = {t.get("name"): t for t in xsd.findall(XS + "simpleType")}
    errors = []

    def check_value(decl, value, path):
        """Hodnota atributu proti omezením v něm nebo v pojmenovaném typu (datum)."""
        rules = simple.get(decl.get("type"), decl)
        patterns = [p.get("value") for p in rules.iter(XS + "pattern")]
        if patterns and not any(re.fullmatch(p, value) for p in patterns):
            errors.append(f"{path}: „{value}“ nesedí na {' nebo '.join(patterns)}")
        limit = {name: int(rule.get("value")) for name in ("maxLength", "minLength", "totalDigits", "fractionDigits")
                 for rule in rules.iter(XS + name)}
        if len(value) > limit.get("maxLength", len(value)) or len(value) < limit.get("minLength", 0):
            errors.append(f"{path}: „{value}“ má špatnou délku")
        if "totalDigits" in limit:
            number = re.fullmatch(r"-?0*([0-9]*)(?:\.([0-9]*?)0*)?", value)
            if not value or not number:
                errors.append(f"{path}: „{value}“ není číslo")
            elif len(number[2] or "") > limit.get("fractionDigits", 99) or len(number[1] + (number[2] or "")) > limit["totalDigits"]:
                errors.append(f"{path}: „{value}“ má moc číslic")

    def check(el, ctype, path):
        declared = {a.get("name"): a for a in ctype.findall(XS + "attribute")}
        for name, value in el.attrib.items():
            if name not in declared:
                errors.append(f"{path}: neznámý atribut {name}")
                continue
            check_value(declared[name], value, f"{path}/@{name}")
            if declared[name].get("fixed") not in (None, value):
                errors.append(f"{path}/@{name}: má být {declared[name].get('fixed')}")
        errors.extend(f"{path}: chybí atribut {n}" for n, a in declared.items() if a.get("use") == "required" and n not in el.attrib)
        sequence = ctype.find(XS + "sequence")
        children, pos = list(el), 0
        for decl in (sequence.findall(XS + "element") if sequence is not None else []):
            name, count = decl.get("name"), 0
            sub = decl.find(XS + "complexType")
            if sub is None and decl.get("type") in types:
                sub = types[decl.get("type")]
            while pos < len(children) and local(children[pos].tag) == name:
                if sub is not None:
                    check(children[pos], sub, f"{path}/{name}")
                elif len(children[pos]):
                    errors.append(f"{path}/{name}: nemá mít podprvky")
                count, pos = count + 1, pos + 1
            if count < int(decl.get("minOccurs", "1")):
                errors.append(f"{path}: chybí prvek {name}")
            if decl.get("maxOccurs", "1") != "unbounded" and count > int(decl.get("maxOccurs", "1")):
                errors.append(f"{path}: prvek {name} je tam {count}×")
        if pos < len(children) and (sequence is None or sequence.find(XS + "any") is None):
            errors.append(f"{path}: prvek {local(children[pos].tag)} je navíc nebo ve špatném pořadí")

    root = ET.fromstring(xml)
    top = xsd.find(XS + "element")
    space = xsd.get("targetNamespace")
    if root.tag != (f"{{{space}}}" if space else "") + top.get("name"):
        errors.append(f"kořen {root.tag} nesedí na jmenný prostor schématu")
    inline = top.find(XS + "complexType")
    check(root, types[top.get("type").split(":")[-1]] if inline is None else inline, top.get("name"))
    return errors


def paths(xml):
    """Cesty všech prvků a atributů, bez ukázkové přílohy a hlavičky odesílatele."""
    out = set()

    def walk(el, path):
        path = f"{path}/{local(el.tag)}"
        out.add(path)
        out.update(f"{path}/@{a}" for a in el.attrib)
        for child in el:
            walk(child, path)

    walk(ET.fromstring(xml), "")
    return {p for p in out if not re.match(r"/OSVC/(SENDER|prehledosvc/prilo)", p)}


def values(el):
    """Prvky pod `el` jako {název: (text, atributy)}."""
    return {local(c.tag): ((c.text or "").strip(), dict(c.attrib)) for c in el}


class Cssz(TempData):
    def prepare(self, income=1500000, side=False, rate=60, **settings):
        with db.open_data(True) as data:
            db.save_settings(data, {**PERSON, "side_activity": side, "expense_rate": rate, "side_reason": "student" if side else "", **settings})
            if income:
                db.save_income(data, {"date": "2026-05-05", "amount": str(income), "payer": "Pořadatel"})

    def overview(self, year=2026, **kwargs):
        with db.open_data() as data:
            return podani.cssz(data, year, version="1.9.0", today=TODAY, **kwargs)


class VzorTests(Cssz):
    """XML musí sedět na schéma a na vzor od ČSSZ."""

    def test_schemas_accept_the_official_samples(self):
        """Kontrola proti schématu je důvěryhodná jen když přijme vzory od ČSSZ."""
        for name in ("OSVC25", "OSVC26"):
            with self.subTest(name):
                self.assertEqual(validate((FIXTURES / f"{name}-vzor.xml").read_bytes(), f"{name}.xsd"), [])

    def test_schema_check_catches_mistakes(self):
        xml = (FIXTURES / "OSVC26-vzor.xml").read_text(encoding="utf-8")
        for broken, expected in ((xml.replace('<birth bno="7203212676" den="1972-03-21" />', ""), "chybí prvek birth"),
                                 (xml.replace('dep="122"', 'dep="1"'), "nesedí na"),
                                 (xml.replace('rok="2026"', ""), "chybí atribut rok"),
                                 (xml.replace("<idds>rsscfmb</idds>", "<idds>rsscfmb</idds><idds>x</idds>"), "idds"),
                                 (xml.replace("<tel>777777777</tel>", "<tel>1</tel><zzz />"), "zzz")):
            self.assertTrue(any(expected in e for e in validate(broken.encode(), "OSVC26.xsd")), expected)

    def test_generated_xml_matches_schema_and_sample(self):
        for year, name in ((2025, "OSVC25"), (2026, "OSVC26")):
            for side in (False, True):
                with self.subTest(rok=year, vedlejsi=side):
                    self.prepare(side=side, income=1500000 if not side else 300000)
                    xml = self.overview(year)["xml"]
                    self.assertEqual(validate(xml, f"{name}.xsd"), [])
                    sample = paths((FIXTURES / f"{name}-vzor.xml").read_bytes())
                    self.assertLessEqual(sample - {"/OSVC/VENDOR/@productName"}, paths(xml))  # nic, co má vzor, nechybí
                    self.assertTrue(xml.startswith(b"<?xml"))

    def test_rows_match_the_2026_sample(self):
        """Hlavní činnost celý rok 2026, základ 600 000 Kč: všechny řádky jako ve vzoru od ČSSZ (zálohy 72 000 Kč)."""
        form = podani.CSSZ_FORMS[2026]
        r = {**podani.rows(form, 600000, 12, False, paid_advances=72000), "rok": 2026}
        xml = podani.build_xml(form, podani._person({**db.DEFAULT_SETTINGS, **PERSON}), {**db.DEFAULT_SETTINGS, **PERSON},
                               r, list(range(1, 13)), False, False, today=date(2026, 12, 8))
        got, sample = ET.fromstring(xml).find("{*}prehledosvc"), ET.fromstring((FIXTURES / "OSVC26-vzor.xml").read_bytes()).find("{*}prehledosvc")
        self.assertEqual(got.find("{*}pvv").attrib, sample.find("{*}pvv").attrib)
        self.assertEqual(values(got.find("{*}pvv")), values(sample.find("{*}pvv")))
        advances = lambda el: {k: v for k, v in el.find("{*}zal").attrib.items() if k != "np"}  # noqa: E731 – ř. 37 je dobrovolné
        self.assertEqual(advances(got), advances(sample))
        for name in ("client/{*}hlavc", "client/{*}narok", "client/{*}sleva"):
            self.assertEqual(values(got.find("{*}" + name)), values(sample.find("{*}" + name)))
        self.assertEqual(got.find("{*}prizn").find("{*}pov").text, "N")  # příjmy nad 50 000 Kč: přiznání se podává
        self.assertEqual(sample.find("{*}prizn").find("{*}pov").text, "N")


class RowsTests(unittest.TestCase):
    F25, F26 = podani.CSSZ_FORMS[2025], podani.CSSZ_FORMS[2026]

    def test_main_activity(self):
        r = podani.rows(self.F26, 100000, 12, False)  # ř. 25 = 55 000, ale minimum je 12 × 17 139
        self.assertEqual((r["vvz"], r["mvz"], r["poj"]), (55000, 205668, 60056))
        self.assertEqual((r["vz"], r["dpz"]), (18083, 5281))  # záloha se zvedne na minimum pro příští rok
        r = podani.rows(self.F26, 3000000, 12, False)  # strop vyměřovacího základu
        self.assertEqual((r["vvz"], r["mvz"], r["vz"], r["dpz"]), (1650000, 1650000, 137500, 40150))
        r = podani.rows(self.F26, 9000000, 12, False)
        self.assertEqual((r["mvz"], r["vz"], r["dpz"]), (2350416, 206652, 60343))

    def test_side_activity_under_and_over_the_limit(self):
        under = podani.rows(self.F26, 117520, 12, True)
        self.assertFalse(under["dp"])
        self.assertEqual({k: under[k] for k in ("vvz", "mvz", "uvz", "poj", "pojposlev", "zal", "ned")}, {k: 0 for k in ("vvz", "mvz", "uvz", "poj", "pojposlev", "zal", "ned")})
        self.assertIsNone(under["vz"])
        at = podani.rows(self.F26, 117521, 12, True)
        self.assertTrue(at["dp"])
        self.assertEqual((at["vvz"], at["mvz"], at["poj"], at["ned"]), (64637, 64644, 18877, 18877))  # minimum 12 × 5 387
        big = podani.rows(self.F26, 200000, 12, True)
        self.assertEqual((big["vvz"], big["mvz"], big["poj"], big["vz"], big["dpz"]), (110000, 110000, 32120, 9167, 2677))

    def test_part_of_year(self):
        """Za měsíc bez činnosti se rozhodná částka i minimum krátí: 10 měsíců = 117 521 − 2 × 9 794."""
        self.assertFalse(podani.rows(self.F26, 97932, 10, True)["dp"])
        r = podani.rows(self.F26, 97933, 10, True)
        self.assertTrue(r["dp"])
        self.assertEqual((r["mesc"], r["mesp"], r["mvz"], r["vz"]), (10, 9794, 53870, 5683))  # minimum 10 × 5 387
        self.assertEqual(podani.rows(self.F25, 111736 - 6 * 9312, 6, True)["dp"], True)
        self.assertEqual(podani.rows(self.F25, 111736 - 6 * 9312 - 1, 6, True)["dp"], False)

    def test_rounding_goes_up(self):
        r = podani.rows(self.F26, 200001, 12, True)  # 110 000,55 → 110 001; × 0,292 = 32 120,29 → 32 121
        self.assertEqual((r["vvz"], r["poj"]), (110001, 32121))
        self.assertEqual(r["mesp"], 16667)  # 200 001 / 12 = 16 666,75


class XmlTests(Cssz):
    def parse(self, **kwargs):
        return ET.fromstring(self.overview(**kwargs)["xml"])

    def test_client_data_from_settings(self):
        self.prepare()
        client = self.parse().find("{*}prehledosvc/{*}client")
        self.assertEqual(client.find("{*}name").attrib, {"fir": "Jan Karel", "sur": "Novák", "tit": "Ing."})
        self.assertEqual(client.find("{*}birth").attrib, {"bno": "7203212676", "den": "1972-03-21"})
        self.assertEqual(client.find("{*}adr").attrib, {"cit": "Litoměřice", "cnt": "CZ", "num": "1868/28", "pnu": "41201", "str": "Heydukova"})
        self.assertEqual([client.find("{*}" + t).text for t in ("idds", "email", "tel", "druc")], ["rsscfmb", "jan@example.cz", "777777777", "H"])
        head = self.parse().find("{*}prehledosvc").attrib
        self.assertEqual((head["vsdp"], head["dep"], head["rok"], head["typ"], head["for"]), ("5557446701", "122", "2026", "N", "prehledosvc"))
        self.assertEqual(self.parse().find("{*}VENDOR").attrib, {"productName": "Faktury", "productVersion": "1.9.0"})
        self.assertEqual(self.parse().find("{*}prehledosvc/{*}dat").get("dre"), "2027-01-20")

    def test_side_activity_marks_reason_and_months(self):
        self.prepare(side=True, income=400000, activity_start="2026-04-01")
        client = self.parse().find("{*}prehledosvc/{*}client")
        self.assertEqual(client.find("{*}druc").text, "V")
        vedc = values(client.find("{*}vedc"))
        self.assertEqual([k for k, (text, _) in vedc.items() if text == "A"], [f"m{i}" for i in range(4, 13)] + ["ndite"])
        self.assertEqual(values(client.find("{*}hlavc"))["m13"][0], "")
        self.assertEqual(self.parse().find("{*}prehledosvc/{*}pvv/{*}mesc").attrib, {"h": "", "v": "9"})
        self.prepare(side=True, income=400000, side_reason="zamestnani")
        self.assertEqual(values(self.parse().find("{*}prehledosvc/{*}client/{*}vedc"))["zam"][0], "A")

    def test_dates_for_the_overview(self):
        """Lhůta „Měl podat na OSSZ“ podle toho, jestli se podává přiznání (příjmy nad 50 000 Kč)."""
        self.prepare(income=40000)
        prizn = self.parse().find("{*}prehledosvc/{*}prizn")
        self.assertEqual((prizn.find("{*}pov").text, prizn.find("{*}meldat").text), ("N", "2027-08-02"))
        self.prepare(income=60000)
        prizn = self.parse().find("{*}prehledosvc/{*}prizn")
        self.assertEqual((prizn.find("{*}pov").text, prizn.find("{*}meldat").text), ("A", "2027-06-03"))

    def test_preview_lists_rows_and_checks(self):
        self.prepare(side=True, income=400000)
        o = self.overview()
        rows = {r["radek"]: r["hodnota"] for r in o["radky"]}
        self.assertEqual((rows["20"], rows["21"], rows["25"], rows["32.1"], rows["34"]), (160000, 12, 88000, 25696, 25696))
        self.assertEqual(o["soubor"], "Prehled-CSSZ-2026.xml")
        self.assertTrue(any("Doplatek" in n for n in o["kontrola"]))
        self.assertLessEqual(len(o["kontrola"]), 6)

    def test_side_activity_under_the_limit_says_so(self):
        self.prepare(side=True, income=100000)
        o = self.overview()
        self.assertTrue(any("pod rozhodnou částkou" in n for n in o["kontrola"]))
        self.assertEqual({r["radek"]: r["hodnota"] for r in o["radky"]}["34"], 0)

    def test_helpful_errors(self):
        self.prepare()
        for year, text in ((2027, "ještě nevyšel"), (2024, "za roky 2025 až 2026")):
            with self.subTest(rok=year), self.assertRaisesRegex(ValueError, text):
                self.overview(year)
        self.prepare(rate=0)
        with self.assertRaisesRegex(ValueError, "skutečných výdajích"):
            self.overview()
        self.prepare(side=True, side_reason="")
        with self.assertRaisesRegex(ValueError, "důvod vedlejší činnosti"):
            self.overview()
        self.prepare(activity_start="2027-02-01")
        with self.assertRaisesRegex(ValueError, "nepodnikal"):
            self.overview()
        with db.open_data(True) as data:
            db.save_settings(data, {"birth_number": "", "ossz": "", "activity_start": ""})
        with self.assertRaisesRegex(ValueError, "rodné číslo, kód OSSZ"):
            self.overview()

    def test_name_and_street_split(self):
        self.assertEqual(podani.split_name("Jan Novák"), ("", "Jan", "Novák"))
        self.assertEqual(podani.split_name("Ing. Jana Marie Nováková, Ph.D."), ("Ing. Ph.D.", "Jana Marie", "Nováková"))
        self.assertEqual(podani.split_street("Heydukova 1868/28"), ("Heydukova", "1868/28"))
        self.assertEqual(podani.split_street("5. května 12a"), ("5. května", "12a"))
        self.assertEqual(podani.split_street("Lhota 12"), ("Lhota", "12"))
        self.assertEqual(podani.split_street("123"), ("", "123"))
        with self.assertRaises(ValueError):
            podani.split_name("Novák")
        with self.assertRaises(ValueError):
            podani.split_street("Heydukova")


class Dap(Cssz):
    """Přiznání k dani z příjmů (DPFDP7)."""
    DAP = {"tax_workplace": "2507", "nace": "901300", "obec_code": "564567"}

    def prepare(self, income=500004, side=False, rate=60, **settings):
        super().prepare(income=0, side=side, rate=rate, **{**self.DAP, **settings})
        if income:
            with db.open_data(True) as data:
                for year in (2025, 2026):
                    db.save_income(data, {"date": f"{year}-05-05", "amount": str(income), "payer": "Pořadatel"})

    def tax(self, year=2025, today=TODAY):
        with db.open_data() as data:
            return podani.dap(data, year, version="1.9.0", today=today)

    def sentences(self, **kwargs):
        return {el.tag: dict(el.attrib) for el in ET.fromstring(self.tax(**kwargs)["xml"]).find("DPFDP7")}


class DapVzorTests(Dap):
    def test_schema_accepts_the_sample_and_catches_mistakes(self):
        xml = (FIXTURES / "DPFDP7-vzor.xml").read_text(encoding="utf-8")
        self.assertEqual(validate(xml.encode(), "DPFDP7.xsd"), [])
        for old, new, expected in (('rok="2025"', "", "chybí atribut rok"), ('dokument="DP7"', 'dokument="DP6"', "má být DP7"),
                                   ('titul="Ing."', 'titul="Ing. Mgr. Bc."', "špatnou délku"),
                                   ('zdobd_od="01.01.2025"', 'zdobd_od="2025-01-01"', "nesedí na"),
                                   ('kc_zd7="200002"', 'kc_zd7="200002.5"', "moc číslic"), ('kc_zd7="200002"', 'kc_zd7=""', "není číslo"),
                                   ('m_podnik="12"', 'm_podnik="123"', "moc číslic"), ('c_nace="901300"', 'nace="901300"', "neznámý atribut"),
                                   ("<VetaB", '<VetaO kc_zd7="1" /><VetaB', "ve špatném pořadí")):
            with self.subTest(expected, zmena=new):
                self.assertIn(old, xml)
                self.assertTrue(any(expected in e for e in validate(xml.replace(old, new).encode(), "DPFDP7.xsd")))

    def test_generated_xml_equals_the_portal_sample(self):
        """Stejná osoba a příjmy jako ve vzoru: věty i všechny hodnoty vyjdou stejně. Státní občanství appka nezná."""
        self.prepare()
        sample = {el.tag: dict(el.attrib) for el in ET.parse(FIXTURES / "DPFDP7-vzor.xml").getroot().find("DPFDP7")}
        self.assertEqual(sample["VetaP"].pop("st_prislus"), "CZ")
        self.assertEqual(self.sentences(), sample)

    def test_generated_xml_matches_the_schema(self):
        for year in podani.DAP_FORMS:
            for income, settings in ((0, {}), (45000, {}), (333333, {"rate": 40}), (5000000, {}),
                                     (300000, {"side": True, "activity_start": f"{year}-03-15", "activity_end": f"{year}-11-30"}),
                                     (300000, {"street": "Lhota 12", "phone": "", "email": "", "obec_code": "", "name": "Jana Nováková"})):
                with self.subTest(rok=year, prijmy=income, **settings):
                    self.prepare(income, **settings)
                    self.assertEqual(validate(self.tax(year)["xml"], "DPFDP7.xsd"), [])
                    with db.open_data(True) as data:  # další případ začíná bez příjmů a s celým rokem
                        data["incomes"].clear()
                        db.save_settings(data, {**PERSON, "activity_start": "", "activity_end": ""})


class DapTests(Dap):
    def test_expenses_round_to_the_nearest_crown(self):
        """Kontrola na portálu chce výdaje paušálem matematicky na koruny: 300 002,40 → 300 002 a 300 000,60 → 300 001."""
        for income, expenses in ((500004, 300002), (500001, 300001)):
            self.prepare(income)
            vetat = self.sentences()["VetaT"]
            self.assertEqual((vetat["kc_prij7"], vetat["kc_vyd7"], vetat["kc_zd7p"]), (str(income), str(expenses), str(income - expenses)))
            with db.open_data(True) as data:
                data["incomes"].clear()

    def test_rows(self):
        def rows(year, base):
            return podani.dap_rows(podani.DAP_FORMS[year], {"income": base, "expenses": 0, "base": base})
        r = rows(2025, 300099)
        self.assertEqual((r["rounded"], r["exact"], r["tax"], r["after"], r["due"]), (300000, "45000.00", 45000, 14160, 14160))
        self.assertEqual(rows(2025, 205699)["after"], 0)   # 15 % z 205 600 je přesně sleva na poplatníka
        self.assertEqual(rows(2025, 205700)["after"], 15)
        # 23 % nad 36násobkem průměrné mzdy, stejná čísla prošla kontrolou na portálu (2025: 1 676 052 Kč)
        r = rows(2025, 1800000)
        self.assertEqual((r["exact"], r["tax"], r["after"]), ("279915.84", 279916, 249076))
        r = rows(2026, 1800000)
        self.assertEqual((r["exact"], r["tax"]), ("272975.04", 272976))

    def test_base_is_the_same_as_for_cssz(self):
        self.prepare(777777)
        with db.open_data() as data:
            cssz = podani.cssz(data, 2025)["radky"][0]["hodnota"]
        self.assertEqual(self.sentences()["VetaO"]["kc_zd7"], str(cssz))

    def test_part_of_year_and_address(self):
        self.prepare(300000, activity_start="2025-03-15", activity_end="2026-02-10", street="Lhota 12", title="Mgr.", phone="", obec_code="")
        s = self.sentences()
        self.assertEqual((s["VetaT"]["m_podnik"], s["VetaT"]["d_zahcin"], "d_ukoncin" in s["VetaT"]), ("10", "15.03.2025", False))
        self.assertEqual((s["VetaP"]["ulice"], s["VetaP"]["c_pop"], s["VetaP"]["titul"]), ("Lhota", "12", "Mgr."))  # titul z Nastavení má přednost
        self.assertFalse({"c_orient", "c_telef", "c_obce"} & set(s["VetaP"]))
        s = self.sentences(year=2026)["VetaT"]
        self.assertEqual((s["m_podnik"], s["d_ukoncin"], "d_zahcin" in s), ("2", "10.02.2026", False))

    def test_split_number(self):
        for number, expected in (("1868/28", ("1868", "28")), ("1868/28a", ("1868", "28a")), ("12", ("12", "")), ("12a", ("", "12a"))):
            self.assertEqual(podani.split_number(number), expected)

    def test_nace_without_leading_zero(self):
        """Číselník portálu má kódy jako čísla: 01.13 je 11300."""
        self.prepare(nace="01.13")
        self.assertEqual(self.sentences()["VetaT"]["c_nace"], "11300")

    def test_preview_and_checks(self):
        self.prepare(1000000)
        o = self.tax()
        self.assertEqual({r["radek"]: r["hodnota"] for r in o["radky"]},
                         {"101": 1000000, "102": 600000, "37": 400000, "56": 400000, "60": 60000, "64": 30840, "77": 29160, "91": 29160})
        self.assertEqual(o["soubor"], "Priznani-2025.xml")
        self.assertTrue(any("Litoměřice" in n for n in o["kontrola"]))
        self.assertFalse(any("ještě neskončil" in n for n in o["kontrola"]))
        self.assertTrue(any("od 1. 1. 2027" in n for n in self.tax(2026, today=date(2026, 12, 15))["kontrola"]))

    def test_helpful_errors(self):
        self.prepare()
        for year, text in ((2027, "ještě nevyšel"), (2024, "za roky 2025 až 2026")):
            with self.subTest(rok=year), self.assertRaisesRegex(ValueError, text):
                self.tax(year)
        self.prepare(rate=0)
        with self.assertRaisesRegex(ValueError, "skutečných výdajích"):
            self.tax()
        self.prepare(street="Velmi dlouhá ulice generála Jana Nepomuka Nováka 12")
        with self.assertRaisesRegex(ValueError, "Ulice v Nastavení zkrať"):
            self.tax()
        with db.open_data(True) as data:
            db.save_settings(data, {"birth_number": "", "tax_workplace": "", "nace": "", "ossz": ""})
        with self.assertRaisesRegex(ValueError, r"rodné číslo, územní pracoviště finančního úřadu, kód činnosti \(NACE\)\."):
            self.tax()


class CodebookTests(unittest.TestCase):
    def test_tax_offices(self):
        self.assertEqual(len(ciselniky.TAX_OFFICES), 14)
        self.assertEqual(len(ciselniky.WORKPLACES), sum(len(p) for _, p in ciselniky.TAX_OFFICES.values()))  # kódy se neopakují
        self.assertTrue(all(re.fullmatch(r"[0-9]{4}", code) for code in ciselniky.WORKPLACES))
        self.assertEqual(ciselniky.workplace_name("2507"), "Finanční úřad pro Ústecký kraj, Litoměřice")


class FormsTableTests(unittest.TestCase):
    def test_table_matches_the_schemas(self):
        for year, form in podani.CSSZ_FORMS.items():
            xsd = ET.parse(FIXTURES / f"OSVC{year % 100}.xsd").getroot()
            self.assertEqual(form["ns"], xsd.get("targetNamespace"))
            self.assertEqual(form["ns"], ET.parse(FIXTURES / f"OSVC{year % 100}-vzor.xml").getroot().tag[1:-5])
        self.assertEqual(max(podani.CSSZ_FORMS), 2026)
        self.assertEqual(dane.deadline(2026)[1].isoformat(), "2027-05-03")  # lhůta přiznání, na kterou se váže „meldat“
        self.assertEqual(podani.CSSZ_FORMS[2026]["due"]["jinak"], "2027-05-03")
        self.assertEqual(podani.CSSZ_FORMS[2025]["due"]["jinak"], dane.deadline(2025)[1].isoformat())


if __name__ == "__main__":
    unittest.main()
