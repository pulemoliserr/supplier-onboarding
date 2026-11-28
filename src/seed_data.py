"""Mock data. Everything here is invented: no real companies, people or accounts.

The test-case generator uses the same entries, so planted duplicates, blocked names
and sanctions hits really exist in the mock data.
"""
from validate import make_vat

# (supplier_id, company_name, first 8 digits of the VAT ID, status)
SUPPLIERS = [
    ("SUP-001", "Hartmann Logistik KG", "20871356", "active"),
    ("SUP-002", "Kessler Antriebstechnik GmbH", "33145890", "active"),
    ("SUP-003", "Lindner Kunststofftechnik GmbH", "41726305", "active"),
    ("SUP-004", "Ostsee Kabelwerke AG", "52390817", "active"),
    ("SUP-005", "Rheintal Pumpen GmbH", "61804472", "active"),
    ("SUP-900", "Schwarzmann Handels GmbH", "70915263", "blocked"),
]

# (entry_id, name, country). Entirely fictional.
SANCTIONS = [
    ("SAN-001", "Dornfeld Industrial Export GmbH", "ZZ"),
    ("SAN-002", "Baltic Meridian Shipping Ltd", "ZZ"),
    ("SAN-003", "Zorin Petrochem Holdings", "ZZ"),
    ("SAN-004", "Karavan Trade Partners LLC", "ZZ"),
]


def supplier_vat(supplier_id):
    for sid, _name, d8, _status in SUPPLIERS:
        if sid == supplier_id:
            return make_vat(d8)
    raise KeyError(supplier_id)
