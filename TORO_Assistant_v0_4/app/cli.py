"""Командная строка TORO Assistant (до появления GUI)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.core.batch import UserError, run_batch
from app.core.excel_exporter import (RegistryError, append_to_registry, export_batch,
                                     order_status)
from app.core.settings import load_settings

ROOT = Path(__file__).resolve().parents[1]
YES = {"д", "да", "y", "yes", "l"}


def _ask(question: str) -> bool:
    try:
        return input(f"{question} [д/н]: ").strip().lower() in YES
    except EOFError:
        return False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Обработка партии заказов ТОРО (локально)")
    ap.add_argument("pdf", help="исходный многостраничный PDF")
    ap.add_argument("--output", default=str(ROOT / "output"))
    ap.add_argument("--mode", choices=["auto", "text", "ocr", "both"])
    ap.add_argument("--tesseract", help="путь к tesseract.exe")
    ap.add_argument("--config", default=str(ROOT / "config" / "settings.json"))
    ap.add_argument("--registry", help="общий накопительный реестр "
                                       "(по умолчанию output\\Реестр_ТОРО_общий.xlsx)")
    ap.add_argument("--no-registry", action="store_true", help="не трогать общий реестр")
    ap.add_argument("--yes", action="store_true", help="добавить в общий реестр без вопроса")
    args = ap.parse_args(argv)

    settings = load_settings(Path(args.config))
    if args.mode:
        settings["ocr"]["mode"] = args.mode
    if args.tesseract:
        settings["ocr"]["tesseract_cmd"] = args.tesseract
    try:
        r = run_batch(args.pdf, args.output, settings,
                      progress=lambda i, n, msg: print(f"  {msg}", flush=True))
    except UserError as exc:
        print(f"ОШИБКА: {exc}")
        return 1
    try:
        batch_xlsx, rows = export_batch(r)
    except Exception as exc:
        print(f"ОШИБКА: не удалось создать Excel партии: {exc}")
        return 1

    print("\n================ ИТОГ ================")
    counts: dict[str, int] = {}
    for g in r.seg.groups:
        status = order_status(g)
        counts[status] = counts.get(status, 0) + 1
        print(f"[{status}] {g.order_no} (стр. {', '.join(str(i + 1) for i in g.page_indices)})")
        print(f"    {g.summary.text if g.summary and g.summary.text else '— содержание не сформировано'}")
        for msg in g.all_issues:
            print(f"    ! {msg}")
    for u in r.seg.unassigned:
        print(f"[НЕ ОПРЕДЕЛЕНА] стр. {u.index + 1}: {u.reason}")
    stat = "; ".join(f"{k}: {v}" for k, v in counts.items()) or "заказов нет"
    print(f"\nЗаказов: {len(r.seg.groups)} ({stat}); нераспознанных страниц: {len(r.seg.unassigned)}")
    if r.seg.integrity_issues:
        print("ОШИБКИ ЦЕЛОСТНОСТИ:", *r.seg.integrity_issues, sep="\n  ")
    print(f"Результаты партии: {r.batch_dir}")
    print(f"Реестр партии:     {batch_xlsx}")
    print("«OK (авто)» = автоматические проверки противоречий не нашли. "
          "Это не подтверждение сотрудником.")

    if not args.no_registry and rows.main:
        registry = Path(args.registry) if args.registry else Path(args.output) / "Реестр_ТОРО_общий.xlsx"
        if registry.exists() and not args.yes and not _ask(
                f"\nДобавить {len(rows.main)} строк(и) в общий реестр {registry}?"):
            print("Общий реестр не изменён.")
        else:
            try:
                res = append_to_registry(registry, rows)
            except RegistryError as exc:
                print(f"ОШИБКА общего реестра: {exc}")
            else:
                print(f"Общий реестр {'создан' if res.created else 'дополнен'}: "
                      f"{res.path} (+{res.added} строк)")
                if res.backup:
                    print(f"  резервная копия до изменения: {res.backup}")
                if res.duplicates:
                    print(f"  ! уже были в реестре (не удалены, отмечены): {', '.join(res.duplicates)}")
    return 2 if (r.review_count or r.seg.unassigned or r.seg.integrity_issues) else 0


if __name__ == "__main__":
    sys.exit(main())
