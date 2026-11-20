#!/usr/bin/env python3
"""Import starých faktur a kontaktů z JSON souboru nebo z XML exportu Pohody / mPohody.

    python3 import_data.py soubor.json            # import
    python3 import_data.py soubor.json --zkouska  # jen ukáže, co by se stalo
    python3 import_data.py vydane.xml zalohove.xml --zkouska   # víc souborů najednou

Formát JSON souboru:
{
  "settings": {"name": "...", ...},                       # nepovinné – doplní prázdná pole v Nastavení
  "contacts": [{"name": "...", "ico": "...", ...}],
  "invoices": [{
      "number": "20260001", "issue_date": "2026-03-09", "due_date": "2026-03-23",
      "kind": "invoice" | "proforma",                     # nepovinné – proforma = zálohová faktura
      "customer": {"name": "...", "ico": "...", "street": "...", "city": "...", "zip": "..."},
      "supplier": {...},                                  # nepovinné – jinak z Nastavení
      "items": [{"description": "...", "quantity": 1, "unit": "", "price": 1000}],
      "deposits": ["Z20260001"],                          # nepovinné – čísla odečtených zálohových faktur
      "total": 1000,                                      # kontrola proti součtu položek
      "status": "issued" | "paid", "paid_date": "...",    # nepovinné
      "pdf": "cesta/k/puvodni.pdf"                        # nepovinné – původní PDF faktury
  }]
}

XML z Pohody (Doklady → Export, vydané faktury a vydané zálohové faktury) se převede na stejný formát.
Pohoda v exportu neuvádí úhrady, takže faktury po splatnosti se převezmou jako zaplacené k datu splatnosti.

Nic se nepřepisuje: existující kontakty (stejné IČO / název) a faktury (stejné číslo) se přeskočí.
Zálohové faktury se převezmou před konečnými, aby na nich šly odečíst.
Převzatá faktura bez původního PDF dostane PDF vytvořené z údajů, až ji poprvé otevřeš.
Před importem se udělá záloha do data/zalohy. Když cokoli selže, neuloží se nic.
"""
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date
from decimal import Decimal
from pathlib import Path

import db


class DryRun(Exception):
    pass


# ---------- Pohoda XML ----------

NS = {"inv": "http://www.stormware.cz/schema/version_2/invoice.xsd",
      "typ": "http://www.stormware.cz/schema/version_2/type.xsd"}
POHODA_KINDS = {"issuedInvoice": "invoice", "issuedAdvanceInvoice": "proforma"}


def _x(el, path):
    found = el.find(path, NS) if el is not None else None
    return (found.text or "").strip() if found is not None and found.text else ""


def _zip(value):
    digits = value.replace(" ", "")
    return f"{digits[:3]} {digits[3:]}" if re.fullmatch(r"\d{5}", digits) else value


def _dec(value):
    return Decimal(value or "0")


def _plain(d):
    """Celé číslo bez desetinných míst (3500.0000 → 3500), jinak desetinné (3.5)."""
    d = d.normalize()
    return int(d) if d == d.to_integral() else float(d)


def pohoda_spec(path):
    """Faktury z XML exportu Pohody ve formátu JSON importu."""
    root = ET.parse(path).getroot()
    today = date.today().isoformat()
    invoices, contacts = [], {}
    for el in root.iter(f"{{{NS['inv']}}}invoice"):
        h = el.find("inv:invoiceHeader", NS)
        number = _x(h, "inv:number/typ:numberRequested") or _x(h, "inv:number/typ:numberDocument")
        pohoda_type = _x(h, "inv:invoiceType")
        if pohoda_type not in POHODA_KINDS:
            raise ValueError(f"Doklad {number}: druh {pohoda_type} Faktury neumí převzít "
                             f"(jen vydané faktury a vydané zálohové faktury).")
        a = h.find("inv:partnerIdentity/typ:address", NS)
        country = _x(a, "typ:country/typ:ids")
        customer = {"name": _x(a, "typ:company") or _x(a, "typ:name"), "ico": _x(a, "typ:ico"),
                    "dic": _x(a, "typ:dic"), "street": _x(a, "typ:street"), "city": _x(a, "typ:city"),
                    "zip": _zip(_x(a, "typ:zip")), "country": "" if country in ("", "CZ") else country,
                    "email": _x(a, "typ:email")}
        # Když položka nemá popis, převezme úvodní text faktury („Fakturuji Vám …:“).
        intro = re.sub(r"^Fakturuji V[áa]m\s+", "", _x(h, "inv:text")).rstrip(" :") or "Bez popisu"
        intro = intro[:1].upper() + intro[1:]

        items, deposits, deducted = [], [], Decimal(0)
        for it in el.findall("inv:invoiceDetail/*", NS):
            line = _dec(_x(it, "inv:homeCurrency/typ:price"))
            if it.tag.endswith("invoiceAdvancePaymentItem"):
                deposits.append(_x(it, "inv:sourceDocument/typ:number"))
                deducted -= line
                continue
            if _dec(_x(it, "inv:discountPercentage")):
                raise ValueError(f"Faktura {number}: položky se slevou Faktury neumí převzít.")
            qty, price = _dec(_x(it, "inv:quantity") or "1"), _dec(_x(it, "inv:homeCurrency/typ:unitPrice"))
            if abs(qty * price - line) > Decimal("0.005"):
                raise ValueError(f"Faktura {number}: u položky nesedí množství × cena s částkou {line}.")
            items.append({"description": _x(it, "inv:text") or intro, "quantity": _plain(qty),
                          "unit": _x(it, "inv:unit"), "price": _plain(price)})
        total = sum((_dec(str(i["price"])) * _dec(str(i["quantity"])) for i in items), Decimal(0))
        summary = el.find("inv:invoiceSummary/inv:homeCurrency", NS)
        to_pay = _dec(_x(summary, "typ:priceNone")) + _dec(_x(summary, "typ:round/typ:priceRound"))
        if summary is not None and abs(total - deducted - to_pay) > Decimal("0.005"):
            raise ValueError(f"Faktura {number}: součet položek {total - deducted} nesedí s částkou {to_pay}.")

        due = _x(h, "inv:dateDue") or _x(h, "inv:date")
        paid = due < today
        invoices.append({"number": number, "kind": POHODA_KINDS[pohoda_type],
                         "issue_date": _x(h, "inv:date"), "due_date": due, "customer": customer,
                         "items": items, "deposits": deposits, "total": _plain(total),
                         "status": "paid" if paid else "issued", "paid_date": due if paid else None})
        key = customer["ico"] or customer["name"]
        if key not in contacts or contacts[key][0] < _x(h, "inv:date"):  # kontakt podle nejnovější faktury
            contacts[key] = (_x(h, "inv:date"), customer)
    return {"contacts": [c for _, c in contacts.values()], "invoices": invoices}


