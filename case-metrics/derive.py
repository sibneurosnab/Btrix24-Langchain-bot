import argparse
import glob
import json
import os
from pathlib import Path

import matplotlib as mpl
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.ticker import FuncFormatter, PercentFormatter

# Формат отображения чисел с плавающей точкой в CSV (2 знака после запятой)
CSV_FLOAT_FMT = "%.2f"

# ---- Глобальные константы стиля фигур и палитры ----
FIGSIZE = (8, 5)
DPI = 200
COLORS = {
    "primary": "#2F4B7C",
    "accent": "#59A14F",
    "danger": "#F95D6A",
    "muted": "0.2",
}

# Единый стиль и палитра
sns.set_theme(style="whitegrid", context="talk")
sns.set_palette([COLORS["primary"], COLORS["danger"], COLORS["accent"], "#4E79A7"])

# Глобальные параметры отображения
mpl.rcParams.update(
    {
        "figure.dpi": DPI,
        "savefig.dpi": DPI,
        # Единый типографский зазор
        "axes.titlepad": 14,
        "axes.labelpad": 10,
        "xtick.major.pad": 6,
        "ytick.major.pad": 6,
        # Чуть крупнее шрифты — меньше визуального шума
        "axes.titlesize": 18,
        "axes.labelsize": 14,
        "xtick.labelsize": 12,
        "ytick.labelsize": 12,
        # Шрифт, корректно тянущий кириллицу и NBSP
        "font.family": "DejaVu Sans",
    }
)


def _new_fig(size: tuple[float, float] = FIGSIZE):
    return plt.subplots(figsize=size, constrained_layout=True)


def _save(fig: mpl.figure.Figure, name: str) -> None:
    # bbox_inches="tight" защищает легенду, вынесенную вправо, от обрезки
    fig.savefig(charts_dir / name, bbox_inches="tight")
    plt.close(fig)


# CLI: опциональная фильтрация по датам
parser = argparse.ArgumentParser(description="Aggregate case metrics and build charts")
parser.add_argument("--date-from", dest="date_from")
parser.add_argument("--date-to", dest="date_to")
args = parser.parse_args()

# 1) загрузка RAW
raws = []
for path in glob.glob("case-metrics/data/raw/*_run_*.jsonl"):
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            try:
                obj = json.loads(line)
                if "operation" in obj:
                    raws.append(obj)
            except Exception:
                pass
df = pd.DataFrame(raws)

# Приведение числовых колонок к numeric для устойчивых агрегатов
for _col in ["duration_ms", "steps", "input_tokens", "output_tokens", "total_tokens"]:
    if _col in df.columns:
        df[_col] = pd.to_numeric(df[_col], errors="coerce")

# Фильтрация по датам, если указаны флаги и есть ts
if "ts" in df.columns:
    df["ts"] = pd.to_datetime(df["ts"], errors="coerce", utc=True)
    if args.date_from:
        _start = pd.to_datetime(args.date_from, errors="coerce", utc=True)
        if pd.notna(_start):
            df = df[df["ts"] >= _start]
    if args.date_to:
        _end = pd.to_datetime(args.date_to, errors="coerce", utc=True)
        if pd.notna(_end):
            # если пришёл только день, делаем конец дня эксклюзивным
            if isinstance(args.date_to, str) and len(args.date_to) == 10:
                _end = _end + pd.Timedelta(days=1)
            df = df[df["ts"] < _end]

# 2) базовые CSV
# добавляем ts для построения временных рядов p95 по шагам
steps_df = df[df.operation == "agent_step"][
    ["ts", "request_id", "session_id", "step_index", "duration_ms"]
]
Path("case-metrics/data/derived").mkdir(parents=True, exist_ok=True)
steps_df.to_csv(
    "case-metrics/data/derived/steps_all.csv", index=False, float_format=CSV_FLOAT_FMT
)

