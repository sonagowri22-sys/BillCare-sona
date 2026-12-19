import re

def extract_bill_details(text):
    details = {}

    invoice = re.search(
        r"\b(?:invoice|bill)\s*(?:no\.?|number|#)\s*[:,.]?\s*([A-Z0-9-]+)",
        text,
        re.IGNORECASE
    )

    if invoice:
        details["invoice_number"] = invoice.group(1)

    date_pattern = (
        r'\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b'
        r'|\b\d{1,2}\s+[A-Za-z]+\s+\d{4}\b'
    )

    dates = re.findall(date_pattern, text)

    if dates:
        details["possible_date"] = dates[0]

    prices = re.findall(
        r'(?:total|grand total|amount)\s*[:\-]?\s*'
        r'(?:\u20b9|Rs\.?|INR|\$)?\s*'
        r'([\d,]+(?:\.\d{1,2})?)',
        text,
        re.IGNORECASE
    )

    if prices:
        details["possible_total"] = prices[-1].replace(",", "")

    return details
