"""Testy výpočtu daně a pojistného (funkce yearlyDues ve static/app.js).

Výpočet je v JavaScriptu, protože ho dělá prohlížeč. Test z app.js vyřízne jen potřebné konstanty
a funkce a spustí je v JavaScriptCore, který je na každém Macu (`osascript -l JavaScript`, stejný
engine jako okno Faktur). Mimo Mac použije Node.js, když je nainstalovaný, jinak se testy přeskočí.
Celá app.js se nespouští, protože hned při načtení sahá na stránku (document, fetch).
"""
import json
import re
import shutil
import subprocess
import sys
import unittest
from fractions import Fraction
from math import ceil, floor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dane  # noqa: E402
import podani  # noqa: E402

APP_JS = Path(__file__).resolve().parent.parent / "static" / "app.js"
NEEDED = ("EXPENSE_CAPS", "SOCIAL_LIMITS", "TAX_RATE", "TAX_CREDIT", "HEALTH_RATE", "SOCIAL_RATE",
          "SOCIAL_BASE", "round2", "ceilKc", "socialMaxIncome", "yearlyDues", "activityMonths", "sideLimit")


def js_runner():
    if sys.platform == "darwin" and shutil.which("osascript"):
        return ["osascript", "-l", "JavaScript", "-e"]
    if shutil.which("node"):
        return ["node", "-p"]
    return None


RUNNER = js_runner()


def extract(src, name):
    """Definice `const NAME = …;` nebo `function name(…) { … }` z app.js (styl souboru: funkce končí `}` na začátku řádku)."""
    m = re.search(rf"^(const|function) {name}\b", src, re.M)
    if not m:
        raise AssertionError(f"{name} v app.js chybí")
    lines = []
    for line in src[m.start():].splitlines():
        lines.append(line)
        if (m.group(1) == "function" and line == "}") or (m.group(1) == "const" and re.search(r";\s*(//.*)?$", line)):
            return "\n".join(lines)
    raise AssertionError(f"konec definice {name} nenalezen")


def run_js(expr):
    """Vyhodnotí výraz nad vyříznutými definicemi z app.js a vrátí výsledek JSON.stringify."""
    src = APP_JS.read_text(encoding="utf-8")
    script = "\n".join(extract(src, n) for n in NEEDED) + f"\nJSON.stringify({expr})"
    out = subprocess.run(RUNNER + [script], capture_output=True, text=True, timeout=60, check=True)
    return json.loads(out.stdout)


def dues(cases):
    """cases: [(přijato, paušál %, rozhodná částka)] → výsledky yearlyDues ve stejném pořadí (jedno spuštění JS)."""
    return run_js(f"{json.dumps(cases)}.map(([r, rate, limit]) => yearlyDues(r, rate, limit))")


# Rozhodné částky pro vedlejší činnost (ČSSZ) a sleva na poplatníka, se kterými testy počítají.
LIMITS = {2025: 111736, 2026: 117521, 2027: 123992}
L2026 = LIMITS[2026]


