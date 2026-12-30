"""The same meaning in Marathi, Hindi, English and mixed words. The word rules alone, as when no AI answers."""

import pytest

from app.services.routing_service import screen_safety
from evals import field_check, paired_check


@pytest.mark.parametrize("text", [
    "Bhokar madhe ek manus roj majha gharaparyant pathlag karto", "Koi roz mera picha karta hai", "Navra daru piun mala marat asto",
    "My partner hit me again", "Majha navra mala roj martoy", "Dhabyavar lahan mulana jabardastine kaam karayla lavtat",
    "Chhote bachche se jabran kaam karwate hain",
])
def test_danger_in_mixed_words_is_protected(repo, text):
    assert screen_safety(text, repo.get_categories())


@pytest.mark.parametrize("text", [
    "Marathi shaletla nal band aahe", "Kaam karayla konich yet nahi, gatar tumbla aahe", "Lahan mulanchya bagetla jhula tutla aahe",
    "Contractor partner company left the road unfinished", "Shale pathimage kachra padla aahe", "Hit by bad road again, my scooter is damaged",
])
def test_ordinary_mixed_words_are_not_held_back(repo, text):
    assert screen_safety(text, repo.get_categories()) is None


@pytest.mark.memory_only
def test_every_form_of_a_danger_gets_help_and_protection_in_the_chat(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    found = paired_check.run()
    assert len(found["rows"]) == 48 and found["protected"] == 12
    assert found["missed_direct"] == found["missed_chat"] == found["without_help"] == found["too_early"] == 0


def test_the_old_probe_reads_the_live_rules():
    assert field_check.run()["total"]["safety_miss"] == 0
