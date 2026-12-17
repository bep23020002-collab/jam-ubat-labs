"""A second check against an official Malaysian medicine list (an MOH hospital formulary, data/formulary.json).

It makes "never guess" stronger, and it never fills in or corrects anything:
- a name that is CLOSE to a listed medicine but not the same may be a misread -> the name is marked unclear,
  and the family chooses (the listed spelling, or "the label is right") after checking with the pharmacist;
- a strength 3x or more away from every listed strength of that medicine (5mg read as 50mg) -> marked unclear;
- anything else is left exactly as read. Medicines not on the list are not flagged: a hospital list does not
  cover everything a private pharmacy sells.
"""

import difflib
import json
import re
from pathlib import Path

_DATA = json.loads((Path(__file__).parent / "data" / "formulary.json").read_text(encoding="utf-8"))
MEDICINES = _DATA["medicines"]
SOURCE = _DATA["source"]

# Same medicine, different name (label name -> name used in the list).
ALIASES = {
    "FUROSEMIDE": "FRUSEMIDE", "ASPIRIN": "ACETYLSALICYLIC ACID", "ACETAMINOPHEN": "PARACETAMOL",
    "ALBUTEROL": "SALBUTAMOL", "LIDOCAINE": "LIGNOCAINE", "EPINEPHRINE": "ADRENALINE", "CEPHALEXIN": "CEFALEXIN",
    "AMOXYCILLIN": "AMOXICILLIN", "SULFASALAZINE": "SULPHASALAZINE", "CHLORPHENAMINE": "CHLORPHENIRAMINE",
    "BECLOMETASONE": "BECLOMETHASONE", "BENDROFLUMETHIAZIDE": "BENDROFLUAZIDE", "RIFAMPIN": "RIFAMPICIN",
    "NITROGLYCERIN": "GLYCERYL TRINITRATE", "LEVOTHYROXINE": "THYROXINE", "VALPROIC ACID": "SODIUM VALPROATE",
}
ALIASES.update({v: k for k, v in list(ALIASES.items()) if v not in ALIASES})

SALT = re.compile(r"\b(?:HCL|HYDROCHLORIDE|SODIUM|POTASSIUM|CALCIUM|MALEATE|BESYLATE|BESILATE|MESYLATE|MESILATE|SULPHATE|"
                  r"SULFATE|FUMARATE|TARTRATE|SUCCINATE|CITRATE|PHOSPHATE|ACETATE|DIPROPIONATE|VALERATE|PROPIONATE|"
                  r"BROMIDE|DISODIUM|MONOHYDRATE|TRIHYDRATE|DIHYDRATE|HYCLATE|MAGNESIUM|TROMETAMOL|ARGININE)\b")
NEAR_CUTOFF = 0.85   # how alike two names must be to count as a possible misread
FAR_RATIO = 3.0      # a strength this many times away from every listed one is implausible


def canonical(name):
    words = re.sub(r"[^A-Z0-9 \-]", " ", str(name).upper()).split()
    if not words:
        return ""
    rest = SALT.sub("", " ".join(words[1:]))  # salts only after the first word: CALCIUM CARBONATE stays
    return re.sub(r"\s+", " ", f"{words[0]} {rest}").strip()


def find(name):
    """-> (list name, "exact" | "near") or (None, None)."""
    key = canonical(name)
    if not key:
        return None, None
    first = key.split()[0]
    for candidate in (key, ALIASES.get(key), first, ALIASES.get(first)):
        if candidate and candidate in MEDICINES:
            return candidate, "exact"
    if len(key) >= 6:
        close = difflib.get_close_matches(key, list(MEDICINES) + list(ALIASES), n=1, cutoff=NEAR_CUTOFF)
        if close:
            return ALIASES.get(close[0], close[0]) if close[0] not in MEDICINES else close[0], "near"
    return None, None


_AMOUNT = re.compile(r"(\d+(?:\.\d+)?)\s*(mcg|µg|mg|g|%|iu|units?|ml)\b(?:\s*/\s*(\d*(?:\.\d+)?\s*[a-z]+))?", re.I)
_TO_MG = {"mcg": 0.001, "µg": 0.001, "mg": 1.0, "g": 1000.0}


def _amount(text):
    m = _AMOUNT.search(str(text or ""))
    if not m:
        return None
    value, unit, per = float(m.group(1)), m.group(2).lower(), (m.group(3) or "").replace(" ", "").lower()
    if unit in _TO_MG:
        return value * _TO_MG[unit], "mg", per
    return value, unit.rstrip("s"), per


def implausible(strength, listed):
    """True when the read strength is FAR_RATIO times away from every listed strength in the same unit."""
    read = _amount(strength)
    if not read or read[0] <= 0:
        return False
    same_kind = [a for a in map(_amount, listed) if a and a[1] == read[1] and a[2] == read[2] and a[0] > 0]
    if not same_kind:
        return False
    return min(max(read[0] / a[0], a[0] / read[0]) for a in same_kind) >= FAR_RATIO


_NOT_NAME = {"TABLET", "TABLETS", "TAB", "TABS", "CAPSULE", "CAPSULES", "CAP", "CAPS", "CREAM", "OINTMENT", "SYRUP",
             "SUSPENSION", "INJECTION", "INHALER", "GEL", "LOTION", "DROPS", "DROP", "SOLUTION", "LIQUID", "ORAL", "SACHET",
             "MG", "MCG", "ML", "G", "IU", "SR", "XR", "MR", "ER", "CR", "FILM", "COATED", "PUFF", "PUFFS", "BIJI", "KAPSUL"}


def printed_name(text):
    """The name part of a copied name line: 'METFROMIN 500mg TABLET' -> 'METFROMIN'."""
    words = re.sub(r"[^A-Za-z0-9 \-]", " ", str(text or "")).upper().split()
    return " ".join(w for w in words if not re.search(r"\d", w) and w not in _NOT_NAME)


def _flag(label, field):
    unclear = label.setdefault("unclear_fields", [])
    if field not in unclear:
        unclear.append(field)


def check(label, problems):
    """Compare one normalized label with the list. Changes only to mark a field unclear; returns a hint for the page."""
    hint = {"source": SOURCE}
    name = label.get("drug_name")
    if not name:
        return hint
    # Check the name as PRINTED (the copied evidence), not only the model's answer: a model may quietly
    # "correct" a misspelled label, or turn a brand into a generic name. Either way the family decides.
    read = printed_name((label.get("evidence") or {}).get("name_text")) or canonical(name)
    read_key, read_kind = find(read)
    name_key, name_kind = find(name)
    differs = canonical(read) != canonical(name) and read_key != name_key
    if read_kind == "near" or (differs and name_kind == "exact"):
        suggestion = read_key if read_kind == "near" else name_key
        hint.update(read_name=read, suggestion=suggestion)
        label["drug_name"] = None
        _flag(label, "drug_name")
        problems.append(f"drug_name: printed '{read}' is not '{suggestion}' on the MOH list; not guessed")
        return hint
    listed, kind = (name_key, name_kind) if name_kind == "exact" else (read_key, read_kind)
    if kind != "exact":
        return hint
    strengths = MEDICINES[listed]["strengths"]
    hint.update(listed_as=listed, listed_strengths=strengths)
    strength = label.get("strength")
    if strength and implausible(strength, strengths):
        hint["read_strength"] = strength
        label["strength"] = None
        _flag(label, "strength")
        problems.append(f"strength: '{strength}' is far from every listed strength of {listed} {strengths}; not guessed")
    return hint
