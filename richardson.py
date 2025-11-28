import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin
import os
import pdfplumber
import json 

BASE_URL = "https://richardsonwealth.com"
FINANCIAL_INFO_URL = "https://richardsonwealth.com/investor-relations/financial-information/"

SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (compatible; WinnipegFinanceBot/0.1; +https://example.com)"
})


def fetch_html(url: str) -> str:
    """Fetch HTML content from a URL and return it as text."""
    resp = SESSION.get(url, timeout=15)
    resp.raise_for_status()
    return resp.text


def is_earnings_like(item: dict) -> bool:
    """
    Heuristic filter to keep only 'core' financial result docs.
    """
    title = item["title"].lower()
    url = item["url"].lower()

    keywords = [
        "earnings",
        "report to shareholders",
        "quarterlyreports",
        "financial-results",
        "results"
    ]

    return any(k in title or k in url for k in keywords)


def extract_year(*strings) -> int | None:
    """
    Look for a 4-digit year like 2023, 2024, 2025 in any of the given strings.
    """
    year_pattern = re.compile(r"\b(20[0-4][0-9])\b")  # 2000–2049
    for s in strings:
        if not s:
            continue
        m = year_pattern.search(s)
        if m:
            return int(m.group(1))
    return None


def extract_quarter(*strings) -> str | None:
    """
    Try to detect quarter from text/url.
    Returns 'Q1', 'Q2', 'Q3', 'Q4' or None.
    """
    joined = " ".join(filter(None, strings)).lower()


    m = re.search(r"q([1-4])", joined)
    if m:
        return f"Q{m.group(1)}"


    patterns = {
        "first": "Q1",
        "1st": "Q1",
        "second": "Q2",
        "2nd": "Q2",
        "third": "Q3",
        "3rd": "Q3",
        "fourth": "Q4",
        "4th": "Q4",
    }
    for word, quarter in patterns.items():
        if word in joined and "quarter" in joined:
            return quarter

    return None


def extract_pdfs_from_page(html: str, base_url: str):
    """
    Parse HTML and return a list of PDF links with some basic metadata.
    """
    soup = BeautifulSoup(html, "html.parser")
    pdf_links = []

    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = (a.get_text(strip=True) or "").strip()

       
        href_lower = href.lower()
        text_lower = text.lower()

        looks_like_pdf = (
            ".pdf" in href_lower         
            or "view pdf" in text_lower    
        )

        if not looks_like_pdf:
            continue

        full_url = urljoin(base_url, href)

       
        title = text if text else full_url.split("/")[-1]

       
        year = extract_year(title, full_url)
        quarter = extract_quarter(title, full_url)

        pdf_links.append({
            "title": title,
            "url": full_url,
            "year": year,
            "quarter": quarter
        })

    return pdf_links


def scrape_richardson_financial_pdfs():
    """
    Main function: fetches page, extracts links, sorts them.
    """
    html = fetch_html(FINANCIAL_INFO_URL)
    pdfs = extract_pdfs_from_page(html, BASE_URL)


    def sort_key(item):
        year = item["year"] or 0
        q_map = {"Q1": 1, "Q2": 2, "Q3": 3, "Q4": 4}
        q = q_map.get(item["quarter"], 0)
        return (year, q)

    pdfs_sorted = sorted(pdfs, key=sort_key, reverse=True)
    return pdfs_sorted


def pick_latest_quarter(pdfs: list[dict]) -> dict | None:
    """
    From a list of items with year & quarter, pick the latest one.
    """
    q_order = {"Q1": 1, "Q2": 2, "Q3": 3, "Q4": 4}

    candidates = [
        p for p in pdfs
        if p["year"] is not None and p["quarter"] in q_order
    ]

    if not candidates:
        return None

    candidates.sort(
        key=lambda p: (p["year"], q_order[p["quarter"]]),
        reverse=True
    )
    return candidates[0]


def download_pdf(url: str, dest_folder: str = "downloads") -> str:
    """
    Download a PDF from a URL. Handles HTML redirects.
    """
    os.makedirs(dest_folder, exist_ok=True)

    
    resp = SESSION.get(url, timeout=30)
    resp.raise_for_status()
    content_type = resp.headers.get("Content-Type", "").lower()

    
    def save_pdf(content: bytes, suggested_name: str) -> str:
        filename = suggested_name.split("/")[-1].split("?")[0]
        if not filename.lower().endswith(".pdf"):
            filename += ".pdf"
        dest_path = os.path.join(dest_folder, filename)
        with open(dest_path, "wb") as f:
            f.write(content)
        return dest_path

    
    if "application/pdf" in content_type or url.lower().endswith(".pdf"):
        print(f"Downloading direct PDF from {url}")
        return save_pdf(resp.content, url)

    
    print(f"{url} is HTML, searching for embedded PDF link...")
    html = resp.text
    soup = BeautifulSoup(html, "html.parser")
    pdf_href = None
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if ".pdf" in href.lower():
            pdf_href = urljoin(url, href)
            break

    if not pdf_href:
        raise RuntimeError(f"No PDF link found inside {url}")

    print(f"Found embedded PDF link: {pdf_href}")
    pdf_resp = SESSION.get(pdf_href, timeout=30)
    pdf_resp.raise_for_status()
    return save_pdf(pdf_resp.content, pdf_href)


