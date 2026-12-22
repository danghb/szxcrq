"""Use synthetic pages; no account links or credentials in test fixtures."""
import importlib
import sys
import types
import unittest
from datetime import date
from pathlib import Path

package = types.ModuleType("gas_test_package")
package.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components/szxcgas")]
sys.modules[package.__name__] = package
api = importlib.import_module("gas_test_package.api")
parse_page = importlib.import_module("gas_test_package.parser").parse_page

URL = ("http://www.szxcgas.com/Template1/WebForm/IotChargeRecordList.aspx"
       "?CustomerGuid=example&CustomerID=example")


def page(records=""):
    return ('<input name="__VIEWSTATE" value="fresh-form-value">'
            '<span id="lblForeheadPool">-12.34</span>' + records)


class ParserTests(unittest.TestCase):
    def test_balance_and_dated_usage(self):
        result = parse_page(page('<strong>1.25 m³</strong><div>2026-01-01</div>'))
        self.assertEqual(result["balance"], -12.34)
        self.assertEqual(result["records"], {"2026-01-01": 1.25})

    def test_missing_usage_is_not_zero(self):
        self.assertEqual(parse_page(page())["records"], {})

    def test_login_page_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_page('<html>Please sign in</html>')

    def test_scripts_are_not_usage(self):
        result = parse_page(page('<script>99 m³ 2026-01-01</script>'))
        self.assertEqual(result["records"], {})

    def test_wrong_host_or_endpoint_is_rejected(self):
        for bad in (URL.replace('www.szxcgas.com', 'example.com'),
                    URL.replace('IotChargeRecordList.aspx', 'UserList.aspx')):
            with self.assertRaises(ValueError):
                api.validate_url(bad)


class SnapshotTests(unittest.IsolatedAsyncioTestCase):
    async def test_month_boundary_and_fresh_form(self):
        client = api.GasClient(None, URL)
        requests = []

        async def request(method, data=None):
            requests.append((method, data))
            if method == 'GET':
                return page()
            return page('<strong>2.50 m³</strong><div>2025-12-31</div>'
                        '<strong>1.25 m³</strong><div>2026-01-01</div>')

        client._request = request
        result = await client.snapshot(date(2026, 1, 1))
        self.assertEqual(requests[1][1]['__VIEWSTATE'], 'fresh-form-value')
        self.assertEqual(requests[1][1]['showDatePickerStart'], '2025-12-01')
        self.assertEqual(requests[1][1]['showDatePickerEnd'], '2026-01-31')
        self.assertEqual(result['yesterday_usage'], 2.5)
        self.assertEqual(result['latest_date'], '2026-01-01')
        self.assertEqual(result['month_usage'], 1.25)
        self.assertEqual(result['month_record_count'], 1)

    async def test_absent_records_remain_unknown(self):
        client = api.GasClient(None, URL)

        async def request(method, data=None):
            return page()

        client._request = request
        result = await client.snapshot(date(2026, 1, 15))
        self.assertIsNone(result['latest_usage'])
        self.assertIsNone(result['yesterday_usage'])
        self.assertIsNone(result['month_usage'])


if __name__ == '__main__':
    unittest.main()
