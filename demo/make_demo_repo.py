"""Build a small local repository for demos of Impact Map: an online bookshop with work in flight.

    python demo/make_demo_repo.py            # creates repos/bookshop (repos/ is gitignored)

It has one merged task, three branches in progress by different people and a PLAN.md whose dates
are relative to today, so the timeline always looks current. Nothing touches GitHub: run it again
to reset the demo after visitors have tried things.
"""
import os
import shutil
import stat
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

MARKER = "impactmap-demo"          # file inside .git: only a repository made here is ever deleted
PEOPLE = {"alice": "Alice Chen", "bob": "Bob Lin", "carol": "Carol Wu", "dave": "Dave Huang", "erin": "Erin Tsai"}
EXAMPLES = ["Pay with a saved card", "Sort search results by price", "Log out idle users"]

FILES = {
    "README.md": """# Bookshop

A small online bookstore: customers search the catalog, fill a cart, pay and get their order.

- `shop/web.py`: URL routes, one function per page
- `shop/catalog.py`, `shop/search.py`: browsing and searching books
- `shop/cart.py`, `shop/payments.py`, `shop/orders.py`: buying
- `shop/auth.py`: login and sessions
- `shop/emails.py`: outgoing email
- `shop/models.py`, `shop/db.py`: data classes and the in-memory store

Run the tests with `python -m pytest tests`.
""",
    "AGENTS.md": """# Notes for coding agents

- Money is stored in cents (int), never floats.
- Every page function in `shop/web.py` takes the session first.
- Add a test in `tests/` next to every change.
""",
    "shop/__init__.py": "",
    "shop/models.py": """from dataclasses import dataclass, field


@dataclass
class Book:
    id: int
    title: str
    author: str
    price: int            # cents


@dataclass
class Customer:
    id: int
    email: str
    name: str


@dataclass
class Order:
    id: int
    customer_id: int
    book_ids: list = field(default_factory=list)
    total: int = 0
""",
    "shop/db.py": """from shop.models import Book

BOOKS = {
    1: Book(1, "The Pragmatic Programmer", "Hunt and Thomas", 1500),
    2: Book(2, "Clean Code", "Robert C. Martin", 1200),
    3: Book(3, "Refactoring", "Martin Fowler", 1800),
}
ORDERS = {}


def get_book(book_id):
    return BOOKS[book_id]


def all_books():
    return list(BOOKS.values())


def save_order(order):
    ORDERS[order.id] = order
    return order
""",
    "shop/catalog.py": """from shop import db


def list_books():
    return sorted(db.all_books(), key=lambda b: b.title)


def book_page(book_id):
    book = db.get_book(book_id)
    return {"title": book.title, "author": book.author, "price": book.price}
""",
    "shop/search.py": """from shop import db


def search(query):
    q = query.lower()
    return [b for b in db.all_books() if q in b.title.lower() or q in b.author.lower()]
""",
    "shop/cart.py": """from shop import db


class Cart:
    def __init__(self):
        self.book_ids = []

    def add(self, book_id):
        self.book_ids.append(book_id)

    def remove(self, book_id):
        self.book_ids.remove(book_id)

    def total(self):
        return sum(db.get_book(i).price for i in self.book_ids)
""",
    "shop/payments.py": """class PaymentError(Exception):
    pass


def charge(card_number, amount):
    \"\"\"Charge `amount` cents to a card; returns a receipt id.\"\"\"
    if amount <= 0:
        raise PaymentError("nothing to charge")
    if len(card_number) != 16:
        raise PaymentError("invalid card number")
    return f"rcpt-{card_number[-4:]}-{amount}"
""",
    "shop/orders.py": """import itertools

from shop import db, payments
from shop.models import Order

_ids = itertools.count(1)


def place_order(customer, cart, card_number):
    order = Order(next(_ids), customer.id, list(cart.book_ids), cart.total())
    payments.charge(card_number, order.total)
    return db.save_order(order)
""",
    "shop/auth.py": """import time

SESSION_SECONDS = 24 * 3600
_sessions = {}


def login(email, password):
    token = f"tok-{len(_sessions) + 1}"
    _sessions[token] = {"email": email, "since": time.time()}
    return token


def current_user(token):
    session = _sessions.get(token)
    if not session or time.time() - session["since"] > SESSION_SECONDS:
        return None
    return session["email"]
""",
    "shop/emails.py": """SENT = []


def send(to, subject, body):
    SENT.append({"to": to, "subject": subject, "body": body})
""",
    "shop/web.py": """from shop import auth, cart, catalog, orders, search

ROUTES = {
    "/": catalog.list_books,
    "/book": catalog.book_page,
    "/search": search.search,
    "/login": auth.login,
    "/checkout": orders.place_order,
}


def new_cart():
    return cart.Cart()
""",
    "tests/test_cart.py": """from shop.cart import Cart


def test_total_adds_up_prices():
    c = Cart()
    c.add(1)
    c.add(2)
    assert c.total() == 2700
""",
    "tests/test_search.py": """from shop.search import search


def test_search_matches_title_and_author():
    assert [b.id for b in search("fowler")] == [3]
""",
}


