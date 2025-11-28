import requests
from bs4 import BeautifulSoup
import pdfplumber
import re
import io
import json
from datetime import datetime

# --- Configuration ---
START_URL = "https://boydgroup.com/investors/financial-reports-filings/"
BASE_URL = "https://boydgroup.com"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"

headers = {
    "User-Agent": USER_AGENT
}

def parse_number(text_val):
    """
    Parses a string like '790,210' or '12.4%' into a float.
    Returns the float and a boolean indicating if it was a percentage.
    """
    if not text_val:
        return None, False
    
    clean_val = text_val.replace('$', '').replace(',', '').strip()
    
    # Check for parens (negative)
    if '(' in clean_val and ')' in clean_val:
        clean_val = clean_val.replace('(', '').replace(')', '')
        multiplier = -1
    else:
        multiplier = 1
        
    is_percent = False
    if '%' in clean_val:
        clean_val = clean_val.replace('%', '')
        is_percent = True
        
    try:
        return float(clean_val) * multiplier, is_percent
    except ValueError:
        return None, False

def extract_financials_via_regex(pdf_content, report_title, pdf_url):
    """
    Scrapes data by converting pages to raw text and searching for specific key phrases
    line-by-line. Prioritizes lines with 4 columns (Q_Curr, Q_Prev, YTD_Curr, YTD_Prev).
    """
    data = {
        "date": None,
        "title": report_title,
        "pdf_url": pdf_url,
        "aua_ending": None, # Not applicable
        "revenue": None,
        "revenue_prev_q": None, # will calculate later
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
        "adjusted_eps": None
    }
    
    with pdfplumber.open(io.BytesIO(pdf_content)) as pdf:
        full_text_pages = []
        
        
        for i in range(min(len(pdf.pages), 20)):
            text = pdf.pages[i].extract_text(layout=True)
            if text:
                full_text_pages.append(text)

        
        combined_text = "\n".join(full_text_pages)
        date_pattern = re.search(r'(?:Date:|Winnipeg, Manitoba [–-])\s+((?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+\d{4})', combined_text)
        if date_pattern:
            data["date"] = date_pattern.group(1)
        else:
            period_pattern = re.search(r'((?:Three|Nine) Months Ended (?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+\d{4})', combined_text, re.IGNORECASE)
            if period_pattern:
                data["date"] = period_pattern.group(1) + " (Period End)"

        
        for line in combined_text.split('\n'):
            line_lower = line.lower()
            
           
            tokens = line.split()
            numbers_on_line = []
            for token in tokens:
                val, is_pct = parse_number(token)
                if val is not None:
                    
                    if val in [2023, 2024, 2025, 2026] and not is_pct:
                        continue
                    numbers_on_line.append({"val": val, "is_pct": is_pct})
            
            if not numbers_on_line:
                continue

           
            large_nums = [n['val'] for n in numbers_on_line if abs(n['val']) > 1000 and not n['is_pct']]
            
            
            if "sales" in line_lower and "total" in line_lower and "same-store" not in line_lower:
                if len(large_nums) >= 4:
                    
                    data["revenue"] = large_nums[0] 
                    data["revenue_last_year_same_q"] = large_nums[1]
                    data["revenue_ytd"] = large_nums[2]
                    data["revenue_ytd_prev_year"] = large_nums[3]
                elif len(large_nums) >= 2 and data["revenue"] is None:
                    
                    data["revenue"] = large_nums[0]
                    data["revenue_last_year_same_q"] = large_nums[1]
                
                
                pcts = [n['val'] for n in numbers_on_line if n['is_pct']]
                if pcts and data["revenue_yoy_growth"] is None:
                    data["revenue_yoy_growth"] = f"{pcts[0]}%"

           
            if "gross profit" in line_lower or ("gross margin" in line_lower and "%" not in line_lower):
                if len(large_nums) >= 1:
                    
                    data["gross_margin"] = large_nums[0]

           
            if "gross margin" in line_lower and "%" in line_lower:
                pcts = [n['val'] for n in numbers_on_line if n['is_pct'] or (n['val'] < 100 and n['val'] > 0)]
                if pcts:
                    data["gross_margin_pct"] = f"{pcts[0]}%"

           
            if "adjusted ebitda" in line_lower and "margin" not in line_lower:
                if len(large_nums) >= 1:
                    data["ebitda"] = large_nums[0]

           
            if "adjusted ebitda margin" in line_lower:
                pcts = [n['val'] for n in numbers_on_line if n['is_pct'] or (n['val'] < 100 and n['val'] > 0)]
                if pcts:
                    data["ebitda_margin"] = f"{pcts[0]}%"

            
            if "net earnings" in line_lower and "adjusted" not in line_lower and "share" not in line_lower:
                
                nums = [n['val'] for n in numbers_on_line if not n['is_pct']]
                if nums:
                    data["net_income_loss"] = nums[0]

           
            if "adjusted net earnings" in line_lower and "share" not in line_lower:
                nums = [n['val'] for n in numbers_on_line if not n['is_pct']]
                if nums:
                    data["adjusted_net_earnings"] = nums[0]

           
            if "adjusted net earnings per share" in line_lower:
                small_nums = [n['val'] for n in numbers_on_line if abs(n['val']) < 100 and not n['is_pct']]
                if small_nums:
                    data["adjusted_eps"] = small_nums[0]

           
            if "cash flows from operating activities" in line_lower or "net cash from operating activities" in line_lower:
               
                if len(large_nums) >= 1:
                    data["cash_from_ops"] = large_nums[0]

    
    monetary_keys = ["revenue", "revenue_prev_q", "revenue_last_year_same_q", "revenue_ytd", 
                     "revenue_ytd_prev_year", "gross_margin", "ebitda", "net_income_loss", 
                     "cash_from_ops", "adjusted_net_earnings"]
    
    for key in monetary_keys:
        val = data[key]
        if val is not None:
           
            if 100 < abs(val) < 10000:
                 data[key] = val * 1000
           
    
    return data

