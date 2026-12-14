from datetime import datetime
from pathlib import Path
import base64
import re
import pandas as pd
from local_browser import FIXTURES, local_url


def old_values(service_date, taxa_servico_total):
    service_date_dt = datetime.strptime(service_date, "%a, %B %d, %Y")
    service_date_str = service_date_dt.strftime("%d-%m-%Y")
    value = float(taxa_servico_total.replace("€", "").replace("\xa0", "").replace(",", ".").strip())
    return service_date_str, value


def new_values(service_date, amount_text):
    service_date_dt = datetime.strptime(service_date, "%Y-%m-%d")
    service_date_str = service_date_dt.strftime("%d-%m-%Y")
    m = re.search(r"([\d\.]+,\d+)", amount_text)
    if not m:
        raise ValueError(f"Could not extract invoice value from: {amount_text}")
    value = float(m.group(1).replace(".", "").replace(",", "."))
    return service_date_str, value


def extract_invoice(driver):
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.common.exceptions import NoSuchElementException
    wait = WebDriverWait(driver, 5)
    wait.until(EC.visibility_of_element_located((By.XPATH, "//button[normalize-space()='Imprimir']")))
    # Try the old format first, then the new format, as in the original.
    try:
        date_element = driver.find_element(By.XPATH, "//h6[normalize-space()='Data de Serviços Prestados']/following-sibling::p")
        service_date = date_element.text.strip()
        cost_table_index = driver.find_element(By.XPATH, "//th[normalize-space()='Taxa de Serviço Total']").get_attribute("cellIndex")
        if cost_table_index is None:
            raise ValueError('Could not determine service fee column')
        taxa_servico_total = driver.find_element(By.XPATH, f"//tbody/tr/td[{int(cost_table_index) + 1}]").text
        return old_values(service_date, taxa_servico_total)
    except (NoSuchElementException, ValueError):
        date_element = wait.until(EC.visibility_of_element_located((By.XPATH, "//div[normalize-space()='Data de emissão da fatura:']/following-sibling::div[1]")))
        amount_el = wait.until(EC.visibility_of_element_located((By.XPATH,
            "//table//thead//th[normalize-space()='Montante']/ancestor::table//tbody/tr[1]/td[@data-label='Montante']//div[1]")))
        return new_values(date_element.text.strip(), amount_el.text.strip())


def save_current_page_as_pdf(driver, output_path):
    from selenium.webdriver.common.print_page_options import PrintOptions
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    opts = PrintOptions()
    pdf_b64 = driver.print_page(opts)
    pdf_bytes = base64.b64decode(pdf_b64)
    if not pdf_bytes.startswith(b'%PDF-'):
        raise ValueError('Browser did not return a PDF')
    with open(output_path, 'xb') as f:
        f.write(pdf_bytes)
    return output_path


def collect(driver, reservations_path, output):
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.common.exceptions import TimeoutException, NoSuchElementException, WebDriverException
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    reservations_df = pd.read_excel(reservations_path, sheet_name='Reservations', dtype={'Reservas': 'string'})
    reservations = reservations_df['Reservas'].str.strip().tolist()
    if any(pd.isna(r) or re.fullmatch(r'[A-Z0-9_-]+', r) is None for r in reservations) or len(set(reservations)) != len(reservations):
        raise ValueError('Reservation references must be unique, nonempty fixture identifiers')
    reservations_failed = []
    reservations_with_invoice = []
    wait = WebDriverWait(driver, 5)
    for reservation in reservations:
        reservation_found = False
        reservation_not_found_reason = 'Reservation not found'
        page = FIXTURES / f'{reservation}.html'
        if page.is_file():
            for attempt in range(1, 4):
                reservation_tab = driver.current_window_handle
                invoice_href = None
                try:
                    driver.get(local_url(page.as_uri()))
                    total_fee_element = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, '.payment-info button')))
                    driver.execute_script('arguments[0].click();', total_fee_element)
                    try:
                        invoice_link = wait.until(EC.visibility_of_element_located((By.XPATH,
                            '//a[.//span[contains(normalize-space(.), "Fatura com IVA")]]')))
                    except TimeoutException:
                        reservation_not_found_reason = 'Found reservation but there was no invoice'
                        print(f'{reservation}: no visible VAT invoice')
                        break
                    invoice_href = local_url(invoice_link.get_attribute('href'))
                    driver.switch_to.new_window('tab')
                    driver.get(invoice_href)
                    service_date_str, value = extract_invoice(driver)
                    save_current_page_as_pdf(driver, output / 'pdfs' / f'{reservation}.pdf')
                    # Record success after PDF creation, not before.
                    reservations_with_invoice.append({'Reservas': reservation, 'Date': service_date_str, 'Value': value})
                    reservation_found = True
                    print(f'{reservation}: invoice saved')
                    break
                except (TimeoutException, NoSuchElementException, WebDriverException, ValueError, OSError) as exc:
                    if invoice_href is None and isinstance(exc, (TimeoutException, NoSuchElementException)):
                        reservation_not_found_reason = 'Reservation not found'
                    else:
                        reservation_not_found_reason = f'Invoice processing failed: {type(exc).__name__}'
                    print(f'{reservation}: attempt {attempt} failed ({type(exc).__name__})')
                finally:
                    for handle in driver.window_handles:
                        if handle != reservation_tab:
                            driver.switch_to.window(handle)
                            driver.close()
                    driver.switch_to.window(reservation_tab)
                if attempt < 3:
                    # Original fresh-tab recovery before the next attempt.
                    driver.switch_to.new_window('tab')
                    new_tab = driver.current_window_handle
                    driver.switch_to.window(reservation_tab)
                    driver.close()
                    driver.switch_to.window(new_tab)
        if not reservation_found:
            reservations_failed.append({'Reservas': reservation, 'Reason': reservation_not_found_reason})
    pd.DataFrame(reservations_with_invoice, columns=['Reservas', 'Date', 'Value']).to_excel(output / 'reservations_final.xlsx', index=False)
    pd.DataFrame(reservations_failed, columns=['Reservas', 'Reason']).to_excel(output / 'reservations_without_invoice.xlsx', index=False)
    return len(reservations_with_invoice), len(reservations_failed)
