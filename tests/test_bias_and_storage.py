import json
from types import SimpleNamespace

from src import database
from src.bias_detector import audit_jd_language, check_score_fairness
from src.models import CandidateScore, JobDescription, Resume


def candidate(name, score):
    return CandidateScore(
        resume=Resume(filename="r.pdf", raw_text="", candidate_name=name),
        tfidf_score=0.5,
        skills_score=5,
        experience_score=5,
        education_score=5,
        overall_llm_score=5,
        weighted_final_score=score,
        reasoning="",
    )


def fake_client():
    body = json.dumps({"overall_tone": "neutral", "feedback": "ok"})
    reply = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=body))])
    return SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **_: reply))
    )


def test_language_audit_flags_coded_and_exclusionary_terms():
    jd = JobDescription(raw_text="We want a Rockstar who is a culture fit", title="Dev")
    flags = {f.phrase: f.category for f in audit_jd_language(jd, fake_client()).flags}
    assert flags == {"rockstar": "masculine-coded", "culture fit": "exclusionary"}


def test_language_audit_matches_whole_words_only():
    jd = JobDescription(raw_text="Work on analytics and heroics", title="Dev")
    assert audit_jd_language(jd, fake_client()).flags == []


def test_fairness_needs_at_least_four_candidates():
    result = check_score_fairness([candidate("Emily Stone", 80)])
    assert "minimum 4" in result.warning_message
    assert not result.significant_disparity


def test_fairness_detects_a_clear_gap_between_groups():
    scores = [candidate(n, s) for n, s in [
        ("Emily A", 90), ("Greg B", 91), ("Anne C", 92),
        ("Jamal D", 50), ("Lakisha E", 51), ("Tyrone F", 52),
    ]]
    result = check_score_fairness(scores)
    assert result.significant_disparity
    assert result.p_value < 0.05


def test_fairness_does_not_flag_equal_groups():
    scores = [candidate(n, s) for n, s in [
        ("Emily A", 70), ("Greg B", 80), ("Jamal D", 71), ("Lakisha E", 79),
    ]]
    assert not check_score_fairness(scores).significant_disparity


def test_session_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "sessions.db")
    database.init_db()
    jd = JobDescription(raw_text="text", title="Dev")
    sid = database.save_session("First", jd, [candidate("Emily A", 70)])

    loaded = database.load_session(sid)
    assert loaded.jd == jd
    assert loaded.scores[0].weighted_final_score == 70

    database.delete_session(sid)
    assert database.load_session(sid) is None
