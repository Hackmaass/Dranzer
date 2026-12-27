"""What the chat understands without any model: yes, no, a taluka, a time, a landmark.

These rules answer at once, and they keep the chat working when Sarvam and Gemini are away.
"""

from __future__ import annotations

import re
import unicodedata

from app.services.district import DEVANAGARI as _DEV, DISTRICT


def _simple(text: str) -> str:
    """One spelling for letters that people mix up: नाहीं = नाही = नाहि."""
    text = re.sub(r"[\u093c\u0901\u0902\u200c\u200d]", "", unicodedata.normalize("NFD", text))
    return text.replace("ी", "ि").replace("ू", "ु").replace("ॉ", "ा").replace("ॅ", "")


def fold(text: str) -> str:
    """Lower case, simple spelling, and only the words."""
    return re.sub(rf"[^a-z0-9{_DEV}]+", " ", _simple((text or "").lower())).strip()


def _folded(pattern: str) -> re.Pattern[str]:
    """For text that went through ``fold``. The pattern may use the normal spelling."""
    return re.compile(_simple(pattern))


def _plain(pattern: str) -> re.Pattern[str]:
    return re.compile(unicodedata.normalize("NFC", pattern), re.IGNORECASE)


def _phrases(text: str) -> frozenset[str]:
    return frozenset(fold(part) for part in text.split("|"))


# ------------------------------------------------------------------ short answers
_WHOLE = {
    "yes": _phrases(
        "हो|होय|हो हो|हो ना|होना|हो की|हो हो चालेल|हां|हाँ|हा|हाँ हाँ|जी|जी हाँ|हाँ जी|बरोबर|बरोबर आहे|हो बरोबर आहे|हो बरोबर|एकदम बरोबर"
        "|ठीक|ठीक आहे|हो ठीक आहे|ठीक है|हाँ ठीक है|चालेल|हो चालेल|नोंदवा|हो नोंदवा|नोंदव|नोंदवून टाका|हो बरोबर आहे नोंदवा|बरोबर आहे नोंदवा"
        "|करा|हो करा|करून टाका|पाठवा|हो पाठवा|हो कळवा|कळवा|सही|सही है|हाँ सही है|कर दो|हाँ कर दो|कर दीजिए|हाँ कर दीजिए|दर्ज कर दो|दर्ज करो"
        "|दर्ज कर दीजिए|हाँ दर्ज कर दीजिए|हाँ दर्ज कर दो|बता दो|हाँ बता दो|बता दीजिए|हाँ सही है कर दो|yes|yeah|yep|ok|okay|yes please|yes ok|correct|right"
        "|yes correct|yes right|that is right|that s right|yes that is right|yes that s right|sure|go ahead|yes go ahead|ok go ahead|register it|yes register it|please register it"
        "|yes tell them|ho|hoy|ho ho|haan|han|ha|ji|ji haan|haan ji|barobar|barobar ahe|ho barobar ahe|sahi hai|haan sahi hai|theek hai|thik ahe|nondva|ho nondva"
        "|chalel|ho chalel|दर्ज करें|हाँ दर्ज करें"
    ),
    "no": _phrases("नाही|नाय|नाही हो|नको|नको नको|नहीं|नही|जी नहीं|ना|no|nope|no thanks|nahi|nako|nahin"),
    "stop": _phrases(
        "राहू दे|राहू द्या|नको राहू दे|नको राहू द्या|जाऊ दे|जाऊ द्या|सोडा|सोडून द्या|रद्द करा|नको तक्रार|रहने दो|रहने दीजिए|नहीं रहने दो|छोड़ो|छोड़ दो|जाने दो|रद्द करो"
        "|cancel|cancel it|stop|never mind|leave it|no leave it|forget it|rahu de|rahu dya|rehne do|chhodo|do not register|don t register"
    ),
    "unknown": _phrases(
        "माहीत नाही|मला माहीत नाही|काही माहीत नाही|आठवत नाही|मला आठवत नाही|सांगता येत नाही|नक्की माहीत नाही|काहीच नाही|काही नाही जवळ|जवळ काही नाही|पता नहीं|मुझे पता नहीं"
        "|नहीं पता|मुझे नहीं पता|मालूम नहीं|याद नहीं|याद नहीं है|कुछ नहीं है|don t know|i don t know|do not know|i do not know|no idea|not sure|i am not sure|i don t remember"
        "|mahit nahi|mala mahit nahi|pata nahi|pata nahin|malum nahi"
    ),
    "greeting": _phrases(
        "नमस्कार|नमस्कार ताई|राम राम|राम राम ताई|जय भीम|जय महाराष्ट्र|जय जिजाऊ|नमस्ते|नमस्ते जी|सलाम|अस्सलाम वालेकुम|आदाब|प्रणाम|शुभ सकाळ|hello|hi|hey|hi there|hello there"
        "|good morning|good evening|good afternoon|namaskar|namaste|ram ram|jai bhim|salam"
    ),
    "thanks": _phrases(
        "धन्यवाद|खूप धन्यवाद|थँक्यू|थँक यू|थैंक यू|थैंक्स|आभारी आहे|शुक्रिया|बहुत शुक्रिया|बहुत धन्यवाद|thanks|thank you|thank you so much|thank you very much|dhanyavad|shukriya|bye|ok bye|ok thanks"
    ),
}
# "Yes, that is right, register it": several ways to say yes in one breath. "Ha ha ha" is a laugh.
_ONE_YES = "|".join(sorted((re.escape(phrase) for phrase in _WHOLE["yes"] - _phrases("हा|ha")), key=len, reverse=True))
_ONLY_YES = re.compile(rf"(?:{_ONE_YES})(?: (?:{_ONE_YES}))+")
_BUT = _folded(
    rf"(?<![{_DEV}a-z])(?:पण|परंतु|लेकिन|मगर|पर(?![{_DEV}])|किंतु|but|however|except|wait|थांब|रुक|नाही|नाय|नको|नहीं|नका|मत(?![{_DEV}])|no(?![a-z])|not|nahi|nako|pan(?![a-z])|lekin"
    r"|चुक|गलत|wrong|बदल|change|instead)"
)
_YES_START = _folded(rf"^(?:हो|होय|हां|जी|yes|yeah|yep|ho|haan|han|ok)(?![{_DEV}a-z])")
_NO_START = _folded(rf"^(?:नाही|नाय|नको|नहीं|ना|no|nope|nahi|nako|nahin)(?![{_DEV}a-z])")