@unittest.skipIf(RUNNER is None, "chybí JavaScript (osascript na Macu nebo node)")
class YearlyDuesTests(unittest.TestCase):
    def check(self, cases):
        """cases: [((přijato, paušál, limit), {očekávané hodnoty})]."""
        results = dues([args for args, _ in cases])
        for (args, expected), got in zip(cases, results):
            with self.subTest(prijato=args[0], pausal=args[1], limit=args[2]):
                self.assertEqual({k: got[k] for k in expected}, expected)

    def test_constants(self):
        got = run_js("{ limits: SOCIAL_LIMITS, credit: TAX_CREDIT, caps: EXPENSE_CAPS, rates: [TAX_RATE, HEALTH_RATE, SOCIAL_RATE, SOCIAL_BASE] }")
        self.assertEqual({int(k): v for k, v in got["limits"].items()}, LIMITS)
        self.assertEqual(got["credit"], 30840)
        self.assertEqual(got["caps"], {"40": 800000, "60": 1200000, "80": 1600000})
        self.assertEqual(got["rates"], [15, 13.5, 29.2, 55])

    def test_flat_rate_expenses(self):
        """Paušály 80, 60 a 40 %, vedlejší činnost nad rozhodnou částkou za rok 2026."""
        self.check([
            # 60 %: zisk 120 000, daň 18 000 pokryje sleva; zdravotní 13,5 % ze 60 000; sociální 29,2 % ze 66 000
            ((300000, 60, L2026), {"profit": 120000, "base": 120000, "tax": 0, "health": 8100, "social": 19272, "over": True}),
            # 80 %: zisk 200 000, daň 30 000 pořád pod slevou
            ((1000000, 80, L2026), {"profit": 200000, "tax": 0, "health": 13500, "social": 32120, "over": True}),
            # 40 %: zisk 300 000, daň 45 000 − 30 840
            ((500000, 40, L2026), {"profit": 300000, "tax": 14160, "health": 20250, "social": 48180, "over": True}),
        ])

    def test_expense_caps(self):
        """Paušál má roční strop: 60 % nejvýš 1 200 000 Kč, 80 % nejvýš 1 600 000 Kč."""
        self.check([
            ((2500000, 60, L2026), {"profit": 1300000, "tax": 164160, "health": 87750, "social": 208780}),
            ((2100000, 80, L2026), {"profit": 500000, "tax": 44160, "health": 33750, "social": 80300}),
            ((2000000, 40, L2026), {"profit": 1200000, "tax": 149160}),
        ])

    def test_actual_expenses_count_as_zero(self):
        """„Skutečné výdaje“ (paušál 0): appka výdaje nezná, takže počítá ze všech příjmů (horní odhad)."""
        self.check([
            ((250000, 0, L2026), {"profit": 250000, "tax": 6660, "health": 16875, "social": 40150, "over": True}),
            ((L2026 - 1, 0, L2026), {"profit": L2026 - 1, "social": 0, "over": False}),
            ((L2026, 0, L2026), {"profit": L2026, "over": True}),
        ])

    def test_rounding(self):
        """Základ daně dolů na stovky, daň a pojistné na koruny nahoru, vyměřovací základ na koruny nahoru."""
        self.check([
            # zisk 240 000,60 → základ 240 000; zdravotní 16 200,04 → 16 201; VZ 132 000,33 → 132 001 → 38 544,29 → 38 545
            ((400001, 40, L2026), {"profit": 240000.6, "base": 240000, "tax": 5160, "health": 16201, "social": 38545}),
            # sleva na poplatníka pokryje daň přesně do základu 205 600 Kč
            ((514000, 60, 0), {"profit": 205600, "tax": 0}),
            ((514250, 60, 0), {"profit": 205700, "tax": 15}),
        ])

    def test_main_activity_and_nothing(self):
        """Bez rozhodné částky (hlavní činnost) appka sociální pojištění nepočítá; bez příjmů je všechno 0."""
        self.check([
            ((1000000, 60, 0), {"profit": 400000, "tax": 29160, "health": 27000, "social": 0, "over": False}),
            ((0, 60, L2026), {"profit": 0, "base": 0, "tax": 0, "health": 0, "social": 0, "over": False}),
        ])

    def test_social_limit_side_activity(self):
        """Sociální pojištění u vedlejší činnosti 2025–2027: platí se, když zisk dosáhne rozhodné částky.
        Přímo pod hranicí (zisk nejvýš rozhodná částka − 1 Kč) se neplatí, od zisku rovného rozhodné
        částce ano. Mezi tím je pásmo do 2 Kč příjmů, kde rozhoduje zaokrouhlení výdajů v přiznání;
        appka v něm varuje raději dřív (počítá s pojištěním)."""
        cases, expected = [], []
        for year, limit in LIMITS.items():
            for rate in (0, 40, 60, 80):
                share = 1 - Fraction(rate, 100)
                below = floor((limit - 1) / share)  # nejvyšší příjem se ziskem <= limit − 1
                at = ceil(limit / share)  # nejnižší příjem se ziskem >= limit
                cases += [(below, rate, limit), (at, rate, limit)]
                expected += [(year, rate, below, False), (year, rate, at, True)]
        for (year, rate, received, over), got in zip(expected, dues(cases)):
            with self.subTest(rok=year, pausal=rate, prijato=received):
                self.assertEqual(got["over"], over)
                self.assertEqual(got["social"] > 0, over)
        # příklad za rok 2026 při 60 %: do 293 800 Kč příjmů se neplatí, od 293 803 Kč ano
        self.assertEqual(floor(Fraction(L2026 - 1) / Fraction(2, 5)), 293800)
        self.assertEqual(ceil(Fraction(L2026) / Fraction(2, 5)), 293803)


