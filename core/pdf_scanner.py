import camelot
import pdfplumber
import logging
import pandas as pd
import pymupdf as fitz
import pytesseract
from PIL import Image
from models.bom_table import BOMTable
from core.bom_detector import score_table, is_valid_column, validate_column_data

# Set logging level to WARNING
logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)

# Reduce pdfminer debug logging
logging.getLogger('pdfminer').setLevel(logging.ERROR)
logging.getLogger('pdfminer.psparser').setLevel(logging.ERROR)
logging.getLogger('pdfminer.pdfinterp').setLevel(logging.ERROR)
logging.getLogger('pdfminer.pdfdocument').setLevel(logging.ERROR)

# Minimum score threshold for a table to be considered a valid BOM table
MIN_BOM_SCORE = 50

class PDFScanner:
    def scan_pdf(self,pdf_file):
        results=[]
        
        # NEW: Try targeted Parts List detection first
        parts_list_tables = self._find_parts_list_grids(pdf_file)
        if parts_list_tables:
            results = parts_list_tables
            logger.info(f"Found {len(results)} Parts List tables")
        
        # Fallback: Try pdfplumber for other tables
        if not results:
            pdfplumber_tables = self._try_pdfplumber(pdf_file)
            results = pdfplumber_tables
        
        # Also try camelot for comparison
        camelot_tables = self._try_camelot(pdf_file)
        if camelot_tables and not results:
            results = camelot_tables
        
        # Method 3: Try OCR if still nothing found
        if not results or max(t.score for t in results) < MIN_BOM_SCORE:
            ocr_tables = self._try_ocr(pdf_file)
            if ocr_tables:
                results = [t for t in ocr_tables if t.score >= MIN_BOM_SCORE]
        
        # Filter out low-scoring tables
        results = [t for t in results if t.score >= MIN_BOM_SCORE]
        
        logger.info(f"Returning {len(results)} tables after filtering")
        return sorted(results, key=lambda x: x.score, reverse=True)
    
    def _find_parts_list_grids(self, pdf_file):
        """Find tables specifically labeled as 'Parts List'"""
        results = []
        try:
            with pdfplumber.open(pdf_file) as pdf:
                for page_num, page in enumerate(pdf.pages, 1):
                    # Find text with "Parts List"
                    words = page.extract_words()
                    parts_list_positions = []
                    
                    for word in words:
                        if "PARTS LIST" in word['text'].upper():
                            parts_list_positions.append({
                                'x0': word['x0'],
                                'top': word['top'],
                                'x1': word['x1'],
                                'bottom': word['bottom']
                            })
                    
                    if not parts_list_positions:
                        continue
                    
                    # Find tables near "Parts List" text
                    tables = page.find_tables()
                    for table_obj in tables:
                        if self._is_table_near_parts_list(table_obj.bbox, parts_list_positions):
                            # Process this table with higher priority
                            table_data = table_obj.extract()
                            if table_data and len(table_data) > 1:
                                df = self._process_table_data(table_data, page_num, 1)
                                if df is not None and len(df) >= 1:
                                    score = score_table(df)
                                    bbox = tuple(table_obj.bbox) if table_obj.bbox else None
                                    results.append(BOMTable("Parts List Table", page_num, score, df, bbox))
                                    logger.info(f"Found Parts List table on page {page_num}: {len(df)} rows")
        except Exception as ex:
            logger.warning(f"Parts List detection failed: {ex}")
        return results
    
    def _is_table_near_parts_list(self, table_bbox, parts_list_positions):
        """Check if table is near a 'Parts List' text"""
        if not table_bbox or not parts_list_positions:
            return False
        
        table_x0, table_top, table_x1, table_bottom = table_bbox
        
        for pl_pos in parts_list_positions:
            # Check if table is within 200 points below "Parts List"
            if (table_top >= pl_pos['bottom'] and 
                table_top <= pl_pos['bottom'] + 200 and
                abs((table_x0 + table_x1)/2 - (pl_pos['x0'] + pl_pos['x1'])/2) < 200):
                return True
            
            # Or if "Parts List" is within the table area
            if (pl_pos['top'] >= table_top and pl_pos['bottom'] <= table_bottom):
                return True
        
        return False
    
    def _try_camelot(self, pdf_file):
        results=[]
        try:
            tables=camelot.read_pdf(pdf_file,pages="all",flavor="stream")
            logger.info(f"Camelot stream found {len(tables)} tables")
        except Exception as ex:
            logger.warning(f"Camelot stream failed: {ex}")
            try:
                tables=camelot.read_pdf(pdf_file,pages="all",flavor="lattice")
                logger.info(f"Camelot lattice found {len(tables)} tables")
            except Exception as ex2:
                logger.warning(f"Camelot lattice failed: {ex2}")
                return results
        
        for i,table in enumerate(tables):
            df=table.df.copy()
            if len(df)<1: continue
            
            # Find the row with the most BOM keywords - that's likely the header
            from core.bom_detector import BOM_KEYWORDS
            from core.bom_detector import is_valid_column
            
            best_header_idx = 0
            best_keyword_count = 0
            
            for row_idx in range(len(df)):
                keyword_count = 0
                for cell in df.iloc[row_idx]:
                    if cell:
                        cell_upper = str(cell).upper()
                        for kw in BOM_KEYWORDS:
                            if kw in cell_upper:
                                keyword_count += 1
                if keyword_count > best_keyword_count:
                    best_keyword_count = keyword_count
                    best_header_idx = row_idx
            
            # Skip tables with no BOM keywords in headers
            if best_keyword_count < 3:
                continue
            
            # Use the best header row
            headers = df.iloc[best_header_idx]
            # Get data rows (excluding header row)
            data_rows = [row for idx, row in df.iterrows() if idx != best_header_idx]
            
            # If header is at the bottom, reverse the data rows
            if best_header_idx == len(df) - 1:
                data_rows = data_rows[::-1]
            
            df = pd.DataFrame(data_rows, columns=headers)
            
            # Filter columns: only keep columns with valid BOM headers
            valid_cols = [col for col in df.columns if is_valid_column(col)]
            if len(valid_cols) >= 2:
                df = df[valid_cols]
            
            if len(df) < 1:
                continue
                
            score = score_table(df)
            bbox = None
            
            # Get bounding box from camelot table
            if hasattr(table, '_bbox') and table._bbox:
                bbox = tuple(table._bbox)
            elif hasattr(table, 'bbox') and table.bbox:
                bbox = tuple(table.bbox)
            
            results.append(BOMTable(f"Table {i+1}", table.page, score, df, bbox))
            logger.info(f"Table {i+1}: {len(df)} rows, score={score}")
        return results
    
    def _try_pdfplumber(self, pdf_file):
        results=[]
        try:
            with pdfplumber.open(pdf_file) as pdf:
                table_counter = 1
                for page_num, page in enumerate(pdf.pages, 1):
                    tables = page.find_tables()
                    if tables:
                        for i, table_obj in enumerate(tables):
                            table_data = table_obj.extract()
                            if table_data and len(table_data) > 0:
                                df = self._process_table_data(table_data, page_num, table_counter)
                                if df is not None and len(df) >= 1:
                                    score = score_table(df)
                                    if score >= MIN_BOM_SCORE:
                                        bbox = tuple(table_obj.bbox) if table_obj.bbox else None
                                        results.append(BOMTable(f"Table {table_counter}", page_num, score, df, bbox))
                                        table_counter += 1
        except Exception as ex:
            pass
        return results
    
    def _process_table_data(self, table_data, page_num, table_counter):
        """Process table data with multi-row header detection and validation"""
        from core.bom_detector import BOM_KEYWORDS, is_valid_column, validate_column_data, identify_column_type
        
        # Multi-row header detection
        header_rows = self._find_header_rows(table_data)
        if not header_rows:
            return None
        
        # Extract headers from the first header row
        headers = [str(c) for c in table_data[header_rows[0]]]
        
        # Get data rows (after all header rows)
        data_rows = [row for idx, row in enumerate(table_data) if idx >= header_rows[-1] + 1]
        
        if not data_rows:
            return None
        
        df = pd.DataFrame(data_rows, columns=headers)
        
        # Filter columns with valid BOM headers
        valid_cols = [col for col in df.columns if is_valid_column(col)]
        if len(valid_cols) < 2:
            return None
        
        # Validate column data
        validated_cols = []
        for col in valid_cols:
            values = df[col].dropna().tolist()[:20]  # Check first 20 rows
            if validate_column_data(col, values):
                validated_cols.append(col)
        
        if len(validated_cols) < 2:
            return None
        
        return df[validated_cols]
    
    def _find_header_rows(self, table_data):
        """Find one or more header rows by analyzing keyword density"""
        from core.bom_detector import BOM_KEYWORDS
        
        # Check first 3 rows for headers
        max_rows_to_check = min(3, len(table_data) - 1)
        
        for num_header_rows in range(1, max_rows_to_check + 1):
            # Calculate total keyword count for these rows
            total_keywords = 0
            for row_idx in range(num_header_rows):
                for cell in table_data[row_idx]:
                    if cell:
                        cell_upper = str(cell).upper()
                        for kw in BOM_KEYWORDS:
                            if kw in cell_upper:
                                total_keywords += 1
            
            # If we found keywords and this looks reasonable
            if total_keywords >= 3:
                return list(range(num_header_rows))
        
        # Default: first row as header
        return [0]
    
    def _try_ocr(self, pdf_file):
        """Use OCR to extract text from scanned PDFs
        
        Alternative methods if Tesseract is not available:
        1. Try PyMuPDF's built-in text extraction first
        2. Fall back to Tesseract if available
        """
        results = []
        try:
            logger.info("Attempting OCR extraction...")
            import fitz  # PyMuPDF
            
            doc = fitz.open(pdf_file)
            
            # First, try PyMuPDF's built-in text extraction
            # This works for PDFs that have embedded text
            all_text = ""
            for page in doc:
                text = page.get_text()
                if text.strip():
                    all_text += text + "\n"
            
            # If PyMuPDF found text, use it
            if all_text.strip():
                logger.info("PyMuPDF found embedded text, using that instead of OCR")
                doc.close()
                return self._parse_text_for_tables(all_text, pdf_file)
            
            doc.close()
            
            # Try Tesseract OCR
            try:
                import pytesseract
                from PIL import Image
                
                doc = fitz.open(pdf_file)
                
                table_counter = 1
                for page_num, page in enumerate(doc, 1):
                    mat = fitz.Matrix(3, 3)  # 3x zoom for better OCR
                    pix = page.get_pixmap(matrix=mat)
                    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                    
                    custom_config = '--oem 3 --psm 6'
                    text = pytesseract.image_to_string(img, config=custom_config)
                    
                    lines = [l.strip() for l in text.split('\n') if l.strip()]
                    if len(lines) < 2:
                        continue
                    
                    results.extend(self._extract_table_from_lines(lines, page_num, table_counter))
                    table_counter += len([r for r in results if r.page_number == page_num])
                
                doc.close()
                    
            except Exception as tess_ex:
                logger.warning(f"Tesseract OCR failed: {tess_ex}")
                logger.warning("Install Tesseract for OCR: https://github.com/UB-Mannheim/tesseract/wiki")
                
        except Exception as ex:
            logger.warning(f"OCR failed: {ex}")
        return results

    def _parse_text_for_tables(self, text, pdf_file):
        """Parse text extracted by PyMuPDF into tables"""
        from core.bom_detector import BOM_KEYWORDS, is_valid_column
        from models.bom_table import BOMTable
        
        results = []
        lines = [l.strip() for l in text.split('\n') if l.strip()]
        if len(lines) < 2:
            return results
            
        # Find header line
        best_header_idx = 0
        best_keyword_count = 0
        
        for line_idx, line in enumerate(lines):
            keyword_count = 0
            words = line.split()
            for word in words:
                word_upper = word.upper()
                for kw in BOM_KEYWORDS:
                    if kw in word_upper:
                        keyword_count += 1
            if keyword_count > best_keyword_count:
                best_keyword_count = keyword_count
                best_header_idx = line_idx
        
        if best_keyword_count < 3:
            return results
            
        headers = lines[best_header_idx].split()
        if len(headers) < 2:
            return results
            
        valid_header_indices = [i for i, h in enumerate(headers) if is_valid_column(h)]
        if len(valid_header_indices) < 2:
            return results
            
        headers = [headers[i] for i in valid_header_indices]
        
        data = []
        for line_idx, line in enumerate(lines):
            if line_idx == best_header_idx:
                continue
            parts = line.split()
            if len(parts) >= len(headers):
                filtered_parts = [parts[i] if i < len(parts) else '' for i in valid_header_indices]
                if len(filtered_parts) == len(headers):
                    data.append(filtered_parts)
        
        if len(data) < 1:
            return results
            
        df = pd.DataFrame(data, columns=headers)
        score = score_table(df)
        
        # Create a simple bbox (full page)
        bbox = (0, 0, 100, 100)
        results.append(BOMTable("Table 1", 1, score, df, bbox))
        
        return results
    
    def _extract_table_from_lines(self, lines, page_num, table_counter):
        """Extract table from OCR lines"""
        from core.bom_detector import BOM_KEYWORDS, is_valid_column
        from models.bom_table import BOMTable
        
        results = []
        
        # Find header line
        best_header_idx = 0
        best_keyword_count = 0
        
        for line_idx, line in enumerate(lines):
            keyword_count = 0
            words = line.split()
            for word in words:
                word_upper = word.upper()
                for kw in BOM_KEYWORDS:
                    if kw in word_upper:
                        keyword_count += 1
            if keyword_count > best_keyword_count:
                best_keyword_count = keyword_count
                best_header_idx = line_idx
        
        if best_keyword_count < 3:
            return results
            
        headers = lines[best_header_idx].split()
        if len(headers) < 2:
            return results
            
        valid_header_indices = [i for i, h in enumerate(headers) if is_valid_column(h)]
        if len(valid_header_indices) < 2:
            return results
            
        headers = [headers[i] for i in valid_header_indices]
        
        data = []
        for line_idx, line in enumerate(lines):
            if line_idx == best_header_idx:
                continue
            parts = line.split()
            if len(parts) >= len(headers):
                filtered_parts = [parts[i] if i < len(parts) else '' for i in valid_header_indices]
                if len(filtered_parts) == len(headers):
                    data.append(filtered_parts)
        
        if best_header_idx == len(lines) - 1:
            data = data[::-1]
        
        if len(data) < 1:
            return results
            
        df = pd.DataFrame(data, columns=headers)
        score = score_table(df)
        results.append(BOMTable(f"Table {table_counter}", page_num, score, df))
        
        return results
