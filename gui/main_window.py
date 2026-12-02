import customtkinter as ctk
from tkinter import filedialog, messagebox, ttk, Canvas, Scrollbar
import threading
import logging
import pandas as pd
import pymupdf as fitz  # PyMuPDF (fitz is the common alias)
from core.pdf_scanner import PDFScanner
from core.excel_exporter import ExcelExporter
from core.bom_detector import score_table
from models.bom_table import BOMTable
from PIL import Image, ImageTk

# Reduce pdfminer debug logging
logging.getLogger('pdfminer').setLevel(logging.ERROR)
logging.getLogger('pdfminer.psparser').setLevel(logging.ERROR)
logging.getLogger('pdfminer.pdfinterp').setLevel(logging.ERROR)
logging.getLogger('pdfminer.pdfdocument').setLevel(logging.ERROR)
logging.getLogger('playa').setLevel(logging.ERROR)

# Custom logging handler to redirect to GUI
class GuiLogHandler(logging.Handler):
    def __init__(self, gui_callback):
        super().__init__()
        self.gui_callback = gui_callback
    
    def emit(self, record):
        msg = self.format(record)
        self.gui_callback(msg)

class MainWindow(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title('Generic PDF BOM Extractor')
        self.geometry('1920x1080')  # 20% larger than default
        self.scanner=PDFScanner()
        self.exporter=ExcelExporter()
        self.tables=[]
        self.selected_table_idx = 0
        self.table_vars = []  # Store BooleanVars for tables
        self.column_vars = {}  # Store BooleanVars for columns
        self.current_pdf_path = None
        self.current_image_path = None  # For uploaded images
        
        # Setup logging to GUI
        self.setup_logging()
        
        # Top button row
        button_frame = ctk.CTkFrame(self)
        button_frame.pack(pady=10, padx=10, fill='x')
        ctk.CTkButton(button_frame, text='Scan PDF', command=self.scan_pdf).pack(side='left', padx=5)
        ctk.CTkButton(button_frame, text='Upload Image', command=self.upload_image).pack(side='left', padx=5)
        ctk.CTkButton(button_frame, text='Export', command=self.export, fg_color="green").pack(side='left', padx=5)
        
        # Status bar
        self.status_label = ctk.CTkLabel(self, text="Ready", text_color="gray")
        self.status_label.pack(pady=5)
        
        # Progress indicator for scanning
        self.progress_label = ctk.CTkLabel(self, text="", text_color="blue")
        self.progress_label.pack(pady=2)
        
        # Main content area - horizontal layout with resizable panels
        main_frame = ctk.CTkFrame(self)
        main_frame.pack(fill='both', expand=True, padx=10, pady=5)
        
        # Use tkinter PanedWindow for true resizable panels
        from tkinter import PanedWindow
        paned = PanedWindow(main_frame, orient='horizontal', sashrelief='raised', sashwidth=4)
        paned.pack(fill='both', expand=True, padx=2, pady=2)
        
        # Left panel - table selection with checkboxes
        left_panel = ctk.CTkFrame(paned, width=180)
        paned.add(left_panel)
        
        ctk.CTkLabel(left_panel, text="Tables:", font=ctk.CTkFont(weight="bold")).pack(anchor='w', padx=5, pady=2)
        self.table_frame = ctk.CTkScrollableFrame(left_panel)
        self.table_frame.pack(fill='both', expand=True, padx=5, pady=5)
        
        # Middle panel - column selection with checkboxes
        mid_panel = ctk.CTkFrame(paned, width=150)
        paned.add(mid_panel)
        
        ctk.CTkLabel(mid_panel, text="Columns:", font=ctk.CTkFont(weight="bold")).pack(anchor='w', padx=5, pady=2)
        self.column_frame = ctk.CTkScrollableFrame(mid_panel)
        self.column_frame.pack(fill='both', expand=True, padx=5, pady=5)
        
        # Right panel - preview and scanned area (vertical paned window)
        right_paned = PanedWindow(paned, orient='vertical', sashrelief='raised', sashwidth=4)
        paned.add(right_paned)
        
        # Preview section (smaller, fixed height)
        preview_frame = ctk.CTkFrame(right_paned, height=250)
        right_paned.add(preview_frame)
        
        ctk.CTkLabel(preview_frame, text="Preview:", font=ctk.CTkFont(weight="bold")).pack(anchor='w', padx=5, pady=2)
        
        self.preview_tree = ttk.Treeview(preview_frame, height=15)
        self.preview_tree.pack(side='left', fill='both', expand=True)
        
        self.preview_scrollbar = ttk.Scrollbar(preview_frame, orient='vertical', command=self.preview_tree.yview)
        self.preview_scrollbar.pack(side='right', fill='y')
        self.preview_tree.configure(yscrollcommand=self.preview_scrollbar.set)
        
        # Page preview section - takes remaining space
        page_preview_frame = ctk.CTkFrame(right_paned)
        right_paned.add(page_preview_frame)
        
        ctk.CTkLabel(page_preview_frame, text="Scanned Area:", font=ctk.CTkFont(weight="bold")).pack(anchor='w', padx=5, pady=2)
        
        # Store reference for dimension calculation
        self.page_preview_canvas = page_preview_frame
        
        # Horizontal scrollbar at the bottom of the preview frame
        self.h_scrollbar = Scrollbar(page_preview_frame, orient='horizontal')
        self.h_scrollbar.pack(side='bottom', fill='x')
        
        # Canvas for page preview with vertical scrollbar
        self.canvas = Canvas(page_preview_frame, bg='white', highlightthickness=0)
        self.canvas.pack(side='left', fill='both', expand=True, padx=5, pady=5)
        
        self.v_scrollbar = Scrollbar(page_preview_frame, orient='vertical', command=self.canvas.yview)
        self.v_scrollbar.pack(side='right', fill='y')
        
        # Configure canvas scrollbars
        self.canvas.configure(yscrollcommand=self.v_scrollbar.set, xscrollcommand=self.h_scrollbar.set)
        self.h_scrollbar.configure(command=self.canvas.xview)
        
        # Frame inside canvas for the image
        self.canvas_frame = ctk.CTkFrame(self.canvas, fg_color='white')
        self.canvas.create_window((0, 0), window=self.canvas_frame, anchor='nw')
        
        # Initialize page preview state
        self.page_img = None
        self.tk_img = None
        self.page_zoom = 1.0
        
        # Bind canvas resize to update page preview
        self.canvas.bind('<Configure>', self.on_canvas_configure)
        
        # Debug log section (at bottom of main window)
        debug_frame = ctk.CTkFrame(self, height=200)
        debug_frame.pack(fill='x', padx=5, pady=5)
        
        ctk.CTkLabel(debug_frame, text="Debug Log:", font=ctk.CTkFont(weight="bold")).pack(anchor='w', padx=5, pady=2)
        self.debug_box = ctk.CTkTextbox(debug_frame, font=("Courier", 10))
        self.debug_box.pack(fill='both', expand=True, padx=5, pady=5)
    
    def setup_logging(self):
        """Redirect Python logging to GUI debug box"""
        handler = GuiLogHandler(self.log)
        handler.setLevel(logging.WARNING)
        logging.getLogger().addHandler(handler)
        logging.getLogger().propagate = False
        
    def log(self, msg):
        self.debug_box.insert('end', msg + '\n')
        self.debug_box.see('end')
        
    def scan_pdf(self):
        f=filedialog.askopenfilename(filetypes=[('PDF Files','*.pdf')])
        if not f:return
        self.current_pdf_path = f  # Store for page preview
        self.status_label.configure(text="Scanning...")
        self.progress_label.configure(text="Trying PDFPlumber...")
        self.update_idletasks()
        
        def do_scan():
            try:
                # Automatic detection: Try all methods
                tables = self.scanner.scan_pdf(f)
                self.after(0, lambda: self.on_scan_complete(tables))
            except Exception as e:
                self.after(0, lambda: self.status_label.configure(text=f"Error: {e}"))
                self.after(0, lambda: self.log(f"Error: {e}"))
                self.after(0, lambda: self.progress_label.configure(text=""))
        
        threading.Thread(target=do_scan, daemon=True).start()
    
    def upload_image(self):
        """Upload an image (screenshot) for manual table selection"""
        from tkinter import filedialog
        f = filedialog.askopenfilename(filetypes=[
            ('Image Files', '*.png *.jpg *.jpeg *.bmp *.tiff'),
            ('PNG Files', '*.png'),
            ('JPEG Files', '*.jpg *.jpeg')
        ])
        if not f:
            return
        
        self.current_image_path = f
        self.status_label.configure(text="Processing image...")
        self.progress_label.configure(text="Running OCR...")
        self.update_idletasks()
        
        def do_ocr():
            try:
                import pytesseract
                from PIL import Image
                
                img = Image.open(f)
                text = pytesseract.image_to_string(img)
                
                self.after(0, lambda: self.on_image_processed(text))
            except Exception as e:
                self.after(0, lambda: self.status_label.configure(text=f"Error: {e}"))
                self.after(0, lambda: self.log(f"OCR error: {e}"))
                self.after(0, lambda: self.progress_label.configure(text=""))
        
        threading.Thread(target=do_ocr, daemon=True).start()
    
    def on_image_processed(self, text):
        """Process OCR text from uploaded image"""
        from core.bom_detector import BOM_KEYWORDS, is_valid_column
        from models.bom_table import BOMTable
        from core.pdf_scanner import score_table
        
        lines = [l.strip() for l in text.split('\n') if l.strip()]
        if len(lines) < 2:
            self.status_label.configure(text="No text found in image")
            self.progress_label.configure(text="")
            return
        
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
            self.status_label.configure(text="No valid BOM table found")
            self.progress_label.configure(text="")
            return
        
        headers = lines[best_header_idx].split()
        if len(headers) < 2:
            self.status_label.configure(text="Could not parse table columns")
            self.progress_label.configure(text="")
            return
        
        valid_header_indices = [i for i, h in enumerate(headers) if is_valid_column(h)]
        if len(valid_header_indices) < 2:
            self.status_label.configure(text="No valid BOM columns found")
            self.progress_label.configure(text="")
            return
        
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
            self.status_label.configure(text="No data rows found")
            self.progress_label.configure(text="")
            return
        
        import pandas as pd
        df = pd.DataFrame(data, columns=headers)
        score = score_table(df)
        
        self.tables = [BOMTable("Uploaded Image Table", 1, score, df)]
        self.current_pdf_path = None  # Clear PDF path
        
        self.on_scan_complete(self.tables)
        self.log(f"Processed image: {len(df)} rows, score={score}")
        self.status_label.configure(text="Image processed successfully")
        self.progress_label.configure(text="")
    
    def on_scan_complete(self, tables):
        self.tables = tables
        self.status_label.configure(text=f"Found {len(self.tables)} tables")
        self.log(f"Found {len(self.tables)} tables")
        
        # Clear existing table checkboxes
        for widget in self.table_frame.winfo_children():
            widget.destroy()
        
        self.table_vars = []
        for i, t in enumerate(self.tables):
            var = ctk.BooleanVar(value=(i == 0))
            self.table_vars.append(var)
            # Handle both PDF tables (with page_number) and image tables
            if hasattr(t, 'page_number') and t.page_number:
                text = f"{t.title} (Page {t.page_number}, Score: {t.score:.1f})"
            else:
                text = f"{t.title} (Image, Score: {t.score:.1f})"
            cb = ctk.CTkCheckBox(
                self.table_frame, 
                text=text,
                variable=var,
                command=lambda idx=i: self.on_table_checkbox_change(idx)
            )
            cb.pack(anchor='w', pady=2)
        
        if self.tables:
            self.update_idletasks()
            self.on_table_checkbox_change(0)
            self.update_idletasks()
            self.update_page_preview()
            self.progress_label.configure(text="")
        else:
            self.progress_label.configure(text="No tables found")
    
    def on_table_checkbox_change(self, idx):
        """Handle table selection via checkbox"""
        # Uncheck other tables
        for i, var in enumerate(self.table_vars):
            if i != idx:
                var.set(False)
        
        self.selected_table_idx = idx
        table = self.tables[idx]
        
        # Populate column checkboxes
        for widget in self.column_frame.winfo_children():
            widget.destroy()
        
        self.column_vars = {}
        for col in table.dataframe.columns:
            var = ctk.BooleanVar(value=True)
            self.column_vars[col] = var
            ctk.CTkCheckBox(self.column_frame, text=str(col), variable=var).pack(anchor='w')
        
        # Update preview table
        for item in self.preview_tree.get_children():
            self.preview_tree.delete(item)
        
        # Set columns with auto-width - use numeric indices
        cols = [str(c) for c in table.dataframe.columns]
        self.preview_tree["columns"] = tuple(range(len(cols)))
        self.preview_tree["show"] = "headings"
        for i, col_name in enumerate(cols):
            self.preview_tree.heading(i, text=col_name)
            # Auto-size columns based on header length
            width = max(len(col_name) * 12, 80)
            self.preview_tree.column(i, width=width, stretch=True)
        
        # Insert ALL data
        for _, row in table.dataframe.iterrows():
            self.preview_tree.insert("", "end", values=[str(v) for v in list(row)])
        
        # Log preview info
        self.log(f"Preview: {len(table.dataframe)} rows, {len(cols)} columns")
        
        # Update page preview
        self.update_page_preview()
    
    def update_page_preview(self):
        """Update the page preview canvas with the selected table highlighted"""
        idx = self.selected_table_idx if hasattr(self, 'selected_table_idx') else 0
        table = self.tables[idx]
        
        try:
            # Handle PDF source
            if self.current_pdf_path:
                doc = fitz.open(self.current_pdf_path)
                page_num = table.page_number - 1
                
                if 0 <= page_num < len(doc):
                    page = doc[page_num]
                    pix = page.get_pixmap(dpi=150)
                    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                doc.close()
            # Handle image source
            elif self.current_image_path:
                img = Image.open(self.current_image_path)
            else:
                return
            
            self.page_img = img
            
            # Clear canvas
            self.canvas.delete("all")
            
            # Get canvas dimensions from the parent container
            canvas_width = self.page_preview_canvas.winfo_width() if hasattr(self, 'page_preview_canvas') else 600
            canvas_height = self.page_preview_canvas.winfo_height() if hasattr(self, 'page_preview_canvas') else 200
            
            # Account for header label and padding
            header_height = 30  # Approximate height for "Scanned Area:" label
            canvas_height = max(canvas_height - header_height - 20, 100)
            
            if canvas_width < 100:
                canvas_width = 600
            
            # Calculate zoom to fill the area
            zoom = max(canvas_width / img.width, canvas_height / img.height)
            new_width = int(img.width * zoom)
            new_height = int(img.height * zoom)
            
            resized_img = img.resize((new_width, new_height), Image.LANCZOS)
            self.tk_img = ImageTk.PhotoImage(resized_img)
            
            self.canvas.config(scrollregion=(0, 0, new_width, new_height))
            self.canvas.create_image(new_width//2, new_height//2, anchor='center', image=self.tk_img)
            
            # Draw highlight if bbox available (only for PDF tables)
            if self.current_pdf_path:
                bbox = getattr(table, 'bbox', None)
                if bbox and len(bbox) == 4:
                    scale = 150 / 72 * zoom
                    x1 = float(bbox[0]) * scale
                    y1 = float(bbox[1]) * scale
                    x2 = float(bbox[2]) * scale
                    y2 = float(bbox[3]) * scale
                    
                    # Clamp coordinates
                    x1 = max(0, min(x1, new_width))
                    y1 = max(0, min(y1, new_height))
                    x2 = max(0, min(x2, new_width))
                    y2 = max(0, min(y2, new_height))
                    
                    # Draw highlight
                    self.canvas.create_rectangle(x1, y1, x2, y2, outline='lime', width=5)
                    self.canvas.create_rectangle(x1, y1, x2, y2, outline='red', width=2)
        except Exception as ex:
            self.log(f"Page preview error: {ex}")
    
    def on_canvas_configure(self, event):
        """Handle canvas resize - update page preview"""
        if self.page_img:
            self.update_page_preview()
    
    def export(self):
        if not self.tables:
            messagebox.showwarning("No Table", "Please scan a PDF or upload an image first.")
            return
        
        # Find selected table
        selected_idx = None
        for i, var in enumerate(self.table_vars):
            if var.get():
                selected_idx = i
                break
        
        if selected_idx is None:
            messagebox.showwarning("No Table", "Please select a table.")
            return
        
        # Get selected columns
        cols = [col for col, var in self.column_vars.items() if var.get()]
        if not cols:
            messagebox.showwarning("No Columns", "Please select columns to export.")
            return
        
        fn=filedialog.asksaveasfilename(defaultextension='.xlsx')
        if not fn:return
        self.exporter.export(self.tables[selected_idx], cols, fn)
        messagebox.showinfo("Export Complete", f"Successfully exported to {fn}")
