import unittest
from invoice_collection import old_values, new_values
from local_browser import local_url, FIXTURES

class InvoiceValuesTests(unittest.TestCase):
    def test_old_format(self):
        self.assertEqual(old_values('Mon, January 05, 2026', '€12,50'), ('05-01-2026', 12.5))

    def test_new_format(self):
        self.assertEqual(new_values('2026-01-06', '1.234,56 EUR'), ('06-01-2026', 1234.56))

    def test_missing_amount(self):
        with self.assertRaises(ValueError):
            new_values('2026-01-06', 'Unavailable')

    def test_local_only(self):
        self.assertEqual(local_url((FIXTURES / 'old-invoice.html').as_uri()), (FIXTURES / 'old-invoice.html').as_uri())
        with self.assertRaises(ValueError):
            local_url('https://example.invalid')
