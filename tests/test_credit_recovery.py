import unittest

from collect_reception import preserve_saved_credits


class CreditRecoveryTest(unittest.TestCase):
    def setUp(self):
        self.record = {
            'tmdbId': 123,
            'actors': [],
            'director': '',
            'observations': [{
                'tmdbId': 123,
                'actors': [{'name': 'Actor', 'id': 7}],
                'director': 'Director',
                'directorId': 9,
            }],
        }
        self.empty = {
            'tmdbId': None,
            'actors': [],
            'director': '',
            'directorId': None,
            'collectionId': None,
        }

    def test_same_film_preserves_old_credits(self):
        recovered = preserve_saved_credits(self.record, self.empty)
        self.assertEqual(recovered['actors'][0]['id'], 7)
        self.assertEqual(recovered['director'], 'Director')

    def test_different_movie_does_not_inherit_credits(self):
        self.empty['tmdbId'] = 456
        recovered = preserve_saved_credits(self.record, self.empty)
        self.assertEqual(recovered['actors'], [])
        self.assertEqual(recovered['director'], '')


if __name__ == '__main__':
    unittest.main()
