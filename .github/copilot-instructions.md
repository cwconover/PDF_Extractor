# Copilot Instructions: RTX PDF Parts List Extractor

## Source of truth

- Read `COPILOT_REWRITE_PLAN.md` before making implementation changes. It is the rewrite specification and takes precedence over assumptions in the existing code.
- This is a Python 3 desktop application using CustomTkinter/Tkinter, Camelot, pdfplumber, pandas, PyMuPDF, Pillow, and openpyxl.
- The application entry point is `main.py`; the GUI is in `gui/main_window.py`; extraction is in `core/pdf_scanner.py`; scoring and header logic belongs in `core/bom_detector.py`; the table model is `models/bom_table.py`; export is in `core/excel_exporter.py`.

## Rewrite objectives

- Refactor this application for RTX-style engineering drawing parts lists. Scanned-image support is not required.
- The output is a PDF-only, vector-table extraction workflow. Do not retain OCR, OCR fallbacks, image upload, or image parsing.
- Target the following text and layout features: `PARTS LIST`, `FIND NO`, `PART NUMBER`, `PART OR IDENTIFYING NUMBER`, `DESCRIPTION`, `NOMENCLATURE OR DESCRIPTION`, `QTY`, `MATERIAL INFORMATION`, `NOTES`, and grid structure.
- A table is not invalid merely because it has too few generic BOM keywords. Score every candidate and automatically select the highest-scoring candidate.

## Mandatory extraction pipeline

Implement this pipeline in `PDFScanner.scan_pdf()`:

1. Camelot Lattice across all PDF pages: `camelot.read_pdf(pdf_file, pages="all", flavor="lattice")`
2. Camelot Stream across all PDF pages
3. pdfplumber table detection
4. Candidate-table normalization and scoring
5. Continuation-sheet merging
6. Highest-score table selection
7. GUI preview and export

Run all extraction stages rather than selecting one stage as an early fallback. Do not use OCR or PyMuPDF text/OCR parsing. PyMuPDF is allowed only for rendering a PDF page in the preview.

## OCR removal checklist

- Remove `pytesseract`, Tesseract imports, OCR methods, OCR fallbacks, scanned-image imports, and uploaded-image workflows.
- Delete the `_try_ocr()`, `_parse_text_for_tables()`, `_extract_table_from_lines()`, and GUI image-upload/OCR methods.
- Remove the Upload Image button and image file handling from the GUI.
- Remove `pytesseract` and all OCR dependencies from `requirements.txt`.
- Remove OCR-related progress text and status branches.
- Ensure the repository contains no OCR code path or image-upload file dialog.

## Candidate table model

- Preserve `BOMTable(title, page_number, score, dataframe, bbox)`.
- Every extraction source must return a bbox when available.
- Camelot tables must expose their extraction bbox as `table._bbox` or `table.bbox`.
- pdfplumber candidates must preserve `table_obj.bbox`.
- Never replace a real extraction bbox with an invented full-page or placeholder bbox.
- Keep page numbers consistent and 1-based in `BOMTable`.

## Scoring

Replace the current strict keyword-threshold/three-keyword system in `core/bom_detector.py`.

Use the rewrite plan's positive scoring model:

- `PARTS LIST`: +150
- `FIND NO`: +150
- `PART NUMBER`: +100
- `PART OR IDENTIFYING NUMBER`: +100
- `DESCRIPTION`: +100
- `NOMENCLATURE OR DESCRIPTION`: +100
- `QTY`: +75
- `MATERIAL INFORMATION`: +50
- Grid detected: +100
- 10+ rows: +50
- 20+ rows: +100
- 40+ rows: +150
- 60+ rows: +200
- Bounding box present: +25
- Continuation page: +50

Score table content, normalized headers, text immediately above the table, and title cells within the table. Define `PARTS_LIST_TITLES` as `["PARTS LIST", "PART LIST", "BILL OF MATERIAL", "BILL OF MATERIALS", "BOM"]`. Award the title bonuses without rejecting tables based on a minimum keyword count. Track the signals that produced a score so they can be displayed in diagnostics.