def plan_md(today):
    d = lambda days: (today + timedelta(days=days)).isoformat()
    return f"""# Plan

The bookshop's tasks. Impact Map draws its timeline from this file; status comes from git.

## T1 — Order history page
**Owner:** dave
**Start:** {d(-7)}
**End:** {d(-4)}
**Branch:** feat/1-order-history
**Files:** `shop/orders.py`, `shop/web.py`

## T2 — Coupon codes at checkout
**Owner:** alice
**Start:** {d(-3)}
**End:** {d(1)}
**Branch:** feat/2-coupon-codes
**Files:** `shop/cart.py`, `shop/payments.py`

## T3 — Filter search results by price
**Owner:** bob
**Start:** {d(-2)}
**End:** {d(2)}
**Branch:** feat/3-search-filters
**Files:** `shop/search.py`, `shop/models.py`

## T4 — Shorter login sessions
**Owner:** carol
**Start:** {d(-1)}
**End:** {d(0)}
**Branch:** fix/4-login-timeout
**Files:** `shop/auth.py`

## T5 — Email a receipt after payment
**Owner:** dave
**Start:** {d(1)}
**End:** {d(3)}
**Branch:** feat/5-email-receipts
**After:** T2
**Files:** `shop/orders.py`, `shop/emails.py`, `shop/payments.py`

## T6 — Wishlist
**Owner:** erin
**Start:** {d(2)}
**End:** {d(5)}
**Branch:** feat/6-wishlist
**Files:** `shop/wishlist.py`, `shop/web.py`
"""


class Repo:
    def __init__(self, path, today):
        self.path, self.today = Path(path), today

    def git(self, *args, who="erin", days_ago=0):
        when = datetime.combine(self.today - timedelta(days=days_ago), datetime.min.time()) + timedelta(hours=10)
        env = {**os.environ, "GIT_AUTHOR_NAME": PEOPLE[who], "GIT_AUTHOR_EMAIL": f"{who}@example.com",
               "GIT_COMMITTER_NAME": PEOPLE[who], "GIT_COMMITTER_EMAIL": f"{who}@example.com",
               "GIT_AUTHOR_DATE": when.isoformat(), "GIT_COMMITTER_DATE": when.isoformat()}
        subprocess.run(["git", "-C", str(self.path), *args], check=True, capture_output=True, env=env)

    def write(self, name, text):
        f = self.path / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")

    def edit(self, name, old, new):
        text = (self.path / name).read_text(encoding="utf-8")
        assert old in text, (name, old)
        self.write(name, text.replace(old, new, 1))

    def commit(self, message, who, days_ago):
        self.git("add", "-A", who=who, days_ago=days_ago)
        self.git("commit", "-q", "-m", message, who=who, days_ago=days_ago)


