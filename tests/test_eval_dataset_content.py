"""The real evaluation dataset: the composition agreed in docs/scope.md and US0.2.2."""

import json
from collections import Counter
from pathlib import Path

import pytest

from eval.dataset import TARGET_COUNTS, load_dataset
from eval.schema import Language, QuestionType

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = load_dataset(ROOT / "eval" / "dataset.jsonl")
GAME_DATA = ROOT / "data" / "raw" / "en-US.json"


def test_counts_by_type_match_the_target() -> None:
    assert Counter(q.question_type for q in QUESTIONS) == TARGET_COUNTS


def test_ids_are_consecutive() -> None:
    assert [q.id for q in QUESTIONS] == [f"Q{i:03d}" for i in range(1, 41)]


def test_tiers_follow_the_agreed_split() -> None:
    tiers = Counter(q.tier for q in QUESTIONS if q.tier is not None)

    assert tiers == {0: 10, 1: 4, 2: 9, 3: 7, 4: 6}


def test_english_questions_follow_the_scope() -> None:
    english = Counter(q.question_type for q in QUESTIONS if q.language is Language.EN)

    assert english == {
        QuestionType.CONCEPTUAL: 1,
        QuestionType.LOOKUP: 2,
        QuestionType.QUANTITATIVE: 2,
        QuestionType.GUIDE: 1,
    }


@pytest.mark.skipif(not GAME_DATA.exists(), reason="game data is not in the repository")
def test_every_entity_exists_in_the_game() -> None:
    blocks = json.loads(GAME_DATA.read_text(encoding="utf-8"))
    known = {entity["ClassName"] for block in blocks for entity in block["Classes"]}
    referenced = {
        entity
        for q in QUESTIONS
        for entity in (*q.expected_entities, *(n.entity for n in q.expected_numbers))
    }

    assert referenced - known == set()
