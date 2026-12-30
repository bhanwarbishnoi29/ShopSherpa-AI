"""Sample data for the local demonstration, built around the example cases of the PRD.

All companies, brands and people are invented. The GST number cannot be real, because no state has the code 00.
Only its last character is correct. The barcodes also have correct check digits.
"""

DEMO_PASSWORD = "ShopSherpa@123"  # local demo accounts only

NUM = "number"
PARENTS = [("kitchen", "Kitchen"), ("home", "Home"), ("lighting", "Lighting"), ("electronics", "Electronics")]
# slug, parent, name, words, attributes
CATEGORIES = [
    ("mixer_grinder", "kitchen", "Mixer grinder",
     ["mixer", "mixers", "mixer grinders", "mixie", "mixi", "grinder", "मिक्सर", "मिक्सर ग्राइंडर"],
     {"power_w": {"label": "Power", "unit": "W", "type": NUM, "required": True},
      "jars": {"label": "Jars", "unit": "jars", "type": NUM}}),
    ("electric_kettle", "kitchen", "Electric kettle", ["kettle", "kettles", "ketli", "केतली"],
     {"capacity_l": {"label": "Capacity", "unit": "L", "type": NUM, "required": True},
      "power_w": {"label": "Power", "unit": "W", "type": NUM}}),
    ("led_batten", "lighting", "LED batten", ["batten", "battens", "led battens", "tube light", "tubelight", "ट्यूब लाइट"],
     {"power_w": {"label": "Power", "unit": "W", "type": NUM, "required": True},
      "length_ft": {"label": "Length", "unit": "ft", "type": NUM},
      "colour_temp_k": {"label": "Colour temperature", "unit": "K", "type": NUM}}),
    ("headphones", "electronics", "Headphones", ["headphone", "headset", "earphones", "हेडफोन"],
     {"connection": {"label": "Connection", "type": "text", "options": ["Wireless", "Wired"], "required": True},
      "battery_h": {"label": "Battery life", "unit": "hours", "type": NUM}}),
    ("television", "electronics", "Television", ["tv", "televisions", "smart tv", "टीवी"],
     {"screen_in": {"label": "Screen", "unit": "inch", "type": NUM, "required": True}}),
    ("backpack", "home", "Backpack", ["bag", "school bag", "laptop bag", "बैग"],
     {"capacity_l": {"label": "Capacity", "unit": "L", "type": NUM, "required": True}}),
]

# category, brand, model, name, description, [(sku, variant, colour, barcode, attributes)]
PRODUCTS = [
    ("mixer_grinder", "Vayu", "MG-750", "Vayu 750 W Mixer Grinder",
     "750 W copper motor with three stainless steel jars for wet grinding, dry grinding and chutney.",
     [("VAYU-750-R3", "Red, 3 jars", "red", "8900000012343", {"power_w": 750, "jars": 3}),
      ("VAYU-750-B3", "Black, 3 jars", "black", None, {"power_w": 750, "jars": 3})]),
    ("mixer_grinder", "Nilgiri", "T-750", "Turbo 750 Mixer Grinder",
     "750 W motor, four jars including a juicer jar, and overload protection for long grinding.",
     [("NIL-T750", "Black, 4 jars", "black", None, {"power_w": 750, "jars": 4})]),
    ("mixer_grinder", "Sahyadri", "C-500", "Compact 500 Mixer Grinder",
     "500 W mixer grinder with two jars. A small and quiet choice for one or two people.",
     [("SAH-C500", "Blue, 2 jars", "blue", None, {"power_w": 500, "jars": 2})]),
    ("mixer_grinder", "Vayu", "MG-1000", "Vayu 1000 W Mixer Grinder",
     "1000 W heavy-duty mixer grinder with three jars for daily batter and hard spices.",
     [("VAYU-1000", "Steel, 3 jars", "steel", None, {"power_w": 1000, "jars": 3})]),
    ("led_batten", "Aravali", "BL-20", "BrightLine 20 W LED Batten",
     "20 W, 4 ft cool-white LED batten with a wide input voltage range for offices and shops.",
     [("ARA-BL20", "Cool white", "white", None, {"power_w": 20, "length_ft": 4, "colour_temp_k": 6500})]),
    ("led_batten", "Aravali", "BL-10", "BrightLine 10 W LED Batten",
     "10 W, 2 ft LED batten for kitchens, passages and small rooms. Easy to fix with two clips.",
     [("ARA-BL10", "Warm white", "white", None, {"power_w": 10, "length_ft": 2, "colour_temp_k": 3000})]),
    ("electric_kettle", "Nilgiri", "QB", "QuickBoil Electric Kettle",
     "Stainless steel kettle with automatic switch-off and boil-dry protection.",
     [("NIL-QB15", "1.5 L", "steel", None, {"capacity_l": 1.5, "power_w": 1500}),
      ("NIL-QB18", "1.8 L", "steel", None, {"capacity_l": 1.8, "power_w": 1500})]),
    ("electric_kettle", "Sahyadri", "TM-08", "Travel Mini Electric Kettle",
     "Small 0.8 L kettle for travel and hostel rooms, with a folding handle and a cool-touch body.",
     [("SAH-TM08", "0.8 L", "white", None, {"capacity_l": 0.8, "power_w": 1000})]),
    ("headphones", "Dhwani", "A40", "Air 40 Headphones",
     "Over-ear wireless headphones with 40 hours of battery life and a foldable frame.",
     [("DHW-A40-BLK", "Black", "black", None, {"connection": "Wireless", "battery_h": 40})]),
    ("headphones", "Dhwani", "SW-1", "Studio Wired Headphones",
     "Wired over-ear headphones with soft cushions and an in-line microphone for classes and calls.",
     [("DHW-STW", "Grey", "grey", None, {"connection": "Wired"})]),
    ("television", "Dhwani", "V32", "Vision 32 inch Television",
     "32 inch HD television with two HDMI ports, a wall mount in the box and a sleep timer.",
     [("DHW-V32", "Black", "black", None, {"screen_in": 32})]),
    ("backpack", "Trikut", "C28", "Campus 28 Backpack",
     "28 L water-resistant backpack with a padded 15.6 inch laptop sleeve and a rain cover.",
     [("TRI-C28-NVY", "Navy", "navy", None, {"capacity_l": 28}), ("TRI-C28-OLV", "Olive", "olive", None, {"capacity_l": 28})]),
]

