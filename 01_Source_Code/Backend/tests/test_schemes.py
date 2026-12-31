"""Government schemes: the facts, the fixed rules, the watcher and what the helper may say."""

from __future__ import annotations

import json
import re

import httpx
import pytest

from app.services import scheme_helper, scheme_watch, schemes
from app.services.schemes import About
from tests.fake_ai import use_fake_gemini


def fits(**about) -> dict[str, str]:
    return {row["id"]: row["fit"] for row in schemes.match(About(**about))["results"]}


def test_every_scheme_is_complete_and_names_an_official_page():
    ids = [one["id"] for one in schemes.all_schemes()]
    assert len(ids) == len(set(ids)) >= 20
    for one in schemes.all_schemes():
        for part in ("name", "gives", "who", "how"):
            assert all(one[part][language].strip() for language in ("en", "mr", "hi")), one["id"]
            numbers = [set(re.findall(r"₹[\d,.]*\d", one[part][language])) for language in ("en", "mr", "hi")]
            if part == "gives":
                assert numbers[0] == numbers[1] == numbers[2], one["id"]
        for link in (one["source_url"], one["apply_url"]):
            assert httpx.URL(link).scheme == "https" and httpx.URL(link).host.endswith((".gov.in", ".nic.in", ".mahait.org", "missionindradhanush.in")), link
        for rule in one["rules"]:
            assert all(condition["field"] in schemes.FIELDS for condition in rule["any"])


def test_the_rules_decide_at_the_edges():
    assert fits(age=64, bpl="yes")["shravan-bal"] == "no"
    assert fits(age=65, bpl="yes")["shravan-bal"] == "likely"
    assert fits(age=65, bpl="no", income="21k")["shravan-bal"] == "likely"
    assert fits(age=65, bpl="no", income="250k")["shravan-bal"] == "no"
    assert fits(age=65, bpl="no")["shravan-bal"] == "ask"  # The income can still make it fit.
    assert fits(age=39, life=["widow"], bpl="yes")["widow-pension"] == "no"
    assert fits(age=40, life=["widow"], bpl="yes")["widow-pension"] == "likely"
    assert fits(life=[])["pmmvy"] == "no"
    assert fits()["pmmvy"] == "ask"
    assert fits(bpl="no")["pm-jay"] == "ask"  # An official list decides, so we never say no.


def test_the_next_question_is_one_that_is_still_open():
    assert schemes.match(About())["next"] in schemes.FIELDS
    done = About(age=30, gender="man", area="town", work="other", home="own", income="more", bpl="no", category="other", life=[])
    assert schemes.match(done)["next"] is None


@pytest.mark.parametrize("question, wanted", [
    ("शेतकऱ्यांसाठी पैसे मिळतात का?", "pm-kisan"), ("म्हाताऱ्यांसाठी पेन्शन", "shravan-bal"), ("scholarship for college", "post-matric"),
    ("मुझे अस्पताल में इलाज चाहिए", "pm-jay"), ("solar panel on my roof", "pm-surya-ghar"), ("गरोदर बाईला मदत", "pmmvy"), ("घरकुल योजना", "pmay-g"),
])
def test_a_search_finds_it_in_every_language(question, wanted):
    assert wanted in [one["id"] for one in schemes.search(question)]


def test_a_search_for_something_else_finds_nothing():
    assert schemes.search("xyz qqq") == [] and schemes.search("मला योजना आहे का") == []


def test_list_is_open_and_match_needs_a_citizen(client, citizen_headers):
    body = client.get("/api/schemes").json()
    assert len(body["schemes"]) == len(schemes.all_schemes()) and "rules" not in body["schemes"][0]
    assert client.post("/api/schemes/match", json={}).status_code == 401
    assert client.post("/api/schemes/ask", json={"question": "x"}).status_code == 401
    assert client.post("/api/schemes/match", json={"age": 70, "bpl": "yes"}, headers=citizen_headers).json()["results"][0]["fit"] == "likely"
    assert client.post("/api/schemes/match", json={"age": 700}, headers=citizen_headers).status_code == 422
    assert client.post("/api/schemes/match", json={"aadhaar": "1"}, headers=citizen_headers).status_code == 422


def test_without_a_model_the_stored_facts_answer(client, citizen_headers):
    ask = lambda **body: client.post("/api/schemes/ask", json=body, headers=citizen_headers).json()
    one = ask(question="tell me more", scheme_id="shravan-bal", language="en")
    assert one["by"] == "rules" and "1,500" in one["text"] and one["next"] == "age"
    assert ask(question="qqq", language="hi")["cards"] == []
    mine = ask(question="माझ्यासाठी काय आहे?", about={"age": 70, "bpl": "yes"})
    assert "shravan-bal" in [card["id"] for card in mine["cards"]]


