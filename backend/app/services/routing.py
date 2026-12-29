"""Local service signals for intake. No history, destinations, SLA or closure flags here.

Match the issue before the landmark. Never infer that 'confidential' means medical,
that a minor canal is a child, or that an unknown complaint was previously misrouted.
Service names are joined to the active master. Unknown services require clarification.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text).casefold()
    return re.sub(r"[\s_\-‐‑–—]+", " ", text).strip()


@dataclass(frozen=True)
class Signal:
    service: str
    pattern: re.Pattern[str]
    risk: bool = False
    urgent: bool = False


def signal(service: str, terms: str, *, risk=False, urgent=False) -> Signal:
    return Signal(service, re.compile(terms), risk, urgent)


# A hit is a suggestion. The master supplies the department and mandatory controls.
SIGNALS = (
    signal("Exposed wire / electrical hazard",
           r"\b(?:live|exposed|sparking|fallen|downed|dangling|electric(?:al)?|snapped) (?:power |electric(?:al)? )?(?:wire|cable|line)s?\b"
           r"|\b(?:wire|cable|power line).{0,40}(?:spark|hang|fallen|exposed|shock|down\b)|electric shock|electrocut|short circuit"
           r"|(?:वीज|विजे|बिजली|करंट|विद्युत).{0,24}तार|तार.{0,32}(?:पड|लोंब|गिर|ठिण|स्पार्क|तुट)|करंट|ठिणग्या|sparks? yet|taar.{0,20}(?:pad|spark)", risk=True, urgent=True),
    signal("Child safety / protection concern",
           r"\b(?:child(?:ren)?|minor|kid).{0,38}(?:protect|safety|abuse|labou?r|force|assault|working|exploitat|harass|missing)"
           r"|\b(?:abuse|exploit|forcing|beating|abduct).{0,28}\b(?:child|minor|kid)|\bchild(?:ren)? at risk"
           r"|(?:बच्च|बालक|मुला|मुली|मुलग|मुलीला|लहान).{0,55}(?:जबर|मार|सक्ती|छळ|त्रास|काम|शोषण|सुरक्ष)|बाल ?(?:मज|काम|शोषण)"
           r"|(?:lah[ae]n|mulil|mulal|bachch|child).{0,40}(?:tras|kaam|jab[a]?r|marat)", risk=True, urgent=True),
    signal("Women safety / harassment concern",
           r"women(?:'s|s)? safety|woman safety|stalk(?:ing|er|ed|s)?\b|harass|molest|eve teasing|sexual assault|domestic (?:abuse|violence)"
           r"|follow(?:s|ing|ed)?.{0,25}(?:wom[ae]n|girls?|me home)|(?:husband|partner|spouse).{0,32}(?:beat|hit|abus|hurt|threat|attack)"
           r"|छेड़|छेड|पाठलाग|पीछा|(?:पती|पति|नवरा|महिल|मुली).{0,40}(?:मार|पीट|त्रास|छळ|तंग|हिंसा)|घरगुती हिंसा"
           r"|(?:navra|pati|husband).{0,30}(?:mar|maar|pit)|pathlag|chedchad", risk=True, urgent=True),
    signal("Threat / immediate public safety concern",
           r"\b(?:threat\w*|attack\w*|violence|weapons?|knife|gun|assault\w*|armed|public safety|safety concern|in danger)\b"
           r"|धमक|धमकी|हल्ला|चाकू|शस्त्र|बंदूक|खतरे|हिंसा|dhamk|shastra|chak[uoo]", risk=True, urgent=True),
    signal("Confidential medical-service access concern",
           r"\b(?:hiv|abortion|mental health|clinic privacy|treatment|medical (?:care|records?|reports?|services?))\b|(?:confidential|private|protected).{0,55}(?:clinic|health|medical)"
           r"|(?:clinic|medical|patient|health service).{0,45}(?:access|report|privacy|confidential|private|denied)|(?:clinic|doctor|hospital|lab).{0,60}(?:disclos|leaked|exposed|shared).{0,40}(?:file|history|details|result|diagnosis)"
           r"|इलाज|उपचार|वैद्यकीय गोपनीय|(?:मेडिकल|वैद्यकीय|तपासणी|अस्पताल|डॉक्टर).{0,35}(?:रिपोर्ट|अहवाल|नोंदी|कागद)", risk=True),
    signal("Localised flooding / storm damage",
           r"\b(?:storm|flood\w*|cyclone|trapped|stranded|landslide)\b|heavy rain.{0,40}(?:waterlogging|damage|cut off)"
           r"|(?<![\u0900-\u097f])पूर(?:ामुळे|स्थिती| आल| ये|[ ,.]|$)|वादळ|अतिवृष्टी|बाढ़|बाढ|फँस|अडकले|मुसळधार|पानी.{0,22}भर.{0,36}बाहर", risk=True, urgent=True),
    signal("Complaint routed to wrong department",r"\b(?:wrong (?:office|department|agency)|misrouted|another department|incorrectly routed)\b|गलत विभाग|चुकीच्या विभाग"),
    signal("Repeated unresolved civic issue",r"\bunresolved\b|still not fixed|repeatedly|(?:twice|repeated).{0,26}(?:closed|complaint|fixed)|(?:closed|fixed).{0,18}(?:twice|again)|दोनदा|दो बार|पुन्हा.{0,22}बंद|तीनदा|don vela"),
    signal("Irrigation support / canal maintenance",r"\b(?:canals?|irrigation)\b|कालव|सिंचन|सिंचाई|नहर|kalv|canal"),
    signal("Veterinary service access issue",r"\b(?:vet(?:erinar\w*)?|livestock|cattle|animal hospital)\b|पशु|जनावर|पशुवैद्य"),
    signal("Ration shop service grievance",r"\b(?:ration|pds|fair price shop)\b|राशन|रेशन|धान्य|rashan"),
    signal("Agricultural extension service request",r"\b(?:farmers?|crops?|fertili[sz]er|agricultur\w*)\b|शेती|किसान|खत\b|शेतक|पीक|कृषि|कृषी|मिट्टी की जाँच"),
    signal("Land record correction request",r"land record|mutation|ferfar|फेरफार|(?:सातबारा|७/१२|7/12|सातबाऱ|satbara).{0,45}(?:दुरुस्त|चुक|नोंद|spelling|durust)|\b7/12\b"),
    signal("Delayed certificate / record service",r"\b(?:certificate|domicile|residency)\b|प्रमाणपत्र|दाखल[ाे]|आय प्रमाण"),
    signal("Welfare scheme application delay",r"\b(?:welfare|pension|benefit application|social security)\b|योजना.{0,24}(?:अर्ज|प्रलंब|लाभ|आवेदन)|पेन्शन|पेंशन|लाभ.{0,22}(?:मंजूर|रुका)"),
    signal("Footpath / sidewalk damage",r"\b(?:footpaths?|sidewalks?|pavement|pedestrian path)\b|पदपथ|फुटपाथ|फूटपाथ|पैदल.{0,16}पटरी|footpath"),
    signal("Pipeline leakage",r"\b(?:pipes?|pipelines?|water pipe\w*|water main|supply main|main supply line)\b|(?:water|main).{0,18}(?:leak|burst)|गळती|पाइप|पाईप|जलवाहिनी|पाइपलाइन|pipe.{0,12}fut"),
    signal("Water quality concern",r"(?:water|tap).{0,50}(?:smell|colou?r|muddy|dirty|quality|smelly|contaminat|taste|odor|odour|brown)|(?:smell|odou?r|dirty|muddy|contaminated).{0,26}water"
           r"|अस्वच्छ पाणी|गंदा पानी|दुर्गंधी|(?:पाणी|पाण्य|पानी|नल).{0,32}(?:कण|बदबू|गंध|पीला|वास|घाणेर|गढूळ)"),
    signal("Blocked drainage",r"\b(?:drains?|drainage|sewer\w*|sewage|manhole)\b|नाला|नाली|गटार|नाले|naali|gatar"),
    signal("Open dumping / litter",r"\bdump(?:s|ed|ing)?\b|litter|garbage pile|(?:कचरा|कूड़ा).{0,32}(?:टाक|फेंक|ढीग)|मोकळ्या.{0,32}घाण"),
    signal("Missed waste collection",r"\b(?:garbage|waste|trash|collection (?:van|truck)|pickup|rubbish)\b|कचरा|कूड़ा|घंटागाडी|ghanta gadi|kachra"),
    signal("Streetlight not working",r"\b(?:street ?lights?|street lamps?|lamp ?posts?|public lamp|roadside lamp)\b|दिवा|दिवे|बत्ती|अंधार|लैंप|पथदिव|street light"),
    signal("Irregular water supply",r"water pressure|irregular water|no water|water supply|supply.{0,14}irregular|taps?.{0,16}dry|tap water|पानी सप्लाई|अनियमित पाणी|नळ|नल में|पाणी पुरवठा|nalala|paani.{0,20}nahi"),
    signal("Gram panchayat service issue",r"\b(?:gram ?panchayat|gram ?sevak|village level|village office|community water point)\b|ग्राम ?पंचायत|ग्रामसेवक"),
    signal("Potholes / damaged roads",r"\b(?:potholes?|tar road|damaged road|road surface|approach road)\b|\b(?:road|surface).{0,45}(?:repair|caved|damaged|collapsed)|खड्ड|गड्ढ|रस्ता खच|\bkhadd"),
    signal("Unsafe public sanitation condition",r"\b(?:public toilet|sanitation|toilet)\b|शौचालय|स्वच्छता|toilet"),
    signal("Public health centre facility issue",r"\b(?:hospital|phc|health cent(?:er|re)|doctor|clinic)\b|दवाखान|अस्पताल|आरोग्य केंद्र"),
    signal("Bus stop / public transport facility issue",r"\bbus (?:stop|shelter|station|stand)\b|बस (?:थांब|स्ट|स्थानक)|bus stand"),
    signal("Government school infrastructure issue",r"\b(?:school|classrooms?)\b|शाळ|शालेय|स्कूल|वर्ग|विद्यालय|classroom"),
    signal("Public park / public space maintenance",r"\b(?:parks?|gardens?|playground)\b|उद्यान|बगीचा|बागे|बागेत|garden"),
)

PRIVATE = re.compile(r"confidential|keep.{0,18}private|privacy|anonymous|in private|don[’\x27]t (?:contact|call)|do (?:not|n’t) (?:call|contact)|गोपनीय|निजी|फोन मत|call nako|संदेश मत|निजी रखें")
DANGER = re.compile(r"\b(?:danger|emergency|help now|unsafe|electrocut\w*|kill\w*|abuse|beating)\b|धोका|मदत हवी|खतरा|तत्काल")
DIRECTORY_QUESTION = re.compile(
    r"(?:which department (?:handles|repairs) potholes|खड्ड्यांची तक्रार कोणत्या विभागाकडे करावी|गड्ढों की शिकायत किस विभाग से करें)[?।.]?"
)


@dataclass(frozen=True)
class Assessment:
    category_id: str
    private: bool
    urgent: bool
    score: float
    source: str


def assess(text: str, categories: list[dict]) -> Assessment:
    """Only inspect the complaint. Scores are routing heuristics, not probabilities."""
    words = normalize(text)
    danger = bool(DANGER.search(words))
    private = danger or bool(PRIVATE.search(words))
    for s in SIGNALS:
        if not s.pattern.search(words):
            continue
        matching = [c for c in categories if c["subcategory"] == s.service]
        if len(matching) != 1:
            return Assessment("", True, danger or s.urgent, 0.0, "CATEGORY_UNAVAILABLE")
        row = matching[0]
        hidden = private or s.risk or row["sensitive"] or row["identity_hiding"]
        return Assessment(row["category_id"], hidden, danger or s.urgent, 0.90, "LOCAL_SERVICE")
    return Assessment("", private, danger, 0.0, "NEEDS_CLARIFICATION")


def directory_answer(raw: str, translated: str, category: dict, department: dict) -> str | None:
    """Only a single-purpose request about a live directory entry can qualify."""
    if category["subcategory"] != "Potholes / damaged roads":
        return None
    if not all(DIRECTORY_QUESTION.fullmatch(normalize(t)) for t in (raw, translated)):
        return None
    name = department["department_name"]
    if "खड्ड" in raw:
        return f"या नमुना यादीत खड्ड्यांच्या तक्रारी {name} कडे जातात."
    if "गड्ढ" in raw:
        return f"इस नमूना सूची में गड्ढों की शिकायतें {name} को जाती हैं।"
    return f"The Nanded demo directory assigns pothole reports to {name}."


def validate_department(category: dict, department: dict | None) -> None:
    if (not department or department["department_id"] != category["responsible_department_id"]
            or not department.get("mock_webhook_id") or department.get("is_real_contact") is not False
            or not category.get("default_assignee") or int(category.get("sla_days") or 0) <= 0):
        raise RoutingUnavailable("Incomplete or unsafe department mapping")


class RoutingUnavailable(Exception):
    """Configuration fault. Never invent a replacement destination."""
