"""Настройки: значения по умолчанию + config/settings.json."""
from __future__ import annotations

import copy
import json
from pathlib import Path

DEFAULTS: dict = {
    "ocr": {
        "mode": "both",
        "tesseract_cmd": "",
        "lang": "rus+eng",
        "dpi": 300,
        "psm": 6,
        "osd": True,
        "workers": 4,
        "column_gap": 0.025,
        "min_conf_single_source": 75,
    },
    "segmentation": {
        "min_header_markers": 3,
        "header_markers": [
            "резервирован", "заказчик", "инвентарн", "срок выполн",
            "категория ремонт", "единица оборуд", "техническое место",
        ],
    },
    "dictionary": "config/work_dictionary.json",
}


def _merge(base: dict, extra: dict) -> dict:
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value
    return base


def load_settings(path: Path | None) -> dict:
    settings = copy.deepcopy(DEFAULTS)
    if path and Path(path).is_file():
        with open(path, encoding="utf-8-sig") as f:
            _merge(settings, json.load(f))
    return settings
