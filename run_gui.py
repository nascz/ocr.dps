"""Entry point para iniciar o Sistema OCR com Splash Screen estilizada e animada."""
import os
import sys
import threading

project_root = os.path.abspath(os.path.dirname(__file__))
if project_root not in sys.path:
    sys.path.insert(0, project_root)


def _auto_sync_git_background() -> None:
    """Sincroniza silenciosamente novos commits de origin/main quando executado em clone limpo."""
    try:
        from codigo.config import get_config_value
        if not bool(get_config_value("auto_git_pull_startup", True)):
            return
        from codigo.auto_updater import UpdateChecker
        UpdateChecker().sync_git_if_repo(timeout=5)
    except Exception:
        pass


def main() -> None:
    threading.Thread(target=_auto_sync_git_background, daemon=True).start()

    import customtkinter as ctk
    from codigo.config import get_config_value
    from codigo.splash import SplashScreen
    from codigo.theme import apply_customtkinter_theme

    apply_customtkinter_theme(ctk)

    # Aplicar escala salva pelo usuário (padrão 1.05 para melhor legibilidade em monitores Full HD+)
    try:
        escala = float(get_config_value("ui_scale", 1.05))
        ctk.set_widget_scaling(escala)
    except Exception:
        pass

    root = ctk.CTk()
    root.withdraw()

    splash = SplashScreen(root)
    splash.atualizar_progresso(0.20, "Configurando motor OCR (Tesseract / OpenCV)...")

    def _carregar_etapa_1():
        try:
            from codigo.tesseract_config import apply_to_environment
            apply_to_environment()
        except Exception:
            pass
        splash.atualizar_progresso(0.55, "Carregando banco SQLite e módulos de auditoria...")
        root.after(120, _carregar_etapa_2)

    def _carregar_etapa_2():
        splash.atualizar_progresso(0.85, "Construindo interface gráfica...")
        from codigo.gui_ocr import OCRguiModerna
        root._app = OCRguiModerna(root)
        splash.atualizar_progresso(1.0, "Sistema pronto!")

        def _mostrar_principal():
            root.deiconify()
            try:
                root.lift()
                root.focus_force()
            except Exception:
                pass

        root.after(220, lambda: splash.fechar_suave(on_done=_mostrar_principal))

    root.after(120, _carregar_etapa_1)
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)
