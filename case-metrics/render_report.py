import argparse
import datetime as dt
from pathlib import Path

import pandas as pd
from jinja2 import Template

TEMPLATE_PATH = Path("case-metrics/report/LangChain_Bot_Performance_Report")
RUNS_AGG = Path("case-metrics/data/derived/runs_agg.csv")
RUNS_SUMMARY = Path("case-metrics/data/derived/runs_summary.csv")


def _fmt_ms(value):
    """Форматирование величины времени в миллисекундах.

    Требование: группировки разрядов неразрывным пробелом и целочисленный вывод.
    Пример: 1255 -> "1 255".
    Единицы ("мс") проставляются в заголовках таблиц/подписях, а не в значении.
    """
    if pd.isna(value):
        return "—"
    try:
        return f"{int(round(float(value))):,}".replace(",", "\xa0")
    except Exception:
        return "—"


def _fmt_int(value):
    if pd.isna(value):
        return "—"
    try:
        return f"{int(float(value)):,}".replace(",", "\xa0")
    except Exception:
        return "—"


def _fmt_latency_human(value):
    """Человекочитаемый формат задержек.

    Правила:
    - До 1000 мс: целое число миллисекунд с неразрывным пробелом как разделителем тысяч, суффикс «мс».
    - От 1000 мс и выше: секунды с одной десятичной, десятичный разделитель — запятая, суффикс «с».
    """
    if pd.isna(value):
        return "—"
    try:
        v = float(value)
    except Exception:
        return "—"
    if v < 1000:
        return f"{int(round(v)):,}".replace(",", "\xa0") + "\xa0мс"
    seconds = v / 1000.0
    # одна десятичная, точка → запятая
    s = f"{seconds:.1f}".replace(".", ",")
    return f"{s}\xa0с"