ttft = (
    df[df.operation == "TTFT"][["request_id", "duration_ms", "model_name"]]
    .set_index("request_id")
    .rename(columns={"duration_ms": "ttft_ms"})
)
ttl = (
    df[df.operation.isin(["TTLT", "TTL"])][["request_id", "duration_ms"]]
    .set_index("request_id")
    .rename(columns={"duration_ms": "ttl_ms"})
)
steps_cnt = df[df.operation == "steps_count"].groupby("request_id")["steps"].max()
usage = df[df.operation == "token_usage"].set_index("request_id")

runs = (
    ttft[["ttft_ms"]]
    .join(ttl[["ttl_ms"]], how="outer")
    .join(steps_cnt, how="left")
    .join(
        usage[
            [
                "session_id",
                "tools_used",
                "input_tokens",
                "output_tokens",
                "total_tokens",
            ]
        ],
        how="left",
    )
    .join(ttft[["model_name"]], how="left")
)
runs = runs[~runs.index.duplicated(keep="last")]

# Коррекция TTFT/TTLT на случай дубликатов/ретраев: min для TTFT, max для TTLT
ttft_corrected = df[df.operation == "TTFT"].groupby("request_id")["duration_ms"].min()
ttl_corrected = (
    df[df.operation.isin(["TTLT", "TTL"])].groupby("request_id")["duration_ms"].max()
)
if not runs.empty:
    runs["ttft_ms"] = runs.index.to_series().map(ttft_corrected)
    runs["ttl_ms"] = runs.index.to_series().map(ttl_corrected)

# Запасной источник метки tools_used: из run_complete, если в token_usage её нет
try:
    tools_from_complete = (
        df[df.operation == "run_complete"][["request_id", "tools_used"]]
        .dropna(subset=["request_id"])
        .drop_duplicates(subset=["request_id"], keep="last")
        .set_index("request_id")
        .rename(columns={"tools_used": "tools_used_complete"})
    )
    runs = runs.join(tools_from_complete, how="left")
    if "tools_used_complete" in runs.columns:
        runs["tools_used"] = runs["tools_used"].fillna(runs["tools_used_complete"])  # type: ignore
        runs = runs.drop(columns=["tools_used_complete"])  # type: ignore
except Exception:
    pass

# p95 per-run по времени шага агента
step_p95_per_run = (
    steps_df.groupby("request_id")["duration_ms"]
    .quantile(0.95)
    .rename("agent_step_p95_ms")
)
runs = runs.join(step_p95_per_run, how="left")
runs.reset_index().to_csv(
    "case-metrics/data/derived/runs_agg.csv", index=False, float_format=CSV_FLOAT_FMT
)

# Дополнительный датасет запросов: собираем из структурированного события user_prompt
try:
    prompts = (
        df[df.operation == "user_prompt"][
            ["ts", "request_id", "session_id", "model_name", "prompt"]
        ]
        .dropna(subset=["request_id", "prompt"])
        .sort_values("ts")
    )
    prompts.to_json(
        "case-metrics/data/derived/dataset_prompts.jsonl",
        orient="records",
        lines=True,
        force_ascii=False,
    )
except Exception:
    pass


# 3) суммарные метрики (p50/p95/p99 и доля с инструментами)
def q(s, p):
    s = s.dropna()
    return s.quantile(p) if len(s) else None


share_with_tools = float(runs["tools_used"].fillna(False).astype(int).mean())

ttft_series = runs["ttft_ms"]
ttl_series = runs["ttl_ms"]
steps_series = steps_df["duration_ms"]

# Сегментный p95 по сырым шагам
steps_with_seg = steps_df.merge(
    runs[["tools_used"]], left_on="request_id", right_index=True, how="left"
)
steps_with_seg["tools_used"] = steps_with_seg["tools_used"].fillna(False)
agent_step_p95_tools = q(
    steps_with_seg.loc[steps_with_seg["tools_used"].astype(bool), "duration_ms"], 0.95
)
agent_step_p95_no_tools = q(
    steps_with_seg.loc[~steps_with_seg["tools_used"].astype(bool), "duration_ms"], 0.95
)

