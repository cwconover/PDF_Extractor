import re
from difflib import SequenceMatcher
from typing import Iterable, Optional

import pandas as pd


PARTS_LIST_TITLES = [
    "PARTS LIST",
    "PART LIST",
    "BILL OF MATERIAL",
    "BILL OF MATERIALS",
    "BOM",
]

HEADER_MAP = {
    "PART NUMBER": "PART NUMBER",
    "PART OR IDENTIFYING NUMBER": "PART NUMBER",
    "NOMENCLATURE OR DESCRIPTION": "DESCRIPTION",
    "DESCRIPTION": "DESCRIPTION",
    "FIND NO": "FIND NO",
    "QTY": "QTY",
    "MATERIAL INFORMATION": "MATERIAL",
    "NOTES": "NOTES",
    "DRAWING OR SPECIFICATION NO": "DRAWING/SPEC",
    "DAI": "DAI",
    "SHT": "SHT",
}

BOM_KEYWORDS = set(HEADER_MAP) | {
    "PART NO",
    "PART",
    "QUANTITY",
    "ITEM",
    "DWG",
    "DRAWING",
    "REV",
    "STOCK",
    "SPECIFICATION NO",
}

COLUMN_PATTERNS = {
    "part": ["PART", "PART NUMBER", "PART NO", "ITEM NO", "ITEM NUMBER", "ITEM #"],
    "qty": ["QTY", "QUANTITY", "QTY#", "QTY.", "AMOUNT", "QTY REQUIRED"],
    "description": ["DESCRIPTION", "DESC", "PART DESC", "ITEM DESC", "NOMENCLATURE", "ITEM NAME"],
    "drawing": ["DRAWING", "DWG", "DAI", "DRAWING NO", "DRAWING #"],
    "revision": ["REV", "REVISION", "REV#"],
    "stock": ["STOCK", "STOCK CODE", "STOCK#", "PART CODE"],
}


def clean_header(value) -> str:
    text = re.sub(r"\s+", " ", str(value or "").replace("\n", " ")).strip()
    text = re.sub(r"\s*[\r\n]+\s*", " ", text)
    return text


def normalize_header(header) -> str:
    text = clean_header(header).upper()
    text = re.sub(r"[_]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" :-")
    if text in HEADER_MAP:
        return HEADER_MAP[text]

    # Conservative substring matching for common column wrapping and prefixes.
    if "PART OR IDENTIFYING NUMBER" in text:
        return "PART NUMBER"
    if "NOMENCLATURE" in text and "DESCRIPTION" in text:
        return "DESCRIPTION"
    if "MATERIAL INFORMATION" in text:
        return "MATERIAL"
    if "DRAWING" in text and "SPECIFICATION" in text:
        return "DRAWING/SPEC"
    if text.startswith("PART NUMBER") or text.startswith("PART NO"):
        return "PART NUMBER"
    if text == "FIND NO" or text.startswith("FIND"):
        return "FIND NO"
    if text.startswith("QTY") or text.startswith("QUANTITY"):
        return "QTY"
    if text == "DESCRIPTION" or text.startswith("DESCRIPTION"):
        return "DESCRIPTION"
    return text


def normalize_headers(df: pd.DataFrame) -> pd.DataFrame:
    result = df.copy()
    result.columns = [normalize_header(column) for column in result.columns]

    # Collapse duplicate normalized columns by joining their values.
    if result.columns.duplicated().any():
        collapsed = pd.DataFrame(index=result.index)
        for header in dict.fromkeys(result.columns):
            duplicate_values = result.loc[:, result.columns == header]
            collapsed[header] = duplicate_values.apply(
                lambda row: " ".join(
                    str(value).strip()
                    for value in row.tolist()
                    if pd.notna(value) and str(value).strip()
                ),
                axis=1,
            )
        result = collapsed
    return result


def is_valid_column(header) -> bool:
    normalized = normalize_header(header)
    if normalized in HEADER_MAP.values():
        return True
    header_upper = str(header).upper().strip()
    return any(keyword in header_upper for keyword in BOM_KEYWORDS)


def fuzzy_match(header, pattern, threshold: float = 0.6) -> bool:
    return SequenceMatcher(None, str(header).upper(), str(pattern).upper()).ratio() >= threshold


def identify_column_type(header) -> Optional[str]:
    header_upper = normalize_header(header)
    for col_type, patterns in COLUMN_PATTERNS.items():
        for pattern in patterns:
            if pattern in header_upper:
                return col_type
    return None


def score_table(
    df: pd.DataFrame,
    bbox=None,
    title_text: str = "",
    grid_detected: bool = False,
    continuation: bool = False,
) -> tuple[float, list[str]]:
    score = 0.0
    signals: list[str] = []
    headers = [normalize_header(column) for column in df.columns]
    content = " ".join(headers + [clean_header(value) for value in df.astype(str).fillna("").values.flat])
    content_upper = content.upper()
    title_upper = str(title_text).upper()

    title_detected = any(title in title_upper for title in PARTS_LIST_TITLES)
    table_title_detected = any(title in content_upper for title in PARTS_LIST_TITLES)
    if title_detected or table_title_detected:
        score += 150
        signals.append("PARTS LIST")

    signal_scores = {
        "FIND NO": (150, "FIND NO"),
        "PART NUMBER": (100, "PART NUMBER"),
        "PART OR IDENTIFYING NUMBER": (100, "PART OR IDENTIFYING NUMBER"),
        "DESCRIPTION": (100, "DESCRIPTION"),
        "NOMENCLATURE OR DESCRIPTION": (100, "NOMENCLATURE OR DESCRIPTION"),
        "QTY": (75, "QTY"),
        "MATERIAL INFORMATION": (50, "MATERIAL INFORMATION"),
    }
    for phrase, (points, label) in signal_scores.items():
        if phrase in content_upper or phrase in " ".join(headers):
            score += points
            if label not in signals:
                signals.append(label)

    if grid_detected:
        score += 100
        signals.append("GRID DETECTED")

    row_count = len(df)
    if row_count >= 10:
        score += 50
    if row_count >= 20:
        score += 100
    if row_count >= 40:
        score += 150
    if row_count >= 60:
        score += 200
    if row_count >= 10:
        signals.append(f"ROWS >= {next((threshold for threshold in (60, 40, 20, 10) if row_count >= threshold), 10)}")
    if bbox:
        score += 25
        signals.append("BOUNDING BOX")
    if continuation:
        score += 50
        signals.append("CONTINUATION PAGE")

    return score, signals


def validate_column_data(column_name, values) -> bool:
    col_type = identify_column_type(column_name)
    if not values:
        return True
    if col_type != "qty":
        return True

    special_values = {"AR", "AS REQUIRED", "ALTN", "ALT", "N/A", "NA", "-", "NONE"}
    valid_count = 0
    for value in values:
        text = str(value).strip().upper()
        if text.replace(".", "").replace("-", "").isdigit():
            valid_count += 1
        elif text in special_values:
            valid_count += 1
        elif any(marker in text for marker in ("AR", "ALTERNATE", "ALT")):
            valid_count += 1
        elif any(character.isdigit() for character in text):
            valid_count += 1
    return valid_count / len(values) >= 0.7


def remove_duplicate_rows(df: pd.DataFrame) -> pd.DataFrame:
    return df.drop_duplicates().reset_index(drop=True)


def continuation_layout(df: pd.DataFrame) -> tuple[str, ...]:
    return tuple(normalize_header(header) for header in df.columns)
