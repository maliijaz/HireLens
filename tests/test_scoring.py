import json
from types import SimpleNamespace

import pytest

from src.llm_scorer import score_all_candidates
from src.ml_scorer import compute_tfidf_scores
from src.models import JobDescription, Resume


def fake_client(scores_by_name):
    """Groq stand-in: returns the overall score registered for whichever candidate is in the prompt."""

    def create(**kwargs):
        prompt = " ".join(str(m["content"]) for m in kwargs["messages"])
        overall = next(s for name, s in scores_by_name.items() if name in prompt)
        body = {
            "skills_score": overall,
            "experience_score": overall,
            "education_score": overall,
            "overall_score": overall,
            "reasoning": "stub",
        }
        message = SimpleNamespace(content=json.dumps(body))
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


def resume(name):
    return Resume(filename=f"{name}.pdf", raw_text=f"{name} resume", candidate_name=name)


JD = JobDescription(raw_text="Python engineer", title="Engineer")


def test_tfidf_ranks_the_matching_resume_first():
    scores = compute_tfidf_scores(
        "python machine learning engineer pytorch",
        ["pastry chef with bakery experience", "python engineer, machine learning, pytorch"],
    )
    assert scores[1] == pytest.approx(1.0)
    assert scores[0] < scores[1]


def test_tfidf_handles_no_resumes_and_no_overlap():
    assert compute_tfidf_scores("python", []) == []
    assert compute_tfidf_scores("python", ["gardening"]) == [0.0]


def test_final_score_is_30_percent_tfidf_and_70_percent_llm():
    [result] = score_all_candidates(JD, [resume("Dana")], [0.5], fake_client({"Dana": 8}))
    assert result.weighted_final_score == pytest.approx(71.0)


def test_candidates_are_sorted_best_first():
    results = score_all_candidates(
        JD, [resume("Dana"), resume("Robin")], [0.5, 0.5], fake_client({"Dana": 4, "Robin": 9})
    )
    assert [r.resume.candidate_name for r in results] == ["Robin", "Dana"]


def test_out_of_range_llm_scores_are_clamped():
    [result] = score_all_candidates(JD, [resume("Dana")], [1.0], fake_client({"Dana": 42}))
    assert result.overall_llm_score == 10.0
    assert result.weighted_final_score == 100.0
