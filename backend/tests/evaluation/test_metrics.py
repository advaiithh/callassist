"""The metric functions on tiny examples whose answers are worked out by hand."""

from __future__ import annotations

import pytest

from evaluation.chrf import chrf_plus_plus
from evaluation.extraction_f1 import FieldScore, Value, micro, score_fields
from evaluation.latency import percentile, summarize
from evaluation.routing import accuracy, top_k_accuracy
from evaluation.wer import character_error_rate, normalize, word_error_rate


class TestNormalize:
    def test_punctuation_danda_and_hyphens_become_spaces(self) -> None:
        assert normalize("पीएम-किसान की किस्त नहीं आई।") == "पीएम किसान की किस्त नहीं आई"

    def test_vowel_signs_and_viramas_survive(self) -> None:
        # A \w-based clean-up would split these words at every vowel sign.
        assert normalize("किसान") == "किसान"
        assert normalize("தெரிய வேண்டும்.") == "தெரிய வேண்டும்"

    def test_digits_case_and_invisible_joiners(self) -> None:
        assert normalize("ধারা ৮, Section 45") == "ধারা 8 section 45"
        assert normalize("র‍্যাঙ্ক") == "র্যাঙ্ক"

    def test_nukta_spellings_compare_equal(self) -> None:
        precomposed, decomposed = "ज़", "ज़"
        assert normalize(precomposed) == normalize(decomposed)


class TestErrorRates:
    def test_one_substitution_in_three_words(self) -> None:
        assert word_error_rate(["the cat sat"], ["the cat sit"]) == pytest.approx(1 / 3)

    def test_corpus_rate_pools_the_edits(self) -> None:
        # 0 edits in 2 words + (1 substitution + 1 insertion) in 3 words = 2 / 5.
        assert word_error_rate(["a b", "c d e"], ["a b", "c x e f"]) == pytest.approx(0.4)

    def test_hindi_spelling_slip_and_punctuation(self) -> None:
        assert word_error_rate(["मेरी पेंशन नहीं आई।"], ["मेरी पेंशन नही आई"]) == pytest.approx(0.25)

    def test_empty_transcript_deletes_every_word(self) -> None:
        assert word_error_rate(["a b"], [""]) == 1.0

    def test_character_error_rate(self) -> None:
        assert character_error_rate(["abc"], ["abd"]) == pytest.approx(1 / 3)
        assert character_error_rate(["abc"], ["ABC."]) == 0.0

    @pytest.mark.parametrize(
        ("references", "hypotheses"), [(["a"], []), ([], []), (["..."], ["a"])]
    )
    def test_bad_input(self, references: list[str], hypotheses: list[str]) -> None:
        with pytest.raises(ValueError, match="reference"):
            word_error_rate(references, hypotheses)


class TestChrf:
    def test_identical_and_disjoint(self) -> None:
        assert chrf_plus_plus(["मेरी पेंशन नहीं आई"], ["मेरी पेंशन नहीं आई"]) == 100.0
        assert chrf_plus_plus(["xyz"], ["abc"]) == 0.0

    def test_a_near_miss_scores_in_between(self) -> None:
        score = chrf_plus_plus(["the cat sat on the mat"], ["the cat sat on a mat"])
        assert score == pytest.approx(72.03, abs=0.01)

    def test_bad_input(self) -> None:
        with pytest.raises(ValueError, match="same length"):
            chrf_plus_plus(["a"], [])
        with pytest.raises(ValueError, match="at least one"):
            chrf_plus_plus([], [])


