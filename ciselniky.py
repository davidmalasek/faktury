"""Finanční úřady a jejich územní pracoviště (číselníky „ufo“ a „pracufo“ Finanční správy, stav 15. 12. 2026).
Aktuální číselník: https://mojedane.gov.cz/dpr/epo_ciselnik?C=pracufo (a C=ufo). Mění se výjimečně."""

# kód finančního úřadu: (název, {kód územního pracoviště: název})
TAX_OFFICES = {
    451: ("Finanční úřad pro hlavní město Prahu", {
        "2001": "Praha 1", "2002": "Praha 2", "2003": "Praha 3", "2004": "Praha 4", "2005": "Praha 5", "2006": "Praha 6",
        "2007": "Praha 7", "2008": "Praha 8", "2009": "Praha 9", "2010": "Praha 10", "2011": "Praha-Jižní Město",
        "2012": "Praha-Modřany",
    }),
    452: ("Finanční úřad pro Středočeský kraj", {
        "2101": "Praha-východ", "2102": "Praha-západ", "2103": "Benešov", "2104": "Beroun",
        "2105": "Brandýs nad Labem-Stará Boleslav", "2106": "Čáslav", "2109": "Hořovice", "2110": "Kladno", "2111": "Kolín",
        "2112": "Kralupy nad Vltavou", "2113": "Kutná Hora", "2114": "Mělník", "2115": "Mladá Boleslav", "2118": "Nymburk",
        "2119": "Poděbrady", "2120": "Příbram", "2121": "Rakovník", "2122": "Říčany", "2124": "Slaný", "2125": "Vlašim",
    }),
    453: ("Finanční úřad pro Jihočeský kraj", {
        "2201": "České Budějovice", "2203": "Český Krumlov", "2205": "Jindřichův Hradec", "2208": "Písek",
        "2209": "Prachatice", "2211": "Strakonice", "2212": "Tábor",
    }),
    454: ("Finanční úřad pro Plzeňský kraj", {
        "2301": "Plzeň", "2302": "Plzeň-sever", "2303": "Plzeň-jih", "2305": "Domažlice", "2308": "Klatovy",
        "2312": "Rokycany", "2313": "Tachov",
    }),
    455: ("Finanční úřad pro Karlovarský kraj", {
        "2401": "Karlovy Vary", "2403": "Cheb", "2407": "Sokolov",
    }),
    456: ("Finanční úřad pro Ústecký kraj", {
        "2501": "Ústí nad Labem", "2503": "Děčín", "2504": "Chomutov", "2505": "Kadaň", "2507": "Litoměřice",
        "2509": "Louny", "2510": "Most", "2512": "Roudnice nad Labem", "2513": "Rumburk", "2514": "Teplice", "2515": "Žatec",
    }),
    457: ("Finanční úřad pro Liberecký kraj", {
        "2601": "Liberec", "2602": "Česká Lípa", "2604": "Jablonec nad Nisou", "2607": "Semily", "2609": "Turnov",
    }),
    458: ("Finanční úřad pro Královéhradecký kraj", {
        "2701": "Hradec Králové", "2707": "Jičín", "2709": "Náchod", "2712": "Rychnov nad Kněžnou", "2713": "Trutnov",
    }),
    459: ("Finanční úřad pro Pardubický kraj", {
        "2801": "Pardubice", "2804": "Chrudim", "2808": "Svitavy", "2809": "Ústí nad Orlicí", "2810": "Vysoké Mýto",
        "2811": "Žamberk",
    }),
    460: ("Finanční úřad pro Kraj Vysočina", {
        "2901": "Jihlava", "2903": "Havlíčkův Brod", "2910": "Pelhřimov", "2912": "Třebíč", "2913": "Velké Meziříčí",
        "2914": "Žďár nad Sázavou",
    }),
    461: ("Finanční úřad pro Jihomoravský kraj", {
        "3001": "Brno I", "3002": "Brno II", "3003": "Brno III", "3004": "Brno IV", "3005": "Brno-venkov", "3006": "Blansko",
        "3007": "Boskovice", "3008": "Břeclav", "3010": "Hodonín", "3011": "Hustopeče", "3013": "Kyjov",
        "3018": "Veselí nad Moravou", "3019": "Vyškov", "3020": "Znojmo",
    }),
    462: ("Finanční úřad pro Olomoucký kraj", {
        "3101": "Olomouc", "3102": "Hranice", "3103": "Jeseník", "3106": "Prostějov", "3107": "Přerov", "3108": "Šternberk",
        "3109": "Šumperk", "3110": "Zábřeh",
    }),
    463: ("Finanční úřad pro Moravskoslezský kraj", {
        "3201": "Ostrava I", "3202": "Ostrava II", "3203": "Ostrava III", "3205": "Bruntál", "3207": "Frýdek-Místek",
        "3210": "Havířov", "3212": "Karviná", "3213": "Kopřivnice", "3214": "Krnov", "3215": "Nový Jičín", "3216": "Opava",
        "3218": "Třinec",
    }),
    464: ("Finanční úřad pro Zlínský kraj", {
        "3301": "Zlín", "3304": "Kroměříž", "3306": "Otrokovice", "3307": "Rožnov pod Radhoštěm", "3308": "Uherský Brod",
        "3309": "Uherské Hradiště", "3310": "Valašské Meziříčí", "3312": "Vsetín",
    }),
}
WORKPLACES = {code: office for office, (_, places) in TAX_OFFICES.items() for code in places}


def workplaces():
    """Seznam pro výběr v Nastavení: [{"urad": …, "pracoviste": [[kód, název], …]}, …]."""
    return [{"urad": name, "pracoviste": [list(item) for item in places.items()]} for name, places in TAX_OFFICES.values()]


def workplace_name(code):
    """„Finanční úřad pro Ústecký kraj, Litoměřice“"""
    name, places = TAX_OFFICES[WORKPLACES[code]]
    return f"{name}, {places[code]}"