summary = pd.DataFrame(
    {
        "runs_total": [len(runs)],
        # TTFT
        "ttft_p50": [q(ttft_series, 0.50)],
        "ttft_p95": [q(ttft_series, 0.95)],
        "ttft_p99": [q(ttft_series, 0.99)],
        "ttft_p99_9": [q(ttft_series, 0.999)],
        "ttft_max": [float(ttft_series.max()) if ttft_series.dropna().size else None],
        # TTL
        "ttl_p50": [q(ttl_series, 0.50)],
        "ttl_p95": [q(ttl_series, 0.95)],
        "ttl_p99": [q(ttl_series, 0.99)],
        "ttl_p99_9": [q(ttl_series, 0.999)],
        "ttl_max": [float(ttl_series.max()) if ttl_series.dropna().size else None],
        # Agent step (сырые шаги)
        "agent_step_p50_overall": [q(steps_series, 0.50)],
        "agent_step_p95_overall": [q(steps_series, 0.95)],
        "agent_step_p99_overall": [q(steps_series, 0.99)],
        "agent_step_max_overall": [
            float(steps_series.max()) if steps_series.dropna().size else None
        ],
        # Сегменты по шагам
        "agent_step_p95_tools": [agent_step_p95_tools],
        "agent_step_p95_no_tools": [agent_step_p95_no_tools],
        # Доля с инструментами
        "share_with_tools": [share_with_tools],
    }
)
summary.to_csv(
    "case-metrics/data/derived/runs_summary.csv",
    index=False,
    float_format=CSV_FLOAT_FMT,
)

# 4) latency по инструментам (устойчиво к отсутствию tool_call)
tool_cols = ["ts", "request_id", "session_id", "tool", "duration_ms", "success"]
tool_mask = (
    (df["operation"] == "tool_call")
    if "operation" in df.columns
    else pd.Series([], dtype=bool)
)

if tool_mask.any():
    subset = df.loc[tool_mask].copy()
    for c in tool_cols:
        if c not in subset.columns:
            subset[c] = pd.NA
    # Корректный success_rate: приводим к числу 0.0/1.0
    mapped = subset["success"].map({True: 1.0, False: 0.0, "true": 1.0, "false": 0.0})
    subset["success_num"] = pd.to_numeric(mapped, errors="coerce")
    subset["duration_ms"] = pd.to_numeric(subset["duration_ms"], errors="coerce")
    tool_calls = subset[tool_cols]
    tool_calls.to_csv(
        "case-metrics/data/derived/tool_calls.csv",
        index=False,
        float_format=CSV_FLOAT_FMT,
    )

    tool_summary = (
        subset.groupby("tool", dropna=False)
        .agg(
            n=("tool", "count"),
            p50_ms=("duration_ms", "median"),
            p95_ms=("duration_ms", lambda s: s.quantile(0.95)),
            p99_ms=("duration_ms", lambda s: s.quantile(0.99)),
            success_rate=("success_num", "mean"),
        )
        .reset_index()
    )
    tool_summary.to_csv(
        "case-metrics/data/derived/tool_summary.csv",
        index=False,
        float_format=CSV_FLOAT_FMT,
    )
else:
    pd.DataFrame(columns=tool_cols).to_csv(
        "case-metrics/data/derived/tool_calls.csv",
        index=False,
        float_format=CSV_FLOAT_FMT,
    )
    # tool_summary не создаём, чтобы не путать артефактами


# 5) Диаграммы
#   - ttlt_dist.png              — распределение TTLT
#   - ttft_by_segment.png        — TTFT: с/без инструментов
#   - steps_hist.png             — гистограмма количества шагов
#   - agent_step_p95_over_time.png — p95 по шагам во времени (по дате)

charts_dir = Path("case-metrics/report/charts")
os.makedirs(charts_dir, exist_ok=True)


def _nbsp_thousands(value: float, decimals: int = 0) -> str:
    """Форматирование числа с неразрывными пробелами в группах разрядов.

    decimals=0 по умолчанию, т.к. для latency в отчёте показываем целые мс.
    """
    if decimals <= 0:
        return format(float(value), ",.0f").replace(",", "\xa0")
    return format(float(value), f",.{decimals}f").replace(",", "\xa0")


