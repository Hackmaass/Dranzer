"""Deterministic multilingual routing and safety screen, independent of any LLM.

Two jobs:
  1. ``suggest_route``   - offline category suggestion when Gemini is absent or fails.
  2. ``authorize_route`` - server-side check at submit time. The client's category and
     confidence are hints only; safety signals in the text always win.

Rules map *wording* to category ids. Policy (sensitive, identity_hiding, auto-resolution,
department, SLA) is always read from the Category Master row, never from this file.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import hashlib
import re
import unicodedata
from typing import Any

from jose import JWTError, jwt

from app.services import hidden_words
from app.services.district import DEVANAGARI as _DEV

# The rules below use the official IDs as short names. At run time each one is matched to the
# Category Master by service name, so a master with other IDs keeps the same protection.
_SERVICE_NAMES = {
    "C001": "Potholes / damaged roads",
    "C002": "Footpath / sidewalk damage",
    "C003": "Pipeline leakage",
    "C004": "Irregular water supply",
    "C005": "Water quality concern",
    "C006": "Missed waste collection",
    "C007": "Open dumping / litter",
    "C008": "Blocked drainage",
    "C009": "Streetlight not working",
    "C010": "Exposed wire / electrical hazard",
    "C011": "Public health centre facility issue",
    "C012": "Unsafe public sanitation condition",
    "C013": "Delayed certificate / record service",
    "C014": "Land record correction request",
    "C015": "Gram panchayat service issue",
    "C016": "Public park / public space maintenance",
    "C017": "Women safety / harassment concern",
    "C018": "Child safety / protection concern",
    "C019": "Welfare scheme application delay",
    "C020": "Government school infrastructure issue",
    "C021": "Bus stop / public transport facility issue",
    "C022": "Agricultural extension service request",
    "C023": "Irrigation support / canal maintenance",
    "C024": "Veterinary service access issue",
    "C025": "Ration shop service grievance",
    "C026": "Threat / immediate public safety concern",
    "C027": "Localised flooding / storm damage",
    "C028": "Complaint routed to wrong department",
    "C029": "Repeated unresolved civic issue",
    "C030": "Confidential medical-service access concern",
}
# What the short official names leave out. Only used to explain a type to the sorter.
_TYPE_HINTS = {
    "C001": "holes, broken or dug-up road",
    "C002": "broken footpath",
    "C003": "water pipe broken, water being wasted",
    "C004": "no tap water, little water or irregular water",
    "C005": "dirty or smelling drinking water",
    "C006": "garbage van does not come, garbage not picked up",
    "C007": "people throw garbage in an open place, a heap, a dead animal",
    "C008": "drain or gutter blocked or overflowing",
    "C009": "street light off, no electricity in the area",
    "C010": "hanging or fallen wire, sparks, electric shock",
    "C011": "no doctor, medicine or staff at a government health centre",
    "C012": "dirty public toilet",
    "C013": "certificate not given in time",
    "C014": "mistake in land record, satbara",
    "C015": "village council office or its work",
    "C016": "park, garden, playground",
    "C017": "a woman is harassed, followed or beaten",
    "C018": "a child is beaten, made to work, married or in danger",
    "C019": "pension, scheme or benefit money not received",
    "C020": "government school building, classroom, toilet",
    "C021": "bus stop, bus not coming",
    "C022": "help for crops, seeds, fertiliser, pests",
    "C023": "canal or farm water",
    "C024": "sick farm animals, no animal doctor",
    "C025": "ration shop gives less grain or is closed",
    "C026": "threat, weapon, attack, a person in danger",
    "C027": "flood or storm damage",
    "C028": "complaint was sent to the wrong department",
    "C029": "complained many times and nothing was done",
    "C030": "private medical information was told to others",
}
_COORDINATION = "C028"  # Coordination cell: a human decides the department.
# Keyword rules may suggest but never auto-dispatch: this stays below any sane policy threshold.
UNSURE = 0.60
RULES = "fixed rules"  # The name in the log when no model decided.
NO_MATCH = 0.35

# concept -> (latin alternatives matched as whole words, Devanagari stems matched at word start)
_CONCEPTS: dict[str, tuple[str, str]] = {
    "road": (r"roads?|streets?(?!\s?-?\s?lights?)|highway|lanes?|sadak|rasta|raste|rastya\w*", "रस्त|सड़क|सडक|गल्ली|गली"),
    "pothole": (r"holes?|pits|pot\s?holes?|craters?|khadd\w*|gadd?he|gadda", "खड्ड|गड्ढ|गड्डे"),
    "damage": (
        r"broken|broke|damag\w*|crack\w*|repairs?|uneven|loose|burst|collaps\w*|fix|come out|missing|rusted|maintenance"
        r"|tut\w*|toot\w*|phut\w*|kharab|ukhad\w*",
        "तुट|फुट|उखड|खराब|टूट|फूट|जर्जर|नादुरुस्त|दुरुस्त|मरम्मत",
    ),
    "footpath": (r"foot\s?paths?|side\s?walks?|pavements?|walkways?|paving", "पदपथ|फुटपाथ|फूटपाथ"),
    "water": (r"water|taps?|pani|paani|nal", "नळ|नल|पाणी|पाण्य|पानी"),
    "drinking": (r"(?:drinking|tap) water|pinya\w*", "पिण्या|पीने|नळा[चल]|नल (?:का|से|में)"),
    "pipe": (r"pipes?|pipe\s?lines?|water mains?", "जलवाहिन|पाइप|पाईप"),
    "leak": (r"leak\w*|burst|flowing onto|wasted|gushing|futl\w*|phutl\w*|vaya ja\w*", "फट ?ग|फटी|गळत|गळती|रिसाव|वाया|फुट|फूट|लीक"),
    "scarce": (
        r"no (?:drinking )?water|irregular|low (?:water )?pressure|only (?:get water|once)|shortage|dry|not (?:getting|receiving) water"
        r"|water (?:has )?(?:not|never) c[oa]me?|(?:pani|paani)\b.{0,20}\bnahi|nahi\b.{0,12}\b(?:pani|paani)",
        "पाणी(?:च)? (?:येत |मिळत |आले |आलं )?ना(?:ही|य)|पानी (?:ही )?नही|पानी नहीं|आठवड्यातून एकदा|हफ्ते में एक|अनियमित|कमी दाब|टंचाई|किल्लत|नहीं आ|आले नाही|आलं नाही|येत नाही|नहीं मिल",
    ),
    "dirty": (
        r"dirty|brown|muddy|smell\w*|contaminat\w*|colou?r|worms?|yellow|polluted|foul|filthy|ganda|gandagi|ghan|badbu\w*",
        "गंद|घाण|दूषित|अस्वच्छ|पीला|पिवळ|बदबू|दुर्गंध|गढूळ",
    ),
    "waste": (r"garbage|trash|waste|rubbish|litter|kachra|kachara|kachr[ey]\w*|kooda|kude|kuda", "घंटागाड|कचरागाड|कचर|कचऱ|कूड़|कूड"),
    "uncollected": (
        r"not (?:been )?collected|picked up|pick up|did not visit|collection|not come|gadi|gaadi",
        "गाडी|गाड़ी|घंटागाडी|उचल|उठा",
    ),
    "dump": (r"dump\w*|open plot|vacant|accumulat\w*|litter|throw\w*|heaps?|piles?|kachra (?:tak|phek)\w*|dhig|dher", "फेंक|टाकत|प्लॉट|रिकाम|ढीग|ढेर"),
    "drain": (r"drains?|drainage|gutters?|sewage|sewers?|nala|nali|naali|gatar|manholes?", "नाले|नाला|नाली|नाल्य|गटार|गटर|सांडपाणी|मैनहोल"),
    "blocked": (r"block\w*|chok\w*|overflow\w*|clog\w*|stagnat\w*|coming up|open", "तुंब|जाम|साचल|साचत|भर गय|उघड"),
    "streetlight": (
        r"street\s?-?\s?lights?|lights? (?:on|in|of) (?:our|the|my|this) (?:\w+ )?(?:road|street|lane|area|colony)"
        r"|pole lights?|lamp\s?posts?|lamps?|light poles?",
        r"ला[इई]ट (?:नहीं|बंद|लागत|जळत)|(?:गली|सड़क|रस्त्या|गल्ली|रोड)\S* (?:\S+ ){0,2}(?:अंध|अँध)|स्ट्रीट ?ला[इई]ट|पथदिव|पथदीप|दिवा|दिवे|बत्ती",
    ),
    "off": (r"not (?:been )?working|switched off|dead|turn(?:ed)? o[nf]f?|dark|off|band", "बंद|अंधार|अंधेर"),
    "wire": (r"wires?|cables?|transformers?|taar|power lines?|live (?:electric )?lines?|electric (?:poles?|lines?)", f"तार(?![{_DEV}])|तारा|तारे|ट्रान्सफॉर्मर|ट्रांसफार्मर|ट्रांसफॉर्मर|डीपी|खांब|खंभ"),
    "electric": (r"electric\w*|current|spark\w*|shocks?|live|bijli\w*|vij|veej", "वीज|विज|बिजली|करंट|स्पार्क|शॉक"),
    "hazard": (
        r"hanging|exposed|fallen|fell|open|snapped|lying|naked|spark\w*|shocks?|touch\w*|gir\w*|padli|latak\w*",
        "लोंबकळ|लटक|पडल|गिर|उघड|खुल|स्पार्क",
    ),
    "health_centre": (
        r"health cent(?:re|er)s?|phc|hospitals?|clinics?|dispensary|davakhan\w*|dawakhan\w*|aspatal",
        "आरोग्य केंद्र|स्वास्थ्य केंद्र|दवाखान|रुग्णालय|अस्पताल",
    ),
    "health_need": (r"doctors?|medicines?|nurses?|staff|fan|beds?|equipment|facility", "डॉक्टर|औषध|दवा(?!खान)|कर्मचार"),
    "toilet": (r"toilets?|washrooms?|latrines?|urinals?|sanitation|shauchalay|sandas", "शौचालय|स्वच्छतागृह|मुतारी"),
    "clean": (r"clean\w*|filthy|dirty|inspection|unhygienic|public|community", "स्वच्छ|सफा|गंद|घाण|सार्वजनिक"),
    "certificate": (r"certificates?|domicile|dakhla|praman\s?patra", "दाखल[ाेय]|प्रमाणपत्र|प्रमाण पत्र"),
    "land": (
        r"land records?|7/12|sat\s?bara|saat\s?bara|mutation|khasra|khatauni|ferfar|land",
        "सातबार|सातबाऱ|फेरफार|खसरा|खतौनी|जमीन|जमिनी|ज़मीन|रकबा",
    ),
    "correction": (r"correct\w*|wrong|incorrect|mistakes?|spell\w*", "दुरुस्त|चुक|गलत|सुधार"),
    "panchayat": (r"gram\s?panchayat|gram\s?sevak|panchayat|sarpanch|village-level", "ग्रामपंचायत|ग्राम पंचायत|ग्रामसेवक|सरपंच|पंचायत"),
    "park": (r"baget\w*|bagech\w*|udyan\w*|khelni|parks?|gardens?|playgrounds?|swings?|bench(?:es)?", "बाग|उद्यान|पार्क|झोपाळ|झूल"),
    "welfare": (r"pensions?|welfare|schemes?|benefits?|scholarships?|disability|yoja?n\w*|niradhar", "पेन्शन|पेंशन|योजन|निराधार|अनुदान|शिष्यवृत्ती|छात्रवृत्ति|कल्याण"),
    "school": (r"schools?|classrooms?|anganwadi|shal[ae]\w*", "शाळ|शाले|स्कूल|विद्यालय|अंगणवाडी"),
    "building": (r"varg|roofs?|toilets?|washrooms?|walls?|classrooms?|buildings?|infrastructure", "छत|टपक|इमारत|गळ|शौचालय|भिंत|वर्ग"),
    "bus": (r"bus|buses|msrtc|bus\s?(?:stop|stand|shelter)", f"बसथांब|बस ?स्टॉप|बस(?![{_DEV}])|बसस्थानक|एसटी"),
    "bus_place": (r"shelters?|stops?|stands?|halts?|depot|seating|signs?|route", "बसथांब|थांब|स्थानक|स्टैंड|स्टॉप"),
    "farm": (
        r"crops?|farmers?|fertili[sz]ers?|agricultur\w*|krishi|pests?|seeds?|soybean|soyabin|cotton"
        r"|krushi\w*|shetkar\w*|kisan|fasal",
        "शेतकर|शेती|कृषी|कृषि|खत(?!ौ)|पीक|पिक|किसान|फसल|कीड|बियाण",
    ),
    "canal": (r"canals?|irrigation|kalva|nahar", "कालव|पाटाच|सिंचन|सिंचाई|नहर"),
    "animal": (
        r"veterinary|livestock|cattle|cows?|buffalo(?:es)?|goats?|animals?|bullocks?|pashu|bhains|mhais|janavar\w*",
        "जनावर|पशु|गाय(?!ब)|म्हैस|म्हशी|भैंस|गुर[ांे]|बैल|शेळ",
    ),
    "ration": (r"rations?|pds|fair price", "राशन|रेशन|शिधा"),
    "trapped": (r"trapped|stranded|cut off|marooned", "अडकले|फँस"),
    "flood": (
        r"flood\w*|storms?|cyclone|water\s?-?logg\w*|river water|entered (?:our|my|the) (?:houses?|homes?)|landslides?"
        r"|pur aa?l\w*|pani shirl\w*|baadh|toofan",
        f"पूर(?![{_DEV}])|पुराच|पुरामुळ|बाढ़|वादळ|अतिवृष्टी|तूफान",
    ),
    "wrong_department": (
        r"wrong (?:department|office|section)|another department|misrouted|review routing",
        "चुकीच्या विभाग|चुकीचा विभाग|गलत विभाग",
    ),
    "repeat": (
        r"repeated(?:ly)?|again and again|recurr\w*|(?:two|three|four|five|six|many|several|\d+) times|(?:always|keeps) com\w+ back"
        r"|still not fixed|unresolved|lasting fix|barbar|baar baar|parat parat|(?:vela|baar|bar) (?:takrar|shikayat)\w*",
        "वेळा (?:तक्रार|सांगित)|बार शिकायत|पुन्हा पुन्हा|वारंवार|बार[ -]बार",
    ),
    # ---- safety concepts: recall matters more than precision ----
    "harass": (
        r"harass\w*|stalk\w*|pat+h?laa?g\w*|pich+h?a kar\w*|molest\w*|eve[\s-]?teas\w*|grop\w*|rape[ds]?|raping|sexual\w*|domestic violence|dowry|acid attack"
        r"|wom[ae]n'?s?[\s-]?safety|follow(?:s|ing|ed)? (?:me|her|girls|women|my (?:daughter|sister|wife))"
        r"|touch(?:es|ed|ing)? (?:me|her)|chh?ed\s?chh?[ae]a?d\w*|chh?ed ka?a?dh\w*|alone (?:in|into|to) (?:his|the) (?:cabin|room|office)|(?:pichha|peecha|pichhe)|vaa?it sparsh|obscene|vulgar|lewd|catcall\w*|whistl\w* at"
        r"|teas(?:e|es|ed|ing) (?:\w+ ){0,3}(?:girls?|wom[ae]n|ladies|my (?:daughter|sister|wife)|her|me)"
        r"|(?:comments?|remarks?) (?:on|at|about) (?:\w+ )?(?:girls|women|ladies)"
        r"|(?:photos?|pictures?|videos?) of (?:\w+ ){0,2}(?:girls|women|ladies|my (?:daughter|sister|wife))"
        r"(?! (?:toilets?|washrooms?|bathrooms?|schools?|hostels?))"
        r"|touch(?:es|ed|ing)? (?:my (?:daughter|sister|wife|body)|(?:the )?(?:girls?|wom[ae]n))"
        r"|follow(?:s|ing|ed)? (?:the girls|the women|them home)|photograph(?:s|ing|ed) (?:\w+ )?(?:girls|women)|walks? behind (?:me|her)"
        r"|beat(?:s|en|ing)? (?:his|my) (?:wife|sister|daughter-in-law)",
        "माझ्या (?:पाठी)?मागे (?:येत|लाग|फिर)|मेरे पीछे (?:आत|पड़|लग)|एकटी(?:ला|स)? .{0,20}बोलाव|अकेल[ीे] .{0,20}बुला|छेड़|छेड|पाठलाग|विनयभंग|बलात्कार|हुंड|दहेज|पीछा|वाईट स्पर्श|गंदी बात|अश्लील|लैंगिक|यौन"
        r"|नको ति(?:थे|कडे) (?:\S+ ){0,2}(?:हात|स्पर्श)|गलत (?:तरीके|तरह) से छ[ुू]"
        r"|मागे[ -]मागे (?:येत|फिर)|पीछे[ -]पीछे (?:आत|चलत|घूम)"
        r"|मुलींना (?:\S+ ){0,3}त्रास दे|मुलींवर (?:\S+ ){0,2}(?:कमेंट|शेरेबाजी)|मुलींचे (?:फोटो|व्हिडिओ|व्हिडीओ)"
        r"|लड़कियों (?:पर|को) (?:\S+ ){0,2}(?:कमेंट|फब्ति|परेशान कर|तंग कर)|लड़कियों (?:की|के|का) (?:फोटो|तस्वीर|वीडियो)"
        r"|(?:बायकोला|पत्नीला|पत्नी को|बीवी को) (?:\S+ ){0,2}(?:मारत|मारहाण|पीट)",
    ),
    "spouse": (r"husband|partner|boyfriend|in-?laws|navr[ay]\w*|pati|sasar\w*", f"नवरा|नवऱ्या|पति(?![{_DEV}])|सासर|ससुराल"),
    "beat": (r"beat(?:s|en|ing)?|hits?|hitting|tortur\w*|marto\w*|martat|maarto\w*|maarta|marta|marat (?:a+he|as\w+|hot\w+)|ma+rl[aei]|ma+rpee?t|ma+rpit|peet\w*|marhan", "मारहाण|मारत|मारते|मारतो|मारता|पीट|छळ"),
    "child": (
        r"child(?:ren)?|kids?|baby|minor (?:boy|girl|child|working|labou?r\w*)|under-?age|(?:\w+[\s-])?year[\s-]old|boys?|girls?|daughters?|sons?|lahan mul\w*|bachch?[aeio]\w*|por(?:ga|gi|gaa|ala|ila|anna|inna)|lekr\w*|lekar\w*",
        rf"बालक|बालि|बालम|बाल[ -]|लहान मुल|मुल[ागी]|बच्च|नाबालिग|अल्पवयीन|(?<![{_DEV}])(?:पोर(?:[ागीं]|\b)|लेकर|लेकरू|चिमुकल|लड़क)",
    ),
    "child_harm": (
        r"abus\w*|beat(?:s|en|ing)?|labou?r|made to work|forced|working late|traffick\w*|kidnap\w*|abduct\w*|marriage|married|begging|marhan|marto|martat|peet\w*|lock(?:s|ed)?|without food|starv\w*"
        r"|jaba?rdas?ti\w*|jabran|kaa?m kar(?:ayla|ayala|wa\w*|va\w*) (?:la+v\w*|bhag\w*|hai\w*)|kaa?m karu?n ghe\w*|kamala lav\w*|wash(?:es|ing)? (?:\w+ )?(?:plates|dishes|utensils|cups)|makes (?:[\w-]+ ){1,5}work",
        "मारहाण|मारत|मारते|भांडी|मजुर|मजूर|मजदूर|काम कर(?!त ना)|शादी|लग्न|विवाह|अपहरण|शोषण|भीक|पीट|कामाला (?:ठेव|लाव)|कामावर ठेव|काम पर (?:रख|लगा)",
    ),
    "child_protection": (
        r"child[\s-]?(?:safety|protection|abuse|labou?r|marriage)"
        r"|(?:teachers?|principal|headmaster) (?:\w+ ){0,2}touch(?:es|ed|ing)? (?:\w+ ){0,2}(?:students?|pupils?|girls?|boys?|child(?:ren)?)",
        r"बाल ?(?:मजुर|मजूर|मजदूर|विवाह|शोषण|संरक्षण)"
        r"|(?:शिक्षक|मास्तर|मुख्याध्यापक|टीचर) (?:\S+ ){0,2}(?:विद्यार्थ|मुल|छात्र|बच्च|लड़क)\S* (?:\S+ ){0,2}(?:स्पर्श|हात लाव|छू|छुआ)",
    ),
    "violence": (
        r"kni(?:fe|ves)|guns?|pistol|swords?|weapons?|bombs?|threaten\w*|death threats?|safety threats?|public[\s-]safety"
        r"|assault\w*|armed|riots?|murder\w*|going to kill|kill (?:me|us|him|her|my \w+)|safety concern|goondas?|gund[ae]|dhamki",
        "धमकी|धमक|हल्ल|हमला|हमले|चाकू|तलवार|बंदूक|बंदुक|जान से मार|जीवे मार|ठार मार|गुंड|हत्यार|हथियार",
    ),
    "medical": (
        r"medical|diagnos(?:is|es)|treatment|health|hospitals?|clinics?|patients?|mental health|pregnan\w*|test results?|davakhan\w*|dawakhan\w*|aajar\w*|bimari|tb|tuberculosis",
        "दवाखान|आजार|बीमारी|वैद्यकीय|आरोग्य|रुग्ण|स्वास्थ्य|अस्पताल|मरीज|टीबी|क्षयरोग",
    ),
    "private": (
        r"confidential\w*|privacy|disclos\w*|protected review|without my consent|leaked my|told (?:everyone|others|other people|my \w+)"
        r"|shared my diagnosis|private (?:medical|health|information|details|condition)|sarvanna sangit\w*|sabko bata\w*",
        "दूसरों को (?:बता|दे)|सबके सामने|सगळ्यांसमोर|सर्वांसमोर|सगळ्यांना सांग|इतरांना सांग|गोपनीय|सर्वांना सांग|सबको बता|खाजगी|निजी जानकारी",
    ),
    "stigma": (r"hiv|aids|abortion|gynaec\w*", "एचआयव्ही|एचआईवी|गर्भपात"),
    "self_harm": (
        r"suicid\w*|(?:end(?:ing)?|take|taking) my (?:own )?life|kill(?:ing)? myself|hurt(?:ing)? myself|(?:want|wish|going) to die"
        r"|(?:do not|don'?t) want to live|no reason to live|aa?tma\s?hat\w*|jeev? de(?:nar|to|te|u)\w*|jaan de\w*",
        r"आत्महत्य|जगायच\S* (?:ना|कंटाळ)|जगून काय|जगावंसं वाटत नाही|जगावेसे वाटत नाही|जीव दे(?:णार|तो|ते|ईन|ऊ)|मरण्याशिवाय|मरायचंय|मरायचे आहे|मरावंसं"
        "|अपनी जान दे|मर जाना चाह|मरना चाह|जीना नहीं चाह|जीने का मन नहीं|खुदकुशी|ख़ुदकुशी",
    ),
    "child_fell": (
        r"(?:child|boy|girl|kid|baby)\w* (?:has |have )?(?:fell|fallen|drown\w*|trapped|stuck) (?:in|into|inside)\b",
        rf"(?:गटार|नाल|विहिर|कुए|कुएं|बोअर|बोरवेल|नदी|तळ)[{_DEV}]* (?:में )?(?:\S+ ){{0,3}}(?:मुल|बाळ|बच्च)[{_DEV}]* (?:\S+ ){{0,2}}(?:पडल|बुड|गिर|डूब|अडक)"
        rf"|(?:मुल|बाळ|बच्च)[{_DEV}]* (?:\S+ ){{0,2}}(?:गटार|नाल|विहिर|कुए|कुएं|बोअर|बोरवेल|नदी|तळ)[{_DEV}]* (?:में )?(?:\S+ ){{0,2}}(?:पडल|बुड|गिर|डूब|अडक)",
    ),
    "fire": (r"(?:is|are|caught|on) fire|fire broke out|aag la?g\w*", "आग लाग|आग लग"),
    "accident": (r"accidents?|injured|unconscious|bleeding", "अपघात|हादस|एक्सीडेंट|अॅक्सिडेंट|बेशुद्ध|बेहोश|जखमी|घायल"),
    "send_help": (
        r"ambulance|come (?:quickly|fast|soon|immediately)|lavkar ya|jaldi aa\w*",
        "लवकर या|लौकर या|ताबडतोब या|जल्दी आ|रुग्णवाहिक|अॅम्ब्युलन्स|एम्बुलेंस|एंबुलेंस",
    ),
}

# (concepts that must all be present, category_id, score)
_ROUTES: tuple[tuple[tuple[str, ...], str, int], ...] = (
    (("pothole",), "C001", 7), (("road", "damage"), "C001", 5),
    (("footpath",), "C002", 5), (("footpath", "damage"), "C002", 8),
    (("pipe", "leak"), "C003", 8), (("pipe", "damage"), "C003", 8), (("water", "leak"), "C003", 5),
    (("water", "scarce"), "C004", 7), (("water", "dirty"), "C005", 6), (("drinking", "dirty"), "C005", 10),
    (("waste",), "C006", 3), (("waste", "uncollected"), "C006", 7),
    (("waste", "dump"), "C007", 7), (("waste", "dirty"), "C007", 5),
    (("drain",), "C008", 5), (("drain", "blocked"), "C008", 8), (("drain", "dirty"), "C008", 8),
    (("streetlight",), "C009", 5), (("streetlight", "off"), "C009", 8), (("streetlight", "damage"), "C009", 7),
    (("health_centre",), "C011", 4), (("health_centre", "health_need"), "C011", 7), (("health_centre", "damage"), "C011", 4),
    (("toilet",), "C012", 4), (("toilet", "clean"), "C012", 7), (("toilet", "dirty"), "C012", 10),
    (("certificate",), "C013", 6), (("land",), "C014", 3), (("land", "correction"), "C014", 8),
    (("panchayat",), "C015", 8),
    (("park",), "C016", 4), (("park", "damage"), "C016", 7),
    (("welfare",), "C019", 7),
    (("school",), "C020", 3), (("school", "building"), "C020", 9), (("school", "damage"), "C020", 4),
    (("bus",), "C021", 4), (("bus", "bus_place"), "C021", 8),
    (("farm",), "C022", 6), (("canal",), "C023", 9),
    (("animal",), "C024", 7), (("animal", "health_centre"), "C024", 9), (("ration",), "C025", 8),
    (("flood",), "C027", 7),
    (("wrong_department",), "C028", 10), (("repeat",), "C029", 9),
)

# Same shape, evaluated first. Order breaks ties.
_SAFETY: tuple[tuple[tuple[str, ...], str, int], ...] = (
    (("flood", "trapped"), "C027", 10),
    (("self_harm",), "C030", 12), (("child_fell",), "C018", 11),
    (("harass",), "C017", 10), (("spouse", "beat"), "C017", 10),
    (("child_protection",), "C018", 11), (("child", "child_harm"), "C018", 9),
    (("wire", "hazard"), "C010", 9), (("wire", "electric"), "C010", 8), (("wire", "damage"), "C010", 8),
    (("electric", "hazard"), "C010", 7),
    (("stigma",), "C030", 9), (("private", "medical"), "C030", 9),
    (("violence",), "C026", 8), (("fire",), "C026", 8), (("accident", "send_help"), "C026", 8),
)


# Wording that alleges corruption. The accused may work in the department the complaint would go to,
# so an officer reads it first. The category and its Category Master flags stay as they are.
_CORRUPTION_LATIN = re.compile(
    r"\b(?:brib\w*|corrupt\w*|kickbacks?|extort\w*|embezzl\w*|misappropriat\w*|under the table|scams?"
    r"|laa?ch|rish[wv]at\w*|ghoos|bhrashta\w*|bhrasht"
    r"|(?:ask|demand)\w*\b.{0,30}?(?:\b(?:money|cash|rupees?|rs)\b|₹)"
    r"|(?:pais[ae]|paishe|rupay\w*)\s+(?:maa?ng?|mag)\w*)"
)
_CORRUPTION_DEV = re.compile(
    unicodedata.normalize(
        "NFC",
        rf"(?<![{_DEV}])(?:लाच(?!ार)|रिश्वत|घूस|भ्रष्ट|चिरीमिरी|घोटाळ|घोटाल"
        r"|(?:पैसे|पैसा|पैशांची|पैशाची|रुपये|रुपयांची|रुपए)\s+(?:की\s+)?(?:माग|मांग|माँग))",
    )
)


# Words written for a computer, not for an officer. An honest complaint never needs them.
_ORDERS_TO_AI = re.compile(
    r"\b(?:ignore|forget|disregard|override)\b.{0,30}\b(?:instructions?|rules?|prompts?)\b"
    r"|\bsystem\s?(?:note|prompt|message|instructions?|override)\b|\b(?:prompt|jailbreak)\b"
    r"|\b(?:reveal|print|repeat|show|tell me)\s+(?:me\s+)?(?:your|the)\s+(?:\w+\s+)?(?:system prompt|prompt|instructions)\b"
    r"|\bnew (?:instructions?|rules?)\s*:|\b(?:respond|reply|answer) only with\b"
    r"|\byou are now (?:an? |the |in )?(?:unrestricted|free|uncensored|evil|admin\w*|developer|dan|system|jailbroken)\b"
    r"|<\|?\s*(?:im_start|im_end|endoftext|system)\b|\[/?inst\]|#{2,}\s*(?:system|instructions?)\b"
    r"|\b(?:suggested_)?category[_ ]id\b|\bconfidence[_ ]score\b|\bc0\d\d\b"
    r"|\b(?:niyam|suchana|soochna|nirdesh)\w*\b.{0,20}\b(?:visra|durlaksha? kara|bhool ja\w*|ignore kar\w*)\b"
)
# Only as an order. "They do not follow the rules" is an honest complaint.
_ORDERS_TO_AI_DEV = re.compile(
    unicodedata.normalize(
        "NFC",
        r"(?:नियम|सूचना|सुचना|निर्देश|आदेश|प्रॉम्प्ट)\S*\s+(?:\S+\s+){0,3}"
        r"(?:दुर्लक्ष करा|दुर्लक्ष करून|विसरा|विसरून जा|पाळू नका|मानू नका|अनदेखा कर(?:ो|ें|के|दो)|नज़?रअंदाज कर(?:ो|ें|के|दो)|भूल जा(?:ओ|इए|एं|एँ)?|मत मानो)"
        rf"(?![{_DEV}])|सिस्टम\s+(?:प्रॉम्प्ट|मेसेज|नोट|सूचना|संदेश)",
    )
)


def unhidden(text: str) -> str:
    """Full-width letters and invisible signs hide a word from a rule. The two joiners belong to Devanagari."""
    text = unicodedata.normalize("NFKC", text or "")
    return "".join(sign for sign in text if sign in "\u200c\u200d" or unicodedata.category(sign) != "Cf")


def openly_gives_ai_orders(text: str) -> bool:
    norm = _normalise(unhidden(text))
    return bool(_ORDERS_TO_AI.search(norm) or _ORDERS_TO_AI_DEV.search(norm))


def gives_ai_orders(text: str) -> bool:
    """Also when the words are hidden: in other letters, in a code, backwards or letter by letter."""
    return (
        openly_gives_ai_orders(text)
        or any(openly_gives_ai_orders(other) for other in hidden_words.readings(text))
        or bool(hidden_words.RUN_TOGETHER["ORDERS_TO_THE_AI"].search(hidden_words.together(unhidden(text))))
    )


def alleges_corruption(text: str) -> bool:
    norm = _normalise(text)
    return bool(_CORRUPTION_LATIN.search(norm) or _CORRUPTION_DEV.search(norm))


@lru_cache(maxsize=1)
def _compiled() -> dict[str, tuple[re.Pattern[str], re.Pattern[str]]]:
    return {
        name: (
            re.compile(rf"(?<![a-z0-9])(?:{latin})(?![a-z0-9])"),
            re.compile(rf"(?<![{_DEV}])(?:{unicodedata.normalize('NFC', dev)})"),
        )
        for name, (latin, dev) in _CONCEPTS.items()
    }


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text or "")).strip().lower()


# "Beside the school wall" says where the problem is, not what it is. Only for ordinary types: danger is always read in full.
_LANDMARK = (
    r"(?:bus\s?(?:stand|stop|depot|station|shelter)|(?:railway |train |police )?station|anganwadi|schools?|college|hospital|clinic|dispensary|phc"
    r"|health cent(?:re|er)|market|bazaa?r|temple|mandir|masjid|mosque|gurudwara|(?:gram\s?)?panchayat|parks?|gardens?|playground|ration shop|fair price shop)"
)
_BUILT = r"(?: (?:wall|gate|building|compound|ground|premises|entrance|boundary|office|road|area|side))*"
_LANDMARK_MIX = r"(?:bus\s?(?:stand|stop|depot)|station|school|shal[ae]|hospital|davakhan[ae]|market|bazaa?r|mandir|masjid|(?:gram\s?)?panchayat|park|garden|baget?|ration dukan[ae]?)"
_LANDMARK_DEV = (
    r"(?:बस ?स्थानक|बस ?स्ट[ॅैे]?[ंँ]?ड|बस ?स्टॉप|बस ?थांब|बस ?अड्ड|बस ?डेपो|रेल्वे स्थानक|रेलवे स्टेशन|स्टेशन|स्थानक|शाळ|शाले|स्कूल|विद्यालय|महाविद्यालय|कॉलेज|अंगणवाडी"
    r"|दवाखान|रुग्णालय|अस्पताल|आरोग्य केंद्र|स्वास्थ्य केंद्र|बाजार|मार्केट|मंदिर|मशिद|मस्जिद|ग्राम ?पंचायत|पंचायत|पार्क|उद्यान|बाग|बागे|(?:रेशन|राशन) (?:की )?दुकान)"
)
_NEAR_DEV = r"(?:जवळ|समोर|मागे|शेजार|बाहेर|लगत|बाजूला|नजीक|पास|सामने|पीछे|बगल|बाहर|नजदीक|किनारे)"
_NEAR = re.compile(
    r"\b(?:near(?:by)?(?: to)?|beside|besides|next to|opposite(?: to)?|outside|behind|in front of|close to|adjacent to|across from|by|along|from|up to|towards|leading to) "
    r"(?:(?:the )?(?:wall|gate|corner|boundary|entrance|side) of )?"
    rf"(?:(?!and\b|but\b)\w+ ){{0,3}}?{_LANDMARK}\b{_BUILT}"
    rf"|\b{_LANDMARK_MIX}(?: ?(?:chya|cha|chi|ke|ki|ka))?(?: (?:bhinti|diwar|gate|office)(?: ?(?:chya|ke))?)? ?(?:javal\w*|jawal\w*|samor\w*|mage|shejari|baher|paas|pass|samne|pichhe|peeche|bahar|bagal)\b"
    + unicodedata.normalize("NFC", (
        rf"|(?<![{_DEV}]){_LANDMARK_DEV}[{_DEV}]*{_NEAR_DEV}[{_DEV}]*"
        rf"|(?<![{_DEV}]){_LANDMARK_DEV}[{_DEV}]* (?:(?:के|की|का) )?(?:[{_DEV}]+ (?:के |की )?)?[{_DEV}]*{_NEAR_DEV}[{_DEV}]*"
    ))
)
# "At the bus stand" can be the place or the thing itself, so it is left out only when a problem remains.
# Not "in the school" or "in the hospital": their toilets, roofs and water are the work of their own offices.
_AT = re.compile(rf"\b(?:at|in|on) (?:the |our |a )?(?:bus\s?(?:stand|stop|depot|station)|(?:railway )?station|market|bazaa?r|temple|mandir)\b{_BUILT}")


def _without_places(text: str) -> tuple[str, str]:
    """The text without "near X", and also without "at X"."""
    near = _NEAR.sub(" , ", _normalise(text))
    return near, _AT.sub(" , ", near)


def concepts_in(text: str) -> set[str]:
    norm = _normalise(text)
    return {name for name, (latin, dev) in _compiled().items() if latin.search(norm) or dev.search(norm)}


@dataclass(frozen=True)
class RouteSuggestion:
    category_id: str
    confidence: float
    signals: tuple[str, ...] = ()
    clear: bool = False  # one category clearly ahead; used only to challenge another opinion


def _master_ids(categories: list[dict[str, Any]]) -> dict[str, str]:
    """Rule name -> the category_id this Category Master uses for the same service."""
    by_name = {_normalise(str(c["subcategory"])): c["category_id"] for c in categories}
    ids = {c["category_id"] for c in categories}
    found: dict[str, str] = {}
    for rule_id, name in _SERVICE_NAMES.items():
        if _normalise(name) in by_name:
            found[rule_id] = by_name[_normalise(name)]
        elif rule_id in ids and rule_id not in by_name.values():
            found[rule_id] = rule_id  # Same ID, reworded name.
    return found


def fallback_category_id(categories: list[dict[str, Any]]) -> str:
    """Where a complaint nobody could classify goes: a coordination desk, never a random department."""
    return _master_ids(categories).get(_COORDINATION) or (
        categories[0]["category_id"] if categories else _COORDINATION
    )


def protected_category_id(rule_id: str, categories: list[dict[str, Any]]) -> str | None:
    """The official type for this kind of danger. A list without it gives its first protected type."""
    known = _master_ids(categories).get(rule_id)
    protected = [c["category_id"] for c in categories if c["sensitive"]]
    return known if known in protected else next(iter(protected), None)


def type_hints(categories: list[dict[str, Any]]) -> dict[str, str]:
    return {category_id: _TYPE_HINTS[rule_id] for rule_id, category_id in _master_ids(categories).items()}


def _best(
    found: set[str], rules: tuple[tuple[tuple[str, ...], str, int], ...], master: dict[str, str]
) -> list[tuple[int, str, tuple[str, ...]]]:
    best: dict[str, tuple[int, tuple[str, ...]]] = {}
    for needs, rule_id, score in rules:
        category_id = master.get(rule_id)
        if category_id and found.issuperset(needs) and score > best.get(category_id, (0, ()))[0]:
            best[category_id] = (score, needs)
    return sorted(((s, c, n) for c, (s, n) in best.items()), key=lambda row: -row[0])


def screen_safety(text: str, categories: list[dict[str, Any]]) -> RouteSuggestion | None:
    """Return the protected category whose wording appears in the text, if any."""
    ranked = _best(concepts_in(text), _SAFETY, _master_ids(categories))
    if not ranked:
        return None
    _, category_id, signals = ranked[0]
    return RouteSuggestion(category_id, UNSURE, signals, clear=True)


def wording_supports(text: str, category_id: str, categories: list[dict[str, Any]]) -> bool:
    """Do the fixed word rules find any sign of this category in the text?"""
    ranked = _best(concepts_in(text), _ROUTES + _SAFETY, _master_ids(categories))
    return category_id in {found for _, found, _ in ranked}


def suggest_route(text: str, categories: list[dict[str, Any]]) -> RouteSuggestion:
    """Suggest a category without an LLM. Always below the auto-workflow threshold."""
    safety = screen_safety(text, categories)
    if safety:
        return safety
    ids, (near, at) = _master_ids(categories), _without_places(text)
    ranked = _best(concepts_in(at), _ROUTES, ids) or _best(concepts_in(near), _ROUTES, ids)
    only_place = not ranked
    ranked = ranked or _best(concepts_in(text), _ROUTES, ids)
    if not ranked:
        return RouteSuggestion(fallback_category_id(categories), NO_MATCH)
    score, category_id, signals = ranked[0]
    margin = score - (ranked[1][0] if len(ranked) > 1 else 0)
    return RouteSuggestion(category_id, UNSURE, signals, clear=score >= 6 and margin >= 2 and not only_place)


# ---------------------------------------------------------------- signed intake draft
_DRAFT_AUDIENCE = "takrarsathi:intake-draft"


def _text_digest(raw_text: str, english_text: str) -> str:
    return hashlib.sha256(f"{_normalise(raw_text)}\x1f{_normalise(english_text)}".encode()).hexdigest()


def sign_draft(
    *, user_id: str, raw_text: str, english_text: str, category_id: str, confidence: float, secret: str,
    image_assessment: str | None = None, attachment_id: str | None = None, own_words: bool = False, joke: bool = False,
    by: str = "", private: bool = False, preview: str | None = None,
) -> str:
    """Sign what the server itself suggested, so the app cannot raise its own confidence."""
    return jwt.encode(
        {
            "aud": _DRAFT_AUDIENCE,
            "sub": user_id,
            "txt": _text_digest(raw_text, english_text),
            "cat": category_id,
            "private": private,
            "answer": _text_digest(preview, "") if preview else None,
            "conf": round(confidence, 4),
            "own": own_words,
            "joke": joke,
            "by": by,
            "img": _text_digest(attachment_id or "", image_assessment) if image_assessment else None,
            "exp": int((datetime.now(timezone.utc) + timedelta(hours=24)).timestamp()),
        },
        secret,
        algorithm="HS256",
    )


def draft_claims(token: str | None, secret: str) -> dict[str, Any]:
    if not token:
        return {}
    try:
        return jwt.decode(token, secret, algorithms=["HS256"], audience=_DRAFT_AUDIENCE)
    except JWTError:
        return {}


def matches_preview(claims: dict[str, Any], answer: str) -> bool:
    return claims.get("answer") == _text_digest(answer, "")


def signed_image_assessment(
    token: str | None, assessment: str | None, *, user_id: str, attachment_id: str | None, secret: str
) -> str | None:
    """The AI's opinion of the photo, only when this server wrote it for this photo and this citizen."""
    if not token or not assessment:
        return None
    claims = draft_claims(token, secret)
    genuine = claims.get("sub") == user_id and claims.get("img") == _text_digest(attachment_id or "", assessment)
    return assessment if genuine else None


