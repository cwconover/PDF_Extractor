import re
from difflib import SequenceMatcher

BOM_KEYWORDS = {
    "PART NUMBER", "PART NO", "PART", "QTY", "QUANTITY", "ITEM", 
    "FIND", "DESCRIPTION", "DWG", "DAI", "DRAWING", "MATERIAL", 
    "REV", "STOCK", "NOMENCLATURE OR DESCRIPTION", "PART OR IDENTIFYING NUMBER",
    "SHT", "NOTES", "MATERIAL INFORMATION", "SPECIFICATION NO", "FIND NO"
}

# Column patterns for fuzzy matching
COLUMN_PATTERNS = {
    'part': ['PART', 'PART NUMBER', 'PART NO', 'ITEM NO', 'ITEM NUMBER', 'ITEM #'],
    'qty': ['QTY', 'QUANTITY', 'QTY#', 'QTY.', 'AMOUNT', 'QTY REQUIRED'],
    'description': ['DESCRIPTION', 'DESC', 'PART DESC', 'ITEM DESC', 'NOMENCLATURE', 'ITEM NAME'],
    'drawing': ['DRAWING', 'DWG', 'DAI', 'DRAWING NO', 'DRAWING #'],
    'revision': ['REV', 'REVISION', 'REV#', 'REVISED'],
    'stock': ['STOCK', 'STOCK CODE', 'STOCK#', 'PART CODE']
}

def is_valid_column(header):
    """Check if a column header matches one of the BOM keywords"""
    header_upper = str(header).upper().strip()
    # Direct match
    for kw in BOM_KEYWORDS:
        if kw in header_upper:
            return True
    # Fuzzy match for common variations
    for category, patterns in COLUMN_PATTERNS.items():
        for pattern in patterns:
            if pattern in header_upper:
                return True
    return False

def fuzzy_match(header, pattern, threshold=0.6):
    """Fuzzy string matching for column headers"""
    header_upper = str(header).upper()
    ratio = SequenceMatcher(None, header_upper, pattern).ratio()
    return ratio >= threshold

def identify_column_type(header):
    """Identify the type of column based on header"""
    header_upper = str(header).upper().strip()
    for col_type, patterns in COLUMN_PATTERNS.items():
        for pattern in patterns:
            if pattern in header_upper:
                return col_type
    return None

def score_table(df):
    if len(df.columns) < 2:
        return 0
    
    score = 0
    headers = [str(c).upper().strip() for c in df.columns]
    
    # Count BOM keywords found
    keywords_found = 0
    for h in headers:
        for k in BOM_KEYWORDS:
            if k in h: 
                keywords_found += 1
                score += 15
    
    # Bonus for data rows
    score += min(len(df), 100)
    
    # Require at least 3 BOM keywords
    if keywords_found < 3:
        return 0
    
    # Bonus for important BOM keywords
    important = {"PART NUMBER", "QTY", "DESCRIPTION"}
    important_found = sum(1 for h in headers if any(k in h for k in important))
    score += important_found * 20
    
    # Bonus for having multiple column types
    col_types = set()
    for h in headers:
        col_type = identify_column_type(h)
        if col_type:
            col_types.add(col_type)
    score += len(col_types) * 15
    
    return score

def validate_column_data(column_name, values):
    """Validate that column data matches header expectations"""
    col_type = identify_column_type(column_name)
    if not values:
        return True
    
    if col_type == 'qty':
        # QTY can be numeric or special values like "AR", "ALTN"
        special_values = {'AR', 'AS REQUIRED', 'ALTN', 'ALT', 'N/A', 'NA', '-', 'NONE'}
        valid_count = 0
        for v in values:
            v_str = str(v).strip().upper()
            # Check if numeric
            if v_str.replace('.','').replace('-','').isdigit():
                valid_count += 1
            # Check if special value
            elif v_str in special_values:
                valid_count += 1
            # Check if contains special value
            elif any(sv in v_str for sv in ['AR', 'ALTERNATE', 'ALT']):
                valid_count += 1
            # Check if it looks like a valid quantity
            elif any(c.isdigit() for c in v_str):
                valid_count += 1
        
        # At least 70% should be valid
        return valid_count / len(values) >= 0.7
    
    return True





