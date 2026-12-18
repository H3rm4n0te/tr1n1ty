# inventory

Small stock-keeping app. Data lives in a JSON file.

    python3 -m inventory.cli --db data/sample.json list
    python3 -m inventory.cli --db data/sample.json add SKU-9 "Hex key" 40 1.25
    python3 -m inventory.cli --db data/sample.json adjust SKU-9 -5
    python3 -m inventory.cli --db data/sample.json report low --threshold 10
    python3 -m inventory.cli --db data/sample.json report value

Layout: `models.py` (Item), `validation.py`, `storage.py` (JSON load/save), `service.py` (Inventory
operations), `formatting.py` (money + tables), `report.py`, `cli.py`, `errors.py`.
Tests: `python3 -m unittest discover -s tests`

    python3 -m inventory.cli --db data/sample.json move SKU-1 A-03
    python3 -m inventory.cli --db data/sample.json list --location A-03
