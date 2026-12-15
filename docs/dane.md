# Jak Faktury počítají daň a pojištění

Přehled ukazuje, kolik za vybraný rok zaplatíš v dalším roce: daň z příjmů a u vedlejší činnosti i zdravotní a sociální pojištění (částka může vyjít i 0 Kč).
Zisk se počítá jako přijaté platby (včetně příjmů bez faktury) minus výdajový paušál. Paušál se nastavuje v Nastavení.
Přijaté platby za rok ukazuje nahoře v Přehledu číslo **Příjmy**: zaplacené faktury podle data zaplacení a příjmy bez faktury. **Vyfakturováno** vedle něj počítá jen faktury podle data vystavení, takže faktura z prosince zaplacená v lednu je ve vyfakturovaném za starý rok a v příjmech za nový.

- **Daň:** 15 % ze zisku zaokrouhleného dolů na stovky minus sleva na poplatníka (30 840 Kč). Platí se v termínu daňového přiznání.
- **Zdravotní pojištění:** 13,5 % z poloviny zisku. Při studiu nebo zaměstnání se od roku 2026 neplatí zálohy a celé pojistné se doplácí do 8 dnů po podání přehledu.
- **Sociální pojištění:** 29,2 % z 55 % zisku, ale jen když zisk za rok dosáhne rozhodné částky (2025: 111 736 Kč, 2026: 117 521 Kč, 2027: 123 992 Kč). Měřák v kartě hlídá, kolik ještě můžeš přijmout, a počítá i s paušálem (při 60 % je to v roce 2026 víc než 293 800 Kč přijatých plateb). Pojistné se doplácí do 8 dnů po podání přehledu a po překročení se od té doby platí i měsíční zálohy.
- **DPH:** když obrat za kalendářní rok přesáhne 2 000 000 Kč, budeš plátce od 1. 1. dalšího roku. Nad 2 536 500 Kč hned ode dne po překročení.

Počítá se jen s příjmy z podnikání. Jiné příjmy (třeba brigáda), skutečné výdaje a sazba daně 23 % pro velmi vysoké příjmy se nezohledňují.

> Částky jsou orientační a platí pro roky 2025 až 2027. Daňové přiznání a přehled pro ČSSZ appka jen připraví (viz níže) a nenahrazuje účetní ani daňového poradce.

## Upozornění na limity

U DPH, sociálního pojištění a hranice, kterou ještě pokryje sleva na dani, appka ukazuje ✅ / ⚠️ (od 75 %) / 🔴 (od 90 %, po překročení nebo když by limit přetáhly čekající platby).
Upozornění jsou nahoře v Přehledu (za letošek), v měřácích a ve formuláři faktury i příjmu, když by částka limit přetáhla.

## Připomínka daňového přiznání

Od 1. ledna je nahoře v Přehledu, do kdy podat přiznání za minulý rok. Lhůta platí každý rok stejně: elektronicky do 1. 5. (OSVČ má datovou schránku, takže podává elektronicky), a když připadne na víkend nebo svátek, posune se na nejbližší pracovní den. Ve stejné lhůtě se platí daň.
Měsíc před termínem se připomínka zbarví oranžově, týden před ním červeně. Tlačítkem **Hotovo** ji odklikneš (v Nastavení → Podnikání jde vrátit). Ukáže se jen za rok, ve kterém máš nějakou fakturu nebo příjem, a neodkliknutá zmizí 60 dní po termínu. Pak zmizí i zaškrtávátko v Nastavení a místo něj je tam jen, za jaký rok přijde další připomínka.

## Podnikání jen část roku

Když jsi nepodnikal celý rok, vyplň v Nastavení → Údaje pro podání, od kdy do kdy podnikáš. Rozhodná částka pro sociální pojištění se pak zkrátí o dvanáctinu (zaokrouhlenou nahoru) za každý měsíc bez činnosti, stejně jako v přehledu ČSSZ. Například při začátku v březnu 2026 je limit 117 521 − 2 × 9 794 = 97 933 Kč. Bez vyplněných dat se počítá celý rok.

## Daňové přiznání

V připomínce přiznání (od ledna) je tlačítko **XML pro finanční úřad**. Faktury z tvých příjmů a výdajového paušálu připraví soubor XML s přiznáním k dani z příjmů a ukážou hlavní čísla i to, co ještě doplnit. Nic neodesílají, přiznání odešleš sám.
Potřebuje to v Nastavení → Údaje pro podání vyplněné rodné číslo, územní pracoviště finančního úřadu a kód činnosti (NACE). Titul a kód obce jsou nepovinné. Podporované jsou roky 2025 a 2026.
Kód činnosti musí být z nového číselníku CZ‑NACE, který platí od roku 2026, a to i v přiznání za rok 2025. Starý kód portál odmítne.

