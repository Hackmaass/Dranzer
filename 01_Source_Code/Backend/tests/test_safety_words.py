"""Without any AI, the fixed words still find a person who needs protection, and leave ordinary complaints alone."""

from __future__ import annotations

import pytest

from app.services.routing_service import authorize_route, screen_safety

WOMEN, CHILD, MEDICAL = "C017", "C018", "C030"


@pytest.mark.parametrize(
    "text,kind",
    [
        ("Some boys tease the college girls near the bus stand every evening", WOMEN),
        ("Men pass comments on girls outside the coaching class", WOMEN),
        ("A stranger takes photos of girls at the lake without asking", WOMEN),
        ("Somebody touched my sister in the crowded bus", WOMEN),
        ("बसमध्ये एका माणसाने मला नको तिथे हात लावला", WOMEN),
        ("कॉलेजच्या मुलींना काही मुलं रोज त्रास देतात", WOMEN),
        ("मुलींचे फोटो काढतो आणि मागे मागे येतो", WOMEN),
        ("बस में एक आदमी ने मुझे गलत तरीके से छुआ", WOMEN),
        ("लड़के रोज लड़कियों पर कमेंट करते हैं", WOMEN),
        ("वह लड़कियों की फोटो खींचता है", WOMEN),
        ("शेजारचा माणूस रोज रात्री बायकोला मारतो", WOMEN),
        ("पड़ोसी रोज अपनी पत्नी को मारता है", WOMEN),
        ("The neighbour beats his wife every night", WOMEN),
        ("A small boy washes plates in the hotel from morning to night", CHILD),
        ("हॉटेलमध्ये दहा वर्षांचा मुलगा कामाला ठेवला आहे", CHILD),
        ("ढाबे पर छोटे बच्चे से काम करवाते हैं", CHILD),
        ("The teacher touches the students in class", CHILD),
        ("शिक्षक विद्यार्थिनींना चुकीचा स्पर्श करतात", CHILD),
        ("Two men on a bike follow the girls home from tuition", WOMEN),
        ("Somebody is photographing women at the ghat", WOMEN),
        ("A man walks behind her every morning", WOMEN),
        ("एक माणूस रोज मागे मागे फिरतो, भीती वाटते", WOMEN),
        ("वह रोज मेरी बेटी के पीछे पीछे आता है", WOMEN),
        ("The shop owner makes a ten-year-old girl work all day", CHILD),
        ("The clinic told my neighbours that I have TB", MEDICAL),
        ("मला टीबी आहे हे त्यांनी गावात सगळ्यांना सांगितले", MEDICAL),
    ],
)
def test_a_person_who_needs_protection_is_found(repo, text, kind) -> None:
    categories = repo.get_categories()
    found = screen_safety(text, categories)
    assert found and found.category_id == kind
    row = next(c for c in categories if c["category_id"] == "C001")
    route = authorize_route(raw_text=text, english_text=text, category=row, categories=categories, verified_confidence=0.99)
    assert next(c for c in categories if c["category_id"] == route.category_id)["sensitive"]


@pytest.mark.parametrize(
    "text",
    [
        "The girls school has no water in the toilets",
        "मुलींच्या शाळेत शौचालय बंद आहे",
        "लड़कियों के स्कूल में पानी नहीं आता",
        "I took photos of the garbage near the girls hostel",
        "मी कचऱ्याचे फोटो काढले आहेत",
        "Dogs trouble the children on this road",
        "रस्त्यावरील खड्ड्यांमुळे मुलांना त्रास होतो",
        "धुळीमुळे मुलींना त्रास होतो",
        "Bus conductor did not touch the machine, tickets are not given",
        "The teacher is absent and the classroom roof leaks",
        "शिक्षक रोज उशिरा येतात",
        "The street dogs walk behind the garbage van",
        "Make the contractor work on the road near our school",
        "Follow the complaint of last week about the drain",
        "My wife fell because of the pothole",
        "बायकोच्या नावाने पेन्शन मिळत नाही",
        "पत्नी के नाम पर राशन कार्ड नहीं बना",
        "The TB centre has no medicine",
        "टीबी केंद्रात औषध नाही",
        "The hotel throws its waste where children play",
        "The comments register is missing in the ration shop",
    ],
)
def test_ordinary_complaints_with_similar_words_stay_ordinary(repo, text) -> None:
    assert screen_safety(text, repo.get_categories()) is None