def whole_message(text: str) -> str | None:
    """yes, no, stop, unknown, greeting or thanks, when the message says nothing else."""
    words = fold(text)
    known = next((meaning for meaning, phrases in _WHOLE.items() if words in phrases), None)
    return known or ("yes" if _ONLY_YES.fullmatch(words) else None)


def says_but(text: str) -> bool:
    return bool(_BUT.search(fold(text)))


def starts_with_yes(text: str) -> bool:
    return bool(_YES_START.match(fold(text)))


def starts_with_no(text: str) -> bool:
    return bool(_NO_START.match(fold(text)))


# ------------------------------------------------------------------ what the person wants
_COMPLAINT = r"(?:तक्रार|शिकायत|takrar|shikayat|complaint|काम(?!\s*कर)|case|ticket)"
_WHAT_HAPPENED = r"(?:काय झाल|काय झालय|कुठपर्यंत|स्थिती|क्या हुआ|कहाँ तक|kay z?jhal|kay zal|kya hua|status|update|happen|progress)"
_STATUS = _folded(
    rf"{_COMPLAINT}\S*(?: \S+){{0,4}} {_WHAT_HAPPENED}|{_WHAT_HAPPENED}\S*(?: \S+){{0,4}} {_COMPLAINT}"
    r"|^(?:any )?(?:status|updates?|news)$|^(?:काही|कोई) (?:अपडेट|खबर)|(?:is|are) there any (?:update|news|progress)"
)
_STILL_BROKEN = _folded(
    r"अजून|परत (?:बंद|तस|सुरू|झाल|खराब)|तसच|तसंच|पुन्हा|झालच नाही|झालं नाही|नाही झाल|थोडच|थोडं झाल|अभी भी|अब भी|फिर से|वैसा ही|नहीं हुआ|हुआ नहीं"
    r"|not (?:fixed|done|solved|working|yet)|still|again|same problem|ajun|tasach|zala nahi|nahi zala|nahi hua|hua nahi|abhi bhi"
)
_REPAIRED = _folded(
    r"झाल|सुटल|आलं पाणी|येतंय|येत आहे|लागल|दुरुस्त|हो गया|हो गई|ठीक है|आ रहा|आ रही|बन गया|सुधर|fixed|solved|repaired|working now|is back|done|resolved|zala|zal|ho gaya|thik"
)
_ASKING = _folded(
    r"(?:^| )(?:कोण|कुठ|कस|कश|कधी|काय|क्या|कौन|कब|कैस|क्यों|कितन|किती|का(?: |$)|who|what|when|why|how|can|does|will|which|where|is|are|kon|kay|kiti|kaun|kya|kab)"
)
_ABOUT_ME = _folded(
    r"(?:तू|तुम्ही|आपण|तुम|आप) (?:कोण|कौन|माणूस|मशीन|रोबोट|इंसान|खर|असल)|माणूस (?:आहे|आहात|आहेस)|(?:इंसान|मशीन|रोबोट) (?:आहे|आहात|हैं|है|हो|का|या)"
    r"|who are you|what are you|are you (?:a |an |real|human)|tu kon|tumhi kon|aap kaun|tum kaun"
)
_ABOUT_TIME = _folded(
    r"किती (?:दिवस|वेळ)|कधी (?:होईल|होणार)|कधीपर्यंत|कितने दिन|कितना समय|कब तक|कब होगा|how long|how many days|when will|by when|kiti divas|kitne din|kab tak"
)
_ABOUT_WHY = _folded(r"कशाला|कशासाठी|का विचार|का पाहिजे|क्यों|किसलिए|किस लिए|why|kashala|kyu|kyon")
_ABOUT_NAME = _folded(
    r"(?:नाव|नाम|ओळख|पहचान|name|naav|naam|identity)\S*(?: \S+){0,5} (?:का$|क्या|कोण|कौन|who|see|show|दिस|कळ|पता|येईल)|(?:कोणाला|कुणाला|किसको|किसे|who)(?: \S+){0,5} (?:कळ|दिस|पता|see|know)"
)
_ABOUT_MONEY = _folded(r"पैसे|पैसा|फी लाग|खर्च|शुल्क|मोफत|मुफ्त|cost|fees?(?![a-z])|free|charge|money|paise|kharch")
_HIDE_ME = _folded(
    r"(?:नाव|नाम|ओळख|पहचान|name|naav|naam)\S*(?: \S+){0,3} (?:नको|लपव|गुप्त|नका|नहीं|मत|छिपा|छुपा|hide|secret|private|not|nako)|(?:hide|don t (?:show|tell|use)|do not (?:show|tell|use)|without)(?: \S+){0,3} (?:name|identity)"
    r"|नाव न (?:देता|सांगता)|बिना नाम"
)


