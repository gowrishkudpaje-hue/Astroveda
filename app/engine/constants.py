"""Static astronomical/astrological reference data used by the calculation engine.

Signs are indexed 0..11 (0 = Mesha/Aries). Nakshatras 0..26 (0 = Ashwini).
Nothing in here is a calculated result; these are the fixed tables that the
traditional rules are defined over.
"""

from __future__ import annotations

SIGNS = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
]
SIGNS_SANSKRIT = [
    "Mesha", "Vrishabha", "Mithuna", "Karka", "Simha", "Kanya",
    "Tula", "Vrishchika", "Dhanu", "Makara", "Kumbha", "Meena",
]

# Planet keys used across the API.
PLANETS = ["sun", "moon", "mars", "mercury", "jupiter", "venus", "saturn", "rahu", "ketu"]
PLANET_NAMES = {
    "sun": ("Sun", "Surya"),
    "moon": ("Moon", "Chandra"),
    "mars": ("Mars", "Mangala"),
    "mercury": ("Mercury", "Budha"),
    "jupiter": ("Jupiter", "Guru"),
    "venus": ("Venus", "Shukra"),
    "saturn": ("Saturn", "Shani"),
    "rahu": ("Rahu", "Rahu"),
    "ketu": ("Ketu", "Ketu"),
}

# Sign lords (0 = Aries ... 11 = Pisces)
SIGN_LORDS = [
    "mars", "venus", "mercury", "moon", "sun", "mercury",
    "venus", "mars", "jupiter", "saturn", "saturn", "jupiter",
]

# Sign qualities
MOVABLE, FIXED, DUAL = "movable", "fixed", "dual"
SIGN_MODALITY = [MOVABLE, FIXED, DUAL] * 4
SIGN_ELEMENT = ["fire", "earth", "air", "water"] * 3

NAKSHATRAS = [
    "Ashwini", "Bharani", "Krittika", "Rohini", "Mrigashira", "Ardra",
    "Punarvasu", "Pushya", "Ashlesha", "Magha", "Purva Phalguni", "Uttara Phalguni",
    "Hasta", "Chitra", "Swati", "Vishakha", "Anuradha", "Jyeshtha",
    "Mula", "Purva Ashadha", "Uttara Ashadha", "Shravana", "Dhanishta", "Shatabhisha",
    "Purva Bhadrapada", "Uttara Bhadrapada", "Revati",
]
NAKSHATRA_SPAN = 360.0 / 27.0  # 13°20'
PADA_SPAN = NAKSHATRA_SPAN / 4.0  # 3°20'

# Vimshottari dasha lords in sequence starting from Ashwini, and years.
DASHA_SEQUENCE = ["ketu", "venus", "sun", "moon", "mars", "rahu", "jupiter", "saturn", "mercury"]
DASHA_YEARS = {
    "ketu": 7, "venus": 20, "sun": 6, "moon": 10, "mars": 7,
    "rahu": 18, "jupiter": 16, "saturn": 19, "mercury": 17,
}
NAKSHATRA_LORDS = [DASHA_SEQUENCE[i % 9] for i in range(27)]

# Dignity tables (Brihat Parashara Hora Shastra).
# Exaltation sign and deepest exaltation degree within that sign.
EXALTATION = {
    "sun": (0, 10.0), "moon": (1, 3.0), "mars": (9, 28.0), "mercury": (5, 15.0),
    "jupiter": (3, 5.0), "venus": (11, 27.0), "saturn": (6, 20.0),
    # Nodes: traditions differ. Commonly cited: Rahu exalted in Taurus, Ketu in Scorpio.
    "rahu": (1, None), "ketu": (7, None),
}
# Moolatrikona sign and degree range within the sign.
MOOLATRIKONA = {
    "sun": (4, 0.0, 20.0), "moon": (1, 3.0, 30.0), "mars": (0, 0.0, 12.0),
    "mercury": (5, 15.0, 20.0), "jupiter": (8, 0.0, 10.0), "venus": (6, 0.0, 15.0),
    "saturn": (10, 0.0, 20.0),
}
OWN_SIGNS = {
    "sun": [4], "moon": [3], "mars": [0, 7], "mercury": [2, 5],
    "jupiter": [8, 11], "venus": [1, 6], "saturn": [9, 10],
}

# Naisargika (natural) friendships, BPHS.
NATURAL_FRIENDS = {
    "sun": {"moon", "mars", "jupiter"},
    "moon": {"sun", "mercury"},
    "mars": {"sun", "moon", "jupiter"},
    "mercury": {"sun", "venus"},
    "jupiter": {"sun", "moon", "mars"},
    "venus": {"mercury", "saturn"},
    "saturn": {"mercury", "venus"},
}
NATURAL_ENEMIES = {
    "sun": {"venus", "saturn"},
    "moon": set(),
    "mars": {"mercury"},
    "mercury": {"moon"},
    "jupiter": {"mercury", "venus"},
    "venus": {"sun", "moon"},
    "saturn": {"sun", "moon", "mars"},
}

# Special (graha drishti) aspects, counted inclusively in houses from the planet.
# Every planet aspects the 7th. Rahu/Ketu special aspects are tradition dependent
# and are reported separately (see aspects.py).
SPECIAL_ASPECTS = {
    "mars": [4, 7, 8],
    "jupiter": [5, 7, 9],
    "saturn": [3, 7, 10],
}
NODE_ASPECTS_OPTIONAL = [5, 7, 9]

# Combustion orbs in degrees from the Sun (Surya Siddhanta style values commonly used).
COMBUSTION_ORB = {
    "moon": 12.0, "mars": 17.0, "mercury": 14.0, "jupiter": 11.0, "venus": 10.0, "saturn": 15.0,
}
COMBUSTION_ORB_RETRO = {"mercury": 12.0, "venus": 8.0}

DIVISIONS = [1, 2, 3, 7, 9, 10, 12, 16, 20, 24, 30, 60]
DIVISION_NAMES = {
    1: "Rashi", 2: "Hora", 3: "Drekkana", 7: "Saptamsa", 9: "Navamsa",
    10: "Dashamsa", 12: "Dwadasamsa", 16: "Shodasamsa", 20: "Vimsamsa",
    24: "Chaturvimsamsa", 30: "Trimsamsa", 60: "Shashtiamsa",
}
DIVISION_SIGNIFICATION = {
    1: "Body, overall life",
    2: "Wealth",
    3: "Siblings, courage",
    7: "Children, progeny",
    9: "Spouse, dharma, strength of planets",
    10: "Career, status",
    12: "Parents",
    16: "Vehicles, comforts",
    20: "Spiritual practice",
    24: "Education, learning",
    30: "Misfortunes, challenges",
    60: "Past karma, overall assessment",
}
