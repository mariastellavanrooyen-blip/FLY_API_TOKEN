"""Where to search and what to search for."""

# (town, province, latitude, longitude, search radius in km)
TOWNS = [
    ("Johannesburg", "Gauteng", -26.2041, 28.0473, 25),
    ("Sandton", "Gauteng", -26.1076, 28.0567, 10),
    ("Pretoria", "Gauteng", -25.7479, 28.2293, 25),
    ("Centurion", "Gauteng", -25.8603, 28.1894, 12),
    ("Midrand", "Gauteng", -25.9992, 28.1263, 10),
    ("Randburg", "Gauteng", -26.0936, 28.0064, 10),
    ("Roodepoort", "Gauteng", -26.1625, 27.8725, 12),
    ("Kempton Park", "Gauteng", -26.1000, 28.2333, 12),
    ("Benoni", "Gauteng", -26.1885, 28.3208, 12),
    ("Boksburg", "Gauteng", -26.2125, 28.2625, 12),
    ("Germiston", "Gauteng", -26.2309, 28.1772, 10),
    ("Springs", "Gauteng", -26.2500, 28.4000, 12),
    ("Krugersdorp", "Gauteng", -26.0853, 27.7750, 12),
    ("Vereeniging", "Gauteng", -26.6731, 27.9261, 15),
    ("Vanderbijlpark", "Gauteng", -26.7111, 27.8378, 12),
    ("Cape Town", "Western Cape", -33.9249, 18.4241, 15),
    ("Bellville", "Western Cape", -33.9000, 18.6333, 10),
    ("Claremont", "Western Cape", -33.9833, 18.4667, 8),
    ("Durbanville", "Western Cape", -33.8333, 18.6500, 10),
    ("Somerset West", "Western Cape", -34.0833, 18.8500, 12),
    ("Stellenbosch", "Western Cape", -33.9321, 18.8602, 12),
    ("Paarl", "Western Cape", -33.7342, 18.9621, 12),
    ("George", "Western Cape", -33.9630, 22.4617, 15),
    ("Mossel Bay", "Western Cape", -34.1831, 22.1460, 12),
    ("Worcester", "Western Cape", -33.6465, 19.4485, 12),
    ("Hermanus", "Western Cape", -34.4187, 19.2345, 12),
    ("Knysna", "Western Cape", -34.0363, 23.0471, 12),
    ("Durban", "KwaZulu-Natal", -29.8587, 31.0218, 20),
    ("Umhlanga", "KwaZulu-Natal", -29.7262, 31.0844, 8),
    ("Pietermaritzburg", "KwaZulu-Natal", -29.6006, 30.3794, 15),
    ("Ballito", "KwaZulu-Natal", -29.5389, 31.2144, 10),
    ("Richards Bay", "KwaZulu-Natal", -28.7807, 32.0383, 15),
    ("Newcastle", "KwaZulu-Natal", -27.7580, 29.9318, 15),
    ("Port Shepstone", "KwaZulu-Natal", -30.7414, 30.4549, 15),
    ("Gqeberha", "Eastern Cape", -33.9608, 25.6022, 20),
    ("East London", "Eastern Cape", -33.0153, 27.9116, 15),
    ("Mthatha", "Eastern Cape", -31.5889, 28.7844, 15),
    ("Makhanda", "Eastern Cape", -33.3042, 26.5328, 10),
    ("Bloemfontein", "Free State", -29.0852, 26.1596, 20),
    ("Welkom", "Free State", -27.9774, 26.7351, 15),
    ("Bethlehem", "Free State", -28.2308, 28.3071, 12),
    ("Polokwane", "Limpopo", -23.9045, 29.4689, 20),
    ("Tzaneen", "Limpopo", -23.8332, 30.1635, 12),
    ("Mbombela", "Mpumalanga", -25.4753, 30.9694, 20),
    ("Witbank (eMalahleni)", "Mpumalanga", -25.8713, 29.2332, 15),
    ("Middelburg", "Mpumalanga", -25.7751, 29.4648, 12),
    ("Secunda", "Mpumalanga", -26.5167, 29.2000, 12),
    ("Rustenburg", "North West", -25.6676, 27.2421, 15),
    ("Potchefstroom", "North West", -26.7145, 27.0970, 12),
    ("Klerksdorp", "North West", -26.8521, 26.6667, 12),
    ("Mahikeng", "North West", -25.8652, 25.6442, 12),
    ("Kimberley", "Northern Cape", -28.7282, 24.7499, 15),
    ("Upington", "Northern Cape", -28.4478, 21.2561, 15),
]