def _apply_thousands_fmt(ax, axis: str = "y") -> None:
    formatter = FuncFormatter(lambda x, _pos: _nbsp_thousands(x, 0))
    if axis == "x":
        ax.xaxis.set_major_formatter(formatter)
    else:
        ax.yaxis.set_major_formatter(formatter)
    ax.grid(True, alpha=0.25)
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)


def _polish(
    ax,
    add_headroom: float = 0.06,
    *,
    fmt_x: bool = False,
    fmt_y: bool = True,
    legend_right: bool = True,
) -> None:
    """Единая доводка внешнего вида графика.

    - Неизбежные детали: отступы/форматтеры, немного «воздуха» сверху, легенда справа.
    - По умолчанию форматируем только ось Y как тысячи; X форматируем
      явно там, где она числовая (не категории/даты).
    """
    if fmt_x:
        _apply_thousands_fmt(ax, axis="x")
    if fmt_y:
        _apply_thousands_fmt(ax, axis="y")

    # Добавляем «воздух», кроме случаев, когда ось Y — проценты [0, 1]
    try:
        ymin, ymax = ax.get_ylim()
        is_percent01 = (0 <= ymin <= 1) and (0 < ymax <= 1.0000001)
        if add_headroom and not is_percent01:
            ax.set_ylim(ymin, ymax * (1 + add_headroom))
    except Exception:
        pass

    # Легенда — справа, если она вообще есть/нужна
    if legend_right:
        handles, labels = ax.get_legend_handles_labels()
        if labels:
            ax.legend(loc="center left", bbox_to_anchor=(1.02, 0.5), framealpha=0.9)


def _vlines_quantiles(ax, series: pd.Series):
    # Краткие подписи в легенде: p50, p95, p99, max
    for p, ls in [(0.50, "-"), (0.95, "--"), (0.99, ":")]:
        v = series.quantile(p)
        ax.axvline(v, linewidth=1.2, linestyle=ls, label=f"p{int(p*100)}")
    ax.axvline(series.max(), linewidth=1.0, linestyle="--", color="0.5", label="max")


def save_ttl_distribution(runs_df: pd.DataFrame) -> None:
    s = pd.to_numeric(
        runs_df.get("ttl_ms", pd.Series(dtype=float)), errors="coerce"
    ).dropna()
    s = s[s > 0]
    if s.empty:
        return
    # лог-бины на диапазон значений
    bins = np.logspace(np.log10(s.min()), np.log10(s.max()), 25)
    fig, ax = _new_fig()
    ax.hist(s, bins=bins, alpha=0.85, color=COLORS["primary"])
    ax.set_xscale("log")

    # Тики 1k, 2k, 5k, 10k, 20k, ...
    from matplotlib.ticker import LogLocator

    ax.xaxis.set_major_locator(LogLocator(base=10, subs=(1.0, 2.0, 5.0)))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _pos: _nbsp_thousands(x, 0)))
    ax.grid(True, which="both", axis="x", alpha=0.25)

    # Избегаем двусмысленного TTL. Используем TTLT (time to last token)
    ax.set_title("Распределение TTLT (мс)")
    ax.set_xlabel("TTLT, мс (лог-шкала)")
    ax.set_ylabel("Количество")
    for p, ls in [(0.50, "-"), (0.95, "--"), (0.99, ":")]:
        ax.axvline(s.quantile(p), linestyle=ls, linewidth=1.2, label=f"p{int(p*100)}")
    ax.axvline(s.max(), linestyle="--", linewidth=1.0, color="0.5", label="max")
    # На лог-оси X оставляем дефолтный форматтер
    _polish(ax, fmt_x=False, fmt_y=True)
    _save(fig, "ttlt_dist.png")


