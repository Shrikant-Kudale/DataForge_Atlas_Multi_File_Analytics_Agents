"""Deterministic synthetic multi-file e-commerce datasets with known foreign keys.

Seeds are derived from SHA-256, never Python's hash(). The same generator produces the committed sample
(data/samples/ecommerce) and the benchmark datasets, so benchmark scores measure recovery of THIS generator."""
from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass, field
from datetime import date, timedelta

CITIES = ["Pune", "Mumbai", "Bengaluru", "Delhi", "Chennai", "Hyderabad", "Kolkata", "Ahmedabad", "Jaipur", "Kochi", "Indore", "Surat"]
CATEGORIES = ["Audio", "Wearables", "Laptops", "Phones", "Home", "Kitchen", "Fitness", "Gaming"]
STATUSES = ["placed", "shipped", "delivered", "returned"]
CARRIERS = ["BlueDart", "Delhivery", "DTDC", "EcomExpress"]
STYLES = ("explicit", "generic", "aliased")
FIRST = "Aarav Vivaan Aditya Diya Ananya Ishaan Kavya Meera Rohan Saanvi Tara Veer Zoya Neel Riya Arjun Isha Kabir".split()
LAST = "Sharma Patil Iyer Nair Gupta Singh Kulkarni Reddy Joshi Mehta Das Rao Bose Shah Khan".split()
COLS = {
    "explicit": dict(c_pk="customer_id", p_pk="sku", o_pk="order_id", o_c="customer_id", i_p="sku", s_o="order_id", s_pk="shipment_id"),
    "generic": dict(c_pk="id", p_pk="id", o_pk="id", o_c="customer_id", i_p="product_id", s_o="order_id", s_pk="id"),
    "aliased": dict(c_pk="cust_no", p_pk="ProductCode", o_pk="OrderNo", o_c="custRef", i_p="prodCode", s_o="orderRef", s_pk="ShipNo"),
}


def rng_for(seed: int, tag: str = "") -> random.Random:
    return random.Random(int.from_bytes(hashlib.sha256(f"{seed}:{tag}".encode()).digest()[:8], "big"))


@dataclass
class SynthDataset:
    files: dict[str, bytes]
    gold: list[tuple[str, str, str, str]]   # (child_table, child_col, parent_table, parent_col), scored links only
    meta: dict = field(default_factory=dict)


def _fmt(kind: str, prefix: str, i: int) -> str:
    return {"int": str(i), "prefixed": f"{prefix}-{i:04d}", "padded": f"{i:05d}"}[kind]


def _corrupt(v: str, r: random.Random, p: float) -> str:
    if r.random() > p:
        return v
    mode = r.choice(["case", "space", "case", "zeros"])
    if mode == "case":
        return v.lower() if r.random() < 0.5 else v.upper()
    if mode == "space":
        return f" {v} "
    return v  # zeros: normalisation already strips zero padding; keep value unchanged


