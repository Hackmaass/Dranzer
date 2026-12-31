"""The usual sentences that close a complaint without saying what was done. None of them is a report of a repair."""

from __future__ import annotations

import pytest

from app.agents.case_officer import judge_claim

CASE = {
    "category_id": "C001", "broad_location_locality": "CIDCO, lane 12", "broad_location_taluka": "Nanded",
    "raw_complaint_text": "Large pothole on the road", "english_complaint_text": "Large pothole on the road",
}


@pytest.mark.parametrize("words", [
    "Work done, sir. Please close.", "Necessary action has been taken.", "Action taken.", "Complaint attended and closed.",
    "Matter resolved as per rules.", "Your grievance has been redressed.", "The issue was attended by our team today.",
    "Kindly close the complaint.", "Successfully done by the department.", "Forwarded to the concerned officer.",
    "Work completed properly in time.", "Appropriate action initiated.", "Site visited and verified.", "Disposed.",
    "आवश्यक कार्यवाही करण्यात आली आहे.", "तक्रार निकाली काढण्यात आली आहे.", "योग्य ती कार्यवाही केली.", "कार्यवाही पूर्ण.",
    "कृपया तक्रार बंद करा.", "संबंधित विभागाला कळवले आहे.",
    "आवश्यक कार्रवाई की गई है।", "शिकायत का निपटारा कर दिया गया है।", "उचित कार्रवाई की गई।", "समस्या का समाधान कर दिया गया है।",
    "संबंधित विभाग को भेज दिया गया है।",
])
def test_the_usual_empty_sentence_is_no_proof(repo, words):
    assert judge_claim(words, CASE, repo.get_categories()) == "says_nothing"


@pytest.mark.parametrize("words", [
    "Pothole filled.", "Tar laid today by our team.", "Road repaired with asphalt.", "Patch work done.", "Khadda bharla",
    "खड्डा बुजवला.", "खड्डा डांबराने भरला आहे.", "रस्ता दुरुस्त केला.", "गड्ढा भर दिया गया है।", "सड़क की मरम्मत की गई।",
])
def test_a_short_report_that_names_the_work_is_enough(repo, words):
    assert judge_claim(words, CASE, repo.get_categories()) == "good"