def about(text: str) -> str | None:
    """The questions people ask the helper itself. Each has a fixed, true answer."""
    words = fold(text)
    for name, pattern in (
        ("who_am_i", _ABOUT_ME), ("how_long", _ABOUT_TIME), ("about_name", _ABOUT_NAME), ("why_ask", _ABOUT_WHY),
        ("it_is_free", _ABOUT_MONEY),
    ):
        if pattern.search(words):
            return name
    return None


_MEANT = _folded(r"म्हणायच|म्हणाल|म्हणत होत|कहना था|कहना चाहत|मतलब था|i meant|i mean |not that")
_MEANT_WORDS = _plain(
    rf"(?:मला )?(?:असं |असे )?म्हणाय[{_DEV}]*(?: होत[{_DEV}]*| आहे)?(?: मला)?(?: की(?![{_DEV}]))?"
    rf"|(?:मुझे |मेरा )?(?:यह |ये )?(?:कहना|मतलब) (?:था|है)(?: कि(?![{_DEV}]))?|\bi mean(?:t)?\b(?: to say)?(?: that\b)?"
)
_TO_ME = _plain(rf"^(?:मुझे|मला|मेरा)(?![{_DEV}])\s*")
_ONLY_DENIES = _folded(
    r"^(?:नाही|नहीं|नको|ना|no|not|nahi)$|^\S+(?: \S+){0,2} (?:नाही|नहीं|नव्हे|नको|nahi)$|^(?:no |not )\S+(?: \S+){0,3}$"
)


def meant_something_else(text: str) -> bool:
    """The person takes the first problem back: "no, I meant the street lights"."""
    return bool(_MEANT.search(fold(text)))


