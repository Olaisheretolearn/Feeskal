import logging
import re
import json
from pathlib import Path
from urllib.parse import urljoin

import requests
import pdfplumber
from bs4 import BeautifulSoup


logging.getLogger("pdfminer").setLevel(logging.ERROR)
logging.getLogger("pdfplumber").setLevel(logging.ERROR)

EIC_INDEX_URL = "https://www.exchangeincomecorp.ca/quarterly-reports"




def download_pdf(url: str, dest: Path) -> Path:
    """
    Download PDF from `url` to `dest` if it does not already exist.
    Returns the local Path.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        return dest

    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    dest.write_bytes(resp.content)
    return dest




def parse_eic_quarter(pdf_path: str | Path) -> dict:
    """
    Parse key metrics for a single quarter from an Exchange Income Corp
    quarterly report (MD&A package).
    """
    pdf_path = Path(pdf_path)

    metrics = {
        "aua_ending": None,
        "revenue": None,
        "revenue_prev_q": None,
        "revenue_last_year_same_q": None,
        "revenue_ytd": None,
        "revenue_ytd_prev_year": None,
        "gross_margin": None,
        "ebitda": None,
        "net_income_loss": None,
        "cash_from_ops": None,
        "free_cash_flow_available_for_growth": None,
        "free_cash_flow": None,
        "gross_margin_pct": None,
        "ebitda_margin": None,
        "revenue_yoy_growth": None,
        "adjusted_net_earnings": None,
        "dividends_declared": None,
    }

    # Slurp all text
    with pdfplumber.open(pdf_path) as pdf:
        full_text = "\n".join(page.extract_text() or "" for page in pdf.pages)


    
   
    m_block3 = re.search(
        r"For the three months ended September 30\s+(.*?)For the nine months ended",
        full_text,
        flags=re.DOTALL,
    )
    block3 = m_block3.group(1) if m_block3 else ""

   
    m_block9 = re.search(
        r"For the nine months ended September 30\s+(.*?)Trailing Twelve months",
        full_text,
        flags=re.DOTALL,
    )
    block9 = m_block9.group(1) if m_block9 else ""

    
    m = re.search(r"Revenue\s*\$\s*([\d,]+)\s+\$\s*([\d,]+)", block3)
    if m:
        metrics["revenue"] = float(m.group(1).replace(",", ""))
        metrics["revenue_last_year_same_q"] = float(m.group(2).replace(",", ""))

    
    m = re.search(r"Revenue\s*\$\s*([\d,]+)\s+\$\s*([\d,]+)", block9)
    if m:
        metrics["revenue_ytd"] = float(m.group(1).replace(",", ""))
        metrics["revenue_ytd_prev_year"] = float(m.group(2).replace(",", ""))

   
    m = re.search(r"Adjusted EBITDA\(1\)\s*([\d,]+)", block3)
    if m:
        metrics["ebitda"] = float(m.group(1).replace(",", ""))

   
    m = re.search(r"Net Earnings\s*([\d,]+)", block3)
    if m:
        metrics["net_income_loss"] = float(m.group(1).replace(",", ""))

   
    m = re.search(r"Adjusted Net Earnings\(1\)\s*([\d,]+)", block3)
    if m:
        metrics["adjusted_net_earnings"] = float(m.group(1).replace(",", ""))

  
    m = re.search(r"Dividends declared\s*([\d,]+)", block3)
    if m:
        metrics["dividends_declared"] = float(m.group(1).replace(",", ""))

    
    m = re.search(r"Free Cash Flow\(1\)\s*([\d,]+)", block3)
    if m:
        metrics["free_cash_flow"] = float(m.group(1).replace(",", ""))

   
    m = re.search(
        r"Free Cash Flow less Maintenance Capital Expenditures\(1\)\s*([\d,]+)",
        block3,
    )
    if m:
        metrics["free_cash_flow_available_for_growth"] = float(
            m.group(1).replace(",", "")
        )

  
    if metrics["revenue"] and metrics["ebitda"]:
        metrics["ebitda_margin"] = (
            metrics["ebitda"] / metrics["revenue"] * 100.0
        )

    if metrics["revenue"] and metrics["revenue_last_year_same_q"]:
        metrics["revenue_yoy_growth"] = (
            (metrics["revenue"] - metrics["revenue_last_year_same_q"])
            / metrics["revenue_last_year_same_q"]
            * 100.0
        )

    return metrics




def scrape_eic_index(index_url: str = EIC_INDEX_URL) -> list[dict]:
    """
    Scrape the quarterly reports page and find all PDF links.
    """
    resp = requests.get(index_url, timeout=30)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    rows: list[dict] = []

    for a in soup.find_all("a", href=True):
        href = a["href"]
        if ".pdf" not in href.lower():
            continue
        pdf_url = urljoin(index_url, href)
        title = a.get_text(strip=True) or "Quarterly report"
        rows.append({"title": title, "pdf_url": pdf_url})

    return rows



def scrape_all_eic(out_dir: str = "data/eic") -> list[dict]:
    """
    Crawl the EIC quarterly-reports page, download each PDF once,
    parse metrics, and return a list of rows.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    index_rows = scrape_eic_index()
    results: list[dict] = []

    for row in index_rows:
        pdf_url = row["pdf_url"]
        pdf_name = pdf_url.split("/")[-1]
        pdf_path = out_dir / pdf_name

        print(f"[INFO] Processing {row['title']} -> {pdf_name}")

        
        download_pdf(pdf_url, pdf_path)


        metrics = parse_eic_quarter(pdf_path)

        combined = {
            "title": row["title"],
            "pdf_url": pdf_url,
        }
        combined.update(metrics)
        results.append(combined)

    return results


if __name__ == "__main__":
    output_file = "eic.json"
    print("Starting scrape...")
    
    data = scrape_all_eic()
    
   
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        
    print(f"\n[DONE] Successfully scraped {len(data)} reports.")
    print(f"Results saved to: {output_file}")