"""Test to verify the _text_above_bbox coordinate fix"""
import sys
sys.path.insert(0, r'D:\VSCode\Projects\PDF_Extractor-main')

from core.pdf_scanner import PDFScanner


def test_text_above_bbox_logic():
    """Test the coordinate logic for extracting text above a table"""
    
    # Mock page object with bbox method
    class MockPage:
        def __init__(self, height=792):  # Standard letter height in points
            self.height = height
        
        def crop(self, bbox):
            """Mock crop that returns the region coordinates"""
            self.last_crop = bbox
            return self
        
        def extract_text(self):
            """Mock text extraction"""
            x1, top, x2, bottom = self.last_crop
            # Return text indicating the region
            return f"Text in region: x1={x1}, top={top}, x2={x2}, bottom={bottom}"
    
    scanner = PDFScanner()
    
    # Test case 1: Table at bottom of page (y1 < y2 in pdfplumber)
    # Table spans from y=100 to y=300 (bottom to top in pdfplumber)
    page = MockPage(height=792)
    bbox = (50, 100, 550, 300)  # x1, y1, x2, y2
    
    result = scanner._text_above_bbox(page, bbox)
    print(f"Test 1 - Table at bottom:")
    print(f"  BBox: {bbox}")
    print(f"  Result: {result}")
    # Expected: text from y=180 to y=300 (120 points above table top)
    # The crop should be: x=0 to x=600, top=180, bottom=300
    
    # Test case 2: Table at top of page
    page2 = MockPage(height=792)
    bbox2 = (50, 600, 550, 700)  # Table near top
    
    result2 = scanner._text_above_bbox(page2, bbox2)
    print(f"\nTest 2 - Table near top:")
    print(f"  BBox: {bbox2}")
    print(f"  Result: {result2}")
    # Expected: text from y=580 to y=700 (120 points above table top)
    
    # Test case 3: None bbox
    result3 = scanner._text_above_bbox(page, None)
    print(f"\nTest 3 - None bbox:")
    print(f"  Result: {result3}")
    
    print("\n✓ Coordinate logic test completed")


if __name__ == "__main__":
    test_text_above_bbox_logic()