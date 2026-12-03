import customtkinter as ctk
from tkinter import filedialog, messagebox, ttk, Canvas, Scrollbar
import threading
import logging
import pandas as pd
import pymupdf as fitz  # PyMuPDF (fitz is the common alias)
from core.pdf_scanner import PDFScanner
from core.excel_exporter import ExcelExporter
from core.ocr_processor import OCRProcessor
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
        self.title('PDF Parts List Extractor')
        self.geometry('1920x1080')  # 20% larger than default
        self.scanner=PDFScanner(use_ocr_fallback=False)
        self.exporter=ExcelExporter()
        self.tables=[]
        self.selected_table_idx = 0
        self.table_vars = []  # Store BooleanVars for tables
        self.column_vars = {}  # Store BooleanVars for columns
        self.current_pdf_path = None
        self.manual_scan_bbox = None
        self.manual_scan_page = None
        
        # OCR status
        self.ocr_available = self._check_ocr_availability()
        
        # Setup logging to GUI
        self.setup_logging()
        
        # Top button row
        button_frame = ctk.CTkFrame(self)
        button_frame.pack(pady=10, padx=10, fill='x')
        ctk.CTkButton(button_frame, text='Scan PDF', command=self.scan_pdf).pack(side='left', padx=5)
        self.manual_scan_btn = ctk.CTkButton(button_frame, text='Manual Scan', command=self.open_manual_scan)
        self.manual_scan_btn.pack(side='left', padx=5)
        ctk.CTkButton(button_frame, text='Export', command=self.export, fg_color="green").pack(side='left', padx=5)
        
        # OCR toggle checkbox
        self.ocr_var = ctk.BooleanVar(value=False)
        self.ocr_checkbox = ctk.CTkCheckBox(
            button_frame, 
            text='Enable OCR Fallback', 
            variable=self.ocr_var
        )
        self.ocr_checkbox.pack(side='left', padx=10)
        if not self.ocr_available:
            self.ocr_checkbox.configure(state='disabled', text='Enable OCR Fallback (Not Available)')
        else:
            self.ocr_checkbox.configure(text='Enable OCR Fallback (Scanned PDFs)')
        
        # Status bar (centered)
        self.status_label = ctk.CTkLabel(self, text="Ready", text_color="gray")
        self.status_label.pack(pady=2)
        
        # Progress bar frame (centered)
        progress_frame = ctk.CTkFrame(self)
        progress_frame.pack(pady=2)
        
        self.progress_bar = ctk.CTkProgressBar(progress_frame, width=400)
        self.progress_bar.pack(side='left')
        self.progress_bar.set(0)
        self.progress_bar.pack_forget()  # Hidden initially
        
        # Progress indicator for scanning (centered, white text)
        self.progress_label = ctk.CTkLabel(self, text="", text_color="white")
        self.progress_label.pack(pady=2)
        
        # Main content area - horizontal layout with resizable panels
        main_frame = ctk.CTkFrame(self)
        main_frame.pack(fill='both', expand=True, padx=10, pady=5)
        
        # Use tkinter PanedWindow for true resizable panels
        from tkinter import PanedWindow
        paned = PanedWindow(main_frame, orient='horizontal', sashrelief='raised', sashwidth=4)
        paned.pack(fill='both', expand=True, padx=2, pady=2)
        
        # Left panel - table selection with checkboxes (vertical paned window)
        left_paned = PanedWindow(paned, orient='vertical', sashrelief='raised', sashwidth=4)
        paned.add(left_paned)
        
        # Tables section
        tables_panel = ctk.CTkFrame(left_paned, width=180)
        left_paned.add(tables_panel)
        
        ctk.CTkLabel(tables_panel, text="Tables:", font=ctk.CTkFont(weight="bold")).pack(anchor='w', padx=5, pady=2)
        self.table_frame = ctk.CTkScrollableFrame(tables_panel)
        self.table_frame.pack(fill='both', expand=True, padx=5, pady=5)
        
        self.table_info_label = ctk.CTkLabel(
            tables_panel,
            text="Page: -\nRows: -\nColumns: -\nScore: -",
            justify="left",
        )
        self.table_info_label.pack(anchor='w', padx=5, pady=8)
        
        # Debug log section (left side, below tables)
        debug_frame = ctk.CTkFrame(left_paned, height=200)
        left_paned.add(debug_frame)
        
        ctk.CTkLabel(debug_frame, text="Debug Log:", font=ctk.CTkFont(weight="bold")).pack(anchor='w', padx=5, pady=2)
        self.debug_box = ctk.CTkTextbox(debug_frame, font=("Courier", 10))
        self.debug_box.pack(fill='both', expand=True, padx=5, pady=5)
        
        # Middle panel - column selection with checkboxes
        mid_panel = ctk.CTkFrame(paned, width=150)
        paned.add(mid_panel)
        
        ctk.CTkLabel(mid_panel, text="Columns:", font=ctk.CTkFont(weight="bold")).pack(anchor='w', padx=5, pady=2)
        self.column_frame = ctk.CTkScrollableFrame(mid_panel)
        self.column_frame.pack(fill='both', expand=True, padx=5, pady=5)
        
        # Right panel - preview and scanned area (vertical paned window)
        right_paned = PanedWindow(paned, orient='vertical', sashrelief='raised', sashwidth=4)
        paned.add(right_paned)
        
        # Preview section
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
        
        ctk.CTkLabel(page_preview_frame, text="PDF Preview:", font=ctk.CTkFont(weight="bold")).pack(anchor='w', padx=5, pady=2)
        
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
        
        # Drawing state for area selection
        self.drawing_mode = False
        self.draw_start_x = 0
        self.draw_start_y = 0
        self.draw_rect_id = None
        self.selection_bbox = None  # (x1, y1, x2, y2) in PDF points
        
        # Bind canvas resize to update page preview
        self.canvas.bind('<Configure>', self.on_canvas_configure)
        
        # Bind mouse events for drawing
        self.canvas.bind('<ButtonPress-1>', self.on_canvas_click)
        self.canvas.bind('<B1-Motion>', self.on_canvas_drag)
        self.canvas.bind('<ButtonRelease-1>', self.on_canvas_release)
    
    def setup_logging(self):
        """Redirect Python logging to GUI debug box"""
        handler = GuiLogHandler(self.log)
        handler.setLevel(logging.INFO)
        logging.getLogger().addHandler(handler)
        logging.getLogger().propagate = False
        
        # Bind Enter key to confirm area selection
        self.bind('<Return>', self.on_enter_key)
        self.bind('<KP_Enter>', self.on_enter_key)
    
    def on_enter_key(self, event):
        """Handle Enter key press for area selection confirmation."""
        if self.drawing_mode:
            self.do_scan_area()
        return "break"
        
    def _check_ocr_availability(self) -> bool:
        """Check if Tesseract OCR is available."""
        try:
            ocr = OCRProcessor()
            return ocr.is_available()
        except Exception:
            return False
        
    def log(self, msg):
        self.debug_box.insert('end', msg + '\n')
        self.debug_box.see('end')
    
    def start_area_scan(self):
        """Start manual area selection mode."""
        if not self.current_pdf_path:
            messagebox.showwarning("No PDF", "Please scan a PDF first to enable area selection.")
            return
        
        if not self.tk_img:
            messagebox.showwarning("No Preview", "No page preview available. Please scan a PDF first.")
            return
        
        # Enter drawing mode
        self.drawing_mode = True
        self.selection_bbox = None
        self.draw_rect_id = None
        self.canvas.configure(cursor='crosshair')
        self.log("Draw a box around the parts list area, then press Enter to scan")
    
    def open_manual_scan(self):
        """Open the manual scan popup window."""
        if not self.current_pdf_path:
            messagebox.showwarning("No PDF", "Please scan a PDF first.")
            return
        self.manual_scan_popup = ManualScanPopup(self)
        self.manual_scan_popup.show()
    
    def on_canvas_click(self, event):
        """Handle mouse click for drawing."""
        if not self.drawing_mode:
            return
        self.draw_start_x = self.canvas.canvasx(event.x)
        self.draw_start_y = self.canvas.canvasy(event.y)
    
    def on_canvas_drag(self, event):
        """Handle mouse drag for drawing."""
        if not self.drawing_mode:
            return
        
        # Remove existing rectangle
        if self.draw_rect_id:
            self.canvas.delete(self.draw_rect_id)
        
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        
        # Draw new rectangle
        self.draw_rect_id = self.canvas.create_rectangle(
            self.draw_start_x, self.draw_start_y, x, y,
            outline='red', width=2, fill='', stipple='gray25'
        )
    
    def on_canvas_release(self, event):
        """Handle mouse release - check for Enter key to confirm."""
        if not self.drawing_mode:
            return
        
        # Only process if we have a valid rectangle
        current_x = self.canvas.canvasx(event.x)
        current_y = self.canvas.canvasy(event.y)
        
        if self.draw_rect_id and (self.draw_start_x != current_x or self.draw_start_y != current_y):
            # Calculate the selection bbox in canvas coordinates
            x1 = min(self.draw_start_x, current_x)
            y1 = min(self.draw_start_y, current_y)
            x2 = max(self.draw_start_x, current_x)
            y2 = max(self.draw_start_y, current_y)
            
            # Store the selection
            self.selection_bbox = (x1, y1, x2, y2)
            self.log(f"Area selected: ({x1:.0f}, {y1:.0f}) to ({x2:.0f}, {y2:.0f})")
    
    def cancel_area_scan(self):
        """Cancel area selection mode."""
        self.drawing_mode = False
        self.selection_bbox = None
        if self.draw_rect_id:
            try:
                self.canvas.delete(self.draw_rect_id)
            except:
                pass
            self.draw_rect_id = None
        try:
            self.canvas.configure(cursor='arrow')
        except:
            pass
        
    def scan_pdf(self):
        f=filedialog.askopenfilename(filetypes=[('PDF Files','*.pdf')])
        if not f:return
        self.current_pdf_path = f  # Store for page preview
        self.manual_scan_bbox = None
        self.manual_scan_page = None
        
        # Reset drawing mode (safely)
        self.drawing_mode = False
        self.selection_bbox = None
        if self.draw_rect_id:
            try:
                self.canvas.delete(self.draw_rect_id)
            except:
                pass
            self.draw_rect_id = None
        
        # Update scanner OCR setting based on checkbox
        use_ocr = self.ocr_var.get() if self.ocr_available else False
        self.scanner = PDFScanner(use_ocr_fallback=use_ocr)
        
        # Log OCR status
        if use_ocr:
            self.log("OCR fallback: ENABLED (scanned PDFs supported)")
        else:
            self.log("OCR fallback: DISABLED")
        
        self.status_label.configure(text="Scanning...")
        self.progress_bar.pack()  # Show progress bar
        self.progress_bar.set(0)
        self.update_idletasks()
        
        def update_progress(value, status=""):
            self.progress_bar.set(value / 100)
            if status:
                self.progress_label.configure(text=status)
            self.update_idletasks()
        
        def do_scan():
            try:
                tables = self.scanner.scan_pdf(f, progress_callback=update_progress)
                self.after(0, lambda: self.on_scan_complete(tables))
            except Exception as e:
                self.after(0, lambda: self.status_label.configure(text=f"Error: {e}"))
                self.after(0, lambda: self.log(f"Error: {e}"))
                self.after(0, lambda: self.progress_bar.pack_forget())
        
        threading.Thread(target=do_scan, daemon=True).start()
    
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
            text = f"{t.title} (Page {t.page_number}, Score: {t.score:.1f})"
            cb = ctk.CTkCheckBox(
                self.table_frame, 
                text=text,
                variable=var,
                command=lambda idx=i: self.on_table_checkbox_change(idx)
            )
            cb.pack(anchor='w', pady=2)
        
        if self.tables:
            self.update_idletasks()
            # Auto-select the highest-scoring table
            best_idx = max(range(len(self.tables)), key=lambda i: self.tables[i].score)
            self.on_table_checkbox_change(best_idx)
            self.update_idletasks()
            self.update_page_preview()
            self.progress_label.configure(text="")
            self.progress_bar.pack_forget()  # Hide progress bar
        else:
            self.progress_label.configure(text="No tables found")
            self.progress_bar.pack_forget()  # Hide progress bar
    
    def on_table_checkbox_change(self, idx):
        """Handle table selection via checkbox"""
        if not self.tables or idx >= len(self.tables):
            return
        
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
        self.table_info_label.configure(
            text=(
                f"Page: {table.page_number}\n"
                f"Rows: {len(table.dataframe)}\n"
                f"Columns: {len(table.dataframe.columns)}\n"
                f"Score: {table.score:.1f}"
            )
        )
        
        # Update page preview
        self.update_page_preview()
    
    def update_page_preview(self):
        """Update the page preview canvas with the selected table highlighted"""
        if not self.tables and not self.manual_scan_bbox:
            return
        table = None
        if self.tables:
            idx = self.selected_table_idx if hasattr(self, 'selected_table_idx') else 0
            if idx >= len(self.tables):
                idx = 0
            table = self.tables[idx]
        
        try:
            if not self.current_pdf_path:
                return
            doc = fitz.open(self.current_pdf_path)
            page_number = (
                self.manual_scan_page
                if self.manual_scan_bbox and self.manual_scan_page
                else table.page_number
            )
            page_num = page_number - 1
            if not 0 <= page_num < len(doc):
                doc.close()
                return
            page = doc[page_num]
            pix = page.get_pixmap(dpi=150)
            page_width_points = float(page.rect.width)
            page_height_points = float(page.rect.height)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            doc.close()
            
            self.page_img = img
            
            # Clear canvas
            self.canvas.delete("all")
            
            # Get canvas dimensions from the parent container
            canvas_width = self.page_preview_canvas.winfo_width() if hasattr(self, 'page_preview_canvas') else 600
            canvas_height = self.page_preview_canvas.winfo_height() if hasattr(self, 'page_preview_canvas') else 200
            
            header_height = 30
            canvas_height = max(canvas_height - header_height - 20, 100)
            
            if canvas_width < 100:
                canvas_width = 600
            
            zoom = max(canvas_width / img.width, canvas_height / img.height)
            new_width = int(img.width * zoom)
            new_height = int(img.height * zoom)
            
            resized_img = img.resize((new_width, new_height), Image.LANCZOS)
            self.tk_img = ImageTk.PhotoImage(resized_img)
            
            self.canvas.config(scrollregion=(0, 0, new_width, new_height))
            self.canvas.create_image(new_width//2, new_height//2, anchor='center', image=self.tk_img)
            
            if self.manual_scan_bbox and self.manual_scan_page == page_number:
                x1, y1, x2, y2 = self.manual_scan_bbox
                py1 = page_height_points - max(y1, y2)
                py2 = page_height_points - min(y1, y2)
                label = "MANUAL SCAN AREA"
            else:
                bbox = getattr(table, "bbox", None) if table else None
                if not bbox or len(bbox) != 4:
                    return
                x1, y1, x2, y2 = (float(value) for value in bbox)
                if getattr(table, "bbox_origin", "top-left") == "bottom-left":
                    py1 = page_height_points - max(y1, y2)
                    py2 = page_height_points - min(y1, y2)
                else:
                    py1 = y1
                    py2 = y2
                label = "PARTS LIST DETECTED"

            scale_x = new_width / page_width_points
            scale_y = new_height / page_height_points
            rx1 = max(0, min(new_width, min(x1, x2) * scale_x))
            rx2 = max(0, min(new_width, max(x1, x2) * scale_x))
            ry1 = max(0, min(new_height, min(py1, py2) * scale_y))
            ry2 = max(0, min(new_height, max(py1, py2) * scale_y))

            self.canvas.create_rectangle(
                rx1, ry1, rx2, ry2,
                outline="red",
                width=4,
                fill="#ff0000",
                stipple="gray25",
            )
            label_y = max(0, ry1 - 22)
            self.canvas.create_rectangle(
                rx1, label_y, rx1 + 190, label_y + 22,
                fill="red",
                outline="red",
            )
            self.canvas.create_text(
                rx1 + 95,
                label_y + 11,
                text=label,
                fill="white",
                font=("Arial", 10, "bold"),
            )
        except Exception as ex:
            self.log(f"Page preview error: {ex}")
    
    def on_canvas_configure(self, event):
        """Handle canvas resize - update page preview"""
        if self.page_img:
            self.update_page_preview()
    
    def export(self):
        if not self.tables:
            messagebox.showwarning("No Table", "Please scan a PDF first.")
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
    
    def do_scan_area(self):
        """Perform the actual area scan."""
        if not self.selection_bbox:
            messagebox.showwarning("No Selection", "Please draw a selection box first.")
            return
        
        if not self.current_pdf_path:
            messagebox.showwarning("No PDF", "Please scan a PDF first.")
            return
        
        # Get current page
        if self.tables:
            idx = self.selected_table_idx if 0 <= self.selected_table_idx < len(self.tables) else 0
            page_number = self.tables[idx].page_number
        else:
            page_number = 1
        
        # Reset drawing state
        canvas_bbox = self.selection_bbox  # Save before resetting
        self.drawing_mode = False
        self.selection_bbox = None
        if self.draw_rect_id:
            try:
                self.canvas.delete(self.draw_rect_id)
            except:
                pass
            self.draw_rect_id = None
        try:
            self.canvas.configure(cursor='arrow')
        except:
            pass
        try:
            if self.scan_area_btn:
                self.scan_area_btn.configure(fg_color="default")
        except:
            pass
        
        # Get the page dimensions and scaling
        try:
            doc = fitz.open(self.current_pdf_path)
            page = doc[page_number - 1]
            page_width = page.rect.width
            page_height = page.rect.height
            doc.close()
        except Exception:
            page_width = 612
            page_height = 792
        
        # Get image dimensions from the preview
        if self.tk_img:
            img_width = self.tk_img.width()
            img_height = self.tk_img.height()
        else:
            messagebox.showwarning("No Preview", "No page preview available.")
            return
        
        # Calculate scaling factors
        # The image is centered in the canvas
        canvas_width = self.canvas.winfo_width()
        canvas_height = self.canvas.winfo_height()
        
        # Get the actual displayed position of the image
        # The image is created at new_width//2, new_height//2 in the canvas
        scale_x = page_width / img_width
        scale_y = page_height / img_height
        
        # Convert canvas coordinates to PDF coordinates
        # Canvas: y=0 at top, PDF: y=0 at bottom
        # Need to flip y coordinates
        canvas_x1, canvas_y1, canvas_x2, canvas_y2 = canvas_bbox
        
        pdf_x1 = (canvas_x1 / img_width) * page_width
        pdf_x2 = (canvas_x2 / img_width) * page_width
        
        # Flip y coordinates: canvas y=0 becomes PDF y=page_height
        pdf_y1 = page_height - (canvas_y2 / img_height) * page_height
        pdf_y2 = page_height - (canvas_y1 / img_height) * page_height
        
        # Ensure proper ordering (x1 < x2, y1 < y2)
        pdf_bbox = (min(pdf_x1, pdf_x2), min(pdf_y1, pdf_y2), max(pdf_x1, pdf_x2), max(pdf_y1, pdf_y2))
        self.manual_scan_bbox = pdf_bbox
        self.manual_scan_page = page_number
        
        self.log(f"Scanning area: Page {page_number}, BBox: {pdf_bbox}")
        
        self.status_label.configure(text="Scanning area...")
        self.progress_bar.pack()
        self.progress_bar.set(0)
        self.update_idletasks()
        
        def update_progress(value, status=""):
            self.progress_bar.set(value / 100)
            if status:
                self.progress_label.configure(text=status)
            self.update_idletasks()
        
        def run_scan():
            try:
                tables = self.scanner.scan_area(
                    self.current_pdf_path, 
                    page_number, 
                    pdf_bbox,
                    progress_callback=update_progress
                )
                self.after(0, lambda: self.on_area_scan_complete(tables))
            except Exception as e:
                self.after(0, lambda: self.status_label.configure(text=f"Error: {e}"))
                self.after(0, lambda: self.log(f"Error: {e}"))
                self.after(0, lambda: self.progress_bar.pack_forget())
        
        threading.Thread(target=run_scan, daemon=True).start()
    
    def on_area_scan_complete(self, tables):
        """Handle area scan completion."""
        self.tables = tables
        self.status_label.configure(text=f"Found {len(self.tables)} tables in selected area")
        self.log(f"Found {len(self.tables)} tables in selected area")
        
        # Clear existing table checkboxes
        for widget in self.table_frame.winfo_children():
            widget.destroy()
        
        self.table_vars = []
        for i, t in enumerate(self.tables):
            var = ctk.BooleanVar(value=(i == 0))
            self.table_vars.append(var)
            text = f"{t.title} (Page {t.page_number}, Score: {t.score:.1f})"
            cb = ctk.CTkCheckBox(
                self.table_frame, 
                text=text,
                variable=var,
                command=lambda idx=i: self.on_table_checkbox_change(idx)
            )
            cb.pack(anchor='w', pady=2)
        
        if self.tables:
            self.update_idletasks()
            best_idx = max(range(len(self.tables)), key=lambda i: self.tables[i].score)
            self.on_table_checkbox_change(best_idx)
            self.update_idletasks()
            self.update_page_preview()
            self.progress_label.configure(text="")
            self.progress_bar.pack_forget()
        else:
            for item in self.preview_tree.get_children():
                self.preview_tree.delete(item)
            for widget in self.column_frame.winfo_children():
                widget.destroy()
            self.column_vars = {}
            self.table_info_label.configure(text="No table selected")
            self.progress_label.configure(text="No tables found in selected area")
            self.progress_bar.pack_forget()
            self.update_page_preview()


class ManualScanPopup(ctk.CTkToplevel):
    """Popup window for manual area selection on PDF pages."""
    
    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        self.pdf_path = parent.current_pdf_path
        self.current_page = 1
        self.total_pages = 0
        self.selection_bbox = None
        self.draw_rect_id = None
        self.draw_start_x = 0
        self.draw_start_y = 0
        self._canvas_configured = False
        
        self.title("Manual Scan - Select Area")
        self.geometry("1024x768")
        
        # Get total pages
        try:
            doc = fitz.open(self.pdf_path)
            self.total_pages = len(doc)
            doc.close()
        except:
            self.total_pages = 1
        
        self.setup_ui()
        # Don't load page here - wait until window is shown
    
    def show(self):
        """Display the popup window."""
        try:
            self.transient(self.parent)
            self.focus_set()
            self.lift()
            self.attributes('-topmost', True)
            self.after(100, lambda: self.attributes('-topmost', False))
            self.update()
            self.update_idletasks()
            # Set initial size
            self.geometry("1024x768")
            # Allow resizing
            self.resizable(True, True)
            # Load the first page after window is ready
            self.load_page(1)
            # Focus the canvas for mouse events
            self.after(100, lambda: self.canvas.focus_set())
        except Exception as e:
            self.parent.log(f"Error opening Manual Scan: {e}")
    
    def setup_ui(self):
        """Set up the popup UI."""
        # Top control bar
        control_frame = ctk.CTkFrame(self)
        control_frame.pack(side='top', fill='x')
        
        self.page_label = ctk.CTkLabel(control_frame, text="Page 1 of 1")
        self.page_label.pack(side='left', padx=10)
        
        ctk.CTkButton(control_frame, text="Previous", command=self.prev_page).pack(side='left', padx=5)
        ctk.CTkButton(control_frame, text="Next", command=self.next_page).pack(side='left', padx=5)
        
        self.scan_btn = ctk.CTkButton(control_frame, text="Scan This Area", command=self.scan_area)
        self.scan_btn.pack(side='right', padx=10)
        
        # Canvas for PDF preview - fill entire remaining space
        self.canvas = Canvas(self, bg='white', highlightthickness=0)
        self.canvas.pack(side='top', fill='both', expand=True)
        
        # Bind mouse events for drawing
        self.canvas.bind('<ButtonPress-1>', self.on_canvas_click)
        self.canvas.bind('<B1-Motion>', self.on_canvas_drag)
        self.canvas.bind('<ButtonRelease-1>', self.on_canvas_release)
        
        # Bind canvas resize to update image
        self.canvas.bind('<Configure>', self.on_canvas_configure)
    
    def load_page(self, page_num):
        """Load a specific page of the PDF."""
        self.current_page = page_num
        self.page_label.configure(text=f"Page {page_num} of {self.total_pages}")
        
        try:
            doc = fitz.open(self.pdf_path)
            page = doc[page_num - 1]
            pix = page.get_pixmap(dpi=150)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            doc.close()
            
            self.page_img = img
            
            # Get canvas dimensions
            canvas_width = max(self.canvas.winfo_width(), 200)
            canvas_height = max(self.canvas.winfo_height(), 200)
            
            # Calculate zoom to fit (with small margin)
            margin = 20
            zoom = min((canvas_width - margin) / img.width, (canvas_height - margin) / img.height)
            new_width = int(img.width * zoom)
            new_height = int(img.height * zoom)
            
            resized_img = img.resize((new_width, new_height), Image.LANCZOS)
            self.tk_img = ImageTk.PhotoImage(resized_img)
            
            # Clear and redraw canvas
            self.canvas.delete("all")
            self.canvas.config(scrollregion=(0, 0, new_width, new_height))
            self.canvas.create_image(new_width//2, new_height//2, anchor='center', image=self.tk_img)
            
            # Reset selection
            self.reset_selection()
            
        except Exception as e:
            self.parent.log(f"Error loading page {page_num}: {e}")
    
    def reset_selection(self):
        """Reset the selection rectangle."""
        self.selection_bbox = None
        self.draw_rect_id = None
        self.draw_start_x = 0
        self.draw_start_y = 0
        try:
            self.canvas.delete("selection_rect")
        except:
            pass
    
    def prev_page(self):
        """Go to previous page."""
        if self.current_page > 1:
            self.load_page(self.current_page - 1)
    
    def next_page(self):
        """Go to next page."""
        if self.current_page < self.total_pages:
            self.load_page(self.current_page + 1)
    
    def on_canvas_click(self, event):
        """Handle mouse click for drawing."""
        # Convert event coordinates to canvas coordinates
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        self.draw_start_x = x
        self.draw_start_y = y
    
    def on_canvas_drag(self, event):
        """Handle mouse drag for drawing."""
        # Convert event coordinates to canvas coordinates
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        
        if self.draw_rect_id:
            self.canvas.delete(self.draw_rect_id)
        
        self.draw_rect_id = self.canvas.create_rectangle(
            self.draw_start_x, self.draw_start_y, x, y,
            outline='red', width=2, fill='', tags="selection_rect"
        )
    
    def on_canvas_release(self, event):
        """Handle mouse release."""
        current_x = self.canvas.canvasx(event.x)
        current_y = self.canvas.canvasy(event.y)
        
        if self.draw_rect_id and (self.draw_start_x != current_x or self.draw_start_y != current_y):
            x1 = min(self.draw_start_x, current_x)
            y1 = min(self.draw_start_y, current_y)
            x2 = max(self.draw_start_x, current_x)
            y2 = max(self.draw_start_y, current_y)
            
            self.selection_bbox = (x1, y1, x2, y2)
    
    def on_canvas_configure(self, event):
        """Handle canvas resize."""
        # Don't reconfigure if image isn't loaded
        if not hasattr(self, 'page_img') or not self.page_img:
            return
        
        # Get current canvas dimensions
        canvas_width = self.canvas.winfo_width()
        canvas_height = self.canvas.winfo_height()
        
        # Skip if dimensions are too small or unchanged
        if canvas_width < 50 or canvas_height < 50:
            return
        
        # Preserve selection rectangle
        saved_bbox = self.selection_bbox
        saved_rect_id = self.draw_rect_id
        
        self.canvas.delete("all")
        
        # Recreate the image
        img = self.page_img
        margin = 20
        zoom = min((canvas_width - margin) / img.width, (canvas_height - margin) / img.height)
        new_width = int(img.width * zoom)
        new_height = int(img.height * zoom)
        
        resized_img = img.resize((new_width, new_height), Image.LANCZOS)
        self.tk_img = ImageTk.PhotoImage(resized_img)
        
        self.canvas.config(scrollregion=(0, 0, new_width, new_height))
        # Create image first
        self.canvas.create_image(new_width//2, new_height//2, anchor='center', image=self.tk_img)
        
        # Restore selection rectangle if it exists - draw it on top
        if saved_bbox and saved_rect_id:
            x1, y1, x2, y2 = saved_bbox
            # Scale the coordinates
            scale = new_width / img.width
            new_x1 = x1 * scale
            new_y1 = y1 * scale
            new_x2 = x2 * scale
            new_y2 = y2 * scale
            self.draw_rect_id = self.canvas.create_rectangle(
                new_x1, new_y1, new_x2, new_y2,
                outline='red', width=2, fill='', tags="selection_rect"
            )
            # Raise the rectangle to ensure it's visible
            self.canvas.tag_raise("selection_rect")
    
    def scan_area(self):
        """Scan the selected area."""
        if not self.selection_bbox:
            messagebox.showwarning("No Selection", "Please draw a selection box first.")
            return
        
        if not self.parent.current_pdf_path:
            messagebox.showwarning("No PDF", "No PDF loaded.")
            return
        
        # Get image dimensions
        if not self.tk_img:
            messagebox.showwarning("No Image", "No page image loaded.")
            return
        
        img_width = self.tk_img.width()
        img_height = self.tk_img.height()
        
        # Get page dimensions
        try:
            doc = fitz.open(self.pdf_path)
            page = doc[self.current_page - 1]
            page_width = page.rect.width
            page_height = page.rect.height
            doc.close()
        except:
            page_width = 612
            page_height = 792
        
        # Convert canvas coordinates to PDF coordinates
        # Canvas: y=0 at top, PDF: y=0 at bottom
        # Need to flip y coordinates
        canvas_x1, canvas_y1, canvas_x2, canvas_y2 = self.selection_bbox
        
        pdf_x1 = (canvas_x1 / img_width) * page_width
        pdf_x2 = (canvas_x2 / img_width) * page_width
        
        # Flip y coordinates: canvas y=0 becomes PDF y=page_height
        pdf_y1 = page_height - (canvas_y2 / img_height) * page_height
        pdf_y2 = page_height - (canvas_y1 / img_height) * page_height
        
        pdf_bbox = (min(pdf_x1, pdf_x2), min(pdf_y1, pdf_y2), max(pdf_x1, pdf_x2), max(pdf_y1, pdf_y2))
        
        self.parent.log(f"Manual scan: Page {self.current_page}, BBox: {pdf_bbox}")
        self.parent.manual_scan_bbox = pdf_bbox
        self.parent.manual_scan_page = self.current_page
        
        # Close popup
        self.destroy()
        
        # Perform the scan
        self.parent.status_label.configure(text="Scanning area...")
        self.parent.progress_bar.pack()
        self.parent.progress_bar.set(0)
        self.parent.update_idletasks()
        
        def update_progress(value, status=""):
            self.parent.progress_bar.set(value / 100)
            if status:
                self.parent.progress_label.configure(text=status)
            self.parent.update_idletasks()
        
        def run_scan():
            try:
                tables = self.parent.scanner.scan_area(
                    self.pdf_path,
                    self.current_page,
                    pdf_bbox,
                    progress_callback=update_progress
                )
                self.parent.after(0, lambda: self.parent.on_area_scan_complete(tables))
            except Exception as e:
                self.parent.after(0, lambda: self.parent.status_label.configure(text=f"Error: {e}"))
                self.parent.after(0, lambda: self.parent.log(f"Error: {e}"))
                self.parent.after(0, lambda: self.parent.progress_bar.pack_forget())
        
        import threading
        threading.Thread(target=run_scan, daemon=True).start()
