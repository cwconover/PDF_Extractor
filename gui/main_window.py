import customtkinter as ctk
from tkinter import filedialog, messagebox, ttk, Canvas, Scrollbar
import threading
import logging
import pandas as pd
import pymupdf as fitz  # PyMuPDF (fitz is the common alias)
from core.pdf_scanner import PDFScanner
from core.excel_exporter import ExcelExporter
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
        self.title('RTX PDF Parts List Extractor')
        self.geometry('1920x1080')  # 20% larger than default
        self.scanner=PDFScanner()
        self.exporter=ExcelExporter()
        self.tables=[]
        self.selected_table_idx = 0
        self.table_vars = []  # Store BooleanVars for tables
        self.column_vars = {}  # Store BooleanVars for columns
        self.current_pdf_path = None
        
        # Setup logging to GUI
        self.setup_logging()
        
        # Top button row
        button_frame = ctk.CTkFrame(self)
        button_frame.pack(pady=10, padx=10, fill='x')
        ctk.CTkButton(button_frame, text='Scan PDF', command=self.scan_pdf).pack(side='left', padx=5)
        ctk.CTkButton(button_frame, text='Export', command=self.export, fg_color="green").pack(side='left', padx=5)
        
<<<<<<< HEAD
        # Status bar
        self.status_label = ctk.CTkLabel(self, text="Ready", text_color="gray")
        self.status_label.pack(pady=5)
        
        # Progress indicator for scanning
        self.progress_label = ctk.CTkLabel(self, text="", text_color="blue")
=======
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
>>>>>>> c23bb47 (Poolside Fixes)
        self.progress_label.pack(pady=2)
        
        # Main content area - horizontal layout with resizable panels
        main_frame = ctk.CTkFrame(self)
        main_frame.pack(fill='both', expand=True, padx=10, pady=5)
        
        # Use tkinter PanedWindow for true resizable panels
        from tkinter import PanedWindow
        paned = PanedWindow(main_frame, orient='horizontal', sashrelief='raised', sashwidth=4)
        paned.pack(fill='both', expand=True, padx=2, pady=2)
        
<<<<<<< HEAD
        # Left panel - table selection with checkboxes
        left_panel = ctk.CTkFrame(paned, width=180)
        paned.add(left_panel)
        
        ctk.CTkLabel(left_panel, text="Tables:", font=ctk.CTkFont(weight="bold")).pack(anchor='w', padx=5, pady=2)
        self.table_frame = ctk.CTkScrollableFrame(left_panel)
        self.table_frame.pack(fill='both', expand=True, padx=5, pady=5)
        
=======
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
        
>>>>>>> c23bb47 (Poolside Fixes)
        # Middle panel - column selection with checkboxes
        mid_panel = ctk.CTkFrame(paned, width=150)
        paned.add(mid_panel)
        
        ctk.CTkLabel(mid_panel, text="Columns:", font=ctk.CTkFont(weight="bold")).pack(anchor='w', padx=5, pady=2)
        self.column_frame = ctk.CTkScrollableFrame(mid_panel)
        self.column_frame.pack(fill='both', expand=True, padx=5, pady=5)
        
        # Right panel - preview and scanned area (vertical paned window)
        right_paned = PanedWindow(paned, orient='vertical', sashrelief='raised', sashwidth=4)
        paned.add(right_paned)
        
<<<<<<< HEAD
        # Preview section (smaller, fixed height)
=======
        # Preview section
>>>>>>> c23bb47 (Poolside Fixes)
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
<<<<<<< HEAD
        self.table_info_label = ctk.CTkLabel(
            left_panel,
            text="Page: -\nRows: -\nColumns: -\nScore: -",
            justify="left",
        )
        self.table_info_label.pack(anchor='w', padx=5, pady=8)
=======
>>>>>>> c23bb47 (Poolside Fixes)
        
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
<<<<<<< HEAD
        
        # Debug log section (at bottom of main window)
        debug_frame = ctk.CTkFrame(self, height=200)
        debug_frame.pack(fill='x', padx=5, pady=5)
        
        ctk.CTkLabel(debug_frame, text="Debug Log:", font=ctk.CTkFont(weight="bold")).pack(anchor='w', padx=5, pady=2)
        self.debug_box = ctk.CTkTextbox(debug_frame, font=("Courier", 10))
        self.debug_box.pack(fill='both', expand=True, padx=5, pady=5)
=======
>>>>>>> c23bb47 (Poolside Fixes)
    
    def setup_logging(self):
        """Redirect Python logging to GUI debug box"""
        handler = GuiLogHandler(self.log)
        handler.setLevel(logging.INFO)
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
<<<<<<< HEAD
        self.progress_label.configure(text="Scanning PDF...")
        self.update_idletasks()
        
        def do_scan():
            try:
                # Automatic detection: Try all methods
                tables = self.scanner.scan_pdf(f)
=======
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
>>>>>>> c23bb47 (Poolside Fixes)
                self.after(0, lambda: self.on_scan_complete(tables))
            except Exception as e:
                self.after(0, lambda: self.status_label.configure(text=f"Error: {e}"))
                self.after(0, lambda: self.log(f"Error: {e}"))
<<<<<<< HEAD
                self.after(0, lambda: self.progress_label.configure(text=""))
=======
                self.after(0, lambda: self.progress_bar.pack_forget())
>>>>>>> c23bb47 (Poolside Fixes)
        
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
            self.on_table_checkbox_change(0)
            self.update_idletasks()
            self.update_page_preview()
            self.progress_label.configure(text="")
<<<<<<< HEAD
        else:
            self.progress_label.configure(text="No tables found")
=======
            self.progress_bar.pack_forget()  # Hide progress bar
        else:
            self.progress_label.configure(text="No tables found")
            self.progress_bar.pack_forget()  # Hide progress bar
>>>>>>> c23bb47 (Poolside Fixes)
    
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
        idx = self.selected_table_idx if hasattr(self, 'selected_table_idx') else 0
        table = self.tables[idx]
        
        try:
            if not self.current_pdf_path:
                return
            doc = fitz.open(self.current_pdf_path)
            page_num = table.page_number - 1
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
            
            bbox = getattr(table, "bbox", None)
            if bbox and len(bbox) == 4:
                x1, y1, x2, y2 = (float(value) for value in bbox)
                scale_x = new_width / page_width_points
                scale_y = new_height / page_height_points

                if getattr(table, "bbox_origin", "top-left") == "bottom-left":
                    py1 = page_height_points - max(y1, y2)
                    py2 = page_height_points - min(y1, y2)
                else:
                    py1 = y1
                    py2 = y2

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
                    text="PARTS LIST DETECTED",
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
