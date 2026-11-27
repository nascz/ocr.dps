"""Entry point to launch the OCR GUI application.
This script ensures that the project's package root is on sys.path
so that relative imports inside `codigo.gui_ocr` work correctly.
Run it with:
    python run_gui.py
"""
import sys
import os

# Add the project root (the directory containing the 'codigo' package) to PYTHONPATH
project_root = os.path.abspath(os.path.dirname(__file__))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

try:
    from codigo.gui_ocr import OCRguiModerna
    import customtkinter as ctk
    root = ctk.CTk()
    app = OCRguiModerna(root)
    root.mainloop()
except Exception as e:
    import traceback
    traceback.print_exc()
    sys.exit(1)
