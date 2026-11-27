import unittest

from rag_app.rag import cosine_similarity, split_text


class SplitTextTests(unittest.TestCase):
    def test_splits_long_text_with_overlapping_content(self) -> None:
        text = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu"
        chunks = split_text(text, max_chars=25, overlap=6)

        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 25 for chunk in chunks))
        self.assertTrue(any(
            set(left.split()) & set(right.split())
            for left, right in zip(chunks, chunks[1:])
        ))

    def test_empty_text_has_no_chunks(self) -> None:
        self.assertEqual(split_text(" \n\t "), [])


class CosineSimilarityTests(unittest.TestCase):
    def test_ranks_aligned_vectors_above_unrelated_vectors(self) -> None:
        query = [1.0, 0.0]
        aligned = cosine_similarity(query, [2.0, 0.0])
        unrelated = cosine_similarity(query, [0.0, 3.0])

        self.assertGreater(aligned, unrelated)
        self.assertAlmostEqual(aligned, 1.0)
        self.assertAlmostEqual(unrelated, 0.0)

    def test_invalid_vectors_do_not_raise(self) -> None:
        self.assertEqual(cosine_similarity([1.0], [1.0, 2.0]), 0.0)
        self.assertEqual(cosine_similarity([0.0], [1.0]), 0.0)


if __name__ == "__main__":
    unittest.main()