def what_was_meant(text: str) -> str:
    """"Not the water, I meant the street lights are off" is only about the lights."""
    if not meant_something_else(text):
        return text
    text = unicodedata.normalize("NFC", text)
    parts = [part for part in re.split(r"[,.;।]", text) if part.strip()]
    kept = [part for part in parts if len(parts) == 1 or _MEANT.search(fold(part)) or not _ONLY_DENIES.match(fold(part))]
    meant = ", ".join(filter(None, (_TO_ME.sub("", " ".join(_MEANT_WORDS.sub(" ", part).split())) for part in kept)))
    return meant if len(meant) >= 5 else text


_FACT = (
    r"(?:ठिकाण|जाग|पत्ता|गाव|तालुक|खूण|वेळ|दिवस|तारीख|जगह|पता|गाँव|गांव|समय|पहचान|place|area|village|taluka|address|time|date|location|landmark|spot)"
)
_WRONG = r"(?:चुक|गलत|बदल|वेगळ|दुसर|अलग|wrong|chang|differ|not (?:right|correct)|incorrect)"
_FACT_IS_WRONG = _folded(rf"{_FACT}\S*(?: \S+){{0,3}} {_WRONG}|{_WRONG}\S*(?: the| this)? {_FACT}")


def corrects_place_or_time(text: str) -> bool:
    """"The place is wrong, it is near the post office" says nothing new about the problem."""
    return bool(_FACT_IS_WRONG.search(fold(text)))


_FILLERS = _phrases(
    "अरे|अहो|अगं|अरं|वो|वह|ते|तो|ती|हे|ये|यह|क्या|काय|है|आहे|ना|न|हां|हाँ|हा|हो|जी|म्हणजे|मतलब|बघा|बघ|देखो|देखिए|सुनो|सुनिए|ऐका|तर|मग|और|आणि|अच्छा|बरं|बर|अं|हं|उम|मी|मैं|मला|मुझे"
    "|um|uh|hmm|well|so|you|know|like|i|mean|see|look|listen|okay|ok|the|a|and|that|this|it|is|are|na|arre|are|woh|wo|kya|hai|te|kay|mhanje|matlab"
)


def says_nothing(text: str) -> bool:
    """"अरे वो क्या है ना": the person is still looking for the words."""
    words = fold(text).split()
    return bool(words) and all(word in _FILLERS for word in words)


_LINKS = _plain(
    rf"^\s*(?:(?:हो|होय|हाँ|हां|जी|yes|yeah|ok|okay|ho|haan)\s*[,.]?\s+)?(?:(?:आणि|अन्|शिवाय|और|साथ में|and|also|plus)\s+)?(?:(?:also)\s+)?"
)


def without_link(text: str) -> str:
    """"And the street lights are out as well": how the sentence begins does not belong on the card."""
    return _LINKS.sub("", unicodedata.normalize("NFC", text), count=1) or text


def wants_no_name(text: str) -> bool:
    return bool(_HIDE_ME.search(fold(text))) and not text.strip().endswith("?")


def guess_intent(text: str, step: str) -> str:
    """The meaning of a message when no model can tell. ``step`` is the question that is open."""
    whole = whole_message(text)
    words = fold(text)
    if whole:
        return whole
    if step == "fixed":
        if _STILL_BROKEN.search(words) or starts_with_no(text):
            return "not_fixed"
        if _REPAIRED.search(words) or starts_with_yes(text):
            return "fixed"
    if _STATUS.search(words):
        return "status"
    if _ABOUT_ME.search(words) and len(words.split()) <= 7:
        return "question"
    if text.strip().endswith("?") and _ASKING.search(words):
        return "question"
    if step == "confirm":
        return "change"
    return "problem" if step in ("", "what", "fixed") else "answer"


# ------------------------------------------------------------------ the taluka
def _name(text: str) -> str:
    """Latin spellings of a place vary more: Hadgaon = Hadgav, Degloor = Deglur."""
    text = re.sub(r"ga(?:on|av|aon|o|w)", "gav", fold(text))
    return text.replace("oo", "u").replace("ee", "i").replace("aa", "a").replace("w", "v")