def load(source):
    if Path(source).suffix.lower() == ".xml":
        return pohoda_spec(source)
    return json.loads(Path(source).read_text(encoding="utf-8"))


def merge(sources):
    """Spojí víc souborů do jednoho importu. Zálohové faktury jdou první, ať se dají odečíst."""
    spec = {"settings": {}, "contacts": [], "invoices": []}
    for source in sources:
        part = load(source)
        base = Path(source).resolve().parent
        spec["settings"].update(part.get("settings") or {})
        spec["contacts"] += part.get("contacts", [])
        spec["invoices"] += [{**inv, "pdf": str(base / inv["pdf"])} if inv.get("pdf") else inv
                             for inv in part.get("invoices", [])]
    spec["invoices"].sort(key=lambda i: (i.get("kind") != "proforma", i["issue_date"], i["number"]))
    return spec


# ---------- import ----------

def run(sources, dry_run=False):
    if isinstance(sources, (str, Path)):
        sources = [sources]
    spec = merge(sources)
    log = []

    db.init()
    if not dry_run:
        log.append(f"Záloha před importem: {db.backup_now('pred-importem').name}")
    try:
        with db.open_data(write=True) as data:
            if spec.get("settings"):
                current = db.get_settings(data)
                missing = {k: v for k, v in spec["settings"].items() if not current.get(k)}
                if missing:
                    db.save_settings(data, missing)
                    log.append(f"Nastavení: doplněno {', '.join(missing)}")

            seen = set()
            for c in spec.get("contacts", []):
                key = c.get("ico") or c["name"]
                if key in seen:
                    continue
                seen.add(key)
                if db.find_contact(data, c):
                    log.append(f"Kontakt už existuje, přeskakuji: {c['name']}")
                else:
                    db.save_contact(data, c)
                    log.append(f"Kontakt přidán: {c['name']}")

            for inv in spec.get("invoices", []):
                if any(i["number"] == inv["number"] for i in data["invoices"]):
                    log.append(f"Faktura {inv['number']} už existuje, přeskakuji")
                    continue
                pdf = Path(inv["pdf"]) if inv.get("pdf") else None
                if pdf and not pdf.is_file():
                    raise ValueError(f"Faktura {inv['number']}: PDF {pdf} neexistuje.")
                deposits = []
                for n in inv.get("deposits") or []:
                    found = next((i for i in data["invoices"] if i["number"] == n), None)
                    if found is None:
                        raise ValueError(f"Faktura {inv['number']}: zálohová faktura {n} chybí. "
                                         f"Převezmi ji spolu s touhle fakturou.")
                    deposits.append(found["id"])
                contact_id = db.find_contact(data, inv["customer"])
                saved = db.save_invoice(data, {**inv, "deposits": deposits, "contact_id": contact_id,
                                               "save_contact": True, "imported": True})
                if "total" in inv and abs(saved["total"] - float(inv["total"])) > 0.005:
                    raise ValueError(f"Faktura {inv['number']}: součet položek {saved['total']} "
                                     f"nesedí s částkou {inv['total']}.")
                if pdf and not dry_run:
                    db.attach_original_pdf(data, saved["id"], pdf)
                if not pdf:
                    saved["pdf_from_data"] = True  # PDF vytvoří appka z údajů, až fakturu otevřeš
                name = "Zálohová faktura" if db.is_proforma(saved) else "Faktura"
                odecet = f", odečteny zálohy {', '.join(d['number'] for d in saved['deposits'])}" \
                    if saved["deposits"] else ""
                log.append(f"{name} {saved['number']} převzata: {saved['customer']['name']}, "
                           f"{saved['total']:.2f} Kč{odecet}" + (" + původní PDF" if pdf else ""))
            if dry_run:
                raise DryRun
    except DryRun:
        log.append("ZKOUŠKA – nic nebylo uloženo.")
    return log


if __name__ == "__main__":
    files = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not files:
        sys.exit(__doc__)
    for line in run(files, dry_run="--zkouska" in sys.argv):
        print(line)