class TestExtractionF1:
    def test_worked_example(self) -> None:
        pairs: list[tuple[dict[str, Value], dict[str, Value]]] = [
            (
                {"request_type": "grievance", "authority": "A", "state": None},
                {"request_type": "grievance", "authority": "B", "state": "Bihar"},
            ),
            (
                {"request_type": "rti_application", "authority": "A"},
                {"request_type": "grievance", "authority": " a ", "state": "X"},
            ),
        ]

        scores = score_fields(pairs, ("request_type", "authority", "state"))

        # request_type: one right, one wrong (a false positive and a false negative).
        assert (scores["request_type"].tp, scores["request_type"].fp) == (1, 1)
        assert scores["request_type"].fn == 1
        assert scores["request_type"].f1 == pytest.approx(0.5)
        # authority: "B" is wrong; " a " matches "A" ignoring case and spaces.
        assert (scores["authority"].tp, scores["authority"].fp, scores["authority"].fn) == (1, 1, 1)
        # state: a value where none was expected; item 2 does not score state at all.
        assert (scores["state"].tp, scores["state"].fp, scores["state"].fn) == (0, 1, 0)
        assert scores["state"].precision == 0.0
        assert scores["state"].recall is None
        assert scores["state"].f1 is None

        total = micro(scores)
        assert (total.tp, total.fp, total.fn) == (2, 3, 2)
        assert total.precision == pytest.approx(0.4)
        assert total.recall == pytest.approx(0.5)
        assert total.f1 == pytest.approx(4 / 9)
        assert total.support == 4

    def test_booleans_count_only_when_true(self) -> None:
        pairs = [
            ({"life_or_liberty": True}, {"life_or_liberty": False}),
            ({"life_or_liberty": False}, {"life_or_liberty": False}),
            ({"life_or_liberty": True}, {"life_or_liberty": True}),
        ]

        score = score_fields(pairs, ("life_or_liberty",))["life_or_liberty"]

        assert (score.tp, score.fp, score.fn) == (1, 0, 1)
        assert score.precision == 1.0
        assert score.recall == 0.5

    def test_a_missing_prediction_is_a_false_negative(self) -> None:
        score = score_fields([({"state": "Bihar"}, {})], ("state",))["state"]
        assert (score.tp, score.fp, score.fn) == (0, 0, 1)

    def test_all_wrong_gives_zero_not_undefined(self) -> None:
        assert FieldScore(tp=0, fp=1, fn=1).f1 == 0.0
        assert FieldScore().f1 is None


class TestRouting:
    def test_top_k(self) -> None:
        expected = ["A", "B", "C"]
        ranked = [["A", "X"], ["X", "Y", "B"], []]

        assert top_k_accuracy(expected, ranked, 1) == pytest.approx(1 / 3)
        assert top_k_accuracy(expected, ranked, 3) == pytest.approx(2 / 3)
        assert top_k_accuracy([], [], 1) is None

    def test_top_k_bad_input(self) -> None:
        with pytest.raises(ValueError, match="at least 1"):
            top_k_accuracy(["A"], [["A"]], 0)
        with pytest.raises(ValueError, match="same length"):
            top_k_accuracy(["A"], [], 1)

    def test_accuracy(self) -> None:
        assert accuracy(["a", "b", "c", "d"], ["a", "x", "c", None]) == 0.5
        assert accuracy([], []) is None
        with pytest.raises(ValueError, match="same length"):
            accuracy(["a"], [])


class TestLatency:
    def test_percentiles_interpolate_linearly(self) -> None:
        assert percentile([4.0, 1.0, 3.0, 2.0], 50) == 2.5
        # Position (20 - 1) * 0.95 = 18.05: between the 19th and 20th values.
        assert percentile([float(n) for n in range(1, 21)], 95) == pytest.approx(19.05)
        assert percentile([7.0], 95) == 7.0
        assert percentile([1.0, 9.0], 0) == 1.0
        assert percentile([1.0, 9.0], 100) == 9.0

    def test_bad_input(self) -> None:
        with pytest.raises(ValueError, match="at least one"):
            percentile([], 50)
        with pytest.raises(ValueError, match="between 0 and 100"):
            percentile([1.0], 101)

    def test_summary(self) -> None:
        assert summarize([]) is None
        summary = summarize([1.0, 2.0, 3.0, 4.0])
        assert summary is not None
        assert (summary.count, summary.p50, summary.max) == (4, 2.5, 4.0)
        assert summary.p95 == pytest.approx(3.85)