_ENDING = _simple(
    r"(?:ात|त|ला|मध्ये|मधे|मधील|मधून|मधल्या|च्या|चा|ची|चे|चं|हून|जवळ|तील|में|से|का|की|के|la|madhe|madhye|madhun|cha|chi|che|chya|t|at|hun|me|mein)?"
)
_TALUKAS = sorted(
    (
        (re.compile(rf"(?<![{_DEV}a-z]){re.escape(_name(spelling))}{_ENDING}(?![{_DEV}a-z])"), taluka.name)
        for taluka in DISTRICT.talukas
        for spelling in {taluka.name, taluka.local_name, *taluka.also}
    ),
    key=lambda pair: -len(pair[0].pattern),
)
# "माहूर रोड" is a road, and "नांदेड जिल्हा" is the whole district.
_NOT_A_TALUKA = _folded(r"^ ?(?:रोड|रस्त|मार्ग|नाका|जिल्ह|जिला|जिले|हायवे|road|highvay|naka|marg|district|zilla|jilha)")
_DENIED = _folded(r"^ ?(?:मध्ये |में |तालुका |तालुक्यात )?(?:नाही|नहीं|नव्हे|not|nahi)")
_DENIED_BEFORE = re.compile(r"\bnot (?:in |at |from )?$")


def taluka_in(text: str) -> str | None:
    """The taluka that the person names. "Not Nanded, Loha" gives Loha."""
    words = _name(text)
    named: dict[int, str] = {}
    for pattern, name in _TALUKAS:
        for match in pattern.finditer(words):
            rest = words[match.end():]
            if not (_NOT_A_TALUKA.match(rest) or _DENIED.match(rest) or _DENIED_BEFORE.search(words[: match.start()])):
                named.setdefault(match.start(), name)
    return named[max(named)] if named else None


# ------------------------------------------------------------------ since when
_NUMBER = (
    r"(?:\d+|[०-९]+|एक|दोन[- ]तीन|दो[- ]तीन|दोन[- ]चार|चार[- ]पाच|दोन|दो|तीन|चार|पाच|पाँच|पांच|सहा|छह|छः|सात|आठ|नऊ|नौ|दहा|दस|पंधरा|पंद्रह|वीस|बीस|तीस|दीड|डेढ़|अडीच|ढाई"
    r"|काही|कुछ|बरेच|बऱ्याच|कई|खूप|बहुत|लई|लय|अनेक|कितीतरी)"
)
_UNIT = r"(?:दिवस|दिन|आठवड|हफ्त|हफ़्त|महिन|महीन|वर्ष|साल|तास|घंट)"
_LATIN_NUMBER = (
    r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|few|many|several|couple of|don|teen|tin|char|paach|pach|saha|saat|sat|aath|das|daha|do|ek|khup|kahi|kai)"
)
_LATIN_UNIT = r"(?:days?|weeks?|months?|years?|hours?|nights?|divas[a-z]*|diwas[a-z]*|din|dino|aathavd[a-z]*|hafte|hafton|mahin[a-z]*|varsh[a-z]*|saal)"
_MOMENT = (
    rf"(?:आज|काल|कल|परवा|परसों|सकाळ|सुबह|दुपार|संध्याकाळ|शाम|रात्री|रात(?![{_DEV}])|सोमवार|मंगळवार|मंगलवार|बुधवार|गुरुवार|शुक्रवार|शनिवार|रविवार|इतवार|दिवाळी|दिवाली|दसर|दशहर|गणपती|होळी|होली"
    r"|पावसाळ|उन्हाळ|हिवाळ|बारिश|गर्मी|सर्दी|जानेवारी|फेब्रुवारी|मार्च|एप्रिल|जून|जुलै|ऑगस्ट|सप्टेंबर|ऑक्टोबर|नोव्हेंबर|डिसेंबर|जनवरी|फरवरी|अप्रैल|जुलाई|अगस्त|सितंबर|अक्टूबर|नवंबर|दिसंबर)"
)
_ENGLISH_MOMENT = (
    r"(?:yesterday|today|this morning|last night|morning|monday|tuesday|wednesday|thursday|friday|saturday|sunday|diwali|dussehra|monsoon|summer|winter|january|february|march|april|may|june"
    r"|july|august|september|october|november|december)"
)
_TIMES = (
    _plain(rf"(?:(?:गेल्या|मागील|मागच्या|पिछले|गेले) )?{_NUMBER}[ -]?{_UNIT}[{_DEV}]*(?: (?:झाला|झाले|झालं|झाली|झालेत|पासून|से ज़्यादा|से|हो गए|हो गया|पहले|आधीपासून|आधी))*"),
    _plain(rf"(?:{_MOMENT}[{_DEV}]* )?{_MOMENT}[{_DEV}]*(?:पासून| पासून| से(?![{_DEV}]))"),
    _plain(rf"(?<![{_DEV}]){_UNIT}[{_DEV}]*(?:पासून| (?:झाला|झाले|झालं|झाली|पासून|से|हो गया|हो गए|हो गई)(?![{_DEV}]))"),  # महिना झाला
    _plain(r"^\s*(?:about |almost |over )?an? (?:day|week|month|year)\b(?: (?:ago|now))?"),
    _plain(rf"\b(?:for|since) (?:about |almost |over |more than |the )*(?:last |past )?(?:an? )?(?:{_LATIN_NUMBER} )?{_LATIN_UNIT}\b"),
    _plain(rf"\b(?:last |past )?{_LATIN_NUMBER}[ -]{_LATIN_UNIT}\b(?: (?:ago|now|pasun|zale|jhale|se|ho gaye))*"),
    _plain(rf"\b(?:since|from) (?:the )?(?:last )?{_ENGLISH_MOMENT}\b|\b(?:aaj|kaal|kal|parva|sakal|ratri)[a-z]* ?(?:pasun|se)\b"),
    _plain(rf"^\s*(?:{_MOMENT}[{_DEV}]*|{_ENGLISH_MOMENT}|aaj|kaal|kal)\s*[.!।]?\s*$"),
)


