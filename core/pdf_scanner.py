import logging
from typing import Iterable

import camelot
import pandas as pd
import pdfplumber

from core.bom_detector import (
    PARTS_LIST_TITLES,
    continuation_layout,
    normalize_headers,
    remove_duplicate_rows,
    score_table,
)
from core.ocr_processor import OCRProcessor
from models.bom_table import BOMTable


logger = logging.getLogger(__name__)


class PDFScanner:
    def __init__(self, use_ocr_fallback: bool = True):
        self.use_ocr_fallback = use_ocr_fallback
        self.ocr_processor = OCRProcessor() if use_ocr_fallback else None

    def scan_pdf(self, pdf_file: str, progress_callback=None) -> list[BOMTable]:
        candidates: list[BOMTable] = []
        
        # Stage 1: Camelot Lattice
        if progress_callback:
            progress_callback(10, "Detecting tables with Camelot Lattice...")
        lattice = self._try_camelot(pdf_file, "lattice")
        candidates.extend(lattice)
        
        # Stage 2: Camelot Stream
        if progress_callback:
            progress_callback(30, "Detecting tables with Camelot Stream...")
        stream = self._try_camelot(pdf_file, "stream")
        candidates.extend(stream)
        
        # Stage 3: PDFPlumber
        if progress_callback:
            progress_callback(50, "Detecting tables with PDFPlumber...")
        plumber = self._try_pdfplumber(pdf_file)
        candidates.extend(plumber)
        
        # Stage 4: Deduplication and merging
        if progress_callback:
            progress_callback(70, "Merging continuation tables...")
        candidates = self._deduplicate_candidates(candidates)
        merged = self._merge_continuations(candidates)
        candidates = merged + [table for table in candidates if not getattr(table, "_merged", False)]

        # Stage 5: Final sorting and logging
        if progress_callback:
            progress_callback(90, "Scoring and ranking tables...")
        results = sorted(candidates, key=lambda table: table.score, reverse=True)
        self._log_score_summary(results)
        
        # Stage 6: OCR fallback for scanned PDFs (if no tables found and OCR enabled)
        if self.use_ocr_fallback and self.ocr_processor and not results:
            if progress_callback:
                progress_callback(95, "No tables found. Trying OCR for scanned PDF...")
            logger.info("No tables found, attempting OCR fallback...")
            ocr_results = self._try_ocr_extraction(pdf_file, progress_callback)
            if ocr_results:
                results = ocr_results
        
        return results

    def _try_camelot(self, pdf_file: str, flavor: str) -> list[BOMTable]:
        results: list[BOMTable] = []
        try:
            tables = camelot.read_pdf(pdf_file, pages="all", flavor=flavor)
            logger.info("Camelot %s found %d tables", flavor, len(tables))
        except Exception as exc:
            logger.warning("Camelot %s failed: %s", flavor, exc)
            return results

        for index, table in enumerate(tables, 1):
            raw = table.df.copy()
            df = self._process_camelot_table(raw)
            if df is None or df.empty:
                continue

            # Camelot bbox format: (x1, y1, x2, y2) - top-left origin
            # y=0 is at top, x increases rightward
            camelot_bbox = getattr(table, "_bbox", None) or getattr(table, "bbox", None)
            page_number = int(table.page)
            
            if camelot_bbox:
                # Store original bbox for BOMTable, but also get page for coordinate conversion
                bbox = tuple(float(value) for value in camelot_bbox)
            else:
                bbox = None
            
            title_text = self._extract_text_near_table(pdf_file, page_number, bbox, flavor)
            continuation = self._is_continuation(title_text, df)
            grid_detected = getattr(table, "flavor", flavor) == "lattice"
            score, signals = score_table(
                df,
                bbox=bbox,
                title_text=title_text,
                grid_detected=grid_detected,
                continuation=continuation,
            )
            results.append(
                BOMTable(
                    title=f"Camelot {flavor.title()} Table {index}",
                    page_number=page_number,
                    score=score,
                    dataframe=df,
                    bbox=bbox,
                    signals=signals,
                    bbox_origin="top-left",
                    continuation=continuation,
                )
            )
        return results

    def _try_pdfplumber(self, pdf_file: str) -> list[BOMTable]:
        results: list[BOMTable] = []
        try:
            with pdfplumber.open(pdf_file) as pdf:
                table_counter = 1
                for page_number, page in enumerate(pdf.pages, 1):
                    for table_obj in page.find_tables():
                        table_data = table_obj.extract()
                        df = self._process_table_data(table_data)
                        if df is None or df.empty:
                            continue

                        bbox = tuple(float(value) for value in table_obj.bbox) if table_obj.bbox else None
                        title_text = self._text_above_bbox(page, bbox)
                        continuation = self._is_continuation(title_text, df)
                        score, signals = score_table(
                            df,
                            bbox=bbox,
                            title_text=title_text,
                            grid_detected=True,
                            continuation=continuation,
                        )
                        results.append(
                            BOMTable(
                                title=f"PDFPlumber Table {table_counter}",
                                page_number=page_number,
                                score=score,
                                dataframe=df,
                                bbox=bbox,
                                signals=signals,
                                bbox_origin="top-left",
                                continuation=continuation,
                            )
                        )
                        table_counter += 1
        except Exception as exc:
            logger.warning("PDFPlumber failed: %s", exc)
        return results

    def _process_camelot_table(self, raw: pd.DataFrame) -> pd.DataFrame | None:
        if raw is None or raw.empty or len(raw.columns) < 2:
            return None
        header_index = self._find_header_row(raw.values.tolist())
        if header_index is None:
            return None

        headers = [str(value).strip() for value in raw.iloc[header_index].tolist()]
        data = raw.iloc[header_index + 1:].copy()
        data.columns = headers
        df = normalize_headers(data)
        df = df.dropna(how="all")
        df = df.loc[:, df.columns.astype(str).str.strip() != ""]
        df = df.loc[:, df.columns.astype(str).str.upper() != "NONE"]
        df = df.loc[:, df.columns.astype(str).str.upper() != "NAN"]
        return df if len(df.columns) >= 2 and len(df) >= 1 else None

    def _process_table_data(self, table_data) -> pd.DataFrame | None:
        if not table_data or len(table_data) < 2 or len(table_data[0]) < 2:
            return None

        header_index = self._find_header_row(table_data)
        if header_index is None:
            return None

        headers = [str(value).strip() if value is not None else "" for value in table_data[header_index]]
        data = table_data[header_index + 1:]
        if not data:
            return None

        width = len(headers)
        padded = [list(row[:width]) + [""] * max(0, width - len(row)) for row in data]
        df = pd.DataFrame(padded, columns=headers)
        df = normalize_headers(df)
        df = df.dropna(how="all")
        df = df.loc[:, df.columns.astype(str).str.strip() != ""]
        return df if len(df.columns) >= 2 and len(df) >= 1 else None

    def _find_header_row(self, table_data) -> int | None:
        strong_headers = (
            "FIND NO",
            "PART NUMBER",
            "PART OR IDENTIFYING NUMBER",
            "NOMENCLATURE OR DESCRIPTION",
            "DESCRIPTION",
            "QTY",
            "MATERIAL INFORMATION",
            "NOTES",
        )
        for row_index, row in enumerate(table_data[:5]):
            text = " ".join(str(value).upper() for value in row if value is not None)
            matches = sum(1 for header in strong_headers if header in text)
            if matches >= 2:
                return row_index

        for row_index, row in enumerate(table_data[:3]):
            text = " ".join(str(value).upper() for value in row if value is not None)
            if "PART" in text and ("DESCRIPTION" in text or "NOMENCLATURE" in text):
                return row_index
        return None

    def _extract_text_near_table(
        self, pdf_file: str, page_number: int, bbox, flavor: str
    ) -> str:
        if not bbox:
            return ""
        try:
            with pdfplumber.open(pdf_file) as pdf:
                if 1 <= page_number <= len(pdf.pages):
                    page = pdf.pages[page_number - 1]
                    page_width = page.width
                    page_height = page.height
                    
                    # Camelot returns bbox as (x1, y1, x2, y2) in PDF points
                    # Camelot uses top-left origin (y=0 at top)
                    # pdfplumber uses bottom-left origin (y=0 at bottom)
                    x1, y1, x2, y2 = bbox
                    
                    if flavor == "lattice":
                        # Convert Camelot coordinates to pdfplumber coordinates
                        # Camelot: top-left, pdfplumber: bottom-left
                        camelot_top = min(y1, y2)
                        camelot_bottom = max(y1, y2)
                        pdfplumber_top = page_height - camelot_top
                        pdfplumber_bottom = page_height - camelot_bottom
                        table_top = min(pdfplumber_top, pdfplumber_bottom)
                    else:
                        # pdfplumber already uses bottom-left coordinates
                        table_top = min(y1, y2)
                    
                    # Extract region above the table (120 points above)
                    crop_top = max(0, table_top - 120)
                    crop_bottom = table_top
                    crop_left = max(0, x1 - 50)
                    crop_right = min(page_width, x2 + 50)
                    region = page.crop((crop_left, crop_top, crop_right, crop_bottom))
                    return region.extract_text() or ""
        except Exception as exc:
            logger.warning("Could not read text near Camelot table: %s", exc)
        return ""

    def _text_above_bbox(self, page, bbox) -> str:
        if not bbox:
            return page.extract_text() or ""
        x1, y1, x2, y2 = bbox
        page_height = page.height
        page_width = page.width
        # In pdfplumber, y=0 is at the bottom, y increases upward
        # The table's top edge is max(y1, y2)
        table_top = max(y1, y2)
        # Extract region above the table (120 points above)
        top = max(0, table_top - 120)
        bottom = table_top
        left = max(0, min(x1, x2) - 50)
        right = min(page_width, max(x1, x2) + 50)
        region = page.crop((left, top, right, bottom))
        return region.extract_text() or ""

    def _is_continuation(self, title_text: str, df: pd.DataFrame) -> bool:
        text = f"{title_text} {' '.join(str(column) for column in df.columns)}".upper()
        return "CONTINUED" in text or "CONTINUATION" in text

    def _deduplicate_candidates(self, candidates: list[BOMTable]) -> list[BOMTable]:
        unique: list[BOMTable] = []
        for candidate in candidates:
            layout = continuation_layout(candidate.dataframe)
            duplicate = next(
                (
                    existing
                    for existing in unique
                    if existing.page_number == candidate.page_number
                    and continuation_layout(existing.dataframe) == layout
                    and existing.dataframe.equals(candidate.dataframe)
                ),
                None,
            )
            if not duplicate:
                unique.append(candidate)
        return unique

    def _merge_continuations(
        self, candidates: list[BOMTable]
    ) -> list[BOMTable]:
        merged_results: list[BOMTable] = []
        remaining = list(candidates)
        candidates_by_layout: dict[tuple[str, ...], list[BOMTable]] = {}
        for candidate in remaining:
            candidates_by_layout.setdefault(continuation_layout(candidate.dataframe), []).append(candidate)

        for layout, group in candidates_by_layout.items():
            if len(group) < 2:
                continue
            ordered = sorted(group, key=lambda table: table.page_number)
            first = ordered[0]
            continuation = first._merged if hasattr(first, "_merged") else False
            adjacent = []
            for table in ordered:
                if not adjacent:
                    adjacent.append(table)
                elif table.page_number <= adjacent[-1].page_number + 1:
                    adjacent.append(table)

            if len(adjacent) < 2:
                continue

            dataframes = [table.dataframe.reset_index(drop=True) for table in adjacent]
            combined = pd.concat(dataframes, ignore_index=True)
            combined = normalize_headers(remove_duplicate_rows(combined))
            all_bbox = [table.bbox for table in adjacent if table.bbox]
            bbox = all_bbox[0] if all_bbox else None
            score, signals = score_table(
                combined,
                bbox=bbox,
                title_text="PARTS LIST CONTINUED",
                grid_detected=any("GRID DETECTED" in (table.signals or []) for table in adjacent),
                continuation=True,
            )
            merged_results.append(
                BOMTable(
                    title="Combined Parts List",
                    page_number=adjacent[0].page_number,
                    score=score,
                    dataframe=combined,
                    bbox=bbox,
                    signals=signals,
                    bbox_origin=adjacent[0].bbox_origin,
                    continuation=True,
                )
            )
            for table in adjacent:
                setattr(table, "_merged", True)

        return merged_results

    def _log_score_summary(self, tables: Iterable[BOMTable]) -> None:
        logger.warning("TABLE SCORE SUMMARY")
        for index, table in enumerate(tables, 1):
            logger.warning(
                "Table %d\nPage: %d\nRows: %d\nColumns: %d\nScore: %.0f\nSignals:\n    %s\n--------------------------------",
                index,
                table.page_number,
                len(table.dataframe),
                len(table.dataframe.columns),
                table.score,
                "\n    ".join(table.signals or ["No strong signals"]),
            )

    def _try_ocr_extraction(
        self, pdf_file: str, progress_callback=None
    ) -> list[BOMTable]:
        """
        Attempt to extract tables using OCR as a fallback for scanned PDFs.
        
        This method processes the PDF with Tesseract OCR and attempts to
        parse the extracted text as tabular data.
        """
        if not self.ocr_processor or not self.ocr_processor.is_available():
            logger.warning("OCR processor not available")
            return []

        ocr_text_by_page = self.ocr_processor.process_pdf(
            pdf_file, progress_callback
        )
        
        if not ocr_text_by_page:
            return []

        results: list[BOMTable] = []
        
        for page_num, text in ocr_text_by_page.items():
            if not text.strip():
                continue
                
            # Try to parse the OCR text as a table
            df = self._parse_ocr_text_to_table(text)
            if df is not None and not df.empty:
                score, signals = score_table(
                    df,
                    bbox=None,
                    title_text="",
                    grid_detected=False,
                    continuation=False,
                )
                results.append(
                    BOMTable(
                        title=f"OCR Table (Page {page_num})",
                        page_number=page_num,
                        score=score,
                        dataframe=df,
                        bbox=None,
                        signals=signals,
                        bbox_origin="top-left",
                        continuation=False,
                    )
                )
        
        return results

    def _parse_ocr_text_to_table(self, text: str) -> pd.DataFrame | None:
        """
        Parse OCR-extracted text into a tabular DataFrame.
        
        This is a basic implementation that looks for table-like structures
        in the OCR text. It can be enhanced based on specific PDF formats.
        """
        if not text.strip():
            return None

        lines = text.strip().split("\n")
        if len(lines) < 2:
            return None

        # Try to detect table structure by finding lines with similar delimiter patterns
        # For now, use a simple approach: look for lines with multiple spaces/tabs
        parsed_rows = []
        
        for line in lines:
            # Split on multiple spaces or tabs (common in table-formatted text)
            parts = [p.strip() for p in line.split() if p.strip()]
            if len(parts) >= 2:
                parsed_rows.append(parts)

        if len(parsed_rows) < 2:
            return None

        # Assume first row is header
        headers = parsed_rows[0]
        data = parsed_rows[1:]

        # Normalize column count
        max_cols = max(len(headers), max(len(row) for row in data))
        headers = headers + [""] * (max_cols - len(headers))
        data = [row + [""] * (max_cols - len(row)) for row in data]

        df = pd.DataFrame(data, columns=headers)
        df = normalize_headers(df)
        df = df.dropna(how="all")
        df = df.loc[:, df.columns.astype(str).str.strip() != ""]

        return df if len(df.columns) >= 2 and len(df) >= 1 else None

    def scan_area(
        self, 
        pdf_file: str, 
        page_number: int, 
        bbox: tuple[float, float, float, float],
        progress_callback=None
    ) -> list[BOMTable]:
        """
        Scan a specific area of a PDF page for tables.
        
        Args:
            pdf_file: Path to the PDF file
            page_number: Page number (1-indexed)
            bbox: Bounding box as (x1, y1, x2, y2) in PDF points
            progress_callback: Optional progress callback
        
        Returns:
            List of BOMTable objects found in the specified area
        """
        candidates: list[BOMTable] = []
        
        # Stage 1: Camelot Lattice
        if progress_callback:
            progress_callback(10, "Detecting tables with Camelot Lattice (area scan)...")
        lattice = self._try_camelot_area(pdf_file, page_number, bbox, "lattice")
        candidates.extend(lattice)
        
        # Stage 2: Camelot Stream
        if progress_callback:
            progress_callback(30, "Detecting tables with Camelot Stream (area scan)...")
        stream = self._try_camelot_area(pdf_file, page_number, bbox, "stream")
        candidates.extend(stream)
        
        # Stage 3: PDFPlumber
        if progress_callback:
            progress_callback(50, "Detecting tables with PDFPlumber (area scan)...")
        plumber = self._try_pdfplumber_area(pdf_file, page_number, bbox)
        candidates.extend(plumber)
        
        # Stage 4: Deduplication and merging
        if progress_callback:
            progress_callback(70, "Merging continuation tables...")
        candidates = self._deduplicate_candidates(candidates)
        merged = self._merge_continuations(candidates)
        candidates = merged + [table for table in candidates if not getattr(table, "_merged", False)]
        
        # Stage 5: Final sorting and logging
        if progress_callback:
            progress_callback(90, "Scoring and ranking tables...")
        results = sorted(candidates, key=lambda table: table.score, reverse=True)
        self._log_score_summary(results)
        
        return results

    def _try_camelot_area(
        self, 
        pdf_file: str, 
        page_number: int, 
        bbox: tuple[float, float, float, float],
        flavor: str
    ) -> list[BOMTable]:
        """Try Camelot extraction on a specific page area."""
        results: list[BOMTable] = []
        try:
            # Read the specific page
            tables = camelot.read_pdf(pdf_file, pages=str(page_number), flavor=flavor)
            logger.info("Camelot %s found %d tables on page %d", flavor, len(tables), page_number)
        except Exception as exc:
            logger.warning("Camelot %s failed: %s", flavor, exc)
            return results

        for index, table in enumerate(tables, 1):
            raw = table.df.copy()
            df = self._process_camelot_table(raw)
            if df is None or df.empty:
                continue

            table_bbox = getattr(table, "_bbox", None) or getattr(table, "bbox", None)
            
            # Check if table intersects with our target bbox
            if table_bbox:
                # Get page dimensions to convert coordinate systems
                with pdfplumber.open(pdf_file) as pdf:
                    page = pdf.pages[page_number - 1]
                    page_height = page.height
                
                # table_bbox is in Camelot coordinates (top-left origin)
                # bbox is in pdfplumber coordinates (bottom-left origin)
                # Convert bbox to Camelot coordinates for comparison
                input_x1, input_y1, input_x2, input_y2 = bbox
                # Convert from bottom-left to top-left origin
                camelot_bbox_input = (
                    input_x1,
                    page_height - input_y2,  # y1 in Camelot = page_height - y2 in pdfplumber
                    input_x2,
                    page_height - input_y1   # y2 in Camelot = page_height - y1 in pdfplumber
                )
                
                tb_x1, tb_y1, tb_x2, tb_y2 = table_bbox
                # Check for intersection in Camelot coordinates
                if not (tb_x2 < camelot_bbox_input[0] or tb_x1 > camelot_bbox_input[2] or tb_y2 < camelot_bbox_input[1] or tb_y1 > camelot_bbox_input[3]):
                    title_text = ""  # Can't easily get title for area scan
                    continuation = False
                    grid_detected = flavor == "lattice"
                    score, signals = score_table(
                        df,
                        bbox=tuple(float(value) for value in table_bbox),
                        title_text=title_text,
                        grid_detected=grid_detected,
                        continuation=continuation,
                    )
                    results.append(
                        BOMTable(
                            title=f"Camelot {flavor.title()} Table {index}",
                            page_number=page_number,
                            score=score,
                            dataframe=df,
                            bbox=tuple(float(value) for value in table_bbox),
                            signals=signals,
                            bbox_origin="top-left",
                            continuation=continuation,
                        )
                    )
        return results

    def _try_pdfplumber_area(
        self, 
        pdf_file: str, 
        page_number: int, 
        bbox: tuple[float, float, float, float]
    ) -> list[BOMTable]:
        """Try PDFPlumber extraction on a specific page area."""
        results: list[BOMTable] = []
        try:
            with pdfplumber.open(pdf_file) as pdf:
                if not (1 <= page_number <= len(pdf.pages)):
                    return results
                    
                page = pdf.pages[page_number - 1]
                table_counter = 1
                
                for table_obj in page.find_tables():
                    table_data = table_obj.extract()
                    df = self._process_table_data(table_data)
                    if df is None or df.empty:
                        continue

                    table_bbox = table_obj.bbox
                    
                    # Check if table intersects with our target bbox
                    if table_bbox:
                        x1, y1, x2, y2 = table_bbox
                        if not (x2 < bbox[0] or x1 > bbox[2] or y2 < bbox[1] or y1 > bbox[3]):
                            title_text = ""
                            continuation = False
                            score, signals = score_table(
                                df,
                                bbox=table_bbox,
                                title_text=title_text,
                                grid_detected=True,
                                continuation=continuation,
                            )
                            results.append(
                                BOMTable(
                                    title=f"PDFPlumber Table {table_counter}",
                                    page_number=page_number,
                                    score=score,
                                    dataframe=df,
                                    bbox=table_bbox,
                                    signals=signals,
                                    bbox_origin="bottom-left",
                                    continuation=continuation,
                                )
                            )
                            table_counter += 1
        except Exception as exc:
            logger.warning("PDFPlumber area scan failed: %s", exc)
        return results