def _writable_and_retry(remove, name, _):
    """Git's object files are read-only, and Windows will not delete a read-only file."""
    os.chmod(name, stat.S_IWRITE)
    remove(name)


def build(path, today=None):
    today = today or date.today()
    path = Path(path)
    if path.exists():
        if not (path / ".git" / MARKER).exists():
            sys.exit(f"{path} exists and was not made by this script; choose another path.")
        # Python 3.12 renamed onerror to onexc; the handler fits both.
        shutil.rmtree(path, **{"onexc" if sys.version_info >= (3, 12) else "onerror": _writable_and_retry})
    path.mkdir(parents=True)
    r = Repo(path, today)
    r.git("init", "-q", "-b", "main")
    (path / ".git" / MARKER).write_text("")

    for name, text in FILES.items():
        r.write(name, text)
    r.commit("Bookshop: catalog, search, cart, checkout", "erin", 10)
    r.write("PLAN.md", plan_md(today))
    r.commit("Add PLAN.md", "erin", 8)

    # T1, merged the way GitHub merges a pull request, then the branch deleted: done.
    r.git("switch", "-q", "-c", "feat/1-order-history")
    r.edit("shop/orders.py", "def place_order", "def history(customer_id):\n"
           "    return [o for o in db.ORDERS.values() if o.customer_id == customer_id]\n\n\ndef place_order")
    r.edit("shop/web.py", '"/checkout": orders.place_order,', '"/checkout": orders.place_order,\n'
           '    "/orders": orders.history,')
    r.commit("Order history page", "dave", 5)
    r.git("switch", "-q", "main")
    r.git("merge", "-q", "--no-ff", "-m", "Merge pull request #1 from bookshop/feat/1-order-history",
          "feat/1-order-history", who="erin", days_ago=4)
    r.git("branch", "-q", "-D", "feat/1-order-history")

    # T2-T4: branches with commits, not merged: in progress.
    r.git("switch", "-q", "-c", "feat/2-coupon-codes")
    r.edit("shop/cart.py", "        self.book_ids = []", "        self.book_ids = []\n        self.coupon = None")
    r.commit("Cart remembers a coupon", "alice", 3)
    r.edit("shop/payments.py", "def charge(", "COUPONS = {\"WELCOME10\": 10}\n\n\n"
           "def discounted(amount, coupon):\n    return amount * (100 - COUPONS.get(coupon, 0)) // 100\n\n\ndef charge(")
    r.commit("Apply coupon discounts", "alice", 1)
    r.git("switch", "-q", "main")

    r.git("switch", "-q", "-c", "feat/3-search-filters")
    r.edit("shop/search.py", "def search(query):", "def search(query, max_price=None):")
    r.edit("shop/search.py", "    return [b", "    found = [b")
    r.write("shop/search.py", (path / "shop/search.py").read_text(encoding="utf-8")
            + "    return [b for b in found if max_price is None or b.price <= max_price]\n")
    r.commit("Filter search results by price", "bob", 2)
    r.git("switch", "-q", "main")

    r.git("switch", "-q", "-c", "fix/4-login-timeout")
    r.edit("shop/auth.py", "SESSION_SECONDS = 24 * 3600", "SESSION_SECONDS = 2 * 3600")
    r.commit("Sessions last two hours", "carol", 1)
    r.git("switch", "-q", "main")
    return path


if __name__ == "__main__":
    target = build(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "repos" / "bookshop")
    examples = "|".join(EXAMPLES)
    print(f"Demo repository: {target}\n\nStart the app on it:\n\n"
          f"  IMPACTMAP_REPO={target} IMPACTMAP_BASE=main IMPACTMAP_EXAMPLES='{examples}' streamlit run app.py\n")