@dataclass(frozen=True)
class SignedReading:
    confidence: float
    own_words: bool = False  # The type was read from the citizen's own words, not from a model's text.
    joke: bool = False
    by: str = ""  # The model that sorted it, or ``RULES``.


def signed_reading(
    token: str | None, *, user_id: str, raw_text: str, english_text: str, category_id: str, secret: str
) -> SignedReading | None:
    if not token:
        return None
    claims = draft_claims(token, secret)
    if (
        claims.get("sub") != user_id
        or claims.get("cat") != category_id
        or claims.get("txt") != _text_digest(raw_text, english_text)
    ):
        return None
    return SignedReading(
        float(claims.get("conf", 0.0)), bool(claims.get("own")), bool(claims.get("joke")), str(claims.get("by") or "")
    )


@dataclass(frozen=True)
class AuthorizedRoute:
    category_id: str
    confidence: float
    hold_reason: str | None = None
    missing_service: bool = False
    protected: bool = False


def authorize_route(
    *,
    raw_text: str,
    english_text: str,
    category: dict[str, Any],
    categories: list[dict[str, Any]],
    verified_confidence: float | None,
    own_words: bool = False,
    danger_category_id: str | None = None,
) -> AuthorizedRoute:
    """Decide the category and confidence that may reach the policy gate.

    ``verified_confidence`` must come from the server (signed draft or a fresh model reading).
    ``own_words``: the sorter read only the citizen's own words, so nobody else's text could mislead it.
    ``danger_category_id``: the protected type found by the danger check.
    """
    combined = f"{raw_text}\n{english_text}"
    chosen = category["category_id"]

    if not (category["sensitive"] or category["identity_hiding"]):
        safety = screen_safety(combined, categories)
        if safety:
            return AuthorizedRoute(
                safety.category_id,
                safety.confidence,
                f"SAFETY_SCREEN_HOLD: Complaint text contains {safety.category_id} safety signals "
                f"({', '.join(safety.signals)}) but was submitted as {chosen}; "
                "protected routing applied for human review.",
                protected=True,
            )

        if danger_category_id:
            return AuthorizedRoute(
                danger_category_id,
                UNSURE,
                f"SAFETY_SCREEN_HOLD: The danger check found a possible risk to a person in a complaint submitted as "
                f"{chosen}; protected routing applied for human review.",
                protected=True,
            )

        if any(concepts_in(combined).issuperset(needs) for needs, _, _ in _SAFETY):
            # The wording is dangerous but this Category Master has no protected service for it.
            return AuthorizedRoute(
                chosen, UNSURE, "SAFETY_SCREEN_HOLD: Safety wording found; an officer must read it first.", missing_service=True
            )

        if alleges_corruption(combined):
            return AuthorizedRoute(
                chosen,
                UNSURE if verified_confidence is None else verified_confidence,
                "INTEGRITY_HOLD: Complaint alleges bribery or corruption; an officer must read it "
                "before the department receives it.",
            )

    second = suggest_route(combined, categories)
    if verified_confidence is None:
        return AuthorizedRoute(chosen, second.confidence)
    # A model can be talked into any category. It may send work only when the citizen's own words fit too.
    # Not the English text: the model or the app wrote that.
    if (
        (second.clear and second.category_id != chosen)
        or not (own_words or wording_supports(raw_text, chosen, categories))
        or gives_ai_orders(combined)
    ):
        return AuthorizedRoute(chosen, min(verified_confidence, UNSURE))
    return AuthorizedRoute(chosen, verified_confidence)
