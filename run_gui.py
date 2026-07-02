#!/usr/bin/env python3
"""
Launcher para OCR Documentos - GUI
Execute este arquivo para abrir a interface gráfica.

Uso:
  python run_gui.py
"""

if __name__ == "__main__":
    try:
        import customtkinter as ctk
        from codigo.gui_ocr import OCRguiModerna
        
        print("🚀 Iniciando OCR_Documentos...")
        root = ctk.CTk()
        app = OCRguiModerna(root)
        root.mainloop()
    
    except ImportError as e:
        print(f"❌ Erro de importação: {e}")
        print("\nResolva com:")
        print("  python install.py --full")
        exit(1)
    
    except Exception as e:
        print(f"❌ Erro: {e}")
        import traceback
        traceback.print_exc()
        exit(1)