def save_ttft_by_segment(runs_df: pd.DataFrame) -> None:
    """Scatter по сегментам + жирная линия медианы (как на примере).

    Без boxplot'ов и mean-маркеров — чтобы не появлялись большие круги.
    """
    if "ttft_ms" not in runs_df.columns:
        return
    dfp = runs_df.reset_index()[["ttft_ms", "tools_used"]].dropna()
    if dfp.empty:
        return
    dfp["tools_used"] = dfp["tools_used"].fillna(False)
    n_tools = int(dfp["tools_used"].sum())
    n_no = int((~dfp["tools_used"]).sum())
    order = [f"С инструментами (n={n_tools})", f"Без инструментов (n={n_no})"]
    dfp["segment"] = np.where(dfp["tools_used"], order[0], order[1])

    fig, ax = _new_fig()
    # Единый аккуратный stripplot с небольшими маркерами и лёгким джиттером
    sns.stripplot(
        data=dfp,
        x="segment",
        y="ttft_ms",
        order=order,
        jitter=0.15,
        alpha=0.85,
        size=4,
        ax=ax,
    )

    # Горизонтальные медианы по сегментам
    meds = dfp.groupby("segment")["ttft_ms"].median()
    from matplotlib.lines import Line2D

    for i, seg in enumerate(order):
        if seg in meds:
            ax.hlines(meds[seg], i - 0.35, i + 0.35, colors="k", lw=2.5, zorder=3)

    ax.set_title("TTFT по сегментам (мс)")
    ax.set_xlabel("")
    ax.set_ylabel("TTFT, мс")
    _polish(ax, fmt_x=False, fmt_y=True)
    ax.legend(
        handles=[Line2D([], [], color="k", lw=2.5, label="медиана")],
        loc="upper right",
    )
    _save(fig, "ttft_by_segment.png")


def save_steps_histogram(runs_df: pd.DataFrame) -> None:
    """Дискретная столбчатая диаграмма по числу шагов на прогон.

    Отказываемся от «плавающих» бинов в пользу countplot с тиками 1,2,3,...
    Также добавляем подпись-подсказку о трактовке шага.
    """
    if "steps" not in runs_df.columns or runs_df["steps"].dropna().empty:
        return
    series = pd.to_numeric(runs_df["steps"], errors="coerce").dropna().astype(int)
    fig, ax = _new_fig()
    # Строим частоты по дискретным значениям
    order = sorted(series.unique())
    ax = sns.countplot(x=series, order=order, color=COLORS["accent"])  # type: ignore
    ax.set_title("Шаги на прогон")
    ax.set_xlabel("Шаги")
    ax.set_ylabel("Количество")
    # Тики по категориям выставляет seaborn сам (order уже задан)
    _polish(ax, fmt_x=False, fmt_y=True)
    # Подсказка о значении шага
    ax.annotate(
        "Шаг = LLM-вызов или tool-вызов в рамках одного прогона.",
        xy=(0.5, -0.22),
        xycoords="axes fraction",
        ha="center",
        va="top",
        fontsize=10,
        color="0.35",
    )
    _save(fig, "steps_hist.png")


def save_agent_step_p95_over_time(steps: pd.DataFrame) -> None:
    if steps.empty or "ts" not in steps.columns:
        return
    s = steps.copy()
    s["ts"] = pd.to_datetime(s["ts"], errors="coerce", utc=True)
    s = s.dropna(subset=["ts"])
    if s.empty:
        return

    def _agg(df, rule: str, min_per_bucket: int):
        g = (
            df.set_index("ts")[["duration_ms"]]
            .resample(rule)
            .agg(
                p95=("duration_ms", lambda x: x.quantile(0.95)),
                n=("duration_ms", "size"),
            )
            .dropna()
        )
        g = g[g["n"] >= min_per_bucket]
        return g.reset_index()

    daily = _agg(s, "D", min_per_bucket=10)
    hourly = _agg(s, "H", min_per_bucket=10) if len(daily) < 2 else None
    use = (
        daily
        if len(daily) >= 2
        else (hourly if hourly is not None and len(hourly) >= 2 else None)
    )
    if use is None:
        return

    fig, ax = _new_fig()
    ax.plot(use["ts"], use["p95"], marker="o")
    ax.set_title(f"p95 времени шага агента ({'день' if use is daily else 'час'}), мс")
    ax.set_xlabel("Дата/время")
    ax.set_ylabel("p95, мс")
    locator = mdates.AutoDateLocator()
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
    for t in ax.get_xticklabels():
        t.set_rotation(45)
        t.set_horizontalalignment("right")
    _polish(ax, fmt_x=False, fmt_y=True)
    _save(fig, "agent_step_p95_over_time.png")