@unittest.skipIf(RUNNER is None, "chybí JavaScript (osascript na Macu nebo node)")
class PartOfYearTests(unittest.TestCase):
    """Podnikání jen část roku: měsíce a zkrácená rozhodná částka (activityMonths a sideLimit v app.js)."""

    def js(self, cases):
        """cases: [(nastavení, rok)] → [{months, limit}] (jedno spuštění JS)."""
        return run_js(f"{json.dumps(cases)}.map(([s, y]) => ({{ months: activityMonths(s, y), limit: sideLimit(s, y) }}))")

    def test_limit_is_cut_by_a_twelfth_per_missing_month(self):
        side = {"side_activity": True}
        cases = [
            (side, 2025), ({**side, "activity_start": "2025-07-01"}, 2025), ({**side, "activity_end": "2025-06-30"}, 2025),
            ({**side, "activity_start": "2026-03-10"}, 2026), ({**side, "activity_start": "2025-05-01", "activity_end": "2026-02-28"}, 2026),
            ({**side, "activity_start": "2026-12-31"}, 2026), ({**side, "activity_start": "2027-01-01"}, 2026),
            ({"side_activity": False}, 2026), (side, 2030),
        ]
        expected = [
            (12, 111736), (6, 111736 - 6 * 9312), (6, 111736 - 6 * 9312),  # 9 312 = 111 736 / 12 nahoru
            (10, L2026 - 2 * 9794), (2, L2026 - 10 * 9794),
            (1, L2026 - 11 * 9794), (0, L2026 - 11 * 9794),  # bez měsíců se počítá aspoň jeden
            (12, 0), (12, 0),  # hlavní činnost a rok bez známé rozhodné částky se nehlídají
        ]
        for (settings, year), (months, limit), got in zip(cases, expected, self.js(cases)):
            with self.subTest(settings=settings, rok=year):
                self.assertEqual((got["months"], got["limit"]), (months, limit))

    def test_months_match_dane_py(self):
        """Měsíce počítá i Python (dane.py) pro přehled ČSSZ, obě strany musí vyjít stejně."""
        import dane
        settings = [{}, {"activity_start": "2026-03-10"}, {"activity_end": "2025-05-01"}, {"activity_start": "2025-02-01", "activity_end": "2026-11-30"},
                    {"activity_start": "2027-01-01"}, {"activity_end": "2026-01-31"}, {"activity_start": "2026-06-15", "activity_end": "2026-06-15"}]
        cases = [(s, y) for s in settings for y in (2025, 2026, 2027)]
        for (s, y), got in zip(cases, self.js(cases)):
            with self.subTest(settings=s, rok=y):
                self.assertEqual(got["months"], len(dane.activity_months(s, y)))

    def test_shorter_year_pays_social_insurance_sooner(self):
        """Kdo začal podnikat v březnu 2026, překročí zkrácenou částku 97 933 Kč, ne 117 521 Kč."""
        settings = {"side_activity": True, "activity_start": "2026-03-01"}
        limit = run_js(f"sideLimit({json.dumps(settings)}, 2026)")
        short, full = dues([(97933 / 0.4, 60, limit), (97933 / 0.4, 60, L2026)])  # 60 % paušál → zisk 97 933 Kč
        self.assertTrue(short["over"])
        self.assertFalse(full["over"])


