import os
import socket
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin
import pdfplumber

# -----------------------------
# CONFIG / CONSTANTS
# -----------------------------

BASE_URL = "https://www.nfigroup.com"

DEFAULT_EVENT_URL = "https://www.nfigroup.com/events/event-details/nfi-2025-q2-financial-results-call"

SESSION = requests.Session()
SESSION.headers.update({
   
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,"
              "image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
    "Accept-Language": "en-US,en;q=0.9",
    "Connection": "keep-alive",
})



def debug_dns(host: str):
    """Print DNS info for the host."""
    print(f"[DEBUG] Resolving DNS for {host} ...")
    try:
        addrs = socket.getaddrinfo(host, 443)
        for a in addrs:
            fam = "IPv4" if a[0] == socket.AF_INET else "IPv6" if a[0] == socket.AF_INET6 else str(a[0])
            print(f"    - {fam}: {a[4]}")
    except Exception as e:
        print(f"[DEBUG] DNS resolution failed: {e}")


def fetch_html(url: str) -> str:
    """
    Fetch HTML content from a URL and return it as text, with detailed
    debugging prints so we can see what's going on.
    """
    print(f"[DEBUG] fetch_html: starting GET {url}")

    try:
        
        resp = SESSION.get(url, timeout=(5, 30))
        print(f"[DEBUG] fetch_html: got response object")
        print(f"[DEBUG] Status code: {resp.status_code}")
        print(f"[DEBUG] Response headers (truncated):")
        for k, v in list(resp.headers.items())[:10]:
            print(f"    {k}: {v}")
        print(f"[DEBUG] Content length (bytes): {len(resp.content)}")

        resp.raise_for_status()
        print("[DEBUG] fetch_html: response is OK (2xx)")
        return resp.text

    except requests.exceptions.ConnectTimeout as e:
        print(f"[DEBUG] ConnectTimeout while fetching {url}: {e}")
        raise
    except requests.exceptions.ReadTimeout as e:
        print(f"[DEBUG] ReadTimeout while fetching {url}: {e}")
        raise
    except requests.exceptions.SSLError as e:
        print(f"[DEBUG] SSLError while fetching {url}: {e}")
        raise
    except requests.exceptions.RequestException as e:
        print(f"[DEBUG] General RequestException while fetching {url}: {type(e).__name__}: {e}")
        raise


def download_pdf(url: str, dest_folder: str = "downloads") -> str:
    """
    Download a PDF from a URL.
    Handles:
      - Direct PDF links (...file.pdf)
      - 'Pretty' URLs that still return a PDF.
    Returns the local file path.
    """
    os.makedirs(dest_folder, exist_ok=True)

    print(f"[DEBUG] download_pdf: starting GET {url}")
    try:
        resp = SESSION.get(url, timeout=(5, 60))
        print(f"[DEBUG] download_pdf: got response, status={resp.status_code}")
        resp.raise_for_status()
    except Exception as e:
        print(f"[DEBUG] download_pdf: error during GET: {type(e).__name__}: {e}")
        raise

    content_type = resp.headers.get("Content-Type", "").lower()
    print(f"[DEBUG] download_pdf: Content-Type={content_type}")

    def save_pdf(content: bytes, suggested_name: str) -> str:
        filename = suggested_name.split("/")[-1].split("?")[0]
        if not filename.lower().endswith(".pdf"):
            filename += ".pdf"
        dest_path = os.path.join(dest_folder, filename)
        print(f"[DEBUG] Saving PDF to {dest_path}")
        with open(dest_path, "wb") as f:
            f.write(content)
        return dest_path

    
    if "application/pdf" in content_type or url.lower().endswith(".pdf"):
        print(f"[DEBUG] download_pdf: looks like direct PDF")
        return save_pdf(resp.content, url)

    
    print(f"[DEBUG] download_pdf: not direct PDF, searching for embedded PDF link in HTML")
    html = resp.text
    soup = BeautifulSoup(html, "html.parser")

    pdf_href = None
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if ".pdf" in href.lower():
            pdf_href = urljoin(url, href)
            print(f"[DEBUG] Found PDF link in page: {pdf_href}")
            break

    if not pdf_href:
        raise RuntimeError(f"No PDF link found within {url}")

    print(f"[DEBUG] download_pdf: downloading embedded PDF: {pdf_href}")
    pdf_resp = SESSION.get(pdf_href, timeout=(5, 60))
    pdf_resp.raise_for_status()
    return save_pdf(pdf_resp.content, pdf_href)


def extract_text_from_pdf(path: str) -> str:
    """Extract all text from a PDF into a single string."""
    print(f"[DEBUG] extract_text_from_pdf: opening {path}")
    with pdfplumber.open(path) as pdf:
        parts = []
        for i, page in enumerate(pdf.pages):
            txt = page.extract_text() or ""
            print(f"[DEBUG] Page {i+1}/{len(pdf.pages)}: {len(txt)} chars")
            parts.append(txt)
        return "\n".join(parts)



def find_nfi_financial_results_pdf(event_url: str) -> str:
    """
    Given an NFI event page, find the link that corresponds to the
    'Financial Results' document. Returns the absolute URL of the best
    PDF candidate.
    """
    print(f"[DEBUG] find_nfi_financial_results_pdf: fetching HTML for {event_url}")
    html = fetch_html(event_url)
    soup = BeautifulSoup(html, "html.parser")

    candidates: list[tuple[int, str, str]] = []

    for a in soup.find_all("a", href=True):
        text = (a.get_text(strip=True) or "").lower()
        href = a["href"]
        full_url = urljoin(event_url, href)
        href_lower = full_url.lower()

       
        score = 0

        if "financial results" in text or "financial-results" in href_lower:
            if ".pdf" in href_lower:
                score = 3
            else:
                score = 2
        elif ".pdf" in href_lower and "results" in href_lower:
            score = 1

        if score > 0:
            print(f"[DEBUG] Candidate link: text='{text}', url={full_url}, score={score}")
            candidates.append((score, text, full_url))

    if not candidates:
        raise RuntimeError(f"No 'Financial Results' PDF link found on {event_url}")

   
    candidates.sort(key=lambda x: x[0], reverse=True)
    best_score, best_text, best_url = candidates[0]

    print(f"[DEBUG] Best candidate (score={best_score}): '{best_text}' -> {best_url}")
    return best_url


def parse_nfi_financial_pdf(path: str) -> dict:
    """
    Placeholder for future parsing of the NFI financial results PDF.
    """
    text = extract_text_from_pdf(path)
    return {"raw_text": text[:5000]}




if __name__ == "__main__":
    event_url = DEFAULT_EVENT_URL

    print(f"Using event URL: {event_url}")
    debug_dns("www.nfigroup.com")

   
    try:
        print("[DEBUG] Testing connectivity with https://www.google.com")
        test_resp = SESSION.get("https://www.google.com", timeout=(5, 10))
        print(f"[DEBUG] Google test status: {test_resp.status_code}, length={len(test_resp.content)}")
    except Exception as e:
        print(f"[DEBUG] Error fetching Google: {type(e).__name__}: {e}")

    try:
        pdf_url = find_nfi_financial_results_pdf(event_url)
        print(f"\nFinancial results PDF URL: {pdf_url}")

        local_path = download_pdf(pdf_url)
        print(f"PDF downloaded to: {local_path}")

        parsed = parse_nfi_financial_pdf(local_path)
        print("\nPreview of extracted text (truncated):")
        print(parsed["raw_text"])

    except Exception as e:
        print("Error:", type(e).__name__, "->", e)
