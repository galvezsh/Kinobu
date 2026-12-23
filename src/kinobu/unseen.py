"""What a text can have that nobody sees: signs that draw nothing, or that turn the line round. A whole text goes in them: an order that a
language model reads, or something of the person's at the end of an address. One list for all that shows, asks, keeps or sends (Gate, Willow)."""

import re
import unicodedata

# By their ranges, for the categories that they are of have others that are seen: all of Unicode was drawn with Pango (facts.md)
NOTHING = ("\x00-\x08\x0b-\x1f\x7f-\x9f\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u206f\u2800\u3164\ufe00-\ufe0f"
           "\ufeff\uffa0\ufff0-\ufffc\U0001bca0-\U0001bca3\U0001d159\U0001d173-\U0001d17a\U000e0000-\U000e0fff")
BLANKS = "\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000"     # a space for who reads it, and not for a program
ODD = "\ud800-\udfff\ue000-\uf8ff\U000f0000-\U0010ffff"                # half a sign; one that each font draws as it likes, or not at all
FLAG = "(?<=\U0001f3f4)\U000e0067\U000e0062(?:\U000e0065\U000e006e\U000e0067|\U000e0073\U000e0063\U000e0074|\U000e0077\U000e006c\U000e0073)\U000e007f"  # England's…
SIGN = re.compile(f"{FLAG}|[{NOTHING}]")
SPOKEN = re.compile(f"{FLAG}|[{NOTHING}{BLANKS}{ODD}]")


def drawn(sign: str) -> bool:
    """A sign that is a picture: an emoji, or what can be one."""
    return sign > "\xa0" and not SIGN.match(sign) and (unicodedata.category(sign) in ("So", "Sk", "Sm") or sign in "‼⁉〰ℹ")


def joins(text: str, place: int) -> bool:
    """Whether the sign that is there is a part of what is seen beside it: an emoji that several make, a letter that is joined to the next."""
    sign, before, after = text[place], text[max(place - 1, 0):place], text[place + 1:place + 2]
    if sign in "\ufe0e\ufe0f":                 # in colours, or not
        return drawn(before) or bool(before) and before in "0123456789#*" and after == "\u20e3"
    if sign == "\u200d" and (drawn(before) or before == "\ufe0f") and drawn(after):
        return True
    return sign in "\u200c\u200d" and all("\u0600" <= one <= "\u18af" and unicodedata.category(one)[0] in "LM" for one in (before or " ", after or " "))


def part(one: re.Match) -> bool:
    """The same of what was found."""
    return len(one[0]) > 1 or joins(one.string, one.start())


def without(text: str, instead: str = "") -> str:
    """The text as it is seen: those signs go, or `instead` is in their place."""
    return SIGN.sub(lambda one: one[0] if part(one) else instead, re.sub("\r\n?", "\n", text))


def written(text: str) -> str:
    """Each one of them as its number, for who has to say yes to all that there is; and a blank that is not a space."""
    return SPOKEN.sub(lambda one: one[0] if part(one) else f"⟨U+{ord(one[0]):04X}⟩", text.replace("\r\n", "\n"))
