import unittest
from unittest.mock import patch

from assessment import CASES
from assistant import answer
from index import collection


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


if __name__ == "__main__":
    unittest.main()
