#!/usr/bin/env python3
"""
naive_baseline.py — наивный генератор Mermaid-диаграмм из текстовых описаний.

Логика:
  1. Читает файлы desc_1.txt … desc_10.txt из ./corpus/
  2. Разбивает каждый файл на предложения и классифицирует их по ключевым словам.
  3. Строит линейную flowchart TD диаграмму и сохраняет в ./output/naive_N.mmd
"""

import re
import os
from pathlib import Path

# ─────────────────────────────────────────────
# Конфигурация: ключевые слова для каждой категории
# ─────────────────────────────────────────────
KEYWORD_PATTERNS: dict[str, list[str]] = {
    "condition": [
        r"если", r"иначе", r"когда", r"проверяет", r"проверить",
    ],
    "loop": [
        r"для\s+каждого", r"пока", r"цикл", r"повторяет", r"повторять",
    ],
    "input": [
        r"ввод", r"введите", r"получает", r"считывает",
    ],
    "output": [
        r"вывод", r"результат", r"возвращает", r"выводит",
    ],
}


def detect_keywords(text: str) -> list[tuple[str, str]]:
    """
    Анализирует текст и возвращает список пар (тип_блока, текст_фрагмента).

    Алгоритм:
      - Разбиваем текст на предложения (по '.', '!', '?', ';').
      - Для каждого предложения проверяем ключевые слова каждой категории.
      - Если совпадение найдено — записываем соответствующий тип.
      - Если совпадений нет — тип «action» (действие).

    Args:
        text: входная строка с описанием алгоритма.

    Returns:
        Список кортежей вида (тип_блока, очищенный_текст_предложения).
        Типы: 'condition', 'loop', 'input', 'output', 'action'.
    """
    # Разбиваем текст на предложения по знакам препинания
    raw_sentences = re.split(r"[.!?;]+", text)

    result: list[tuple[str, str]] = []

    for sentence in raw_sentences:
        sentence_clean = sentence.strip()

        # Пропускаем пустые фрагменты
        if not sentence_clean:
            continue

        # Определяем тип блока по первому совпадению с ключевыми словами
        block_type = "action"  # тип по умолчанию, если ничего не найдено
        for category, patterns in KEYWORD_PATTERNS.items():
            # Проверяем каждый паттерн без учёта регистра
            combined = "|".join(patterns)
            if re.search(combined, sentence_clean, flags=re.IGNORECASE):
                block_type = category
                break  # берём только первую найденную категорию

        result.append((block_type, sentence_clean))

    return result


def sanitize_label(text: str) -> str:
    """
    Экранирует специальные символы Mermaid в тексте метки.

    Убирает кавычки и квадратные/фигурные скобки, которые
    нарушают синтаксис Mermaid-диаграмм.

    Args:
        text: исходный текст метки.

    Returns:
        Очищенная строка, безопасная для вставки в Mermaid.
    """
    # Удаляем кавычки и скобки, которые конфликтуют с синтаксисом
    text = text.replace('"', "'")
    text = re.sub(r"[{}\[\]]", "", text)
    # Обрезаем до 60 символов, чтобы диаграмма оставалась читаемой
    return text[:60]


def build_mermaid(blocks: list[tuple[str, str]]) -> str:
    """
    Строит текст Mermaid flowchart TD в виде линейной последовательности.

    Правила форматирования узлов по типу:
      - condition → ромб  {текст}
      - loop      → ромб  {текст}  (цикл тоже условный по структуре)
      - input     → параллелограмм  [/текст/]
      - output    → параллелограмм  [\\текст\\]
      - action    → прямоугольник   [текст]

    Если список блоков пустой — добавляем один блок «Действие».

    Args:
        blocks: список пар (тип_блока, текст) из detect_keywords().

    Returns:
        Строка с полным текстом Mermaid-диаграммы.
    """
    lines: list[str] = ["flowchart TD"]

    # Добавляем стартовый узел
    lines.append('    START([Начало])')

    # Если блоков нет — добавляем единственный блок «Действие»
    if not blocks:
        lines.append('    B0["Действие"]')
        lines.append("    START --> B0 --> END")
        lines.append('    END([Конец])')
        return "\n".join(lines)

    # Формируем узлы диаграммы
    node_ids: list[str] = ["START"]

    for idx, (block_type, text) in enumerate(blocks):
        node_id = f"B{idx}"
        label = sanitize_label(text)

        # Выбираем синтаксис Mermaid в зависимости от типа блока
        if block_type in ("condition", "loop"):
            # Ромб — для условий и циклов
            node_def = f'    {node_id}{{"{label}"}}'
        elif block_type == "input":
            # Параллелограмм — для ввода данных
            node_def = f'    {node_id}[/"{label}"/]'
        elif block_type == "output":
            # Параллелограмм (зеркальный) — для вывода
            node_def = f'    {node_id}[\\"{label}"\\]'
        else:
            # Прямоугольник — для действий
            node_def = f'    {node_id}["{label}"]'

        lines.append(node_def)
        node_ids.append(node_id)

    # Добавляем финальный узел
    lines.append('    END([Конец])')
    node_ids.append("END")

    # Строим линейную цепочку: A --> B --> C --> ...
    chain = " --> ".join(node_ids)
    lines.append(f"    {chain}")

    return "\n".join(lines)


def process_file(input_path: Path, output_path: Path, file_num: int) -> None:
    """
    Обрабатывает один текстовый файл: читает, анализирует, сохраняет .mmd.

    Args:
        input_path:  путь к исходному файлу описания.
        output_path: путь для сохранения Mermaid-диаграммы.
        file_num:    номер файла для вывода в консоль.
    """
    try:
        # Читаем входной файл в кодировке UTF-8
        text = input_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        # Файл не найден — сообщаем и пропускаем
        print(f"[ПРОПУСК] Файл не найден: {input_path}")
        return
    except OSError as exc:
        # Другие ошибки ввода-вывода (права доступа и т.п.)
        print(f"[ОШИБКА] Не удалось прочитать {input_path}: {exc}")
        return

    # Извлекаем список (тип, текст) для каждого предложения
    blocks = detect_keywords(text)

    # Количество блоков с найденными ключевыми словами (не action)
    keyword_count = sum(1 for btype, _ in blocks if btype != "action")

    # Генерируем Mermaid-диаграмму
    diagram = build_mermaid(blocks)

    # Создаём папку output, если её нет
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Сохраняем диаграмму в файл
    output_path.write_text(diagram, encoding="utf-8")

    # Выводим статистику в консоль
    print(f"Обработан файл {file_num}: найдено {keyword_count} ключевых слов")


def main() -> None:
    """
    Точка входа: перебирает файлы desc_1.txt … desc_10.txt и обрабатывает каждый.
    """
    corpus_dir = Path("./corpus")
    output_dir = Path("./output")

    for n in range(1, 11):
        input_path  = corpus_dir / f"desc_{n}.txt"
        output_path = output_dir / f"naive_{n}.mmd"
        process_file(input_path, output_path, n)


if __name__ == "__main__":
    main()
