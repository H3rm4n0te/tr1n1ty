"""Business rules. Each public method runs in one transaction."""
from . import audit, clock, customers, money, validation
from .errors import AppError, StockError, ValidationError
from .repository import OrderRepo, ProductRepo


class InventoryService:
    def __init__(self, conn):
        self.conn = conn
        self.products = ProductRepo(conn)

    def add_product(self, sku, name, price, stock=0):
        validation.quantity(stock, allow_zero=True)
        with self.conn:
            if self.products.exists(sku):
                raise ValidationError(f"sku already exists: {sku}")
            pid = self.products.add(sku, name, price, stock)
            audit.record(self.conn, "product", pid, "create", f"sku={sku} price={money.fmt(price)} qty={stock}")
            return pid

    def change_price(self, sku, price):
        with self.conn:
            p = self.products.get_by_sku(sku)
            self.products.set_price(p.id, price)
            audit.record(self.conn, "product", p.id, "price", f"{money.fmt(p.price)} -> {money.fmt(price)}")
            return p.price, price

    def adjust_stock(self, sku, delta):
        with self.conn:
            p = self.products.get_by_sku(sku)
            new = p.stock + delta
            if new < 0:
                raise StockError(f"stock of {sku} would become {new}")
            self.products.set_stock(p.id, new)
            audit.record(self.conn, "product", p.id, "stock", f"{p.stock} -> {new}")
            return p.stock, new

    def delete_product(self, sku):
        with self.conn:
            p = self.products.get_by_sku(sku)
            self.products.soft_delete(p.id, clock.now())
            audit.record(self.conn, "product", p.id, "delete", "")

    def list_products(self):
        return self.products.list()

    def low_stock(self, threshold):
        return self.products.low_stock(threshold)


class OrderService:
    def __init__(self, conn):
        self.conn = conn
        self.orders = OrderRepo(conn)
        self.products = ProductRepo(conn)

    def create_order(self, items, name=None, email=None, phone=None):
        """items: list of (sku, qty). Takes the current price and removes the stock."""
        if not items:
            raise ValidationError("an order needs at least one item")
        merged = {}
        for sku, qty in items:
            merged[sku] = merged.get(sku, 0) + qty
        with self.conn:
            products = {}
            for sku, qty in merged.items():
                p = self.products.get_by_sku(sku)
                if p.stock < qty:
                    raise StockError(f"not enough stock for {sku} (have {p.stock}, need {qty})")
                products[sku] = p
            customer_id = customers.resolve(self.conn, name, email, phone)
            order_id = self.orders.create(customer_id, clock.now())
            for sku, qty in merged.items():
                p = products[sku]
                self.orders.add_item(order_id, p.id, qty, p.price)
                self.products.set_stock(p.id, p.stock - qty)
            order = self.orders.get(order_id)
            audit.record(self.conn, "order", order_id, "create",
                         f"items={len(order.items)} total={money.fmt(order.total)}")
        return order

    def change_status(self, order_id, status):
        validation.status(status)
        with self.conn:
            order = self.orders.get(order_id)
            if status not in validation.TRANSITIONS[order.status]:
                raise AppError(f"cannot change order {order_id} from {order.status} to {status}")
            if status == "cancelled":
                for item in order.items:
                    p = self.products.get(item.product_id)
                    self.products.set_stock(p.id, p.stock + item.qty)
            self.orders.set_status(order_id, status)
            audit.record(self.conn, "order", order_id, "status", f"{order.status} -> {status}")
            return order.status, status

    def get(self, order_id):
        return self.orders.get(order_id)

    def list(self, status=None):
        if status:
            validation.status(status)
        return self.orders.list(status)
