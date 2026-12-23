import unittest

from backend.assessment import aggregate, indicators, language_supported
from backend.explain import grouped_attribution
from ml.features import domain_group, normalize, url_features


class CoreTests(unittest.TestCase):
    def test_grouped_shap_shares_interaction(self):
        # Each input adds its own effect and the four-unit interaction splits evenly.
        result = grouped_attribution(["first", "second"], [1, 2, 4, 9], "test")
        self.assertEqual(result["explanation"], [
            {"feature": "second", "contribution": 5.0},
            {"feature": "first", "contribution": 3.0},
        ])
        self.assertEqual(result["explanation_remainder"], 0)

    def test_static_url(self):
        self.assertEqual(url_features("https://192.0.2.1/a%20b?k=v")["ip_address"], 1)
        self.assertEqual(url_features("https://192.0.2.1/a%20b?k=v")["encoded_octets"], 1)
        self.assertEqual(domain_group("https://one.example.co.uk"), "example.co.uk")

    def test_malformed_urls(self):
        for url in ("", "file:///etc/passwd", "https://bad host", "https://example.org:bad", "https://foo\\bar.com"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                url_features(url)

    def test_normalization(self):
        self.assertEqual(normalize("  Ａ\u200bBc 123 "), "abc 123")

    def test_indicators(self):
        self.assertFalse(indicators("Never share your OTP with anyone."))
        self.assertTrue(indicators("Please send your O\u200bTP immediately."))

    def test_conflicting_and_missing(self):
        self.assertIsNone(aggregate([])["score"])
        self.assertEqual(aggregate([0.9, 0.1])["level"], "review")
        self.assertEqual(aggregate([0.9])["level"], "high")

    def test_language(self):
        self.assertFalse(language_supported("これは日本語のメッセージです"))
        self.assertTrue(language_supported("A short English example"))
        self.assertTrue(language_supported("Ｃｌａｉｍ ｙｏｕｒ ｐｒｉｚｅ"))


if __name__ == "__main__":
    unittest.main()
