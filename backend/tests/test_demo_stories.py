"""The three HackFusion stories, on the button and in the demo script. A stand-in replaces Gemini."""

from __future__ import annotations

import sys

import pytest

from tests.fake_ai import reading, use_fake_gemini


def test_the_demo_button_shows_all_three_stories(client, officer_headers, repo):
    res = client.post("/api/admin/demo-scenarios", headers=officer_headers)
    assert res.status_code == 201, res.text
    question, routine, private, first, repeat = [row["grievance"] for row in res.json()["scenarios"]]
    assert question["status"] == "Auto-Resolved" and "Public Works" in question["resolution_text"]
    assert routine["status"] == "In Progress" and routine["resolution_text"] in (None, "")
    assert private["status"] == "In Review" and private["identity_hiding"] and private["resolution_actor"] == "NOT_RESOLVED"
    assert repeat["status"] == "In Review" and repeat["duplicate_group_id"]
    assert first["grievance_id"] != repeat["grievance_id"]


@pytest.mark.memory_only
def test_the_demo_script_runs_to_the_end(settings, repo, monkeypatch, capsys):
    import scripts.verify_demo_scenarios as demo
    from app import config, db
    from app.main import create_app

    def answer(call):
        said = str(call["contents"]).split("<complaint>")[-1]
        if "कोणता विभाग" in said:
            return reading(detected_language="mr", transcript_text="",
                           english_complaint_text="Which department handles pothole repairs?")
        if "खड्डे" in said:
            return reading(
                detected_language="mr",
                transcript_text="",
                english_complaint_text="There are large potholes on the main road at Vazirabad Chowk, Nanded.",
            )
        category = "C017" if "Harassment" in said else "C003"
        return reading(transcript_text="", english_complaint_text="", suggested_category_id=category)

    use_fake_gemini(monkeypatch, settings, answer)
    monkeypatch.setattr(settings, "citizen_otp_provider", "mock")

    def app():
        made = create_app(settings_override=settings)
        made.dependency_overrides[config.get_settings] = lambda: settings
        made.dependency_overrides[db.get_repo] = lambda: repo
        return made

    monkeypatch.setattr(demo, "get_settings", lambda: settings)
    monkeypatch.setattr(demo, "create_app", app)
    monkeypatch.setattr(sys, "argv", ["verify_demo_scenarios.py", "--local"])
    assert demo.main() == 0, capsys.readouterr().out
