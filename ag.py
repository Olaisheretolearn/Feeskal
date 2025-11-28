import os
import re
import pdfplumber
import json
import pandas as pd

# --- CONFIGURATION ---
SOURCE_DIRECTORY = r"C:\Users\olaol\OneDrive\Desktop\terquo\data\agi"
# ---------------------

def clean_text_line(line):
    """
    Removes footnote markers like [1], [2], [1][2] from the line
    so they don't get parsed as financial numbers.
    """
   
    line = re.sub(r'\[.*?\]', '', line)
    return line

def parse_number(num_str):
    """
    Converts strings like "(3,221)" -> -3221.0
    "15.6%" -> 15.6
    "348,560" -> 348560.0
    """
    if not num_str:
        return None
    try:
        
        clean = num_str.replace('$', '').replace(',', '').replace(' ', '')
        
        
        if '%' in clean:
            return float(clean.replace('%', ''))
            
       
        if '(' in clean and ')' in clean:
            clean = clean.replace('(', '').replace(')', '')
            return -float(clean)
            
        return float(clean)
    except ValueError:
        return None

def extract_2025_stats_fixed(file_path):
    stats = {
        "file_name": os.path.basename(file_path),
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
        "free_cash_flow": None,
        "gross_margin_pct": None,
        "ebitda_margin": None,
        "revenue_yoy_growth": None,
        "adjusted_ebitda": None,
        "adjusted_ebitda_ytd": None,
        "adjusted_ebitda_margin": None,
        "adjusted_ebitda_margin_ytd": None,
        "profit_before_tax": None,
        "profit_before_tax_ytd": None,
        "adjusted_profit": None,
        "adjusted_profit_ytd": None,
        "adjusted_profit_per_share": None,
        "adjusted_profit_per_share_prev_year": None,
        "diluted_profit_per_share": None,
        "diluted_profit_per_share_prev_year": None,
        "cash_from_ops_prev_year": None,
        "cash_from_ops_ltm": None,
        "free_cash_flow_prev_year": None,
        "free_cash_flow_ltm": None,
    }

    try:
        with pdfplumber.open(file_path) as pdf:
            
            for page in pdf.pages[:6]:
                text = page.extract_text()
                if not text: continue
                
                lines = text.split('\n')
                context = "neutral" 

                for line in lines:
                    
                    if "Three-months ended" in line:
                        context = "three_months"
                    elif "Six-months ended" in line:
                        context = "six_months"

                    
                    cleaned_line = clean_text_line(line)

                    
                    raw_nums = re.findall(r'\(?[\d,]+\.?\d*%?\)?', cleaned_line)
                    
                    
                    nums = []
                    for n in raw_nums:
                        val = parse_number(n)
                        if val is not None:
                            
                            if val in [2024, 2025, 2023] and val.is_integer():
                                continue
                            nums.append(val)

                    if not nums:
                        continue

                    

                    
                    if re.search(r"^Revenue", cleaned_line, re.IGNORECASE):
                        if context == "three_months" and len(nums) >= 2:
                            stats["revenue"] = nums[0]
                            stats["revenue_last_year_same_q"] = nums[1]
                        elif context == "six_months" and len(nums) >= 2:
                            stats["revenue_ytd"] = nums[0]
                            stats["revenue_ytd_prev_year"] = nums[1]

                    
                    if re.search(r"^Adjusted EBITDA\s*$", cleaned_line.strip(), re.IGNORECASE) or \
                       (re.search(r"^Adjusted EBITDA", cleaned_line, re.IGNORECASE) and "margin" not in cleaned_line.lower()):
                        if context == "three_months" and len(nums) >= 1:
                            stats["ebitda"] = nums[0]
                            stats["adjusted_ebitda"] = nums[0]
                        elif context == "six_months" and len(nums) >= 1:
                            stats["adjusted_ebitda_ytd"] = nums[0]

                    
                    if re.search(r"Adjusted EBITDA Margin", cleaned_line, re.IGNORECASE):
                        if context == "three_months" and len(nums) >= 1:
                            stats["ebitda_margin"] = nums[0]
                            stats["adjusted_ebitda_margin"] = nums[0]
                        elif context == "six_months" and len(nums) >= 1:
                            stats["adjusted_ebitda_margin_ytd"] = nums[0]

                    
                    if re.search(r"^Profit \(loss\)$", cleaned_line.strip(), re.IGNORECASE):
                        if context == "three_months" and len(nums) >= 1:
                            stats["net_income_loss"] = nums[0]

                    
                    if re.search(r"Profit \(loss\) before income taxes", cleaned_line, re.IGNORECASE):
                        if context == "three_months" and len(nums) >= 1:
                            stats["profit_before_tax"] = nums[0]
                        elif context == "six_months" and len(nums) >= 1:
                            stats["profit_before_tax_ytd"] = nums[0]

                    
                    if re.search(r"^Adjusted profit", cleaned_line, re.IGNORECASE) and "share" not in cleaned_line.lower():
                        if context == "three_months" and len(nums) >= 1:
                            stats["adjusted_profit"] = nums[0]
                        elif context == "six_months" and len(nums) >= 1:
                            stats["adjusted_profit_ytd"] = nums[0]

                    
                    if re.search(r"^Diluted profit \(loss\) per share", cleaned_line, re.IGNORECASE):
                        if context == "three_months" and len(nums) >= 2:
                            stats["diluted_profit_per_share"] = nums[0]
                            stats["diluted_profit_per_share_prev_year"] = nums[1]

                    
                    if re.search(r"Diluted adjusted profit per share", cleaned_line, re.IGNORECASE):
                        if context == "three_months" and len(nums) >= 2:
                            stats["adjusted_profit_per_share"] = nums[0]
                            stats["adjusted_profit_per_share_prev_year"] = nums[1]

                 
                    if re.search(r"Cash provided by \(used in\) operating activities", cleaned_line, re.IGNORECASE):
                        
                        if len(nums) >= 2:
                            stats["cash_from_ops"] = nums[0]
                            stats["cash_from_ops_prev_year"] = nums[1]

                    
                    if re.search(r"Free cash flows", cleaned_line, re.IGNORECASE):
                        if len(nums) >= 1:
                            stats["free_cash_flow"] = nums[0]
                        
                        if len(nums) >= 3:
                            stats["free_cash_flow_prev_year"] = nums[1]
                            stats["free_cash_flow_ltm"] = nums[2]

    except Exception as e:
        print(f"Error processing {file_path}: {e}")

    return stats

def main():
    if not os.path.exists(SOURCE_DIRECTORY):
        print(f"Error: Directory {SOURCE_DIRECTORY} not found.")
        return

    
    files = [f for f in os.listdir(SOURCE_DIRECTORY) 
             if "2025" in f and f.lower().endswith(".pdf")]
    
    results = []
    print(f"Found {len(files)} 2025 files. Processing...")

    for filename in files:
        print(f"Scanning {filename}...")
        file_path = os.path.join(SOURCE_DIRECTORY, filename)
        data = extract_2025_stats_fixed(file_path)
        results.append(data)

    output_path = os.path.join(SOURCE_DIRECTORY, "agi_2025_fixed.json")
    with open(output_path, 'w') as f:
        json.dump(results, f, indent=4)

    print("\nDone. Check agi_2025_fixed.json")
    
    for r in results:
        print(f"\n--- {r['file_name']} ---")
        print(f"Adj EBITDA: {r['adjusted_ebitda']}")
        print(f"Adj Profit: {r['adjusted_profit']}")
        print(f"EPS (Adj):  {r['adjusted_profit_per_share']}")

if __name__ == "__main__":
    main()