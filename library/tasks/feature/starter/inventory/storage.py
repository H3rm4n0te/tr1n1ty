import json
import os

from .models import Item
from .service import Inventory


def load(path):
    if not os.path.exists(path):
        return Inventory()
    with open(path) as f:
        data = json.load(f)
    return Inventory([Item.from_dict(d) for d in data.get("items", [])])


def save(inv, path):
    data = {"version": 1, "items": [i.to_dict() for i in inv.all()]}
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)