## Header normalization

Implement and use the RTX `HEADER_MAP` from `COPILOT_REWRITE_PLAN.md`:

- `PART OR IDENTIFYING NUMBER` -> `PART NUMBER`
- `NOMENCLATURE OR DESCRIPTION` -> `DESCRIPTION`
- `MATERIAL INFORMATION` -> `MATERIAL`
- `DRAWING OR SPECIFICATION NO` -> `DRAWING/SPEC`
- Preserve the canonical names for `PART NUMBER`, `DESCRIPTION`, `FIND NO`, `QTY`, `NOTES`, `DAI`, and `SHT`

Normalize headers before merging, previewing, and exporting. Merge or trim multi-row headers rather than relying on one generic header row. Preserve text values in part-number columns and do not implement normalization that converts part numbers to numbers.

## Continuation sheets

- Detect `PARTS LIST CONTINUED` and equivalent continuation-style table text.
- Automatically merge tables with matching normalized column layouts and matching headers, including adjacent continuation tables.
- Remove duplicate continuation rows before export.
- Return one merged `BOMTable` for a merged parts-list sequence when that is the selected result.
- Keep the page number of the first table or define the displayed page explicitly; do not lose source page/bbox information unexpectedly.

## GUI behavior

- PDF opening is the only import workflow.
- Automatically select and preview the highest-scoring table after scanning; do not default to the first table merely by list order.
- Table checkboxes may remain as an optional manual override, but selection must stay mutually exclusive.
- Display a table information panel with `Page`, `Rows`, `Columns`, and `Score`.
- Draw the selected extraction region on the PDF preview using a thick red border and transparent red fill, plus the label `PARTS LIST DETECTED` for the selected parts-list region.
- Convert PDF coordinates to the rendered preview coordinate system carefully. Preserve page orientation and current zoom/resize behavior.
- Preview the selected table in the data grid.
- Use GUI logging for extraction diagnostics.

## Debug diagnostics

Log a `TABLE SCORE SUMMARY` for every detected candidate, including table title/number, page, row count, final score, and matched signals. Print useful extraction-method information and warning details, but do not flood the log or hide exceptions silently.

## Export requirements

- Normalize headers before creating the workbook.
- Export only selected columns, while preserving the displayed/normalized header names.
- Freeze the top row and apply an auto filter across the exported dimensions.
- Auto-size columns to the exported values.
- Remove duplicate continuation rows.
- Preserve part numbers as Excel text. Set the `PART NUMBER` column cells to text format and never let pandas/openpyxl infer numeric types for that column.
- Keep export failures visible through existing UI error handling or logging.

## Implementation guidelines

- Make surgical changes across the existing modules; do not rewrite the app framework when a focused extraction/export change is sufficient.
- Follow existing CustomTkinter and Tkinter patterns. Keep thread-based PDF scanning and return GUI updates through `self.after(...)`.
- Use type hints and dataclass fields consistently; avoid casting or suppressing errors without a clear reason.
- Catch source-specific extraction failures, log them, and continue to the next extraction stage.
- Do not remove an extraction candidate without recording or surfacing why it was rejected.
- Preserve existing public method names when practical, but eliminate OCR and image-specific branches completely.
- Update `requirements.txt` when dependencies change. Keep Camelot/pdfplumber dependencies and remove Pillow/PyMuPDF only if page preview no longer uses them.

## Validation

- There is no established test suite in the repository. Prefer focused tests for new scoring, normalization, continuation merging, candidate ordering, and Excel text formatting.
- Use the smallest relevant test command or direct function check before running a broad suite.
- If a test PDF is available, verify the pipeline order, selected table, bbox, overlay, and exported workbook.
- Before finishing, search the Python and requirements files for `OCR`, `pytesseract`, `tesseract`, `Upload Image`, image file dialogs, `_try_ocr`, `_parse_text_for_tables`, and `_extract_table_from_lines`. There must be no active matches.
