import pandas as pd
from pathlib import Path
import json
import re

# ── Конфигурация ──────────────────────────────────────────────────────────────
MODELS = {
    "GPT":      "output/llm/gpt/llm_gpt_{n}.mmd",
    "Claude":   "output/llm/claude/llm_claude_{n}.mmd",
    "Gemini":   "output/llm/gemini/llm_gemini_{n}.mmd",
    "DeepSeek": "output/llm/deepseek/llm_deepseek_{n}.mmd",
    "Kimi":     "output/llm/kimi/llm_kimi_{n}.mmd",
    "Qwen":     "output/llm/qwen/llm_qwen_{n}.mmd",
}
NAIVE_TEMPLATE = "output/native/native_{n}.mmd"
BLOCKS_FILE    = "required_blocks.json"
LLM_COLS       = list(MODELS.keys())

# ── Загрузка обязательных блоков ──────────────────────────────────────────────
with open(BLOCKS_FILE, "r", encoding="utf-8") as f:
    required_blocks: dict[str, list[str]] = json.load(f)

# ── Вспомогательные функции ───────────────────────────────────────────────────
def read_mmd(path: str) -> str | None:
    """Читает .mmd-файл; возвращает None при ошибке или пустом файле."""
    try:
        text = Path(path).read_text(encoding="utf-8").strip()
        return text if text else None
    except (FileNotFoundError, OSError):
        return None


def compute_recall(mmd_text: str | None, blocks: list[str]) -> float | None:
    """
    Вычисляет Block Recall (%) для заданного текста .mmd и списка блоков.
    Блок считается найденным, если хотя бы одно слово (> 3 символов)
    из его названия присутствует в тексте (регистронезависимо, str.find).
    """
    if mmd_text is None or not blocks:
        return None

    text_lower = mmd_text.lower()
    found = 0
    for block in blocks:
        words = re.findall(r"\w+", block)
        long_words = [w for w in words if len(w) > 1]
        if any(text_lower.find(w.lower()) != -1 for w in long_words):
            found += 1

    return round(found / len(blocks) * 100, 1)


# ── Вычисление метрик для каждого алгоритма и каждого метода ──────────────────
rows = []
for n in range(1, 11):
    key = str(n)
    blocks = required_blocks.get(key, [])

    row: dict = {"Алгоритм": n}

    # Recall для каждой LLM-модели
    for model_name, tpl in MODELS.items():
        text = read_mmd(tpl.format(n=n))
        row[model_name] = compute_recall(text, blocks)

    # Recall для наивного бейзлайна
    naive_text = read_mmd(NAIVE_TEMPLATE.format(n=n))
    row["Naive"] = compute_recall(naive_text, blocks)

    rows.append(row)

df = pd.DataFrame(rows)

# ── Добавление столбца «Лучшая LLM» ──────────────────────────────────────────
def best_llm(row):
    vals = {col: row[col] for col in LLM_COLS if pd.notna(row[col])}
    return max(vals, key=vals.get) if vals else None

df["Лучшая LLM"] = df.apply(best_llm, axis=1)

# ── Добавление столбца «Разрыв LLM–Naive» ────────────────────────────────────
def gap(row):
    valid = [row[col] for col in LLM_COLS if pd.notna(row[col])]
    if not valid or pd.isna(row["Naive"]):
        return None
    return round(max(valid) - row["Naive"], 1)

df["Разрыв LLM–Naive"] = df.apply(gap, axis=1)

# ── Строка «Среднее» ──────────────────────────────────────────────────────────
mean_row: dict = {"Алгоритм": "Среднее"}
for col in LLM_COLS + ["Naive"]:
    vals = df[col].dropna()
    mean_row[col] = round(vals.mean(), 1) if not vals.empty else None

valid_best = df["Лучшая LLM"].dropna()
mean_row["Лучшая LLM"] = valid_best.mode()[0] if not valid_best.empty else None

valid_gap = df["Разрыв LLM–Naive"].dropna()
mean_row["Разрыв LLM–Naive"] = round(valid_gap.mean(), 1) if not valid_gap.empty else None

df = pd.concat([df, pd.DataFrame([mean_row])], ignore_index=True)

# ── Сохранение результатов ────────────────────────────────────────────────────
df.to_csv("results.csv", index=False, encoding="utf-8-sig")
df.to_excel("results.xlsx", index=False, engine="openpyxl")

# ── Аналитический вывод в консоль ─────────────────────────────────────────────
data_df = df[df["Алгоритм"] != "Среднее"].copy()
data_df["Разрыв LLM–Naive"] = pd.to_numeric(data_df["Разрыв LLM–Naive"], errors="coerce")

# Топ-3 алгоритма с наибольшим разрывом LLM–Naive
top3 = (
    data_df[["Алгоритм", "Разрыв LLM–Naive"]]
    .dropna()
    .sort_values("Разрыв LLM–Naive", ascending=False)
    .head(3)
)
print("=" * 52)
print("ТОП-3 алгоритма по разрыву LLM–Naive:")
for _, r in top3.iterrows():
    print(f"  Алгоритм {int(r['Алгоритм'])}: {r['Разрыв LLM–Naive']:.1f}%")

# Модель с наивысшим средним recall
mean_row_series = df[df["Алгоритм"] == "Среднее"].iloc[0]
mean_scores = {col: mean_row_series[col] for col in LLM_COLS if pd.notna(mean_row_series[col])}
if mean_scores:
    best_model = max(mean_scores, key=mean_scores.get)
    print(f"\nМодель с наивысшим средним recall: {best_model} ({mean_scores[best_model]:.1f}%)")

# Алгоритм, где Naive ближе всего к лучшей LLM
data_df["abs_gap"] = data_df["Разрыв LLM–Naive"].abs()
closest = data_df.dropna(subset=["abs_gap"]).nsmallest(1, "abs_gap")
if not closest.empty:
    r = closest.iloc[0]
    print(f"\nАлгоритм, где Naive ≈ лучшей LLM: #{int(r['Алгоритм'])} (разрыв = {r['Разрыв LLM–Naive']:.1f}%)")

print("=" * 52)
print("Файлы сохранены: results.csv, results.xlsx")