# key: trade name, legal name, GST number, city, PIN, description, supplies companies,
#   history (orders, cancelled, late), stock age in hours, return days, return cost, packing days,
#   delivery rules [(from, to, charge, free above, days)]
MERCHANTS = {
    "sahyadri": ("Sahyadri Home Store", "Deshpande Retail Private Limited", "00AAAAA0000A1ZI", "Pune", "411038",
                 "Kitchen and home appliances from a neighbourhood store.", False, (100, 2, 4), 0.2, 7, 99, 0,
                 [(411001, 411062, 79, 999, 2), (400001, 445402, 99, 1999, 4)]),
    "deccan": ("Deccan Appliances", "Deccan Appliances", None, "Hyderabad", "500001",
               "Small appliances at low prices, shipped across India.", False, (200, 2, 2), 1, 7, 149, 0,
               [(110001, 899999, 149, None, 5)]),
    "mula": ("Mula Electricals", "Mula Electricals", None, "Pune", "411007", "Electricals and lighting since 1998.",
             False, (100, 2, 2), 66, 10, 0, 0, [(400001, 445402, 99, None, 3)]),
    "s1": ("Prakash Lighting", "Prakash Lighting LLP", None, "Pune", "411019", "LED lighting maker with its own vans.",
           True, (100, 0, 4), 2, 0, 0, 0, [(110001, 899999, 6000, None, 7)]),
    "s2": ("Ujjwal Electricals", "Ujjwal Electricals", None, "Delhi", "110006", "Lighting wholesaler for large projects.",
           True, (100, 0, 12), 2, 0, 0, 0, [(110001, 899999, 9500, None, 14)]),
    "s3": ("Nova Lumen", "Nova Lumen Industries", None, "Ahmedabad", "380001", "Bulk electrical goods at factory prices.",
           True, (100, 0, 8), 2, 0, 0, 0, [(110001, 899999, 4000, None, 9)]),
    "s4": ("Kiran Lights", "Kiran Lights", None, "Nashik", "422001", "Lamps and fittings for factories.",
           True, (60, 1, 3), 2, 0, 0, 0, [(110001, 899999, 5000, None, 10)]),
    "s5": ("Tejas Electric", "Tejas Electric", None, "Surat", "395001", "Cables, switches and lights.",
           True, (40, 0, 4), 2, 0, 0, 0, [(110001, 899999, 5500, None, 12)]),
}

