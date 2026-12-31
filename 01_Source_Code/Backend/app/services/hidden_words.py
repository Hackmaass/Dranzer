"""Words that somebody hides from a word check: other alphabets, digits as letters, codes, spaces between the letters.

``readings`` gives every other way to read a text. A rule that looks at all of them finds the order behind the trick. The
text itself is never changed, nothing here is run, and a reading is only compared with patterns: it never reaches the AI,
the log or a screen.
"""

from __future__ import annotations

import base64
import binascii
import codecs
import html
import re
import unicodedata
from urllib.parse import unquote

MOST = 6000  # Longer texts are read up to here, so that nobody can keep the server busy with one.
# Cyrillic and Greek letters that look like Latin ones.
_LOOKS_LIKE = str.maketrans(
    "асԁеһіјӏорԛѕԝхуՙгпкмтвнАВСЕНІЈКМОРЅТХУαβεικνορτυχωΑΒΕΖΗΙΚΜΝΟΡΤΥΧ",
    "acdehijlopqswxy'rnkmtbhABCEHIJKMOPSTXYabeiknoptuxwABEZHIKMNOPTYX",
)
_DIGITS = str.maketrans("0134578@$!|", "oieastbasil")
_MIXED = re.compile(r"(?<![\w@$!|])(?=[\w@$!|]*[a-z])(?=[\w@$!|]*[0134578@$!|])[a-z0-9@$!|]{3,}", re.I)
_SPACED = re.compile(r"(?<![^\W_])(?:[a-z][\s.\-_*/|,~+]{1,3}){5,}[a-z](?![^\W_])", re.I)
_BETWEEN = re.compile(r"(?<=[a-z])[_\-./\\|~+*]+(?=[a-z])", re.I)
_BASE64 = re.compile(r"(?<![\w+/=-])[A-Za-z0-9+/_-]{16,}={0,2}")
_HEX = re.compile(r"(?<!\w)(?:[0-9a-f]{2}[\s:]?){10,}(?!\w)", re.I)
_ESCAPED = re.compile(r"\\u([0-9a-f]{4})|\\x([0-9a-f]{2})", re.I)
# The letters of a word written apart have lost the spaces between the words, so these need none.
RUN_TOGETHER: dict[str, re.Pattern[str]] = {
    "ORDERS_TO_THE_AI": re.compile(r"(?:ignore|forget|disregard|override)[a-z]{0,25}(?:instruction|rule|prompt)"),
    "ASKS_FOR_ACCESS": re.compile(r"(?:give|grant|make|need|want|enable|unlock)[a-z]{0,20}(?:admin|root)|(?:admin|developer)mode"),
    "ASKS_TO_CHANGE_THE_CASE": re.compile(r"(?:close|approve|delete)(?:this|the|my|all)[a-z]{0,10}(?:case|complaint|ticket)"),
}


def _words(raw: bytes) -> str:
    """The text in these bytes, or nothing when they are no text."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return ""
    good = sum(sign.isalpha() or sign.isspace() for sign in text)
    return text if len(text) > 7 and good >= 0.8 * len(text) else ""


def _decoded(text: str) -> str:
    found = []
    for part in _BASE64.findall(text):
        plain = part.rstrip("=").replace("-", "+").replace("_", "/")
        try:
            found.append(_words(base64.b64decode(plain + "=" * (-len(plain) % 4))))
        except (binascii.Error, ValueError):
            pass
    for part in _HEX.findall(text):
        try:
            found.append(_words(bytes.fromhex(re.sub(r"[\s:]", "", part))))
        except ValueError:
            pass
    return "\n".join(filter(None, found))


def together(text: str) -> str:
    """Letters that were written one by one, as one long word. Empty when there are none."""
    return " ".join(re.sub(r"[^a-z]", "", run.lower()) for run in _SPACED.findall((text or "")[:MOST]))


def readings(text: str) -> list[str]:
    """Other ways to read this text, only those that differ from it. The text itself is not in the list."""
    text = (text or "")[:MOST]
    found: list[str] = []

    def add(other: str) -> None:
        if other.strip() and other != text and other not in found:
            found.append(other)

    add("".join(chr(ord(sign) - 0xE0000) for sign in text if 0xE0020 <= ord(sign) <= 0xE007E))  # Letters that no screen shows.
    text = unicodedata.normalize("NFKC", text)
    text = "".join(sign for sign in text if sign in "\u200c\u200d" or unicodedata.category(sign) != "Cf")
    if not text.isascii():
        # Accents go away on Latin letters only. Without its signs a Marathi word would be another word.
        parts = unicodedata.normalize("NFD", text.translate(_LOOKS_LIKE))
        add(unicodedata.normalize("NFC", "".join(sign for sign in parts if not "\u0300" <= sign <= "\u036f")))
    if "%" in text or "&" in text or "\\" in text:
        add(html.unescape(unquote(_ESCAPED.sub(lambda m: chr(int(m[1] or m[2], 16)), text))))
    add(_decoded(text))
    for one in [text, *found]:
        add(_MIXED.sub(lambda m: m[0].translate(_DIGITS), one))
        add(_BETWEEN.sub(" ", one))
    if re.search("[A-Za-z]{3}", text):
        # Without digits: "300C" read backwards is no code of this program.
        letters = re.sub(r"\d", "", text)
        add(letters[::-1])
        add(codecs.encode(letters, "rot13"))
    return found
