import shutil
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

from context import NSE


class TestNSEOptionChain(unittest.TestCase):
    def setUp(self):
        DIR = Path(__file__).parent
        self.nse = NSE(DIR, use_http2=False, follow_redirects=False)
        self.cache_dir = DIR / ".opt-expiry-cache"
        self.cache_file = self.cache_dir / "nifty.txt"

    def tearDown(self):
        self.nse.exit()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.nse._transport.cookie_store.clear()

    def _mock_req(self, responses) -> MagicMock:
        """Helper to mock _NSE__req returning different .json() values
        on sequential calls.
        """
        mock = MagicMock()
        mock.side_effect = [
            MagicMock(json=MagicMock(return_value=resp)) for resp in responses
        ]
        self.nse._transport.request = mock
        return mock

    def test_uses_cached_expiry_when_valid(self):
        expiry = date(2099, 1, 1)

        self.cache_file.write_text(expiry.isoformat())

        mock = self._mock_req([dict(data="OK")])

        result = self.nse.option_chain("nifty")

        self.assertEqual(result, dict(data="OK"))
        mock.assert_called_once()

    def test_expired_cached_expiry_is_ignored(self):
        expiry = date(2000, 1, 1)

        self.cache_file.write_text(expiry.isoformat())

        responses = [
            {"expiryDates": ["01-Jan-2099"]},
            {"data": "ok"},
        ]

        mock = self._mock_req(responses)

        result = self.nse.option_chain("nifty")

        self.assertEqual(result, {"data": "ok"})
        self.assertEqual(mock.call_count, 2)

    def test_missing_expiry_dates_raises(self):
        self._mock_req([{}])

        with self.assertRaises(ValueError) as ctx:
            self.nse.option_chain("nifty")

        self.assertIn("expiryDates", str(ctx.exception))

    def test_empty_expiry_dates_raises(self):
        self._mock_req([{"expiryDates": []}])

        with self.assertRaises(ValueError) as ctx:
            self.nse.option_chain("nifty")

        self.assertIn("No expiry dates", str(ctx.exception))

    def test_writes_expiry_cache_file(self):
        self._mock_req(
            [
                dict(expiryDates=["01-Jan-2099"]),
                dict(),
            ]
        )

        self.nse.option_chain("nifty")

        self.assertTrue(self.cache_file.exists())

        data = self.cache_file.read_text().strip()
        self.assertEqual("2099-01-01T00:00:00", data)

    def test_equity_type_for_non_index_symbol(self):
        responses = [
            {"expiryDates": ["01-Jan-2099"]},
            {"data": "ok"},
        ]
        mock = self._mock_req(responses)

        self.nse.option_chain("reliance")

        _, kwargs = mock.call_args
        self.assertEqual(kwargs["params"]["type"], "Equity")

    def test_indices_type_for_index_symbol(self):
        responses = [
            {"expiryDates": ["01-Jan-2099"]},
            {"data": "ok"},
        ]
        mock = self._mock_req(responses)

        self.nse.option_chain("nifty")

        _, kwargs = mock.call_args
        self.assertEqual(kwargs["params"]["type"], "Indices")

    def test_explicit_expiry_date_skips_cache_and_contract_info(self):
        expiry = date(2099, 1, 1)
        mock = self._mock_req([{"data": "ok"}])

        result = self.nse.option_chain("nifty", expiry_date=expiry)

        self.assertEqual(result, {"data": "ok"})
        mock.assert_called_once()

    def test_corrupt_cache_file_is_ignored(self):
        self.cache_file.write_text("invalid")

        responses = [
            {"expiryDates": ["01-Jan-2099"]},
            {"data": "ok"},
        ]
        mock = self._mock_req(responses)

        result = self.nse.option_chain("nifty")

        self.assertEqual(result, {"data": "ok"})
        self.assertEqual(mock.call_count, 2)


if __name__ == "__main__":
    unittest.main()
