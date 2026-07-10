# x-ai — PDF parser для документов по металлургии/сплавам

Пайплайн: классификация страниц → извлечение блоков (текст / таблицы /
формулы / рисунки) → сверка двух движков для таблиц → валидация →
JSON + Markdown + отчёт с review queue.

## Установка

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Запуск

```bash
.venv/bin/python -m pdf_parser "data/.../документ.pdf" --out artifacts
```

Результат в `artifacts/<имя документа>/`:

- `<имя>.json` — канонический результат (schema в `pdf_parser/models.py`):
  каждый блок с provenance (движок, bbox, confidence, issues);
- `<имя>.md` — читаемый Markdown: текст, таблицы, формулы, рисунки со
  ссылками на crop'ы в `figures/`;
- `<имя>.report.txt` — сводка: типы страниц, счётчики блоков,
  review queue (блоки с низким confidence или ошибками валидации).

## Архитектура

```
pdf_parser/
  classify.py           # digital / hybrid / scan по признакам PyMuPDF
  extractors/
    text.py             # native текст + эвристика формул + колонтитулы
    tables.py           # PyMuPDF + pdfplumber, сверка cell-by-cell
    figures.py          # crop картинок + поиск подписи (Fig./Рис.)
  validate.py           # структурные + доменные правила (%, °C, элементы,
                        # смешение кириллицы/латиницы, cross-ref таблиц)
  render.py             # Markdown renderer
  pipeline.py           # оркестрация + отчёт
  models.py             # pydantic schema (Block, PageResult, DocumentResult)
```

Ключевые решения:

- **Таблицы извлекаются двумя движками** (PyMuPDF `find_tables` и
  pdfplumber); совпадение ячеек повышает confidence, расхождение — в
  review queue.
- **Классификация страниц** возвращает и label, и признаки
  (`classifier_features` в JSON) — пороги можно калибровать на golden set.
- **Scan-страницы** сейчас только помечаются (`page.scan_needs_ocr`) —
  OCR-движок (PaddleOCR / Marker) подключается следующим шагом.
- **Формулы** ловятся эвристикой по math-символам и номеру уравнения
  `(N)`; для формул-картинок нужен LaTeX-OCR (не подключён).

## Дальнейшие шаги

1. Golden set (размеченные страницы) + `evaluate.py` для подтверждения
   точности классификации 90%+.
2. OCR path для scan-страниц (PaddleOCR PP-Structure).
3. LaTeX-OCR для формул-картинок.
4. Склейка multi-page таблиц по повторяющемуся header.
