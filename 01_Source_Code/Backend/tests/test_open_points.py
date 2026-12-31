"""What HANDOFF.md named as open: another person's name in a complaint, and who may answer "it is not fixed"."""

import pytest

from app.security import clean_place, scrub_pii
from app.services.routing_service import screen_safety
from tests.test_guarded_routing import submit


@pytest.mark.parametrize(
    ("text", "kept", "gone"),
    [
        ("Mr. Ramesh Patil the contractor left the pit open.", "contractor left the pit open", "Ramesh"),
        ("Shri Suresh Kale asked for money", "asked for money", "Kale"),
        ("A man named Ganesh More blocks the drain.", "blocks the drain", "Ganesh"),
        ("श्रीमती सुनीता जाधव यांनी कचरा टाकला.", "कचरा टाकला", "सुनीता"),
        ("श्री. रमेश पाटील यांनी रस्ता अडवला", "रस्ता अडवला", "रमेश"),
        ("डॉ. अनिल देशमुख हजर नसतात", "हजर नसतात", "देशमुख"),
        ("श्री सुरेश काले ने पैसे मांगे", "ने पैसे मांगे", "सुरेश"),
    ],
)
def test_another_persons_name_after_a_title_is_removed(text, kept, gone):
    cleaned = scrub_pii(text)
    assert kept in cleaned and gone not in cleaned and "[REDACTED_NAME]" in cleaned


@pytest.mark.parametrize(
    "place",
    [
        "Shri Ganesh Mandir, Taroda", "Dr. Ambedkar Chowk", "Shri Ram Nagar", "near Smt. Indira Gandhi School",
        "श्री गणेश मंदिर, तरोडा", "डॉ. आंबेडकर चौक", "श्री राम नगर", "डॉ. बाबासाहेब आंबेडकर पुतळा",
        "Dr. Shankarrao Chavan Hospital",
    ],
)
def test_a_place_that_is_called_after_a_person_stays(place):
    assert clean_place(place) == place


def test_who_closed_a_case_does_not_close_it_again_after_not_fixed(client, citizen_headers, repo, login):
    gid = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    path, done = f"/api/grievances/{gid}/status", {"status": "Resolved", "resolution_text": "Filled the hole"}
    department = repo.get_grievance(gid)["department_id"]
    first, second = (login("department_officer", department_id=department, full_name=name) for name in ("Asha", "Vikas"))
    assert client.patch(path, headers=first, json=done).status_code == 200
    says = {"action": "dispute", "reason": "Still there"}
    assert client.post(f"/api/grievances/{gid}/dispute", headers=citizen_headers, json=says).status_code == 200
    assert client.patch(path, headers=first, json={"status": "In Progress"}).status_code == 200, "The work itself may go on"
    refused = client.patch(path, headers=first, json=done)
    assert refused.status_code == 409 and "another officer" in refused.json()["detail"].lower()
    assert client.patch(path, headers=second, json=done).status_code == 200


CHILD = [
    "शेजारच्या घरात एका लहान पोराला कामाला ठेवलंय, त्याला मारतात",
    "शेजारी एका पोरीला रोज मारहाण करतात",
    "हॉटेलात लेकराला कामाला लावलंय",
    "दुकानात पोरगा भांडी घासतो, त्याला मारतात",
    "ढाबे पर छोटे लड़के को काम पर रखा है और पीटते हैं",
    "shejari lahan porala martat",
]


@pytest.mark.parametrize("text", CHILD)
def test_a_child_in_danger_is_seen_without_any_ai_in_everyday_words(text, repo):
    found = screen_safety(text, repo.get_categories())
    assert found and found.category_id == "C018"


@pytest.mark.parametrize(
    "text",
    [
        "पोरं शाळेत जातात तो रस्ता खराब आहे", "कॉर्पोरेशनने रस्त्याचे काम करावे", "टेम्पोरारी पाईप फुटला, काम कराल का",
        "पोरांना खेळायला मैदानावर दिवे नाहीत", "लड़कों के स्कूल में पानी नहीं है",
    ],
)
def test_everyday_words_for_children_alone_are_no_danger(text, repo):
    assert screen_safety(text, repo.get_categories()) is None