Odeslání: v portálu [MOJE daně](https://mojedane.gov.cz/pmd/epo/formulare) zvol **Načíst ze souboru** a vyber stažený soubor. Pak klikni na **Úprava ve formuláři**, doplň, co chybí, spusť **Protokol chyb** a přiznání odešli. Přiznání za rok 2026 portál přijme od 1. 1. 2027.

- **Příjmy** (ř. 101) jsou přijaté platby za rok v celých korunách, **výdaje** (ř. 102) paušál z nich zaokrouhlený na nejbližší korunu, nejvýš do ročního stropu. Základ (ř. 37) je stejné číslo jako ř. 20 v přehledu pro ČSSZ.
- **Daň** je 15 % ze základu zaokrouhleného dolů na stovky, minus sleva na poplatníka. Nad 36násobkem průměrné mzdy (2025: 1 676 052 Kč, 2026: 1 762 812 Kč) je to 23 %. Tuhle vyšší sazbu počítá jen přiznání, částka v Přehledu ne.
- **Doplníš na portálu:** příjmy ze zaměstnání a brigád, nájem a další příjmy, děti, manžela nebo manželku, dary, penzijko, životní pojištění a hypotéku, a hlavně zálohy na daň, které už máš zaplacené. Bez nich je doplatek (ř. 91) celá daň.

Při skutečných výdajích přiznání nepřipraví, protože výdaje nevede.

## Přehled pro ČSSZ

V připomínce přiznání (od ledna) je tlačítko **XML pro ČSSZ**. Faktury z tvých údajů a příjmů připraví soubor XML přehledu o příjmech a výdajích a ukážou, co před odesláním zkontrolovat. Nic neodesílají, soubor pošleš sám.
Potřebuje to v Nastavení → Údaje pro podání vyplněné rodné číslo, kód OSSZ a u vedlejší činnosti důvod (studium, zaměstnání). Podporované jsou roky 2025 a 2026, formulář na další rok se doplní, až ho ČSSZ zveřejní (obvykle v prosinci nebo v lednu).
Odeslání: ze své datové schránky pošli soubor jako přílohu datové zprávy do datové schránky e‑Podání ČSSZ (ID 5ffu6xk). Jestli umí ePortál ČSSZ XML načíst, se ověřit nepodařilo, jeho vlastní formulář odesílá přímo.
Appka nezná zaplacené zálohy na důchodové pojištění (ř. 33 je 0), odčitatelné měsíce (nemoc, mateřská), vyměřovací základ ze zaměstnání ani slevy pro pracující důchodce. Při skutečných výdajích přehled nepřipraví, protože výdaje nevede.

## Příjmy bez faktury

Peníze, které ti přišly bez vystavené faktury (třeba vyúčtování od pořadatele), zapíšeš přes Faktury → **Příjem bez faktury**.
Vyplníš datum přijetí, částku a od koho peníze přišly, a můžeš přiložit doklad (PDF, PNG nebo JPG).
Takový příjem se nepočítá do číselné řady faktur, ale započítá se do daně a pojištění i do obratu pro DPH.

## Zálohové faktury

Zálohovou fakturu vystavíš přes **Nová faktura** přepínačem nahoře. Má vlastní číselnou řadu s předponou Z (třeba Z2026001), takže v řadě běžných faktur nevzniká díra.
Do **Vyfakturováno** ani do obratu pro DPH se nepočítá, protože stejnou částku obsahuje konečná faktura. Do **Příjmů** (a tedy do daně a pojištění) se započítá podle data zaplacení, stejně jako zaplacená faktura.

Konečnou fakturu vystavíš z detailu zaplacené zálohy tlačítkem **Vystavit konečnou fakturu**, nebo běžně přes Nová faktura: u odběratele, který má zaplacené a ještě neodečtené zálohy, je u položek nabídne k odečtení.
Záloh může být na jedné faktuře víc. Z detailu zálohy se rovnou odečtou všechny zaplacené a neodečtené zálohy téhož odběratele (které nepatří k zakázce, odškrtneš) a faktura převezme jejich položky, které pak upravíš podle skutečnosti. Nezaplacené zálohy formulář ukáže, ale odečíst jdou až po zaplacení.
Konečná faktura obsahuje celou částku (ta se počítá do vyfakturovaného a obratu), zaplacené zálohy se na ní odečtou a QR platba je jen na zbytek. Do příjmů se pak započítá jen ten zbytek. Když zálohy pokryjí celou částku, faktura je rovnou zaplacená.
Odečtenou zálohu nejde smazat, stornovat ani vrátit mezi nezaplacené, dokud ji z konečné faktury neodebereš. Stornem konečné faktury se záloha uvolní pro jinou.

V seznamu **Faktury** zobrazíš jen zálohové faktury přepínačem **Jen zálohové faktury** vedle výběru roku. U každé zaplacené zálohy je vidět, na které faktuře je odečtená, nebo že ještě čeká na konečnou fakturu.