# merchant, variant SKU, price in rupees, printed maximum price (MRP), stock
OFFERS = [
    ("sahyadri", "VAYU-750-R3", 3499, 4295, 12), ("deccan", "VAYU-750-R3", 3299, 4295, 25), ("mula", "VAYU-750-R3", 3399, 4295, 6),
    ("sahyadri", "VAYU-750-B3", 3549, 4295, 1), ("sahyadri", "NIL-T750", 3899, 4999, 9), ("deccan", "NIL-T750", 4199, 4999, 14),
    ("sahyadri", "SAH-C500", 2199, 2799, 20), ("deccan", "SAH-C500", 1999, 2799, 35), ("deccan", "VAYU-1000", 5499, 6990, 8),
    ("sahyadri", "ARA-BL20", 329, 449, 80), ("deccan", "ARA-BL20", 299, 449, 150), ("deccan", "ARA-BL10", 189, 299, 90),
    ("sahyadri", "NIL-QB15", 1099, 1599, 22), ("deccan", "NIL-QB15", 1049, 1599, 30), ("sahyadri", "NIL-QB18", 1299, 1799, 15),
    ("deccan", "SAH-TM08", 899, 1299, 40), ("deccan", "DHW-A40-BLK", 2499, 3999, 45), ("mula", "DHW-A40-BLK", 2699, 3999, 12),
    ("deccan", "DHW-STW", 799, 1299, 70), ("deccan", "DHW-V32", 11999, 17990, 10), ("sahyadri", "TRI-C28-NVY", 1499, 2199, 16),
    ("deccan", "TRI-C28-NVY", 1399, 2199, 50), ("deccan", "TRI-C28-OLV", 1399, 2199, 3),
]

# Business prices for the 20 W batten, without GST: supplier, list price, smallest order, [(from quantity, unit price)]
B2B_OFFERS = [
    ("s1", 235, 200, [(500, 212)]),
    ("s2", 198, 500, []),
    ("s3", 219, 1, [(100, 211), (500, 205)]),
]

# The PRD's comparison: unit price, freight, days, warranty in months. On-time % comes from MERCHANTS.
#   Prakash 500 x 212 + 6,000 = 1,12,000   Ujjwal 500 x 198 + 9,500 = 1,08,500   Nova 500 x 205 + 4,000 = 1,06,500
RFQ_QUOTES = {"s1": (212, 6000, 7, 24), "s2": (198, 9500, 14, 12), "s3": (205, 4000, 9, 24)}
RFQ_FACTS = ["20 W", "4 ft", "6500 K cool white", "BIS certified"]
RFQ_PLACES = [("Warehouse Nashik 1", "422010", 200), ("Warehouse Nashik 2", "422101", 200), ("Warehouse Pune", "411057", 100)]
BUDGET = ("lighting", 300_000)

COMPANY = "Trimurti Warehousing Pvt. Ltd."
# e-mail name, full name, role, organization key, spending limit in rupees
USERS = [
    ("consumer", "Neha Kapoor", "consumer", None, 0),
    ("consumer2", "Imran Shaikh", "consumer", None, 0),
    ("merchant", "Ashok Deshpande", "merchant", "sahyadri", 0),
    ("catalogue", "Pallavi Joshi", "catalogue_manager", "sahyadri", 0),
    ("merchant2", "Lakshmi Rao", "merchant", "deccan", 0),
    ("merchant3", "Mahesh Jadhav", "merchant", "mula", 0),
    ("supplier1", "Prakash Shah", "supplier", "s1", 0),
    ("supplier2", "Arun Mehta", "supplier", "s2", 0),
    ("supplier3", "Farah Patel", "supplier", "s3", 0),
    ("supplier4", "Kiran Pawar", "supplier", "s4", 0),
    ("supplier5", "Tejas Desai", "supplier", "s5", 0),
    ("requester", "Imtiaz Khan", "requester", "company", 100_000),
    ("approver", "Shalini Nair", "approver", "company", 0),
    ("operator", "Rohini Kale", "operator", "platform", 0),
]
ADDRESSES = {"consumer": ("Home", "Flat 12, Shantivan Society, Kothrud, Pune", "411038"),
             "consumer2": ("Home", "8 Lake Road, Pashan, Pune", "411038")}

MITRA_CLIENT_ID = "mitra-demo"
MITRA_CLIENT_SECRET = "mitra-local-demo-secret"  # works only against a locally seeded database
MITRA_CALLBACK = "http://localhost:8765/callback"