def _save_ecdf(series: pd.Series, title: str, out_name: str) -> None:
    s = pd.to_numeric(series, errors="coerce").dropna()
    if s.empty:
        return
    x = np.sort(s.values)
    y = np.arange(1, len(x) + 1) / len(x)

    fig, ax = _new_fig()
    ax.plot(x, y)

    # Короткие обозначения в легенде
    for p, ls in [(0.50, "-"), (0.95, "--"), (0.99, ":")]:
        ax.axvline(
            np.quantile(x, p), linestyle=ls, linewidth=1.2, label=f"p{int(p*100)}"
        )

    ax.axvline(x.max(), color="0.5", linestyle="--", linewidth=1.0, label="max")
    # Текст по SLO (опционально)
    slo_env = os.getenv("CASE_METRICS_SLO_MS")
    if slo_env:
        try:
            slo_ms = float(slo_env)
            share = float((x <= slo_ms).mean()) * 100.0
            count = int((x <= slo_ms).sum())
            ax.text(
                0.02,
                0.06,
                f"SLO {_nbsp_thousands(slo_ms)} мс: {share:.1f}% ({count}/{len(x)})",
                transform=ax.transAxes,
                fontsize=10,
                bbox=dict(boxstyle="round,pad=0.3", facecolor="white", alpha=0.7),
            )
        except Exception:
            pass
    ax.set_title(title)
    ax.set_xlabel("мс")
    # Ось Y в процентах — читается проще
    ax.set_ylabel("Доля запросов ≤ t, %")
    ax.set_ylim(0, 1)
    ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    # Отключаем добавочный «воздух» по Y для процентов 0..1
    _polish(ax, fmt_x=True, fmt_y=False, add_headroom=0)
    _save(fig, out_name)


def save_tools_share_bar(runs_df: pd.DataFrame) -> None:
    """Небольшой бар-метрик: доля прогонов с инструментами.

    Читается лучше, чем попытки трактовать хвост на гистограмме шагов.
    """
    if "tools_used" not in runs_df.columns:
        return
    s = runs_df["tools_used"].fillna(False).astype(bool)
    counts = pd.Series(
        {"С инструментами": int(s.sum()), "Без инструментов": int((~s).sum())}
    )
    if counts.sum() == 0:
        return
    fig, ax = _new_fig()
    ax = sns.barplot(
        x=counts.index,
        y=counts.values,
        palette=[COLORS["primary"], COLORS["accent"]],
        ax=ax,
    )
    ax.set_title("Доля прогонов с инструментами")
    ax.set_xlabel("")
    ax.set_ylabel("Количество")
    _polish(ax, fmt_x=False, fmt_y=True, legend_right=False)
    # подписи процентов поверх столбцов
    total = counts.sum()
    for p, v in zip(ax.patches, counts.values):
        percent = (v / total) * 100 if total else 0
        ax.annotate(
            f"{percent:.1f}%",
            (p.get_x() + p.get_width() / 2.0, p.get_height()),
            ha="center",
            va="bottom",
            fontsize=10,
            xytext=(0, 3),
            textcoords="offset points",
        )
    _save(fig, "tools_share.png")


# Генерация всех диаграмм (тихо пропускаем, если данных нет)
save_ttl_distribution(runs)
save_ttft_by_segment(runs)
save_steps_histogram(runs)
_save_ecdf(runs.get("ttft_ms", pd.Series(dtype=float)), "TTFT ECDF", "ttft_ecdf.png")
# Для end-to-end времени используем термин TTLT
_save_ecdf(runs.get("ttl_ms", pd.Series(dtype=float)), "TTLT ECDF", "ttlt_ecdf.png")
save_tools_share_bar(runs)
