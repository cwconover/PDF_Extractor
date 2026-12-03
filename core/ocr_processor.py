"""
OCR processor for scanned/image-based PDFs using Tesseract.

This module provides OCR capabilities for PDFs that are scanned images
rather than vector-based documents.
"""

import logging
from typing import Optional

import pytesseract
from pdf2image import convert_from_path
from PIL import Image

logger = logging.getLogger(__name__)


class OCRProcessor:
    """Handles OCR processing for scanned PDFs."""

    def __init__(self, dpi: int = 300, lang: str = "eng"):
        """
        Initialize OCR processor.

        Args:
            dpi: DPI for image conversion (higher = better quality, slower)
            lang: Tesseract language code (default: 'eng')
        """
        self.dpi = dpi
        self.lang = lang
        self._tesseract_available = self._check_tesseract()

    def _check_tesseract(self) -> bool:
        """Check if Tesseract is available."""
        try:
            pytesseract.get_tesseract_version()
            return True
        except Exception as e:
            logger.warning("Tesseract not available: %s", e)
            return False

    def is_available(self) -> bool:
        """Check if OCR processor is ready."""
        return self._tesseract_available

    def process_pdf(
        self,
        pdf_path: str,
        progress_callback=None,
        page_range: Optional[tuple[int, int]] = None,
    ) -> dict[int, str]:
        """
        Process a PDF and extract text from all pages using OCR.

        Args:
            pdf_path: Path to the PDF file
            progress_callback: Optional callback(progress_percent, status_text)
            page_range: Optional (start_page, end_page) tuple (1-indexed)

        Returns:
            Dictionary mapping page number to extracted text
        """
        if not self._tesseract_available:
            logger.error("Tesseract is not available")
            return {}

        results: dict[int, str] = {}

        try:
            # Convert PDF to images
            if progress_callback:
                progress_callback(10, "Converting PDF to images...")

            images = convert_from_path(
                pdf_path,
                dpi=self.dpi,
                fmt="png",
            )

            if not images:
                logger.warning("No images extracted from PDF")
                return {}

            total_pages = len(images)
            if progress_callback:
                progress_callback(20, f"Processing {total_pages} pages with OCR...")

            # Process each page
            for i, image in enumerate(images):
                page_num = i + 1

                # Check page range if specified
                if page_range:
                    start, end = page_range
                    if not (start <= page_num <= end):
                        continue

                try:
                    text = self._process_image(image)
                    results[page_num] = text
                except Exception as e:
                    logger.warning("OCR failed for page %d: %s", page_num, e)
                    results[page_num] = ""

                # Update progress
                if progress_callback:
                    progress = 20 + int(70 * (i + 1) / total_pages)
                    progress_callback(progress, f"OCR processing page {page_num}/{total_pages}")

            if progress_callback:
                progress_callback(90, "OCR complete")

            return results

        except Exception as e:
            logger.error("OCR processing failed: %s", e)
            return {}

    def _process_image(self, image: Image.Image) -> str:
        """
        Process a single image with Tesseract OCR.

        Args:
            image: PIL Image object

        Returns:
            Extracted text from the image
        """
        # Configure Tesseract options
        custom_config = "--oem 3 --psm 6"  # OEM 3 = default, PSM 6 = Assume uniform block

        try:
            text = pytesseract.image_to_string(image, lang=self.lang, config=custom_config)
            return text
        except Exception as e:
            logger.error("Tesseract OCR error: %s", e)
            return ""

    def process_image(self, image_path: str) -> str:
        """
        Process a single image file with OCR.

        Args:
            image_path: Path to the image file

        Returns:
            Extracted text from the image
        """
        if not self._tesseract_available:
            return ""

        try:
            image = Image.open(image_path)
            return self._process_image(image)
        except Exception as e:
            logger.error("Failed to process image %s: %s", image_path, e)
            return ""