def time_in(text: str) -> str | None:
    """Since when, in the person's own words."""
    text = unicodedata.normalize("NFC", text)
    found = next((match.group() for pattern in _TIMES if (match := pattern.search(text))), "")
    return found.strip(" .!।,") or None


# ------------------------------------------------------------------ the area or landmark
_WORD = rf"[{_DEV}a-zA-Z0-9.'-]+"
_NEAR = r"(?:जवळ|समोर|मागे|शेजारी|बाजूला|पाशी|लगत|पलीकडे|अलीकडे)"
_PLACES = (
    _plain(rf"(?:{_WORD} ){{0,2}}[{_DEV}]+{_NEAR}[{_DEV}]*|(?:{_WORD} ){{1,3}}{_NEAR}[{_DEV}]*"),  # मारुती मंदिराजवळ
    # मारुति मंदिर के पास, पानी की टंकी के पास
    _plain(rf"(?:{_WORD} (?:के|की|का) )?(?:{_WORD} ){{1,2}}(?:के|की) (?:पास|सामने|पीछे|बगल|नज़दीक|नजदीक)[{_DEV}]*"),
    _plain(rf"\b(?:near|behind|opposite|beside|in front of|next to|close to|outside)\b(?: (?!(?:in|at|for|since|from|and|but|because|where|that|which|is|are|was|were|has|have|had|not|no|does|do|did|we|it|there)\b){_WORD}){{1,4}}"),
    _plain(rf"(?:{_WORD} )(?:नगर|चौक|कॉलनी|कॉलोनी|पेठ|रोड|वस्ती|बस्ती|मोहल्ला|वाडी|तांडा|गल्ली|गली|nagar|chowk|colony|peth|road|galli)(?![a-z])[{_DEV}]*"),
    _plain(rf"(?:बाजार|बाज़ार|मार्केट|मंडी|किल्ल|बस ?स्थानक|स्टेशन)[{_DEV}]*(?:ात| में)(?![{_DEV}])"),
    _plain(r"(?:वॉर्ड|वार्ड|प्रभाग|सेक्टर|ward|sector)\s*(?:क्र\.?|नंबर|नं\.?|no\.?|number)?\s*[-#]?\s*[0-9०-९]+"),
    _plain(rf"[{_DEV}]{{2,}}(?:गाव|गांव|वाडी|पूर|खुर्द|बुद्रुक)(?:ात|ला|मध्ये|च्या)?(?![{_DEV}])"),
)
_ITS = re.compile(rf"({_NEAR})(?:चा|ची|चे|चं|च्या)$")  # "शाळेजवळचे दिवे" are lights at the place "शाळेजवळ".
_NOT_PART_OF_IT = _phrases(
    "मध्ये|में|आणि|और|व|पाणी|पानी|नाही|नहीं|आहे|है|झाले|झालं|पासून|से|दिवस|दिन|मोठा|मोठे|इथे|यहाँ|तिथे|मी|आम्ही|मैं|हम|the|water|light"
)
# "our lane" and "my house" name no place.
_NO_NAME = _folded(
    r"^(?:(?:आमच्या|आमचे|आमचा|माझ्या|आपल्या|हमारे|हमारी|मेरे|मेरी|अपने|our|my|the|a|इथे|इथल्या|त्या|या|उस|इस|this|that|येथे|यहाँ|here|in|at|मुख्य|main|near|outside|behind|opposite|beside"
    r"|सगळ्या|सगळी|सगळे|सगळं|सगळीकडे|साऱ्या|सारी|पूर्ण|संपूर्ण|अख्ख्या|अख्खी|फक्त|एका|एकाच|एक|काही|दोन|पूरी|पूरे|पूरा|सारे|सिर्फ़|सिर्फ|केवल|कुछ|ही|च|whole|entire|all|only|just|one|some|every"
    r"|in front of|next to|close to|amchya|aamchya|majhya|mazya|hamare|humare|mere|apne) )*"
    rf"(?:(?:गल्ली|गली|मोहल्ल|गाव|गाँव|गांव|घर|कॉलनी|कॉलोनी|वस्ती|बस्ती|नगर|भाग|इलाक|रस्त्या|रस्ता|सड़क|इथे|इथ|यहीं|यहाँ|तिथे|वहाँ)[{_DEV}]{{0,5}}"
    r"|(?:lane|street|area|house|home|village|colony|place|road|here|there|gav|gavat|galli|gallit|mohalle|ghar|gharajaval))?"
    rf"(?: {_NEAR}| (?:के|की) (?:पास|सामने|पीछे)| (?:में|मध्ये|me|mein|madhe))?$"
)


