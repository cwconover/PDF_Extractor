# PDF Parts List Extractor

A GUI tool for extracting parts lists from PDF documents. This tool automatically detects table structures in PDFs and allows manual area selection for precise extraction.

## Features

- **Automatic Table Detection**: Uses Camelot and PDFPlumber to detect tables in PDF documents
- **OCR Support**: Falls back to OCR for scanned PDFs when needed
- **Manual Scan Mode**: Draw custom boxes around areas of interest for targeted extraction
- **Excel Export**: Export extracted data directly to Excel format
- **Real-time Preview**: View PDF pages with table highlighting

## Requirements

- Python 3.8+
- See `requirements.txt` for detailed dependencies

## Installation

1. Clone the repository:
```bash
git clone https://github.com/yourusername/PDF_Extractor.git
cd PDF_Extractor
```

2. Create a virtual environment (recommended):
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

### Optional: OCR Support

For OCR functionality with scanned PDFs, install Tesseract OCR:

**Windows:**
- Download from: https://github.com/UB-Mannheim/tesseract/wiki
- Install to default location (e.g., `C:\Program Files\Tesseract-OCR\tesseract.exe`)
- Add to system PATH

**macOS:**
```bash
brew install tesseract
```

**Linux (Ubuntu/Debian):**
```bash
sudo apt-get install tesseract-ocr
```

## Running the Tool

```bash
python main.py
```

## Usage Tutorial

### Basic Usage (Automatic Detection)

1. **Open the application**: Run `python main.py`

2. **Load a PDF**: Click the "Scan PDF" button and select your PDF file

3. **View Results**: The tool will automatically:
   - Scan all pages for tables
   - Display detected tables in the left panel
   - Show the highest-scoring table selected by default
   - Display a preview with table highlighting in the right panel

4. **Select Tables**: Check/uncheck tables in the left panel to select which one to export

5. **Export Data**: Click "Export" to save the selected table to an Excel file

### Manual Scan Mode

Use Manual Scan when automatic detection doesn't find the right table or when you need precise control:

1. **Load a PDF**: Click "Scan PDF" and select your file

2. **Open Manual Scan**: Click "Manual Scan" button (opens a popup window)

3. **Navigate Pages**: Use "Previous" and "Next" buttons to find the page with your parts list

4. **Draw Selection Box**: 
   - Click and drag on the PDF to draw a red box around the parts list area
   - The box will appear as you drag

5. **Scan Area**: Click "Scan This Area" to extract tables only from your selected region

6. **Review Results**: The popup closes and results appear in the main window

### OCR Fallback

The "Enable OCR Fallback" checkbox enables OCR processing for scanned PDFs:
- Only available if Tesseract is installed
- Automatically used when no tables are found by standard detection
- Useful for image-based PDFs (scanned documents)

## Technical Details

### Detection Methods

1. **Camelot Lattice**: Detects tables with visible grid lines
2. **Camelot Stream**: Detects tables without grid lines
3. **PDFPlumber**: Alternative table detection engine
4. **OCR (Optional)**: For scanned/image-based PDFs

### File Structure

```
PDF_Extractor/
├── main.py              # Application entry point
├── gui/
│   └── main_window.py   # Main GUI implementation
├── core/
│   ├── pdf_scanner.py   # PDF table detection logic
│   └── ocr_processor.py # OCR processing
├── models/
│   └── bom_table.py     # Data model for table results
├── requirements.txt     # Python dependencies
└── README.md           # This file
```

## Troubleshooting

### No Tables Detected
- Try enabling OCR fallback for scanned PDFs
- Use Manual Scan mode to select the exact area
- Check if the PDF is password-protected

### OCR Not Working
- Verify Tesseract is installed and in PATH
- Check that `ocr_available` shows as available in the GUI

### Performance Issues
- Large PDFs may take time to process
- Consider splitting multi-page PDFs into smaller files
- Enable OCR only when necessary

## License

[Add your license here]