def generate(seed: int, n_orders: int | None = None, style: str | None = None, with_notes: bool | None = None,
             orphan_rate: float | None = None) -> SynthDataset:
    r = rng_for(seed, "shape")
    style = style or STYLES[seed % 3]
    cols = COLS[style]
    n_orders = n_orders or r.randint(300, 1200)
    n_cust, n_prod = r.randint(80, 300), r.randint(40, 120)
    with_notes = r.random() < 0.6 if with_notes is None else with_notes
    orphan_rate = r.choice([0.0, 0.01, 0.03, 0.06]) if orphan_rate is None else orphan_rate
    noise_p = r.choice([0.0, 0.15, 0.4])
    id_kind = "prefixed" if with_notes else r.choice(["int", "prefixed", "padded"])
    sku_kind = "prefixed" if with_notes else r.choice(["prefixed", "int"])
    cust_kind = r.choice(["int", "prefixed", "padded"])

    cust_ids = [_fmt(cust_kind, "C", i) for i in range(1, n_cust + 1)]
    sku_ids = [_fmt(sku_kind, "SKU", i) for i in range(1, n_prod + 1)]
    order_ids = [_fmt(id_kind, "ORD", 1000 + i) for i in range(1, n_orders + 1)]
    rc = rng_for(seed, "customers")
    start = date(2024, 1, 1)

    def fk(pool: list[str], rr: random.Random) -> str:
        if rr.random() < orphan_rate:
            return f"{pool[0][:2]}{rr.randint(900000, 999999)}"
        return _corrupt(rr.choice(pool), rr, noise_p)

    cust_rows = []
    for cid in cust_ids:
        nm = f"{rc.choice(FIRST)} {rc.choice(LAST)}"
        cust_rows.append([cid, nm, f"{nm.lower().replace(' ', '.')}.{cid.lower().replace('-', '')}@example.com", rc.choice(CITIES),
                          (start + timedelta(days=rc.randint(0, 600))).isoformat(), rc.randint(18, 70)])
    cust_header = [cols["c_pk"], "name", "email", "city", "signup_date", "age"]
    csv_c = "\n".join([",".join(cust_header)] + [",".join(map(str, row)) for row in cust_rows])

    rp = rng_for(seed, "products")
    prod_price = {}
    items_xml = []
    for s in sku_ids:
        price = round(rp.uniform(9, 900), 2)
        prod_price[s] = price
        items_xml.append(f'<product><{cols["p_pk"]}>{s}</{cols["p_pk"]}><title>Item {s[-4:]}</title><category>{rp.choice(CATEGORIES)}</category>'
                         f'<list_price>{price}</list_price><stock>{rp.randint(0, 40)}</stock><tags><tag>new</tag><tag>promo</tag></tags></product>')
    xml_p = "<?xml version=\"1.0\"?><catalog>" + "".join(items_xml) + "</catalog>"

    ro = rng_for(seed, "orders")
    orders, shipments, notes = [], [], []
    for oid in order_ids:
        odate = start + timedelta(days=ro.randint(0, 729))
        status = ro.choices(STATUSES, weights=[2, 3, 6, 1])[0]
        items = []
        for _ in range(ro.randint(1, 4)):
            sku = ro.choice(sku_ids)
            items.append({cols["i_p"]: sku if ro.random() > orphan_rate else f"SKU-{ro.randint(900000, 999999)}",
                          "qty": ro.randint(1, 5), "unit_price": round(prod_price[sku] * ro.uniform(0.9, 1.0), 2)})
        for it in items:
            it[cols["i_p"]] = _corrupt(it[cols["i_p"]], ro, noise_p)
        orders.append({cols["o_pk"]: oid, cols["o_c"]: fk(cust_ids, ro), "order_date": odate.isoformat(), "status": status,
                       "priority": ro.randint(1, 5), "items": items})
        if status in ("shipped", "delivered", "returned"):
            shipments.append([_fmt("prefixed", "SHP", len(shipments) + 1), fk(order_ids, ro), ro.choice(CARRIERS),
                              (odate + timedelta(days=ro.randint(1, 6))).isoformat()])
        if with_notes and ro.random() < 0.25:
            notes.append(f"{ro.choice(['Customer said delivery was late', 'Great packaging, love it', 'Refund requested, item damaged', 'Asked about warranty'])} for {oid} ({items[0][cols['i_p']].strip()}).")
    json_o = json.dumps({"orders": orders})
    ship_header = [cols["s_pk"], cols["s_o"], "carrier", "shipped_date"]
    csv_s = "\n".join([",".join(ship_header)] + [",".join(map(str, row)) for row in shipments])

    files = {"customers.csv": csv_c.encode(), "products.xml": xml_p.encode(), "orders.json": json_o.encode(), "shipments.csv": csv_s.encode()}
    gold = [("orders", cols["o_c"], "customers", cols["c_pk"]), ("orders_items", cols["i_p"], "products", cols["p_pk"]),
            ("shipments", cols["s_o"], "orders", cols["o_pk"])]
    if with_notes:
        files["support_notes.txt"] = "\n".join(notes).encode()
        gold += [("support_notes_ord", "entity", "orders", cols["o_pk"]), ("support_notes_sku", "entity", "products", cols["p_pk"])]
    meta = {"seed": seed, "style": style, "n_orders": n_orders, "n_customers": n_cust, "n_products": n_prod, "with_notes": with_notes,
            "orphan_rate": orphan_rate, "noise_p": noise_p, "id_kind": id_kind, "synthetic": True}
    return SynthDataset(files, gold, meta)


def write_sample(out_dir: str) -> SynthDataset:
    """The committed demo sample: 1,200 orders, explicit key names, with free-text notes."""
    import os

    ds = generate(7, n_orders=1200, style="explicit", with_notes=True, orphan_rate=0.01)
    os.makedirs(out_dir, exist_ok=True)
    for name, data in ds.files.items():
        with open(os.path.join(out_dir, name), "wb") as fh:
            fh.write(data)
    with open(os.path.join(out_dir, "gold_links.json"), "w") as fh:
        json.dump({"links": [list(g) for g in ds.gold], "meta": ds.meta}, fh, indent=1)
    return ds
