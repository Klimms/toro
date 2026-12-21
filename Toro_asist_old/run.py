"""Запуск TORO Assistant из PyCharm кнопкой Run или двойным щелчком.

Если передан путь к PDF — обрабатывает его.
Если параметров нет — берёт единственный PDF из папки input
или открывает диалог выбора файла.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def choose_pdf() -> Path | None:
    input_dir = ROOT / "input"
    if input_dir.is_dir():
        pdfs = sorted(input_dir.glob("*.pdf"))
        if len(pdfs) == 1:
            print(f"Найден PDF в папке input: {pdfs[0].name}")
            return pdfs[0]
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        path = filedialog.askopenfilename(title="Выберите PDF с заказами ТОРО",
                                          filetypes=[("PDF", "*.pdf")])
        root.destroy()
        if path:
            return Path(path)
    except Exception as exc:
        print(f"Диалог выбора файла недоступен: {exc}")
    try:
        raw = input("Введите путь к PDF: ").strip().strip('"')
    except EOFError:
        return None
    return Path(raw) if raw else None


def main() -> int:
    from app.cli import main as cli_main
    args = sys.argv[1:]
    if not args:
        pdf = choose_pdf()
        if pdf is None:
            print("PDF не выбран. Выход.")
            return 1
        args = [str(pdf)]
    return cli_main(args)


if __name__ == "__main__":
    sys.exit(main())