"""Demo database: a small, deterministic fake ERP (customers, products, orders, invoices)."""
from __future__ import annotations

import random
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE products  (id INTEGER PRIMARY KEY, name TEXT NOT NULL, price REAL NOT NULL, stock INTEGER NOT NULL);
CREATE TABLE orders    (id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
                        created_at TEXT NOT NULL, total REAL NOT NULL);
CREATE TABLE order_items (order_id INTEGER NOT NULL REFERENCES orders(id), product_id INTEGER NOT NULL REFERENCES products(id),
                          quantity INTEGER NOT NULL, unit_price REAL NOT NULL);
CREATE TABLE invoices  (id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
                        amount REAL NOT NULL, due_date TEXT NOT NULL, paid_at TEXT);
"""

CUSTOMERS = ["Padaria Sol Nascente", "Mercado Bom Preço", "Café Central", "Loja do Porto",
             "Restaurante Maré Alta", "Distribuidora Capixaba", "Farmácia Vida", "Hotel Praia Azul"]
PRODUCTS = [("Café 500g", 18.9), ("Açúcar 1kg", 5.4), ("Leite 1L", 4.99), ("Pão de forma", 8.5),
            ("Queijo minas 500g", 27.0), ("Manteiga 200g", 12.3), ("Achocolatado 400g", 9.8),
            ("Biscoito 200g", 4.2), ("Suco de laranja 1L", 11.5), ("Água 1,5L", 3.1)]


def create_demo_db(path: str | Path, seed: int = 42, start: date = date(2026, 1, 1), days: int = 365) -> Path:
    path = Path(path)
    path.unlink(missing_ok=True)
    rnd = random.Random(seed)
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    con.executemany("INSERT INTO customers(name) VALUES (?)", [(c,) for c in CUSTOMERS])
    con.executemany("INSERT INTO products(name, price, stock) VALUES (?,?,?)",
                    [(n, p, rnd.randint(0, 120)) for n, p in PRODUCTS])
    for d in range(days):
        day = start + timedelta(days=d)
        for _ in range(rnd.randint(0, 4)):
            cust = rnd.randint(1, len(CUSTOMERS))
            ts = datetime(day.year, day.month, day.day, rnd.randint(8, 19), rnd.randint(0, 59)).isoformat(" ")
            items = [(rnd.randint(1, len(PRODUCTS)), rnd.randint(1, 12)) for _ in range(rnd.randint(1, 4))]
            total = round(sum(q * PRODUCTS[p - 1][1] for p, q in items), 2)
            oid = con.execute("INSERT INTO orders(customer_id, created_at, total) VALUES (?,?,?)", (cust, ts, total)).lastrowid
            con.executemany("INSERT INTO order_items VALUES (?,?,?,?)",
                            [(oid, p, q, PRODUCTS[p - 1][1]) for p, q in items])
    for i in range(40):
        due = start + timedelta(days=rnd.randint(0, days - 1))
        paid = None if rnd.random() < 0.3 else (due + timedelta(days=rnd.randint(-5, 10))).isoformat()
        con.execute("INSERT INTO invoices(customer_id, amount, due_date, paid_at) VALUES (?,?,?,?)",
                    (rnd.randint(1, len(CUSTOMERS)), round(rnd.uniform(80, 2500), 2), due.isoformat(), paid))
    con.commit()
    con.close()
    return path
