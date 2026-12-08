import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np

from cineai import movielens_pack


class MovieLensPackTests(unittest.TestCase):
    def test_import_keeps_latest_votes_and_all_matching_viewers(self):
        with tempfile.TemporaryDirectory() as root:
            archive = Path(root) / "ratings.zip"
            output = Path(root) / "ratings.npz"
            with ZipFile(archive, "w") as source:
                source.writestr("ml-32m/links.csv", "movieId,tmdbId\n1,100\n2,100\n3,200\n4,500\n")
                source.writestr("ml-32m/ratings.csv", "userId,movieId,rating,timestamp\n"
                                "8,1,1.5,50\n8,2,2.0,40\n8,2,2.5,50\n8,3,5,20\n"
                                "9,4,4,50\n11,3,4,10\n12,1,3.5,10\n")
            with patch.object(movielens_pack, "CHUNK_SIZE", 2):
                stats = movielens_pack.build_pack(archive, output, {100, 200, 300})
            self.assertEqual((stats["profiles"], stats["ratings"], stats["duplicate_ratings"]), (3, 4, 2))
            matrix, factors = movielens_pack.load_index_data(output, {100: 0, 200: 1, 300: 2})
            np.testing.assert_array_equal(matrix.toarray(), [[5, 10, 0], [0, 8, 0], [7, 0, 0]])
            self.assertEqual(factors.shape[0], matrix.shape[1])
            self.assertGreater(factors.shape[1], 0)
            remapped, factors = movielens_pack.load_index_data(output, {200: 0, 900: 1, 100: 2})
            np.testing.assert_array_equal(remapped.toarray(), [[10, 0, 5], [8, 0, 0], [0, 0, 7]])
            self.assertIsNone(factors)

            before = output.read_bytes()
            with self.assertRaises(ValueError):
                movielens_pack.build_pack(archive, output, {900})
            self.assertEqual(output.read_bytes(), before)

    def test_incomplete_pack_rejected_for_fallback(self):
        with tempfile.TemporaryDirectory() as root:
            output = Path(root) / "bad.npz"
            np.savez(output, version=np.int32(1))
            with self.assertRaises(ValueError):
                movielens_pack.load_matrix(output, {100: 0})


if __name__ == "__main__":
    unittest.main()