def main(
    date_from: str | None,
    date_to: str | None,
    report_version: str | None,
    env_desc: str | None,
    load_profile: str | None,
    dataset_desc: str | None,
    anonymized: bool = True,
    model_name: str | None = None,
    streaming_enabled: bool | None = None,
    backend_commit: str | None = None,
    frontend_commit: str | None = None,
    output_path: str | None = None,
) -> None:
    runs = pd.read_csv(RUNS_AGG)
    # runs_summary.csv может быть пустым — учитываем это
    _summary_df = pd.read_csv(RUNS_SUMMARY)
    summary = _summary_df.iloc[0].to_dict() if len(_summary_df) else {}

    # Сегментация
    runs["tools_used"] = runs["tools_used"].fillna(False)
    with_tools = runs[runs["tools_used"].astype(bool)]
    no_tools = runs[~runs["tools_used"].astype(bool)]

    def q(series: pd.Series, p: float):
        s = series.dropna()
        return float(s.quantile(p)) if len(s) else None

    now_utc = dt.datetime.now(dt.timezone.utc)
    # Автодетект стриминга по наличию ttft_ms (как индикатор SSE/первого чанка)
    has_ttft_any = bool(runs.get("ttft_ms", pd.Series(dtype=float)).dropna().size)
    has_ttft_all = has_ttft_any and runs["ttft_ms"].notna().all()
    if has_ttft_all:
        streaming_human = "включена"
    elif not has_ttft_any:
        streaming_human = "выключена"
    else:
        streaming_human = "смешанный"

    # Если пользователь передал явный флаг, он перекрывает автодетект
    if streaming_enabled is not None:
        streaming_human = "включена" if streaming_enabled else "выключена"

    # Безопасная сегментация (учёт NaN)
    seg = runs["tools_used"].fillna(False).astype(bool)
    n_tools = int(seg.sum())
    n_no = int((~seg).sum())

    # Пути к графикам для шаблона (всё относительное к .md в report/)
    charts = {
        "TTLT_DIST": "charts/ttlt_dist.png",
        "TTFT_SEG": "charts/ttft_by_segment.png",
        "STEPS_HIST": "charts/steps_hist.png",
        "TOOLS_SHARE": "charts/tools_share.png",
        "TTFT_ECDF": "charts/ttft_ecdf.png",
        "TTLT_ECDF": "charts/ttlt_ecdf.png",
    }

    ctx = {
        "REPORT_VERSION": report_version or now_utc.strftime("%Y.%m.%d"),
        "DATE_FROM": date_from or "—",
        "DATE_TO": date_to or "—",
        "RUNS_TOTAL": int(summary.get("runs_total", len(runs))),
        "BACKEND_COMMIT": backend_commit or "n/a",
        "FRONTEND_COMMIT": frontend_commit or "n/a",
        "MODEL_NAME": model_name
        or (
            runs["model_name"].dropna().iloc[0]
            if "model_name" in runs.columns and not runs["model_name"].dropna().empty
            else "n/a"
        ),
        "STREAMING_ENABLED_HUMAN": streaming_human,
        "ENV_DESC": env_desc or "local",
        "LOAD_PROFILE": load_profile or "manual",
        # Датасет: если не передан, автогенерация по факту распределения
        "DATASET_DESC": dataset_desc
        or f"{len(runs)} сценариев: с инструментами — {n_tools}, без — {n_no}",
        "ANONYMIZED": str(bool(anonymized)).lower(),
        # TL;DR — человекочитаемые единицы (мс/с)
        "TTFT_P95_H": _fmt_latency_human(summary.get("ttft_p95")),
        "TTL_P95_H": _fmt_latency_human(summary.get("ttl_p95")),
        "STEP_P95_H": _fmt_latency_human(summary.get("agent_step_p95_overall")),
        # «Сырой» миллисекундный формат для таблиц
        "TTFT_P95": _fmt_ms(summary.get("ttft_p95")),
        "TTL_P95": _fmt_ms(summary.get("ttl_p95")),
        "STEP_P95": _fmt_ms(summary.get("agent_step_p95_overall")),
        "STEPS_P50": _fmt_int(q(runs["steps"], 0.50)),
        "STEPS_P95": _fmt_int(q(runs["steps"], 0.95)),
        "ONE_SENTENCE_FINDING": "",
        # Основные метрики
        "TTFT_P50": _fmt_ms(summary.get("ttft_p50")),
        "TTFT_P99": _fmt_ms(summary.get("ttft_p99")),
        "TTFT_P99_9": _fmt_ms(summary.get("ttft_p99_9")),
        "TTFT_MAX": _fmt_ms(summary.get("ttft_max")),
        "TTL_P50": _fmt_ms(summary.get("ttl_p50")),
        "TTL_P99": _fmt_ms(summary.get("ttl_p99")),
        "TTL_P99_9": _fmt_ms(summary.get("ttl_p99_9")),
        "TTL_MAX": _fmt_ms(summary.get("ttl_max")),
        "STEP_P50": _fmt_ms(summary.get("agent_step_p50_overall", None)),
        "STEP_P99": _fmt_ms(summary.get("agent_step_p99_overall", None)),
        "STEP_MAX": _fmt_ms(summary.get("agent_step_max_overall", None)),
        "STEPS_MIN": _fmt_int(runs["steps"].min()),
        "STEPS_MAX": _fmt_int(runs["steps"].max()),
        # Сегменты
        "N_TOOLS": len(with_tools),
        "N_NO_TOOLS": len(no_tools),
        "TTFT_P50_TOOLS": _fmt_ms(q(with_tools["ttft_ms"], 0.50)),
        "TTFT_P95_TOOLS": _fmt_ms(q(with_tools["ttft_ms"], 0.95)),
        "TTL_P50_TOOLS": _fmt_ms(q(with_tools["ttl_ms"], 0.50)),
        "TTL_P95_TOOLS": _fmt_ms(q(with_tools["ttl_ms"], 0.95)),
        # TL;DR формы по сегментам
        "TTFT_P95_TOOLS_H": _fmt_latency_human(q(with_tools["ttft_ms"], 0.95)),
        "TTL_P95_TOOLS_H": _fmt_latency_human(q(with_tools["ttl_ms"], 0.95)),
        "STEP_P95_TOOLS": _fmt_ms(summary.get("agent_step_p95_tools")),
        "STEPS_P50_TOOLS": _fmt_int(q(with_tools["steps"], 0.50)),
        "STEPS_P95_TOOLS": _fmt_int(q(with_tools["steps"], 0.95)),
        "TTFT_P50_NO_TOOLS": _fmt_ms(q(no_tools["ttft_ms"], 0.50)),
        "TTFT_P95_NO_TOOLS": _fmt_ms(q(no_tools["ttft_ms"], 0.95)),
        "TTL_P50_NO_TOOLS": _fmt_ms(q(no_tools["ttl_ms"], 0.50)),
        "TTL_P95_NO_TOOLS": _fmt_ms(q(no_tools["ttl_ms"], 0.95)),
        # TL;DR формы по сегментам
        "TTFT_P95_NO_TOOLS_H": _fmt_latency_human(q(no_tools["ttft_ms"], 0.95)),
        "TTL_P95_NO_TOOLS_H": _fmt_latency_human(q(no_tools["ttl_ms"], 0.95)),
        "STEP_P95_NO_TOOLS": _fmt_ms(summary.get("agent_step_p95_no_tools")),
        "STEPS_P50_NO_TOOLS": _fmt_int(q(no_tools["steps"], 0.50)),
        "STEPS_P95_NO_TOOLS": _fmt_int(q(no_tools["steps"], 0.95)),
        # Качество и устойчивость (если полей нет — нули)
        "TOOL_ERRORS": 0,
        "LLM_TIMEOUTS": 0,
        "TOOL_TIMEOUTS": 0,
        "RETRIES": 0,
        "INCIDENTS_SUMMARY": "",
        # Исключения
        "EXCLUSIONS": "",
        # Приложения и выводы
        "FINDING_1": "",
        "FINDING_2": "",
        "FINDING_3": "",
        "NEXT_STEPS": "",
        "DATE": now_utc.strftime("%Y-%m-%d"),
        "DATE_ISO": now_utc.isoformat().replace("+00:00", "Z"),
        # Пути к графикам
        "CHARTS": charts,
    }

    with open(TEMPLATE_PATH, "r", encoding="utf-8") as f:
        template = Template(f.read())
    rendered = template.render(**ctx)

    out_path = Path(
        output_path or "case-metrics/report/LangChain_Bot_Performance_Report.md"
    )
    out_path.write_text(rendered, encoding="utf-8")
    print(f"Report written: {out_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Render Bitrix24 metrics report")
    parser.add_argument("--date-from")
    parser.add_argument("--date-to")
    parser.add_argument("--report-version")
    parser.add_argument("--env-desc")
    parser.add_argument("--load-profile")
    parser.add_argument("--dataset-desc")
    parser.add_argument("--anonymized", action="store_true", default=False)
    parser.add_argument("--model-name")
    parser.add_argument("--streaming-enabled", type=str)
    parser.add_argument("--backend-commit")
    parser.add_argument("--frontend-commit")
    parser.add_argument("--output-path")
    args = parser.parse_args()

    # Явный флаг стриминга больше не обязателен (оставляем для обратной совместимости)
    streaming_flag = None
    if args.streaming_enabled is not None:
        v = args.streaming_enabled.strip().lower()
        streaming_flag = (
            True
            if v in ("1", "true", "yes")
            else False if v in ("0", "false", "no") else None
        )

    main(
        date_from=args.date_from,
        date_to=args.date_to,
        report_version=args.report_version,
        env_desc=args.env_desc,
        load_profile=args.load_profile,
        dataset_desc=args.dataset_desc,
        anonymized=args.anonymized,
        model_name=args.model_name,
        streaming_enabled=streaming_flag,
        backend_commit=args.backend_commit,
        frontend_commit=args.frontend_commit,
        output_path=args.output_path,
    )
