import argparse
from pathlib import Path
import tempfile
import pandas as pd
from invoice_collection import collect
from local_browser import open_browser

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--browser', choices=['firefox', 'chrome'], default='firefox')
    parser.add_argument('--driver', required=True, help='Path to an installed WebDriver executable')
    parser.add_argument('--output', type=Path, default=Path('example_run'))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        reservations = Path(tmp) / 'reservations.xlsx'
        pd.DataFrame({'Reservas':['DEMO-OLD','DEMO-NEW','DEMO-NO-INVOICE','DEMO-MISSING','DEMO-RETRY','DEMO-HIDDEN']}).to_excel(reservations, sheet_name='Reservations', index=False)
        driver = open_browser(args.browser, args.driver)
        try:
            found, missing = collect(driver, reservations, args.output)
        finally:
            driver.quit()
    assert (found, missing) == (2, 4), (found, missing)
    success = pd.read_excel(args.output / 'reservations_final.xlsx')
    failures = pd.read_excel(args.output / 'reservations_without_invoice.xlsx')
    assert success['Value'].tolist() == [12.5, 1234.56]
    assert failures['Reservas'].tolist() == ['DEMO-NO-INVOICE', 'DEMO-MISSING', 'DEMO-RETRY', 'DEMO-HIDDEN']
    assert failures['Reason'].tolist() == [
        'Found reservation but there was no invoice', 'Reservation not found',
        'Reservation not found', 'Found reservation but there was no invoice']
    for reservation in success['Reservas']:
        assert (args.output / 'pdfs' / f'{reservation}.pdf').read_bytes().startswith(b'%PDF-')
    print(f'{found} invoices collected; {missing} exceptions')
