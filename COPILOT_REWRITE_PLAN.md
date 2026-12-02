# RTX PDF PARTS LIST EXTRACTOR REWRITE

## Objective

Refactor this application away from a generic BOM extractor and optimize it for RTX-style engineering drawings.

The current application works but extraction accuracy is poor.

Primary causes:

- OCR usage
- Generic BOM keyword matching
- Weak table ranking
- Poor continuation-sheet handling
- Inconsistent column normalization

The target PDFs are vector-based engineering drawings.

Scanned image support is NOT required.

---

# Design Assumptions

90% of target drawings follow RTX-style layouts and contain features such as:

PARTS LIST

FIND NO

PART NUMBER

PART OR IDENTIFYING NUMBER

DESCRIPTION

NOMENCLATURE OR DESCRIPTION

QTY

MATERIAL INFORMATION

NOTES

Tables are typically:

- Vector grids
- CAD-generated
- Multi-page
- Continuation-sheet capable

---

# Required Refactor

## REMOVE OCR COMPLETELY

Delete all OCR functionality.

Remove:

- pytesseract
- OCR workflows
- Uploaded image processing
- OCR parsing
- OCR fallback logic

Delete methods such as:

```python
_try_ocr()

_parse_text_for_tables()

_extract_table_from_lines()
```

Delete GUI image upload support.

Delete any OCR dependencies from requirements.txt.

---

# EXTRACTION STRATEGY

Current:

PDF
→ OCR
→ keywords
→ export

Replace with:

PDF
→ Camelot Lattice
→ PDFPlumber
→ Candidate Table Detection
→ Parts List Ranking
→ Table Selection
→ Export

---

# TABLE DETECTION PRIORITY

Strong Signals:

PARTS LIST

FIND NO

PART NUMBER

PART OR IDENTIFYING NUMBER

DESCRIPTION

NOMENCLATURE OR DESCRIPTION

QTY

Grid Structure

These signals are significantly more important than generic BOM keywords.

---

# TABLE SCORING SYSTEM

Replace current keyword threshold system.

DO NOT reject tables because they fail keyword count requirements.

Instead score every table.

Recommended scoring:

PARTS LIST                          +150

FIND NO                             +150

PART NUMBER                         +100

PART OR IDENTIFYING NUMBER          +100

DESCRIPTION                         +100

NOMENCLATURE OR DESCRIPTION         +100

QTY                                  +75

MATERIAL INFORMATION                 +50

GRID DETECTED                       +100

ROWS >= 10                           +50

ROWS >= 20                          +100

ROWS >= 40                          +150

ROWS >= 60                          +200

Bounding Box Present                 +25

Continuation Page                    +50

Highest score wins.

---

# EXTRACTION ORDER

Run:

Camelot Lattice

FIRST

Example:

```python
camelot.read_pdf(
    pdf_file,
    pages="all",
    flavor="lattice"
)
```

Then:

Camelot Stream

Then:

PDFPlumber

Do not run OCR.

---

# PARTS LIST TITLE DETECTION

Create a helper:

```python
PARTS_LIST_TITLES = [
    "PARTS LIST",
    "PART LIST",
    "BILL OF MATERIAL",
    "BILL OF MATERIALS",
    "BOM"
]
```

Search:

- table content
- text immediately above table
- title cells within table

Award score bonuses accordingly.

---

# RTX HEADER NORMALIZATION

Create normalization mapping:

```python
HEADER_MAP = {

    "PART NUMBER":
        "PART NUMBER",

    "PART OR IDENTIFYING NUMBER":
        "PART NUMBER",

    "NOMENCLATURE OR DESCRIPTION":
        "DESCRIPTION",

    "DESCRIPTION":
        "DESCRIPTION",

    "FIND NO":
        "FIND NO",

    "QTY":
        "QTY",

    "MATERIAL INFORMATION":
        "MATERIAL",

    "NOTES":
        "NOTES",

    "DRAWING OR SPECIFICATION NO":
        "DRAWING/SPEC",

    "DAI":
        "DAI",

    "SHT":
        "SHT"
}
```

Normalize ALL exports.

Exported spreadsheets should have consistent headers regardless of source drawing variation.

---

# CONTINUATION SHEET SUPPORT

Detect:

PARTS LIST CONTINUED

and other continuation-style tables.

If two tables contain:

- matching column layout
- matching normalized headers

Automatically combine them.

Example:

Current:

Table 1
Table 2
Table 3

Desired:

Combined Parts List

Merged DataFrame

Single export

---

# BOUNDING BOX SUPPORT

Every extracted table must preserve:

```python
bbox
```

from:

- Camelot
- PDFPlumber

Store in:

```python
BOMTable(
    title,
    page_number,
    score,
    dataframe,
    bbox
)
```

Never discard bounding box information.

---

# GUI CHANGES

Remove:

Upload Image

Remove all image OCR workflows.

PDF only.

---

# AUTO SELECTION

After scanning:

Automatically select:

Highest Scoring Table

Do NOT simply select first table.

---

# EXTRACTION OVERLAY

Display exact extraction region on page preview.

Requirements:

- Thick Red Border
- Transparent Red Fill
- Label

Example label:

PARTS LIST DETECTED

Example implementation concept:

```python
canvas.create_rectangle(
    x1,
    y1,
    x2,
    y2,
    outline="red",
    width=4
)
```

Overlay must clearly indicate:

- where data came from
- what table was selected

---

# TABLE INFO PANEL

Display:

Page

Rows

Columns

Score

Example:

Page: 3

Rows: 52

Columns: 8

Score: 565

---

# DEBUG LOGGING

Add extraction diagnostics.

For every detected table:

Display:

TABLE SCORE SUMMARY

Table 1

Page: 1

Rows: 54

Score: 565

Signals:
    PARTS LIST
    FIND NO
    DESCRIPTION

--------------------------------

Table 2

Page: 1

Rows: 4

Score: 85

Signals:
    DESCRIPTION

--------------------------------

This helps troubleshoot new drawings.

---

# EXPORT IMPROVEMENTS

Before export:

Normalize headers.

Remove duplicate continuation rows.

Freeze top row.

Apply Auto Filter.

Auto-size columns.

Preserve Part Numbers as TEXT.

Do not allow Excel to convert part numbers to numeric values.

---

# DESIRED END STATE

Workflow:

Open PDF

↓

Camelot Lattice

↓

Camelot Stream

↓

PDFPlumber

↓

Find Candidate Tables

↓

Score Candidate Tables

↓

Normalize Headers

↓

Merge Continuation Sheets

↓

Select Best Table

↓

Display Extraction Overlay

↓

Preview Data

↓

Export Excel

NO OCR

NO IMAGE UPLOAD

PDF ONLY

Optimized for RTX engineering drawing Parts Lists.