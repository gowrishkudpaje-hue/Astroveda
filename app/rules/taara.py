"""Taara (Tarabala) between two birth stars, shown as its own result.

Count the nakshatras from one person's birth star to the other's (the
starting star counts as 1) and take the remainder by 9. Each of the nine
taras has a traditional meaning. Taras 3 (Vipat), 5 (Pratyak) and 7
(Naidhana / Vadha) are inauspicious. The same counting gives the 3 Tara
points in Guna Milan and the Dina Porutham in South Indian matching.
"""

from __future__ import annotations

from ..engine.constants import NAKSHATRAS
from .ashtakoota import count_inclusive

TARAS = [
    ("Janma", "neutral", "Same group of stars as the birth star. Tradition reads it as familiar but asks for care, as both share similar strengths and weaknesses."),
    ("Sampat", "good", "Wealth and prosperity. Traditionally brings material comfort and growth to the relationship."),
    ("Vipat", "bad", "Obstacles. Traditionally linked with difficulties and losses that need patience."),
    ("Kshema", "good", "Well-being. Traditionally brings comfort, safety and good health to the partner."),
    ("Pratyak", "bad", "Opposition. Traditionally linked with disagreements and plans that get blocked."),
    ("Sadhana", "good", "Achievement. Traditionally helps the couple reach shared goals."),
    ("Naidhana", "bad", "Also called Vadha. The most inauspicious tara, traditionally linked with harm and serious obstacles."),
    ("Mitra", "good", "Friendship. Traditionally brings friendliness and mutual support."),
    ("Parama Mitra", "good", "Great friendship. Traditionally the best tara, bringing deep understanding."),
]
ROUNDS = ["first", "second", "third"]


def _direction(frm: int, to: int) -> dict:
    count = count_inclusive(frm, to, 27)
    num = count % 9 or 9
    name, quality, meaning = TARAS[num - 1]
    return {"from_star": NAKSHATRAS[frm], "to_star": NAKSHATRAS[to], "count": count, "tara_number": num,
            "tara": name, "round": ROUNDS[(count - 1) // 9], "quality": quality, "meaning": meaning}


def taara_match(bride_nak: int, groom_nak: int) -> dict:
    b2g = _direction(bride_nak, groom_nak)
    g2b = _direction(groom_nak, bride_nak)
    bad = [d for d in (b2g, g2b) if d["quality"] == "bad"]
    good = [d for d in (b2g, g2b) if d["quality"] == "good"]
    if bride_nak == groom_nak:
        verdict, level = "Same birth star", "mixed"
        text = ("Both have the same birth star (Janma tara both ways). Traditions differ: some stars are accepted when "
                "the padas differ, others are avoided. Check Dina Porutham and Rajju before deciding.")
    elif not bad and len(good) < 2:
        verdict, level = "Acceptable", "good"
        text = ("No inauspicious tara either way; one direction falls on Janma tara (the birth star's group), "
                "which tradition treats as neutral.")
    elif not bad:
        verdict, level = "Good both ways", "good"
        text = "The taras counted both ways are auspicious, traditionally a sign of health, harmony and support."
    elif len(bad) == 2:
        verdict, level = "Not favourable", "bad"
        text = "The taras counted both ways are inauspicious, which tradition reads as friction and obstacles."
    else:
        verdict, level = "Good one way", "mixed"
        text = "One direction is auspicious and the other is not. Many astrologers give more weight to the count from the bride's star to the groom's."
    if b2g["tara"] == "Naidhana":
        text += " Counting from the bride's star, the groom's star is Naidhana (Vadha) tara, which tradition treats most seriously."
    return {"bride_to_groom": b2g, "groom_to_bride": g2b, "verdict": verdict, "level": level, "text": text,
            "good_count": len(good),
            "rule": ("Count from one birth star to the other (the starting star counts as 1) and divide by 9. "
                     "Remainders 3 (Vipat), 5 (Pratyak) and 7 (Naidhana) are inauspicious; 1 (Janma) is neutral; "
                     "the rest are auspicious.")}