def parse_table_row(lines: list[str], label_prefix: str, scale: int) -> float | None:
    """
    Find row starting with label_prefix, return first numeric value scaled.
    """
    for ln in lines:
        if ln.strip().startswith(label_prefix):
            
            tail = ln.split(label_prefix, 1)[1].strip()

            
            m = re.search(r"(\(?-?[\d,]+\)?)", tail)
            if not m:
                return None

            raw = m.group(1)
            neg = raw.startswith("(") and raw.endswith(")")
            raw_clean = raw.replace("(", "").replace(")", "").replace(",", "").strip()
            if not raw_clean:
                return None

            val = int(raw_clean)
            if neg:
                val = -val

            return val * scale

    return None


def parse_table_row_numbers(lines: list[str], label_prefix: str, scale: int) -> list[float]:
    """
    Return ALL numeric values in the row (excluding percentages), scaled.
    """
    for ln in lines:
        if ln.strip().startswith(label_prefix):
            tail = ln.split(label_prefix, 1)[1]

            numbers: list[float] = []
            for m in re.finditer(r"(\(?-?[\d,]+\)?)", tail):
                raw = m.group(1)

                
                end_pos = m.end()
                rest = tail[end_pos:].lstrip()
                if rest.startswith("%"):
                    continue

                neg = raw.startswith("(") and raw.endswith(")")
                raw_clean = raw.replace("(", "").replace(")", "").replace(",", "").strip()
                if not raw_clean:
                    continue

                val = int(raw_clean)
                if neg:
                    val = -val

                numbers.append(val * scale)

            return numbers

    return []


def compute_derived_metrics(metrics: dict) -> dict:
    """
    Add derived ratios: gross_margin_pct, ebitda_margin, revenue_yoy_growth
    """
    m = metrics.copy()

    rev = m.get("revenue")
    gm = m.get("gross_margin")
    ebitda = m.get("ebitda")
    rev_last_year = m.get("revenue_last_year_same_q")

    if rev and rev != 0:
        if gm is not None:
            m["gross_margin_pct"] = gm / rev
        if ebitda is not None:
            m["ebitda_margin"] = ebitda / rev

    if rev and rev_last_year:
        m["revenue_yoy_growth"] = rev / rev_last_year - 1

    return m


def parse_financial_pdf(path: str) -> dict:
    """
    Extract key metrics from the 'Select Financial Information' table.
    """
    with pdfplumber.open(path) as pdf:
        table_page = None
        for page in pdf.pages:
            txt = page.extract_text() or ""
            if "Select Financial Information" in txt:
                table_page = page
                break

        if table_page is None:
            raise RuntimeError("Could not find 'Select Financial Information' page in PDF")

        lines = (table_page.extract_text() or "").splitlines()

    
    metrics: dict[str, float] = {}

    THOUSANDS = 1_000
    MILLIONS = 1_000_000

   
    metrics["aua_ending"] = parse_table_row(
        lines, "AUA - ending2 ($ millions)", MILLIONS
    )


    rev_numbers = parse_table_row_numbers(lines, "Revenue", THOUSANDS)
    if len(rev_numbers) >= 3:
        metrics["revenue"] = rev_numbers[0]                    # Q2 Current
        metrics["revenue_prev_q"] = rev_numbers[1]             # Q1 Current
        metrics["revenue_last_year_same_q"] = rev_numbers[2]   # Q2 Last Year
        if len(rev_numbers) >= 5:
            metrics["revenue_ytd"] = rev_numbers[3]            # YTD Current
            metrics["revenue_ytd_prev_year"] = rev_numbers[4]  # YTD Last Year

    metrics["gross_margin"] = parse_table_row(lines, "Gross margin7", THOUSANDS)
    metrics["ebitda"] = parse_table_row(lines, "EBITDA1", THOUSANDS)
    metrics["net_income_loss"] = parse_table_row(lines, "Net income/(loss)", THOUSANDS)

   
    metrics["cash_from_ops"] = parse_table_row(
        lines, "Cash provided by/(used in) operating activities", THOUSANDS
    )
    metrics["free_cash_flow_available_for_growth"] = parse_table_row(
        lines, "Free cash flow available for growth1", THOUSANDS
    )
    metrics["free_cash_flow"] = parse_table_row(
        lines, "Free cash flow1", THOUSANDS
    )

    return metrics


if __name__ == "__main__":
    pdfs = scrape_richardson_financial_pdfs()
    core = [p for p in pdfs if is_earnings_like(p)]

    print("All PDFs found:", len(pdfs))
    print("Core earnings-type PDFs:", len(core))

    latest = pick_latest_quarter(core)

    if latest:
        print(f"\nProcessing Latest: {latest['title']} ({latest['year']} {latest['quarter']})")
        
        # Download
        pdf_path = download_pdf(latest["url"])
        print("Downloaded to:", pdf_path)

        
        metrics = parse_financial_pdf(pdf_path)
        metrics = compute_derived_metrics(metrics)

        
        final_output = {
            "metadata": {
                "company": "Richardson Wealth",
                "year": latest["year"],
                "quarter": latest["quarter"],
                "source_title": latest["title"],
                "source_url": latest["url"]
            },
            "metrics": metrics
        }

        
        output_filename = "richardson.json"
        with open(output_filename, "w") as f:
            json.dump(final_output, f, indent=4)
        
        print(f"\nSuccess! Data poured into {output_filename}")
        print(json.dumps(final_output, indent=4)) # Print to console for verification
    else:
        print("No valid quarterly report found.")