# Smaller towns: online presence is usually weakest here, which fits the ICP best.
# Suburbs split the big cities, where Google returns at most 60 results per search.
TOWNS += [
    # Gauteng: towns and suburbs
    ("Alberton", "Gauteng", -26.2672, 28.1222, 10), ("Edenvale", "Gauteng", -26.1406, 28.1528, 8),
    ("Bedfordview", "Gauteng", -26.1794, 28.1361, 5), ("Soweto", "Gauteng", -26.2485, 27.8540, 12),
    ("Nigel", "Gauteng", -26.4310, 28.4770, 10), ("Heidelberg (Gauteng)", "Gauteng", -26.5045, 28.3593, 10),
    ("Bronkhorstspruit", "Gauteng", -25.8094, 28.7464, 10), ("Cullinan", "Gauteng", -25.6720, 28.5218, 8),
    ("Meyerton", "Gauteng", -26.5580, 28.0170, 8), ("Carletonville", "Gauteng", -26.3606, 27.3975, 10),
    ("Randfontein", "Gauteng", -26.1844, 27.7020, 10), ("Westonaria", "Gauteng", -26.3190, 27.6486, 8),
    ("Brakpan", "Gauteng", -26.2367, 28.3694, 8), ("Tembisa", "Gauteng", -25.9964, 28.2268, 8),
    ("Soshanguve", "Gauteng", -25.5228, 28.1011, 10), ("Mamelodi", "Gauteng", -25.7167, 28.3833, 8),
    ("Rosebank", "Gauteng", -26.1458, 28.0436, 4), ("Fourways", "Gauteng", -26.0167, 28.0097, 5),
    ("Bryanston", "Gauteng", -26.0570, 28.0230, 4), ("Rivonia", "Gauteng", -26.0520, 28.0600, 4),
    ("Northcliff", "Gauteng", -26.1480, 27.9690, 4), ("Hatfield", "Gauteng", -25.7487, 28.2380, 4),
    ("Menlyn", "Gauteng", -25.7825, 28.2753, 4), ("Brooklyn (Pretoria)", "Gauteng", -25.7700, 28.2380, 3),
    ("Lynnwood", "Gauteng", -25.7650, 28.2800, 4), ("Faerie Glen", "Gauteng", -25.7850, 28.3050, 4),
    ("Montana (Pretoria)", "Gauteng", -25.6800, 28.2700, 5), ("Waterkloof", "Gauteng", -25.7900, 28.2450, 4),
    # Western Cape
    ("Rondebosch", "Western Cape", -33.9610, 18.4760, 4), ("Sea Point", "Western Cape", -33.9150, 18.3870, 4),
    ("Constantia", "Western Cape", -34.0200, 18.4500, 5), ("Table View", "Western Cape", -33.8240, 18.4910, 5),
    ("Milnerton", "Western Cape", -33.8700, 18.5100, 5), ("Pinelands", "Western Cape", -33.9370, 18.5070, 3),
    ("Kuils River", "Western Cape", -33.9270, 18.6830, 5), ("Brackenfell", "Western Cape", -33.8770, 18.6990, 5),
    ("Strand", "Western Cape", -34.1150, 18.8270, 6), ("Fish Hoek", "Western Cape", -34.1370, 18.4300, 5),
    ("Hout Bay", "Western Cape", -34.0450, 18.3570, 4), ("Wellington", "Western Cape", -33.6390, 19.0110, 8),
    ("Malmesbury", "Western Cape", -33.4600, 18.7270, 8), ("Vredenburg", "Western Cape", -32.9060, 17.9900, 10),
    ("Saldanha", "Western Cape", -33.0110, 17.9440, 8), ("Robertson", "Western Cape", -33.8030, 19.8860, 8),
    ("Swellendam", "Western Cape", -34.0230, 20.4420, 8), ("Oudtshoorn", "Western Cape", -33.5900, 22.2010, 10),
    ("Plettenberg Bay", "Western Cape", -34.0530, 23.3720, 8), ("Beaufort West", "Western Cape", -32.3570, 22.5830, 10),
    ("Caledon", "Western Cape", -34.2300, 19.4270, 8), ("Ceres", "Western Cape", -33.3690, 19.3100, 8),
    ("Vredendal", "Western Cape", -31.6680, 18.5020, 10), ("Franschhoek", "Western Cape", -33.9130, 19.1210, 6),
    ("Bredasdorp", "Western Cape", -34.5320, 20.0400, 8),
    # KwaZulu-Natal
    ("Westville", "KwaZulu-Natal", -29.8380, 30.9250, 5), ("Pinetown", "KwaZulu-Natal", -29.8170, 30.8580, 6),
    ("Hillcrest", "KwaZulu-Natal", -29.7800, 30.7630, 6), ("Durban North", "KwaZulu-Natal", -29.7930, 31.0350, 4),
    ("Berea (Durban)", "KwaZulu-Natal", -29.8500, 31.0000, 3), ("Amanzimtoti", "KwaZulu-Natal", -30.0560, 30.8850, 6),
    ("Ladysmith", "KwaZulu-Natal", -28.5600, 29.7810, 10), ("Vryheid", "KwaZulu-Natal", -27.7690, 30.7920, 10),
    ("Empangeni", "KwaZulu-Natal", -28.7620, 31.8930, 8), ("KwaDukuza (Stanger)", "KwaZulu-Natal", -29.3380, 31.2900, 8),
    ("Howick", "KwaZulu-Natal", -29.4800, 30.2300, 8), ("Margate", "KwaZulu-Natal", -30.8640, 30.3700, 8),
    ("Kokstad", "KwaZulu-Natal", -30.5470, 29.4240, 10), ("Estcourt", "KwaZulu-Natal", -29.0070, 29.8710, 8),
    ("Dundee", "KwaZulu-Natal", -28.1660, 30.2360, 8), ("Eshowe", "KwaZulu-Natal", -28.8920, 31.4690, 8),
    ("Scottburgh", "KwaZulu-Natal", -30.2870, 30.7530, 6),
    # Eastern Cape
    ("Kariega (Uitenhage)", "Eastern Cape", -33.7570, 25.3970, 10), ("Jeffreys Bay", "Eastern Cape", -34.0500, 24.9200, 8),
    ("Komani (Queenstown)", "Eastern Cape", -31.8970, 26.8750, 10), ("Graaff-Reinet", "Eastern Cape", -32.2520, 24.5310, 8),
    ("Port Alfred", "Eastern Cape", -33.5900, 26.8910, 8), ("Qonce (King William's Town)", "Eastern Cape", -32.8780, 27.3920, 8),
    ("Cradock", "Eastern Cape", -32.1640, 25.6190, 8), ("Aliwal North", "Eastern Cape", -30.6930, 26.7110, 8),
    ("Butterworth", "Eastern Cape", -32.3300, 28.1500, 8), ("Humansdorp", "Eastern Cape", -34.0300, 24.7700, 6),
    # Free State
    ("Sasolburg", "Free State", -26.8130, 27.8170, 8), ("Kroonstad", "Free State", -27.6500, 27.2340, 10),
    ("Parys", "Free State", -26.9030, 27.4560, 8), ("Harrismith", "Free State", -28.2730, 29.1290, 8),
    ("Phuthaditjhaba", "Free State", -28.5240, 28.8160, 8), ("Bothaville", "Free State", -27.3880, 26.6170, 8),
    ("Virginia", "Free State", -28.1040, 26.8650, 8), ("Ficksburg", "Free State", -28.8740, 27.8790, 8),
    # Limpopo
    ("Thohoyandou", "Limpopo", -22.9450, 30.4850, 10), ("Makhado (Louis Trichardt)", "Limpopo", -23.0430, 29.9030, 8),
    ("Mokopane", "Limpopo", -24.1940, 29.0100, 8), ("Lephalale", "Limpopo", -23.6750, 27.7060, 10),
    ("Bela-Bela", "Limpopo", -24.8850, 28.2930, 8), ("Phalaborwa", "Limpopo", -23.9430, 31.1410, 8),
    ("Musina", "Limpopo", -22.3380, 30.0410, 8), ("Modimolle", "Limpopo", -24.7000, 28.4060, 8),
    ("Burgersfort", "Limpopo", -24.6700, 30.3250, 8), ("Giyani", "Limpopo", -23.3030, 30.7170, 8),
    # Mpumalanga
    ("White River", "Mpumalanga", -25.3310, 31.0110, 8), ("Ermelo", "Mpumalanga", -26.5330, 29.9830, 8),
    ("Standerton", "Mpumalanga", -26.9330, 29.2410, 8), ("Barberton", "Mpumalanga", -25.7870, 31.0530, 8),
    ("Hazyview", "Mpumalanga", -25.0480, 31.1270, 8), ("eMkhondo (Piet Retief)", "Mpumalanga", -27.0070, 30.8130, 8),
    ("Mashishing (Lydenburg)", "Mpumalanga", -25.0960, 30.4590, 8), ("Malelane", "Mpumalanga", -25.4820, 31.5140, 6),
    ("Bethal", "Mpumalanga", -26.4580, 29.4650, 8), ("Delmas", "Mpumalanga", -26.1460, 28.6800, 6),
    # North West
    ("Brits", "North West", -25.6340, 27.7800, 8), ("Hartbeespoort", "North West", -25.7466, 27.8890, 10),
    ("Lichtenburg", "North West", -26.1520, 26.1600, 8), ("Vryburg", "North West", -26.9560, 24.7290, 8),
    ("Zeerust", "North West", -25.5410, 26.0790, 8), ("Wolmaransstad", "North West", -27.1990, 25.9810, 6),
    # Northern Cape
    ("Springbok", "Northern Cape", -29.6640, 17.8860, 10), ("De Aar", "Northern Cape", -30.6500, 24.0120, 8),
    ("Kuruman", "Northern Cape", -27.4520, 23.4330, 8), ("Kathu", "Northern Cape", -27.6960, 23.0490, 8),
    ("Postmasburg", "Northern Cape", -28.3330, 23.0670, 8), ("Colesberg", "Northern Cape", -30.7200, 25.0970, 6),
    ("Calvinia", "Northern Cape", -31.4710, 19.7760, 6),
]

