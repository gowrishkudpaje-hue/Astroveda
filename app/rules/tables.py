"""Traditional lookup tables for marriage matching.

Indices: signs 0..11 (0 = Mesha/Aries), nakshatras 0..26 (0 = Ashwini).
These tables are the widely published versions used by mainstream Indian
almanacs and software. Where traditions differ the difference is documented
at the point of use, and the variant is selectable.
"""

from __future__ import annotations

# --------------------------------------------------------------- Varna (sign)
# 3 Brahmin (water), 2 Kshatriya (fire), 1 Vaishya (earth), 0 Shudra (air)
VARNA_NAMES = ["Shudra", "Vaishya", "Kshatriya", "Brahmin"]
SIGN_VARNA = [2, 1, 0, 3] * 3  # Aries fire, Taurus earth, Gemini air, Cancer water ...

# --------------------------------------------------------------- Vashya (sign)
VASHYA_GROUPS = ["Chatushpada (quadruped)", "Manava (human)", "Jalachara (water)", "Vanachara (wild)", "Keeta (insect)"]


def vashya_group(sign: int, deg_in_sign: float) -> int:
    if sign in (0, 1):
        return 0
    if sign in (2, 5, 6, 10):
        return 1
    if sign in (3, 11):
        return 2
    if sign == 4:
        return 3
    if sign == 7:
        return 4
    if sign == 8:  # Sagittarius: first half human, second half quadruped
        return 1 if deg_in_sign < 15 else 0
    if sign == 9:  # Capricorn: first half quadruped, second half water
        return 0 if deg_in_sign < 15 else 2
    raise ValueError(sign)


# Groom group (row) vs bride group (column).
VASHYA_SCORE = [
    # Chat Manav Jala Vana Keeta
    [2.0, 1.0, 1.0, 0.5, 1.0],  # Chatushpada
    [1.0, 2.0, 0.5, 0.0, 1.0],  # Manava
    [1.0, 0.5, 2.0, 1.0, 1.0],  # Jalachara
    [0.5, 0.0, 1.0, 2.0, 0.0],  # Vanachara
    [1.0, 1.0, 1.0, 0.0, 2.0],  # Keeta
]

# --------------------------------------------------------------- Yoni (nakshatra)
YONI_ANIMALS = ["Horse", "Elephant", "Sheep", "Serpent", "Dog", "Cat", "Rat", "Cow",
                "Buffalo", "Tiger", "Deer", "Monkey", "Mongoose", "Lion"]
# (animal index, gender) per nakshatra
NAKSHATRA_YONI = [
    (0, "m"), (1, "m"), (2, "f"), (3, "m"), (3, "f"), (4, "f"), (5, "f"), (2, "m"), (5, "m"),
    (6, "m"), (6, "f"), (7, "m"), (8, "f"), (9, "f"), (8, "m"), (9, "m"), (10, "f"), (10, "m"),
    (4, "m"), (11, "m"), (12, "m"), (11, "f"), (13, "f"), (0, "f"), (13, "m"), (7, "f"), (1, "f"),
]
YONI_SCORE = [
    [4, 2, 2, 3, 2, 2, 2, 1, 0, 1, 3, 3, 2, 1],
    [2, 4, 3, 3, 2, 2, 2, 2, 3, 1, 2, 3, 2, 0],
    [2, 3, 4, 2, 1, 2, 1, 3, 3, 1, 2, 0, 3, 1],
    [3, 3, 2, 4, 2, 1, 1, 1, 1, 2, 2, 2, 0, 2],
    [2, 2, 1, 2, 4, 2, 1, 2, 2, 1, 0, 2, 1, 1],
    [2, 2, 2, 1, 2, 4, 0, 2, 2, 1, 3, 3, 2, 1],
    [2, 2, 1, 1, 1, 0, 4, 2, 2, 2, 2, 2, 1, 2],
    [1, 2, 3, 1, 2, 2, 2, 4, 3, 0, 3, 2, 2, 1],
    [0, 3, 3, 1, 2, 2, 2, 3, 4, 1, 2, 2, 2, 1],
    [1, 1, 1, 2, 1, 1, 2, 0, 1, 4, 1, 1, 2, 1],
    [3, 2, 2, 2, 0, 3, 2, 3, 2, 1, 4, 2, 2, 1],
    [3, 3, 0, 2, 2, 3, 2, 2, 2, 1, 2, 4, 3, 2],
    [2, 2, 3, 0, 1, 2, 1, 2, 2, 2, 2, 3, 4, 2],
    [1, 0, 1, 2, 1, 1, 2, 1, 1, 1, 1, 2, 2, 4],
]
YONI_ENEMIES = {frozenset(p) for p in [(0, 8), (1, 13), (2, 11), (3, 12), (4, 10), (5, 6), (7, 9)]}

# --------------------------------------------------------------- Gana (nakshatra)
GANA_NAMES = ["Deva", "Manushya", "Rakshasa"]
_D, _M, _R = 0, 1, 2
NAKSHATRA_GANA = [
    _D, _M, _R, _M, _D, _M, _D, _D, _R,  # Ashwini .. Ashlesha
    _R, _M, _M, _D, _R, _D, _R, _D, _R,  # Magha .. Jyeshtha
    _R, _M, _M, _D, _R, _R, _M, _M, _D,  # Mula .. Revati
]
# Groom gana (row) vs bride gana (column)
GANA_SCORE = [
    [6, 6, 1],  # Deva groom
    [5, 6, 0],  # Manushya groom
    [1, 0, 6],  # Rakshasa groom
]

# --------------------------------------------------------------- Nadi (nakshatra)
NADI_NAMES = ["Adi (Vata)", "Madhya (Pitta)", "Antya (Kapha)"]
NAKSHATRA_NADI = [[0, 1, 2, 2, 1, 0][i % 6] for i in range(27)]

# --------------------------------------------------------------- Rajju (nakshatra)
RAJJU_NAMES = ["Pada (feet)", "Kati (waist)", "Nabhi (navel)", "Kantha (neck)", "Siro (head)"]
NAKSHATRA_RAJJU = [[0, 1, 2, 3, 4, 3, 2, 1, 0][i % 9] for i in range(27)]

# --------------------------------------------------------------- Vedha pairs (nakshatra)
_VEDHA_PAIRS = [(0, 17), (1, 16), (2, 15), (3, 14), (5, 21), (6, 20), (7, 19), (8, 18),
                (9, 26), (10, 25), (11, 24), (12, 23), (4, 22), (4, 13), (13, 22)]
VEDHA = {frozenset(p) for p in _VEDHA_PAIRS}

# --------------------------------------------------------------- Vasya signs (Porutham)
# Signs that are "vasya" (under the influence) of each sign, per South Indian texts.
SIGN_VASYA = {
    0: {4, 7}, 1: {3, 6}, 2: {5}, 3: {7, 8}, 4: {6}, 5: {11, 2},
    6: {9, 5}, 7: {3}, 8: {11}, 9: {0, 10}, 10: {0}, 11: {9},
}

# Nakshatras for which the same birth star for both partners is traditionally
# acceptable in Dina Porutham (Tamil practice; other lists exist).
SAME_STAR_ACCEPTED = {3, 5, 9, 12, 15, 21, 25, 26}