def calculate_derived_metrics(reports_data):
   
    def parse_date(d):
        if not d: return datetime.min
        clean = d.split(' (')[0].strip()
        try:
            return datetime.strptime(clean, "%B %d, %Y")
        except:
            return datetime.min

    reports_data.sort(key=lambda x: parse_date(x['date']), reverse=True)

    for i in range(len(reports_data)):
        curr = reports_data[i]
        
        if i + 1 < len(reports_data):
            prev = reports_data[i+1]
            if prev['revenue']:
                curr['revenue_prev_q'] = prev['revenue']

        if not curr['revenue_yoy_growth'] and curr['revenue'] and curr['revenue_last_year_same_q']:
             growth = ((curr['revenue'] - curr['revenue_last_year_same_q']) / curr['revenue_last_year_same_q']) * 100
             curr['revenue_yoy_growth'] = f"{growth:.1f}%"

    return reports_data

def get_latest_reports_list(limit=4):
    print(f"Fetching {START_URL}...")
    try:
        response = requests.get(START_URL, headers=headers)
        response.raise_for_status()
    except Exception as e:
        print(f"Error fetching website: {e}")
        return []

    soup = BeautifulSoup(response.text, 'html.parser')
    report_links = []
    
    for link in soup.find_all('a', href=True):
        href = link['href']
        text = link.get_text().strip()
        
        if href.endswith('.pdf') and ('Quarter' in text or 'Annual' in text) and 'Presentation' not in text:
            if not href.startswith('http'):
                full_url = BASE_URL + href if href.startswith('/') else BASE_URL + '/' + href
            else:
                full_url = href
            report_links.append({'title': text, 'url': full_url})
    
    unique_links = []
    seen = set()
    for r in report_links:
        if r['url'] not in seen:
            unique_links.append(r)
            seen.add(r['url'])
            
    return unique_links[:limit]

def main():
    reports_meta = get_latest_reports_list(4)
    extracted_data = []

    for meta in reports_meta:
        print(f"Processing: {meta['title']}...")
        try:
            r = requests.get(meta['url'], headers=headers)
            data = extract_financials_via_regex(r.content, meta['title'], meta['url'])
            extracted_data.append(data)
            print("  -> Success")
        except Exception as e:
            print(f"  -> Failed: {e}")

    final_data = calculate_derived_metrics(extracted_data)

    print("\n--- FINAL JSON OUTPUT ---\n")
    print(json.dumps(final_data, indent=2))
    

    with open("boyd.json", "w") as f:
        json.dump(final_data, f, indent=2)
    print("\nSaved to boyd.json")

  
if __name__ == "__main__":
    main()