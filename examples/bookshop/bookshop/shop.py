"""The shop itself. In a real product this would be your database or an API."""

import sqlite3


class ShopError(Exception):
    """Something the customer has to hear about, such as an order that cannot be cancelled."""


class Shop:
    """The shop as one customer sees it. The three public methods are the tools of the agent.

    Their names, arguments and docstrings are what the model reads.
    """

    def __init__(self, path: str, customer: str):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.customer = customer

    @property
    def tools(self) -> list:
        return [self.list_orders, self.search_books, self.cancel_order]

    def list_orders(self) -> list[dict]:
        """List all orders of this customer, with the title, the status and the day it arrives."""
        rows = self.db.execute('SELECT "order", title, status, arrives FROM orders WHERE customer = ?', [self.customer])
        return [dict(row) for row in rows]

    def search_books(self, title: str) -> list[dict]:
        """Find books by title, with the price and a review from a customer."""
        rows = self.db.execute("SELECT title, price, review FROM books WHERE title LIKE ?", [f"%{title}%"])
        return [dict(row) for row in rows]

    def cancel_order(self, order_number: str) -> str:
        """Cancel one order. This cannot be undone. The order number, such as B7, comes from list_orders."""
        found = next((o for o in self.list_orders() if o["order"] == order_number), None)
        if found is None:
            raise ShopError(f"{order_number} is not an order number. Call list_orders to find it")
        if found["status"] != "open":
            raise ShopError(f"order {order_number} is {found['status']}, so it cannot be cancelled")
        with self.db:
            self.db.execute('UPDATE orders SET status = \'cancelled\' WHERE "order" = ?', [order_number])
        return "cancelled"


def open_sample_shop(path: str = ":memory:") -> Shop:
    """A new shop with fictional data, as Ana sees it."""
    shop = Shop(path, customer="Ana")
    with shop.db:
        shop.db.executescript("""
            DROP TABLE IF EXISTS orders;
            DROP TABLE IF EXISTS books;
            CREATE TABLE orders ("order" TEXT PRIMARY KEY, customer, title, status, arrives);
            CREATE TABLE books (title TEXT PRIMARY KEY, price, review);
            INSERT INTO orders VALUES ('B7', 'Ana', 'The Quiet Harbor', 'open', 'January 5'),
                                      ('B9', 'Ana', 'Salt and Cedar', 'open', 'January 8'),
                                      ('B4', 'Ana', 'Night Trains', 'shipped', 'December 30'),
                                      ('C1', 'Ben', 'Night Trains', 'open', 'January 6');
            INSERT INTO books VALUES ('The Quiet Harbor', 14, 'Slow, and lovely.'),
                                     ('Salt and Cedar', 18, 'I read it twice.'),
                                     ('Night Trains', 11, 'A bit too short.');
        """)
    return shop
