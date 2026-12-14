# Návrh: export XML pro daňové přiznání a přehled ČSSZ

Stav 14. 12. 2026, zatím neimplementováno. Faktury by připravily XML soubor, který si uživatel sám nahraje a odešle. Appka nic nepodává.

## Jaké formuláře platí

| | za rok 2025 | za rok 2026 (podává se v roce 2027) |
|---|---|---|
| Finanční správa, přiznání DPFO | `DPFDP7` („od roku 2024 včetně“, tiskopis MFin 5405 vzor 29), XSD `https://adisspr.mfcr.cz/adis/jepo/schema/dpfdp7_epo2.xsd` | Zatím nic nového. Kontrola v `DPFDP7` dnes pustí jen rok 2024 nebo 2025. Pro rok 2026 se odemkne nebo vyjde nová verze, nejspíš k 1. 1. 2027. Od 1. 1. 2026 platí nový číselník činností (OKEČ/NACE). |
| ČSSZ, přehled OSVČ | `OSVC25`, namespace `http://schemas.cssz.cz/OSVC2025`, verze 1.0 (XSD, vzorové XML, datová věta, zadání pro programátory) | `OSVC26` ještě nevyšlo, stránka ČSSZ má roky 2010 až 2025. Každý rok je nové schéma. |

Kanály podání:
- **Finanční správa:** v portálu MOJE daně jde písemnost nahrát ze souboru, zkontrolovat a odeslat (přes identitu občana nebo datovou schránku). Zdarma.
- **ČSSZ:** XML podle schématu je e-podání pro kanály ISDS (datová zpráva do schránky ČSSZ s XML v příloze) a VREP (potřebuje certifikát). ePortál ČSSZ má vlastní interaktivní formulář. Jestli umí načíst XML, se mi ověřit nepodařilo, a ověřit se to musí před implementací. Zdarma jde určitě datová schránka (OSVČ ji má ze zákona).

## Termíny (z oficiálních stránek)

- **Přiznání za 2025** (Finanční správa): na papíře do 1. 4. 2026, elektronicky do 4. 5. 2026, přes poradce do 1. 7. 2026. Sedí s `dane.py`.
- **Přehled ČSSZ za 2025**, pokyny k vyplnění: do 4. 5. 2026, když bylo přiznání podané do 1. 4. Do 2. 6. 2026, když bylo podané elektronicky po 1. 4. Do 3. 8. 2026 přes poradce. Do 31. 7. 2026, když se přiznání nepodává. Rozpor: *Zadání pro programátory* od ČSSZ uvádí místo 2. 6. datum 1. 6. 2026.
- **Za 2026** podle stejného pravidla: přiznání na papíře do 1. 4. 2027, elektronicky do 3. 5. 2027 (1. 5. je sobota). Přehled ČSSZ do měsíce po lhůtě přiznání. Oficiální termíny na rok 2027 zatím nevyšly, appka by je měla brát z pokynů, až vyjdou, a ne je odvozovat.

## Co appka vyplní, co doplní uživatel, co chybí

Společný základ obou formulářů: **dílčí základ daně § 7 v celých korunách** (přiznání ř. 113 → ř. 37, přehled ČSSZ ř. 20 `pvv/@pri`). Musí v obou vyjít stejně, proto ho spočítá jedno místo: příjmy zaokrouhlené na koruny minus paušál.

### Přehled ČSSZ (`OSVC`)

| Vyplní appka | Doplní uživatel (nové údaje v Nastavení) | Appka nemá |
|---|---|---|
| rok, typ N (řádný) | rodné číslo (`birth/@bno`, datum narození se odvodí) | zaplacené zálohy na DP (ř. 33), u vedlejší činnosti pod limitem 0 |
| jméno, adresa, e-mail, telefon z údajů dodavatele (ulici a číslo je potřeba rozdělit) | kód OSSZ (`@dep`), variabilní symbol OSVČ (`@vsdp`) | odčitatelné měsíce (nemoc, PPM) |
| druh činnosti H/V (`druc`) podle „vedlejší činnost“ | měsíce výkonu (`hlavc`/`vedc` m1–m13), výchozí celý rok | vyměřovací základ ze zaměstnání (ř. 29) |
| ř. 20 daňový základ, ř. 25 vypočtený VZ (55 %), ř. 27, 28, 31, ř. 32 pojistné, ř. 34 doplatek | důvod vedlejší činnosti (student = `ndite`, zaměstnání = `zam`), ID datové schránky | slevy pro pracující důchodce |
| ř. 39 povinnost podat přiznání, ř. 40 podáno elektronicky po 1. 4. | účet pro přeplatek (předvyplní se z účtu dodavatele) | |

### Přiznání DPFO (`DPFDP7`)