# category key -> (sector label, Google search keywords, OpenStreetMap tags)
#
# Keywords are the specific, high-intent terms clients type into Google ("divorce
# attorney", "RAF claims attorney", "biokineticist"). Each surfaces firms the generic
# term misses. The engine doesn't spend calls on all of them every time: it learns
# which keywords bring in qualified leads and uses the best few per search, while
# still trying untested ones (see worker.PHRASES_PER_RUN and metrics.rank_phrases).
# A category with no OpenStreetMap tags is searched on Google only.
CATEGORIES = {
    "attorneys": (
        "Law firm",
        ["attorneys", "law firm", "divorce attorney", "family law attorney", "RAF claims attorney",
         "personal injury attorney", "labour law attorney", "criminal defence attorney",
         "wills and estates attorney", "debt collection attorney", "commercial attorney", "eviction attorney"],
        ['"office"="lawyer"'],
    ),
    "conveyancing": (
        "Law firm",
        ["conveyancing attorneys", "conveyancer", "property transfer attorney", "bond registration attorney"],
        [],
    ),
    "medical": (
        "Private practice: medical",
        ["general practitioner doctor private practice", "family doctor", "GP practice", "medical practice",
         "paediatrician", "gynaecologist", "dermatologist", "travel clinic doctor"],
        ['"amenity"="doctors"', '"healthcare"="doctor"'],
    ),
    "dental": (
        "Private practice: dental",
        ["dentist", "dental practice", "family dentist", "emergency dentist", "orthodontist",
         "cosmetic dentist", "teeth whitening dentist", "oral hygienist"],
        ['"amenity"="dentist"', '"healthcare"="dentist"'],
    ),
    "allied_health": (
        "Private practice: allied health",
        ["physiotherapist", "sports physiotherapist", "psychologist practice", "counselling psychologist",
         "optometrist", "eye test optometrist", "occupational therapist", "biokineticist"],
        ['"healthcare"="physiotherapist"', '"healthcare"="psychotherapist"', '"healthcare"="optometrist"'],
    ),
    "therapy": (
        "Private practice: allied health",
        ["speech therapist", "audiologist", "hearing test clinic", "dietitian", "registered dietitian"],
        ['"healthcare"="speech_therapist"', '"healthcare"="audiologist"'],
    ),
    "chiro_podiatry": (
        "Private practice: allied health",
        ["chiropractor", "podiatrist", "foot clinic podiatry"],
        ['"healthcare"="podiatrist"', '"healthcare"="chiropractor"'],
    ),
    "accounting": (
        "Finance: accounting & tax",
        ["accountants", "accounting firm", "small business accountant", "bookkeeping services",
         "chartered accountant", "company registration and accounting", "independent reviewer accountant"],
        ['"office"="accountant"', '"office"="tax_advisor"'],
    ),
    "payroll_tax": (
        "Finance: accounting & tax",
        ["tax practitioner", "SARS tax practitioner", "tax return help", "tax consultant", "payroll services"],
        [],
    ),
    "financial_advice": (
        "Finance: financial advisers",
        ["financial advisor", "independent financial adviser", "financial planner", "retirement planning advisor",
         "wealth management", "investment advisor", "estate planning financial planner"],
        ['"office"="financial_advisor"', '"office"="financial"'],
    ),
    "insurance": (
        "Finance: insurance brokers",
        ["insurance broker", "short term insurance broker", "medical aid broker", "life insurance broker",
         "business insurance broker", "car insurance broker"],
        ['"office"="insurance"'],
    ),
}

SECTORS = sorted({c[0] for c in CATEGORIES.values()})

# Big national names and chains. Matched against the normalised company name.
LARGE_FIRM_MARKERS = [
    "webberwentzel", "bowmans", "ensafrica", "cliffedekker", "nortonrose", "werksmans",
    "bakermckenzie", "adamsadams", "spoorfisher", "fasken", "glynmarais", "allenovery", "dlapiper",
    "deloitte", "pwc", "pricewaterhouse", "kpmg", "ernstyoung", "bdo", "mazars", "grantthornton",
    "nexia", "moorestephens", "oldmutual", "sanlam", "discovery", "liberty", "momentum",
    "allangray", "investec", "stanlib", "psg", "absa", "fnb", "nedbank", "standardbank",
    "capitec", "legalaid", "netcare", "mediclinic", "lifehealthcare", "specsavers", "dischem", "clicks",
    "spectacularsavers", "torgaoptical", "mellins", "intercare", "hollard", "outsurance",
]