@unittest.skipIf(RUNNER is None, "chybí JavaScript (osascript na Macu nebo node)")
class CrossCheckTests(unittest.TestCase):
    """Přehled pro ČSSZ (podani.py) a karta v Přehledu (yearlyDues) počítají sociální pojištění dvakrát. Musí vyjít stejně."""

    def test_constants_match(self):
        got = run_js("{ limits: SOCIAL_LIMITS, caps: EXPENSE_CAPS, rates: [SOCIAL_RATE, SOCIAL_BASE] }")
        for year, form in podani.CSSZ_FORMS.items():
            self.assertEqual(form["limit"], got["limits"][str(year)])
        self.assertEqual({int(k): v for k, v in got["caps"].items()}, dane.EXPENSE_CAPS)
        self.assertEqual((podani.DP_RATE / 10, podani.VZ_RATE), tuple(got["rates"]))
        self.assertEqual(run_js("[TAX_RATE, TAX_CREDIT]"), [podani.TAX_RATE, podani.DAP_FORMS[2026]["credit"]])

    def test_tax_matches_yearly_dues(self):
        """Daň v přiznání (ř. 91) a v Přehledu vyjde stejně, dokud je základ pod hranicí pro 23 % (tu yearlyDues nezná)."""
        incomes = list(range(0, 2_400_000, 5 * 7919))  # násobky pěti: paušál 60 % dá celé koruny
        js = run_js(f"{json.dumps(incomes)}.map(i => yearlyDues(i, 60, null).tax)")
        for year, form in podani.DAP_FORMS.items():
            for income, tax in zip(incomes, js):
                expenses = min(income * 60 // 100, dane.EXPENSE_CAPS[60])
                base = {"income": income, "expenses": expenses, "base": income - expenses}
                with self.subTest(rok=year, prijmy=income):
                    self.assertEqual(podani.dap_rows(form, base)["due"], tax)

    def test_social_insurance_matches_yearly_dues(self):
        """Vedlejší činnost: totéž, kdy pojištění vzniká, a stejná výše pojistného. Základ i příjmy jsou v celých korunách
        (paušál 60 % z násobku pěti dá celé koruny), takže zaokrouhlení nemá kde rozejít."""
        side = {"side_activity": True}
        cases = []  # (rok, nastavení, základ)
        for year in podani.CSSZ_FORMS:
            limit = podani.CSSZ_FORMS[year]["limit"]
            for settings in (side, {**side, "activity_start": f"{year}-04-01"}, {**side, "activity_start": f"{year}-08-01", "activity_end": f"{year}-11-30"}):
                short = limit - -(-limit // 12) * (12 - len(dane.activity_months(settings, year)))
                even = short + short % 2  # sudý základ = celé příjmy i paušál (jinak by rozhodlo zaokrouhlení, viz test_social_limit_side_activity)
                for base in (even - 2, even, even + 2, 2 * even, 5 * even):
                    cases.append((year, settings, base))
        js = run_js(f"{json.dumps([(s, y, b) for y, s, b in cases])}.map(([s, y, b]) => yearlyDues(b / 0.4, 60, sideLimit(s, y)))")
        for (year, settings, base), got in zip(cases, js):
            with self.subTest(rok=year, nastaveni=settings, zaklad=base):
                form = podani.CSSZ_FORMS[year]
                r = podani.rows(form, base, len(dane.activity_months(settings, year)), True)
                self.assertEqual(r["dp"], got["over"])
                self.assertEqual(got["profit"], base)
                if r["dp"]:
                    minimum = form["min_side"] * len(dane.activity_months(settings, year))
                    if r["vvz"] >= minimum:
                        self.assertEqual(r["poj"], got["social"])
                    else:  # known gap: yearlyDues ignores the minimum assessment base (docs/podani-navrh.md)
                        self.assertGreater(r["poj"], got["social"])
                        self.assertLessEqual(r["poj"] - got["social"], 3)
                else:
                    self.assertEqual((r["poj"], got["social"]), (0, 0))


class ExtractTests(unittest.TestCase):
    def test_extract_stops_at_end_of_definition(self):
        src = "const A = { x: 1 }; // pozn.\nconst B = 2;\nfunction f(a) {\n  if (a) {\n    return 1;\n  }\n}\nconst C = 3;\n"
        self.assertEqual(extract(src, "A"), "const A = { x: 1 }; // pozn.")
        self.assertEqual(extract(src, "f"), "function f(a) {\n  if (a) {\n    return 1;\n  }\n}")


if __name__ == "__main__":
    unittest.main()