| Vyplní appka | Doplní uživatel | Appka nemá |
|---|---|---|
| věta T (příloha 1): příjmy § 7, výdaje paušálem, sazba, `vyd7proc=A`, dílčí základ | rodné číslo / DIČ, finanční úřad a územní pracoviště (číselník UFO) | jiné příjmy: zaměstnání a brigády § 6 (příjmy, sražené zálohy, potvrzení), § 8, § 9, § 10 |
| věta O: ř. 37, 41, 42; věta S: základ zaokrouhlený na stovky, daň 15 % | kód činnosti NACE (číselník OKEČ, od 2026 nový), počet měsíců podnikání | zaplacené zálohy na daň (ř. 84) |
| věta D: rok, období, typ B, sleva na poplatníka 30 840 Kč, výsledná daň | kód obce (číselník obcí), titul | slevy a zvýhodnění (děti, manžel, ZTP, od 2027 student), nezdanitelné části (dary, penzijko, životko) |
| věta P: jméno, adresa, e-mail, telefon z údajů dodavatele | | skutečné výdaje: appka je nevede, export by šel jen s paušálem, nebo by uživatel zadal výdaje ručně |

## Mezery ve výpočtu, které testy odhalily nebo ukázaly

- **Část roku:** rozhodná částka se snižuje za každý měsíc, kdy se činnost nevykonávala (2025: o 9 312 Kč za měsíc). `yearlyDues` počítá vždy s celým rokem, takže kdo začal podnikat v průběhu roku, dozví se o sociálním pojištění pozdě. Pro přehled ČSSZ to bude potřeba stejně (měsíce výkonu).
- **Minimální vyměřovací základ u vedlejší činnosti** (2025: 61 464 Kč) je o pár korun vyšší než 55 % rozhodné částky (61 454,80 Kč). Těsně nad hranicí tak appka ukáže pojistné asi o 3 Kč nižší. Prakticky nevadí, ale export musí počítat přesně podle řádků přehledu.
- **Hranice rozhodné částky:** appka počítá se sociálním pojištěním až o 2 Kč příjmů dřív, než zisk rozhodnou částku skutečně dosáhne (záleží na zaokrouhlení výdajů). Pro varování je to v pořádku. Export použije celé koruny podle přiznání.

## Jak to zapadne do appky

- **Výpočet a XML v Pythonu**, nový modul `podani.py` (jen `xml.etree.ElementTree` ze standardní knihovny). Má vlastní výpočet po řádcích formuláře, protože ten je podrobnější než `yearlyDues` (minima, měsíce, celé koruny). Křížový test přes `tests/test_dane_js.py` ohlídá, že se s `yearlyDues` shoduje na společných případech.
- **API:** `GET /api/podani/cssz?rok=2026` a `GET /api/podani/dap?rok=2026` vrátí XML ke stažení (`Content-Disposition`), `?nahled=1` vrátí JSON s čísly řádků pro kontrolu.
- **Nastavení → nový oddíl „Údaje pro podání“:** rodné číslo, OSSZ, VS OSVČ, finanční úřad, NACE, ID datové schránky, důvod vedlejší činnosti. Ukládá se do `data/faktury.json` (mimo git; pozor, záloha na iCloud ho obsahuje taky). Číselníky (OSSZ, FÚ, NACE) jako malé výběry, nebo pole na kód s odkazem na číselník.
- **Přehled:** v připomínce přiznání (`taxReturnAlert`) přibudou tlačítka „XML pro finanční úřad“ a „XML pro ČSSZ“. Vedle nich bude krátký seznam, co v portálu ještě zkontrolovat nebo doplnit (jiné příjmy, zálohy), a odkazy na MOJE daně a ePortál ČSSZ. Texty česky a tykáním, například „Stáhni XML a nahraj ho v portálu MOJE daně přes Podání ze souboru.“
- **Schémata:** XSD se do appky nepřibalují. Pro testy by šlo do `tests/fixtures/` dát XSD ČSSZ (17 kB) a kontrolovat jména elementů a atributů vlastní malou kontrolou (validátor XSD ve standardní knihovně není). Opravdovou kontrolu udělá portál (MOJE daně má „Kontrolu písemnosti“).
- **Rok formuláře:** podporovaný rok a verzi schématu drží appka v tabulce jako `SOCIAL_LIMITS`. Pro rok, který tabulka nezná, tlačítko řekne, že formulář na ten rok ještě nevyšel.

## Odhad a pořadí

1. **Společný základ** (asi 0,5 dne): oddíl „Údaje pro podání“ v Nastavení, výpočet dílčího základu v celých korunách, výpočet měsíců výkonu. Opraví i první mezeru výše.
2. **Přehled ČSSZ** (asi 1 den): `podani.py` pro `OSVC25`, test proti vzorovému XML od ČSSZ, tlačítko v Přehledu. Na `OSVC26` se přepne, až vyjde (obvykle prosinec až leden). Předtím ověřit, jestli ePortál XML načte, jinak návod přes datovou schránku.
3. **Přiznání DPFO** (asi 1,5 až 2 dny): víc vět a číselníků, kontroly EPO, vyzkoušet „Kontrolu písemnosti“ v MOJE daně se smyšlenými údaji.

Souhlasím s tipem začít přehledem ČSSZ: je menší a nepotřebuje číselníky kromě OSSZ. Jen ř. 20 je dílčí základ z přiznání, proto krok 1 počítá základ jednou pro oba formuláře.