def is_named_place(value: str) -> bool:
    return len(value.strip()) >= 2 and not _NO_NAME.match(fold(value))


_OURS = _phrases("आमच्या|आमचे|आमचा|आमची|आपल्या|माझ्या|हमारे|हमारी|मेरे|मेरी|अपने|our|my|amchya|aamchya|hamare|humare|mere|apne")


# "कुत्ते बच्चों के पीछे भागते हैं": nobody finds a place behind children.
_PEOPLE = _folded(
    r"(?:^| )(?:बच्च|लोग|लड़क|औरत|महिला|आदमी|गाड़|मुल|पोर|लेकर|माणस|लोका|बायक|गाड्य)\S*?(?: (?:के|की))?"
    r" ?(?:पास|सामने|पीछे|बगल|नजदीक|जवळ|समोर|मागे|शेजारी|बाजूला|पाशी)$"
    r"|^(?:near|behind|beside|outside|next to|close to)(?: the| our| my)? (?:children|kids|people|women|men|cars|bikes)$"
)


# "मंदिराजवळ नाही, शाळेजवळ आहे" names the school. "मंदिराजवळ पाणी नाही" names the temple.
_NOT_THERE = _plain(rf"^\s*(?:नाही|नहीं|नव्हे)(?![{_DEV}])(?=\s*(?:[,.;।!]|$|तर|आहे|है|बल्कि))")
_NOT_AT = _plain(r"\bnot (?:at |in |right )?$")


_OF = _phrases("के|की|का")
_WATER_WORKS = _folded(r"^(?:पाणी|पानी|water) (?:टाक|टंक|पुरव|आपूर्ति|tank|supply)")


def _begins_with_nothing(words: list[str]) -> bool:
    """In "आमच्या गावात शाळेजवळ" only the school helps to find the place, but "पानी की टंकी" keeps its water."""
    first, following = fold(words[0]), fold(" ".join(words[1:2]))
    if first in _OF:
        return True
    if following in _OF or _WATER_WORKS.match(f"{first} {following}"):
        return False
    return first in _NOT_PART_OF_IT or first in _OURS or bool(_NO_NAME.match(first))


def _sounds(place: str) -> str:
    """The same for two spellings of one place: "tahsil office" and "Tehsil office". """
    return re.sub(r"[aeiouऀ-ः़-ॎॕ-ॗ]", "", fold(place))


def without_taluka(place: str, taluka: str) -> str:
    """The taluka is shown on its own, so "Taroda, Nanded" is only "Taroda". The same place is named once."""
    kept = []
    for part in (part.strip(" .।!") for part in place.split(",")):
        only_taluka = taluka_in(part) == taluka and re.fullmatch(r"\S+(?: (?:ता\S*|तह\S*|tal\S*|teh\S*))?", part, re.IGNORECASE)
        if part and not only_taluka and _sounds(part) not in map(_sounds, kept):
            kept.append(part)
    return ", ".join(kept)


