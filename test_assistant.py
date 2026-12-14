import unittest
from unittest.mock import patch

from assessment import CASES
from assistant import answer, ask
import gemini
import os
from index import collection


@patch.dict(os.environ, {"GEMINI_MODE": "off"})
class ManualTests(unittest.TestCase):
    def test_assessment(self):
        for question, terms, sources in CASES:
            with self.subTest(question=question):
                result = answer(question)
                self.assertEqual(result["sources"], sources)
                for term in terms:
                    self.assertIn(term, result["answer"])
                if not sources:
                    self.assertEqual(result["answer"], "[not found]")

    def test_reuse(self):
        first = collection().count()
        collection.cache_clear()
        with patch("index.chunks", side_effect=AssertionError("Re-indexed PDF")):
            self.assertEqual(collection().count(), first)

    def test_technical(self):
        for query, term, page in [
            ("What battery capacity is listed?", "22,000 mAh", 29),
            ("What does solid green mean?", "3D Fix", 12),
            ("How do I resolve ERR_IMU_MAG_07?", "15 meters", 12),
            ("When is critical auto-land triggered?", "3.30 Volts", 29),
            ("What if gusts exceed the limit?", "aborted immediately", 44),
            ("What is the low voltage warning?", "3.60 Volts", 29),
        ]:
            with self.subTest(query=query):
                result = answer(query)
                self.assertEqual(result["sources"], [page])
                self.assertIn(term, result["answer"])

    def test_abstention(self):
        for query in ["", "Battery weight?", "What is the airframe torque?",
                      "What does a blue LED mean?", "Maximum flight altitude?",
                      "What is the wind sensor model?", "What does ERR_IMU_MAG_99 indicate?"]:
            self.assertEqual(answer(query), {"answer": "[not found]", "sources": []}, query)


class GroundingTests(unittest.TestCase):
    def test_invalid_references(self):
        for invalid in [[-1], [999], [True], ["0"], "invented answer"]:
            with patch("gemini.generate", return_value={"lines": invalid}):
                with self.assertRaises(ValueError):
                    gemini.select("Question", ["Evidence"])

    def test_only_selected_evidence(self):
        with patch("gemini.generate", return_value={"lines": [0, 0]}):
            result = ask("What are the wind limits?", engine="grounded")
        self.assertEqual(len(result["evidence"]), 1)
        self.assertEqual(result["answer"], result["evidence"][0]["text"])
        self.assertEqual(result["sources"], [44])

    def test_abstention_is_final(self):
        with patch("gemini.generate", return_value={"lines": []}):
            result = ask("Battery capacity?", engine="grounded")
        self.assertEqual(result["answer"], "[not found]")
        self.assertFalse(result["sources"])

    def test_unavailable_model(self):
        with patch("gemini.generate", side_effect=TimeoutError):
            result = ask("What does solid green mean?", engine="grounded")
        self.assertEqual(result["engine"], "Local fallback")
        self.assertEqual(result["sources"], [12])


if __name__ == "__main__":
    unittest.main()