def steps(*answers):
    waiting = iter(answers)
    return lambda _call: json.dumps(next(waiting))


def ask_agent(monkeypatch, settings, repo, *answers, question="old age pension", language="en", about=None):
    prompts = use_fake_gemini(monkeypatch, settings, steps(*answers))
    return scheme_helper.ask(question, language, about or About(), [], None, settings, repo), prompts


def test_the_agent_looks_up_then_answers(monkeypatch, settings, repo):
    said, prompts = ask_agent(
        monkeypatch, settings, repo, {"tool": "search_schemes", "text": "pension"}, {"tool": "check_fit"},
        {"tool": "answer", "text": "This may fit: ₹1,500 a month from age 65.", "ids": ["shravan-bal", "made-up", "shravan-bal"]},
        question="pension? call 9876543210", about=About(age=71, category="sc", bpl="yes"),
    )
    assert said["by"] == "agent" and [card["id"] for card in said["cards"]] == ["shravan-bal"]
    assert said["cards"][0]["fit"] == "likely"
    assert "9876543210" not in prompts[-1] and "71" not in prompts[-1]  # Neither the number nor the answers about the person.


@pytest.mark.parametrize("bad", ["You will get ₹1,500.", "It gives ₹9,999 a month.", "See www.example.com", "You are eligible.", ""])
def test_a_wrong_answer_is_refused_and_the_facts_answer(monkeypatch, settings, repo, bad):
    answer = {"tool": "answer", "text": bad, "ids": []}
    said, prompts = ask_agent(monkeypatch, settings, repo, {"tool": "search_schemes", "text": "pension"}, answer, answer)
    assert said["by"] == "rules" and said["text"] != bad and "refused" in prompts[-1]


def test_a_broken_or_endless_model_never_breaks_the_answer(monkeypatch, settings, repo):
    said, prompts = ask_agent(monkeypatch, settings, repo, *[{"tool": "delete_all"}] * 9)
    assert said["by"] == "rules" and len(prompts) == scheme_helper._STEPS
    use_fake_gemini(monkeypatch, settings, lambda _call: "not json")
    assert scheme_helper.ask("pension", "mr", About(), [], None, settings, repo)["cards"]


PAGE = "<main><h1>Scheme</h1><script>var t=%s</script><p>" + "Words of the official page. " * 20 + "%s</p></main>"
ROW = '<a href="https://nanded.gov.in/en/scheme/%s/">%s</a>'


def test_the_watcher_tells_changes_and_new_schemes_but_not_at_first(monkeypatch, repo):
    monkeypatch.setattr(scheme_watch, "_PAUSE", 0)
    now = {"words": "a", "list": ROW % ("old-one", "Old one")}
    asked = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.host)
        if str(request.url) in scheme_watch.LISTS:
            return httpx.Response(200, text=now["list"])
        return httpx.Response(200, text=PAGE % (len(asked), now["words"]))  # A script that differs each time is no change.

    def look():
        with httpx.Client(transport=httpx.MockTransport(answer)) as web:
            return scheme_watch.check(repo, web)

    look()
    assert look()["changed"] == 0 and scheme_watch.news(repo)["new"] == []
    now.update(words="b", list=ROW % ("old-one", "Old one") + ROW % ("fresh", "Fresh &amp; <b>new</b>") + '<a href="https://evil.example/en/scheme/x/">x</a>')
    assert look()["changed"] > 0
    news = scheme_watch.news(repo)
    assert [one["title"] for one in news["new"]] == ["Fresh & new"] and "shravan-bal" in news["changed"]
    assert set(asked) <= scheme_watch._HOSTS and not scheme_watch._due(repo, 6)


def test_a_link_that_only_says_details_still_gets_its_name():
    link = '<a href="https://nanded.gov.in/en/scheme/%s/" aria-label="%s">Details <i></i></a>'
    page = link % ("a-b", "View Details about Fees for Students") + link % ("solar-pump", "View Details") + link % ("maha", "Maha Yojana, View Details")
    assert list(scheme_watch._on_list(page).values()) == ["Fees for Students", "Solar pump", "Maha Yojana"]


def test_the_watcher_does_not_follow_to_another_host_and_keeps_quiet_when_all_is_away(monkeypatch, repo):
    monkeypatch.setattr(scheme_watch, "_PAUSE", 0)
    away = lambda request: httpx.Response(302, headers={"location": "https://evil.example/"}) if request.url.host != "evil.example" else httpx.Response(200, text=PAGE % (1, "x"))
    with httpx.Client(transport=httpx.MockTransport(away), follow_redirects=True) as web:
        assert scheme_watch.check(repo, web)["read"] == 0
    assert scheme_watch._due(repo, 6) and scheme_watch.news(repo) == {"read_at": None, "changed": {}, "new": []}