def place_in(text: str) -> str | None:
    """A named area or landmark, in the person's own words."""
    text = unicodedata.normalize("NFC", text)
    spans: list[tuple[int, int]] = []
    for pattern in _PLACES:
        for match in pattern.finditer(text):
            start, words = match.start(), match.group().split(" ")
            while len(words) > 1 and (_begins_with_nothing(words) or taluka_in(words[0])):
                start += len(words.pop(0)) + 1
            name = " ".join(words)
            if _PEOPLE.search(fold(name)) or _NOT_THERE.match(text[match.end():]) or _NOT_AT.search(text[:start]):
                continue
            if is_named_place(name) and not (len(words) == 1 and taluka_in(name)):
                spans.append((start, match.end()))
    parts, last = [], -1
    for start, end in sorted(spans):
        if start >= last:
            parts.append(_ITS.sub(r"\1", text[start:end].strip(" .,।")))
            last = end
    return ", ".join(parts)[:120] or None


_VILLAGE = _folded(r"(?:^| )(?:गाव|गांव|गाँव|मौजे|खेड|gav|gaon|gaav|village|mouje)")
# "It is in Taroda" and "हे तरोडा आहे" are both only Taroda.
_AROUND_A_PLACE = _phrases(
    "हे|हा|ही|ते|तो|ती|तिथे|इथे|आहे|आहेत|है|हैं|यह|ये|वह|वो|वहाँ|यहाँ|जगह|जागा|ठिकाण|पत्ता|पता|मध्ये|मधे|में|हो|होय|हां|हाँ|जी"
    "|it|is|its|it's|that|this|at|in|the|place|address|me|mein|madhe|ho|yes|okay|ok"
)
_ELSEWHERE = _phrases(
    "दुसरीकडे|दुसरीकडे आहे|दूसरी जगह|दूसरी जगह है|कहीं और|somewhere else|elsewhere|मु|पो|ता|जि|मुक्काम|पोस्ट|तालुका|जिल्हा|post|at post"
)
_DENIES = _plain(rf"(?<![{_DEV}a-zA-Z])(?:नाही|नहीं|नव्हे|नाहीत|not|no|isn't)(?![{_DEV}a-zA-Z])")
_MORE_OF_IT = _plain(rf"^\s*(?:in|at|of) {_WORD}(?: {_WORD}){{0,2}}$")  # "near the school in Taroda"


def names_village(text: str) -> bool:
    return bool(_VILLAGE.search(fold(text)))


def place_told(text: str, *, answers: bool) -> str:
    """The place in a reply to "Where is it?". A village that no rule knows stays in: "तरोडा गाव, शाळेजवळ".

    ``answers`` is False when the reply is mainly about something else. Then only a named village is added.
    """
    kept: list[str] = []
    for part in re.split(r"[,;।॥\n]|\.(?:\s|$)", unicodedata.normalize("NFC", text)):
        when = time_in(part)
        words = (part.replace(when, " ") if when else part).split()
        while words and (fold(words[0]) in _AROUND_A_PLACE or _begins_with_nothing(words)):
            words.pop(0)
        while words and fold(words[-1]) in _AROUND_A_PLACE:
            words.pop()
        part = " ".join(words)
        found = place_in(part)
        if found:
            end = part.find(found.split(", ")[-1]) + len(found.split(", ")[-1])
            before, after = part[: part.find(found.split(", ")[0])], part[end:]
            whole = part[:end] + (after if _MORE_OF_IT.match(after) else "")
            kept.append(whole if len(before.split()) <= 4 and not _DENIES.search(before) else found)
        elif _DENIES.search(part) or fold(part) in _ELSEWHERE or whole_message(part) or not is_named_place(part):
            continue
        elif len(fold(part)) >= 3 and (answers or names_village(part) and len(words) <= 3):
            kept.append(part)
    return ", ".join(kept)[:120]


def said(value: str, *spoken: str) -> bool:
    """Do these words come from the person? Endings may differ: मंदिराजवळ and मंदिर."""
    heard = " ".join(fold(text) for text in spoken)
    words = [word for word in fold(value).split() if len(word) > 1]
    known = sum(word[: max(3, len(word) - 3)] in heard for word in words)
    return bool(words) and known >= len(words) * 0.6
