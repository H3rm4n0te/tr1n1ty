"""Customer management and store credit."""
from . import validation
from .errors import ConflictError, PolicyError
from .models import Customer


class CustomerService:
    def __init__(self, app):
        self.app = app
        self.customers = app.customers

    def add(self, name, email, tier="standard"):
        email = validation.email(email)
        if self.customers.by_email(email):
            raise ConflictError(f"a customer with email {email} already exists")
        customer = Customer(id=None, name=validation.name(name), email=email,
                            tier=validation.tier(tier))
        customer.id = self.app.store.insert("customers", customer.to_dict())
        self.customers.invalidate()
        self.app.audit.record("customer.add", customer.id, self.app.now())
        return self.customers.get(customer.id)

    def set_tier(self, customer_id, tier):
        customer = self.customers.get(customer_id)
        customer.tier = validation.tier(tier)
        self.customers.save(customer)
        self.app.audit.record("customer.tier", customer.id, self.app.now(), tier=customer.tier)
        return customer

    def add_credit(self, customer_id, cents, reason):
        """Add (or with a negative amount, use) store credit."""
        customer = self.customers.get(customer_id)
        if customer.credit_cents + cents < 0:
            raise PolicyError(f"customer {customer_id} has only {customer.credit_cents} cents credit")
        customer.credit_cents += cents
        self.customers.save(customer)
        self.app.audit.record("customer.credit", customer.id, self.app.now(), cents=cents, reason=reason)
        return customer

    def get(self, customer_id):
        return self.customers.get(customer_id)

    def list(self):
        return self.customers.all()
