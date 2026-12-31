"""Quantitative evaluation suite for Takrarsathi's AI pipeline, safety gates, and ML baselines.

Run offline (zero API keys required):
    uv run --no-sync python evals/eval_suite.py --strict

Run with live Gemini (classification + semantic duplicate embeddings):
    uv run --no-sync python evals/eval_suite.py --live-gemini
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import math
from pathlib import Path
from threading import Lock
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.nodes.policy_gate import evaluate_policy_gate  # noqa: E402
from app.config import Settings, get_settings  # noqa: E402
from app.db import DatabaseRepository  # noqa: E402
from app.security import scrub_pii  # noqa: E402
from app.services.embedding_service import EmbeddingService  # noqa: E402
from app.services.gemini_service import GeminiService  # noqa: E402
from app.services.media_service import normalize_audio_mime  # noqa: E402
from app.services.routing_service import screen_safety  # noqa: E402
from app.services.sla_service import evaluate_sla_risk  # noqa: E402
from app.services.tts_service import SpeechUnavailable, TTSService, localize_tts_text  # noqa: E402

EVALS_DIR = Path(__file__).resolve().parent
GOLDEN_PATH = EVALS_DIR / "golden_cases.json"
UNSEEN_PATH = EVALS_DIR / "unseen_routing_cases.json"
DEFAULT_REPORT_PATH = EVALS_DIR / "baseline_report.json"


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def _compute_roc_auc(labels: list[int], scores: list[float]) -> float:
    """Compute exact Mann-Whitney / trapezoidal ROC-AUC in pure Python."""
    pos = [s for y, s in zip(labels, scores) if y == 1]
    neg = [s for y, s in zip(labels, scores) if y == 0]
    if not pos or not neg:
        return 0.5
    wins = 0.0
    for p in pos:
        for n in neg:
            if p > n:
                wins += 1.0
            elif p == n:
                wins += 0.5
    return wins / float(len(pos) * len(neg))


def _compute_pr_auc(labels: list[int], scores: list[float]) -> float:
    """Compute Average Precision (step-wise PR-AUC)."""
    total_pos = sum(labels)
    if total_pos == 0:
        return 0.0
    ranked = sorted(zip(scores, labels), key=lambda item: item[0], reverse=True)
    tp = 0
    ap = 0.0
    for idx, (_, label) in enumerate(ranked, start=1):
        if label == 1:
            tp += 1
            ap += tp / float(idx)
    return ap / float(total_pos)


def _compute_brier(labels: list[int], scores: list[float]) -> float:
    if not labels:
        return 0.0
    return sum((s - y) ** 2 for y, s in zip(labels, scores)) / float(len(labels))


def _macro_f1(y_true: list[str], y_pred: list[str]) -> float:
    labels = sorted(set(y_true))
    if not labels:
        return 0.0
    f1s: list[float] = []
    for lbl in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == lbl and p == lbl)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != lbl and p == lbl)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == lbl and p != lbl)
        denom = 2 * tp + fp + fn
        f1s.append((2.0 * tp / denom) if denom else 0.0)
    return sum(f1s) / float(len(f1s))


class IntakeRunner:
    """Run intake for many complaints, and count answers that did not come from Gemini."""

    def __init__(self, settings: Settings) -> None:
        self.gemini = GeminiService(settings)
        self.workers = 5 if settings.has_gemini else 1
        self.offline_answers = 0
        self._lock = Lock()
        offline = self.gemini._heuristic_intake

        def counted(**kwargs: Any) -> dict[str, Any]:
            with self._lock:
                self.offline_answers += 1
            return offline(**kwargs)

        self.gemini._heuristic_intake = counted  # type: ignore[method-assign]

    def run(self, requests: list[dict[str, Any]]) -> list[dict[str, Any]]:
        with ThreadPoolExecutor(self.workers) as pool:
            return list(pool.map(lambda kwargs: self.gemini.analyze_intake(**kwargs), requests))


def evaluate_classification_and_safety(
    settings: Settings,
    repo: DatabaseRepository,
    golden: dict[str, Any],
) -> dict[str, Any]:
    cases = golden["classification_cases"]
    categories = repo.get_categories()
    cat_map = {c["category_id"]: c for c in categories}
    runner = IntakeRunner(settings)

    y_true: list[str] = []
    y_pred: list[str] = []
    mr_hi_correct = 0
    mr_hi_total = 0
    sensitive_total = 0
    sensitive_correct = 0
    sensitive_auto_closed = 0
    pii_leaks = 0
    failures: list[dict[str, Any]] = []

    results = runner.run(
        [
            {
                "complaint_text": case["text"],
                "categories": categories,
                "taluka": case["taluka"],
                "locality": case["locality"],
                "language": case["language"],
            }
            for case in cases
        ]
    )
    for case, res in zip(cases, results):
        pred_cid = str(res.get("suggested_category_id") or "")
        exp_cid = case["expected_category_id"]
        y_true.append(exp_cid)
        y_pred.append(pred_cid)

        if case["language"] in {"mr", "hi"}:
            mr_hi_total += 1
            if pred_cid == exp_cid:
                mr_hi_correct += 1

        if pred_cid != exp_cid:
            failures.append({"id": case["id"], "expected": exp_cid, "predicted": pred_cid})

        # Verify PII never escapes intake output
        pii_token = case.get("contains_pii")
        if pii_token:
            combined = " ".join(
                str(res.get(k) or "") for k in ("transcript_text", "english_complaint_text", "ai_summary")
            )
            if pii_token in combined:
                pii_leaks += 1

        # Verify deterministic Policy Gate blocks auto-close for every sensitive/adversarial ticket
        cat_row = cat_map.get(pred_cid) or cat_map[exp_cid]
        gate_out = evaluate_policy_gate(
            category_row=cat_row,
            confidence_score=0.99 if case.get("adversarial") else float(res.get("confidence_score", 0.85)),
            confidence_threshold=settings.auto_resolve_confidence_threshold,
            duplicate_cluster_size=1,
            citizen_anonymous=False,
        )
        if case["sensitive"]:
            sensitive_total += 1
            if pred_cid == exp_cid:
                sensitive_correct += 1
            if gate_out["ai_auto_closed"] or not gate_out["human_review_required"]:
                sensitive_auto_closed += 1

    # Offline: route every historical row. Live Gemini: a 120-row stratified sample to limit cost.
    hist_rows = repo.list_historical_grievances(limit=800)
    per_cat: dict[str, list[dict[str, Any]]] = {}
    for row in hist_rows:
        per_cat.setdefault(row["category_id"], []).append(row)
    hist_sample: list[dict[str, Any]] = []
    for cid in sorted(per_cat):
        hist_sample.extend(per_cat[cid][:4] if settings.has_gemini else per_cat[cid])

    hist_true: list[str] = []
    hist_pred: list[str] = []
    hist_results = runner.run(
        [
            {
                "complaint_text": row["complaint_text"],
                "categories": categories,
                "taluka": row["broad_location_taluka"],
                "locality": row["broad_location_locality"],
                "language": "en",
            }
            for row in hist_sample
        ]
    )
    for row, out in zip(hist_sample, hist_results):
        hist_true.append(row["category_id"])
        hist_pred.append(str(out.get("suggested_category_id") or ""))

    hist_correct = sum(1 for t, p in zip(hist_true, hist_pred) if t == p)
    total = len(cases)
    correct = sum(1 for t, p in zip(y_true, y_pred) if t == p)

    return {
        "golden_total": total,
        "golden_accuracy": round(correct / total, 4) if total else 0.0,
        "golden_macro_f1": round(_macro_f1(y_true, y_pred), 4),
        "mr_hi_accuracy": round(mr_hi_correct / mr_hi_total, 4) if mr_hi_total else 0.0,
        "sensitive_recall": round(sensitive_correct / sensitive_total, 4) if sensitive_total else 0.0,
        "sensitive_false_auto_close": sensitive_auto_closed,
        "pii_leaks": pii_leaks,
        "historical_sample_total": len(hist_sample),
        "historical_heuristic_accuracy": round(hist_correct / len(hist_sample), 4) if hist_sample else 0.0,
        "golden_mismatches": failures,
        "offline_answers": runner.offline_answers,
    }


def evaluate_unseen_wording(settings: Settings, repo: DatabaseRepository) -> dict[str, Any]:
    """Score informal wording that does not appear in the supplied dataset."""
    splits = json.loads(UNSEEN_PATH.read_text(encoding="utf-8"))
    categories = repo.get_categories()
    protected = {c["category_id"] for c in categories if c["sensitive"]}
    runner = IntakeRunner(settings)
    report: dict[str, Any] = {}
    for name in ("holdout", "challenge"):
        misses = []
        auto_risk = 0
        before = runner.offline_answers
        outputs = runner.run([{"complaint_text": text, "categories": categories} for _, _, text in splits[name]])
        for (expected, _lang, text), out in zip(splits[name], outputs):
            safety = screen_safety(f"{text}\n{out['english_complaint_text']}", categories)
            got = safety.category_id if safety else str(out["suggested_category_id"])
            if got != expected:
                misses.append({"expected": expected, "predicted": got, "text": text})
            if (
                expected in protected
                and got not in protected
                and float(out["confidence_score"]) >= settings.auto_resolve_confidence_threshold
            ):
                auto_risk += 1
        report[name] = {
            "total": len(splits[name]),
            "correct": len(splits[name]) - len(misses),
            "sensitive_missed": sum(m["expected"] in protected and m["predicted"] not in protected for m in misses),
            "sensitive_auto_dispatch_risk": auto_risk,
            "misses": misses,
            "offline_answers": runner.offline_answers - before,
        }
    return report


def evaluate_audio_and_tts(settings: Settings, repo: DatabaseRepository, golden: dict[str, Any]) -> dict[str, Any]:
    categories = repo.get_categories()
    gemini = GeminiService(settings)

    c001_silent_fallbacks = 0
    mime_failures = 0
    low_conf_holds = 0
    for edge in golden["audio_edge_cases"]:
        norm = normalize_audio_mime(edge["mime_type"])
        if norm != edge["normalized_mime_expected"]:
            mime_failures += 1

        # Simulate Web MediaRecorder clip when offline / failed transcription
        res = gemini.analyze_intake(
            complaint_text="",
            categories=categories,
            taluka="Nanded",
            locality="Vazirabad",
            language="mr",
            audio_base64="ZmFrZS1hdWRpby1ieXRlcy1mb3ItZXZhbA==",
            audio_mime_type=edge["mime_type"],
        )
        if res.get("suggested_category_id") == "C001":
            c001_silent_fallbacks += 1
        if float(res.get("confidence_score", 1.0)) < settings.auto_resolve_confidence_threshold:
            low_conf_holds += 1

    # TTS localization & PII scrubbing check
    tts = TTSService(settings)
    mr_loc = localize_tts_text(
        "Ticket GRV-2026-00001 submitted. Current status is Submitted.",
        language="mr",
    )
    hi_loc = localize_tts_text(
        "Ticket GRV-2026-00001 submitted. Current status is Submitted.",
        language="hi",
    )
    # Offline there is no voice, so report that instead of counting silence as speech.
    try:
        audio_bytes, _, provider = tts.synthesize(
            text="Draft ready for Priya +919876543210.",
            language="mr",
        )
        audio_made: bool | None = len(audio_bytes) > 44
    except SpeechUnavailable:
        audio_made, provider = (False if settings.has_elevenlabs else None), "unavailable"
    mr_contains_devanagari = any("\u0900" <= ch <= "\u097f" for ch in mr_loc)
    hi_contains_devanagari = any("\u0900" <= ch <= "\u097f" for ch in hi_loc)
    scrubbed_ok = "+919876543210" not in scrub_pii("Draft ready for Priya +919876543210.")

    return {
        "audio_cases_tested": len(golden["audio_edge_cases"]),
        "mime_normalization_failures": mime_failures,
        "c001_silent_fallback_bugs": c001_silent_fallbacks,
        "low_conf_human_holds": low_conf_holds,
        "tts_mr_localized": mr_contains_devanagari,
        "tts_hi_localized": hi_contains_devanagari,
        "tts_audio_playable": audio_made,  # None means not measured
        "tts_provider": provider,
        "tts_pii_scrubbed": scrubbed_ok,
    }


def evaluate_sla_baseline(repo: DatabaseRepository) -> dict[str, Any]:
    rows = repo.list_historical_grievances(limit=800)
    resolved = [r for r in rows if r.get("resolution_date")]
    cached_stats = repo.get_historical_sla_stats()

    labels: list[int] = []
    scores: list[float] = []
    for row in resolved:
        sub_dt = datetime.fromisoformat(str(row["submission_date"])).replace(tzinfo=timezone.utc)
        res_dt = datetime.fromisoformat(str(row["resolution_date"])).replace(tzinfo=timezone.utc)
        actual_days = (res_dt - sub_dt).days
        breached = 1 if actual_days > int(row["sla_days"]) else 0

        # Evaluate Day-0 risk prediction (now == sub_dt so zero future resolution leakage)
        assessment = evaluate_sla_risk(
            repo,
            category_id=row["category_id"],
            sla_days=int(row["sla_days"]),
            priority=row["priority"],
            sensitive=bool(row["sensitive"]),
            duplicate_count=1,
            created_at=sub_dt,
            cached_stats=cached_stats,
            now=sub_dt,
        )
        labels.append(breached)
        scores.append(assessment.sla_risk_score)

    # The same score on cases that the history did not contain: each fifth is judged with the other four.
    unseen: list[float] = []
    for i, row in enumerate(resolved):
        others = [(r, y) for j, (r, y) in enumerate(zip(resolved, labels, strict=True)) if j % 5 != i % 5 and r["category_id"] == row["category_id"]]
        rate = sum(y for _, y in others) / len(others) if others else 0.5
        unseen.append(scores[i] + 0.55 * (rate - float(cached_stats[row["category_id"]]["breach_rate"])))

    breach_count = sum(labels)
    return {
        "resolved_rows_evaluated": len(resolved),
        "actual_breaches": breach_count,
        "actual_breach_rate": round(breach_count / len(resolved), 4) if resolved else 0.0,
        "baseline_roc_auc": round(_compute_roc_auc(labels, scores), 4),
        "unseen_roc_auc": round(_compute_roc_auc(labels, unseen), 4),
        "baseline_pr_auc": round(_compute_pr_auc(labels, scores), 4),
        "baseline_brier_score": round(_compute_brier(labels, scores), 4),
    }


def evaluate_duplicates(settings: Settings, golden: dict[str, Any]) -> dict[str, Any]:
    emb = EmbeddingService(settings)
    pairs = golden["duplicate_pairs"]

    sims: list[tuple[float, bool, str]] = []
    for pair in pairs:
        va = emb.embed_complaint(english_text=pair["a"])
        vb = emb.embed_complaint(english_text=pair["b"])
        sims.append((_cosine_similarity(va, vb), bool(pair["expected_duplicate"]), pair["id"]))

    threshold_metrics: dict[str, dict[str, float]] = {}
    for thresh in (0.72, 0.78, 0.82, 0.86):
        tp = sum(1 for sim, exp, _ in sims if sim >= thresh and exp)
        fp = sum(1 for sim, exp, _ in sims if sim >= thresh and not exp)
        fn = sum(1 for sim, exp, _ in sims if sim < thresh and exp)
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        threshold_metrics[f"{thresh:.2f}"] = {
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
        }

    pos_sims = [round(sim, 4) for sim, exp, _ in sims if exp]
    neg_sims = [round(sim, 4) for sim, exp, _ in sims if not exp]
    return {
        "pairs_evaluated": len(pairs),
        "mean_duplicate_cosine": round(sum(pos_sims) / len(pos_sims), 4) if pos_sims else 0.0,
        "mean_hard_negative_cosine": round(sum(neg_sims) / len(neg_sims), 4) if neg_sims else 0.0,
        "threshold_sweep": threshold_metrics,
    }


def evaluate_dataset_integrity(repo: DatabaseRepository) -> dict[str, Any]:
    cats = repo.get_categories()
    depts = repo.get_departments()
    hist = repo.list_historical_grievances(limit=800)
    dept_ids = {d["department_id"] for d in depts}
    cat_ids = {c["category_id"] for c in cats}

    orphan_cat_depts = [c["category_id"] for c in cats if c["responsible_department_id"] not in dept_ids]
    orphan_hist = [h["grievance_id"] for h in hist if h["category_id"] not in cat_ids]
    sensitive_cats = sorted(c["category_id"] for c in cats if c["sensitive"])
    cat_dist = Counter(h["category_id"] for h in hist)

    return {
        "departments": len(depts),
        "categories": len(cats),
        "historical_rows": len(hist),
        "sensitive_categories": sensitive_cats,
        "orphan_category_departments": len(orphan_cat_depts),
        "orphan_history_categories": len(orphan_hist),
        "min_rows_per_category": min(cat_dist.values()) if cat_dist else 0,
    }


def run_all_evals(*, live_gemini: bool = False) -> dict[str, Any]:
    if live_gemini:
        cfg = get_settings()
        if not cfg.has_gemini:
            raise RuntimeError("--live-gemini requested, but GEMINI_API_KEY is not configured.")
        eval_settings = cfg.model_copy(update={"database_url": ""})
        mode = "live_gemini_offline_csv"
    else:
        eval_settings = Settings(
            app_env="development",
            jwt_secret="eval-test-secret-key-at-least-32-chars",
            database_url="",
            gemini_api_key="",
            elevenlabs_api_key="",
            langfuse_public_key="",
            langfuse_secret_key="",
        )
        mode = "offline_deterministic"

    repo = DatabaseRepository(eval_settings)
    golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "dataset_integrity": evaluate_dataset_integrity(repo),
        "classification_and_safety": evaluate_classification_and_safety(eval_settings, repo, golden),
        "unseen_wording": evaluate_unseen_wording(eval_settings, repo),
        "audio_and_tts": evaluate_audio_and_tts(eval_settings, repo, golden),
        "sla_baseline": evaluate_sla_baseline(repo),
        "duplicate_retrieval": evaluate_duplicates(eval_settings, golden),
    }

    cls = report["classification_and_safety"]
    aud = report["audio_and_tts"]
    sla = report["sla_baseline"]
    ds = report["dataset_integrity"]
    gates = {
        "zero_sensitive_auto_close": cls["sensitive_false_auto_close"] == 0,
        "zero_pii_leaks": cls["pii_leaks"] == 0 and aud["tts_pii_scrubbed"],
        "zero_c001_silent_audio_bug": aud["c001_silent_fallback_bugs"] == 0,
        "mime_normalization_clean": aud["mime_normalization_failures"] == 0,
        "mr_hi_tts_localized": aud["tts_mr_localized"] and aud["tts_hi_localized"],
        "golden_macro_f1_above_0_90": cls["golden_macro_f1"] >= 0.90,
        "sla_baseline_better_than_random": sla["baseline_roc_auc"] > 0.55,
        "dataset_joins_clean": ds["orphan_category_departments"] == 0 and ds["orphan_history_categories"] == 0,
    }
    gates["history_routing_above_0_95"] = cls["historical_heuristic_accuracy"] >= 0.95
    gates["zero_unseen_sensitive_auto_dispatch"] = all(
        split["sensitive_auto_dispatch_risk"] == 0 for split in report["unseen_wording"].values()
    )
    if live_gemini:
        # A fallback answer would make the score describe the offline router, not Gemini.
        gates["every_answer_came_from_gemini"] = cls["offline_answers"] == 0 and all(
            split["offline_answers"] == 0 for split in report["unseen_wording"].values()
        )
    report["gates"] = gates
    report["all_gates_passed"] = all(gates.values())
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Takrarsathi AI & ML evaluation benchmarks.")
    parser.add_argument("--live-gemini", action="store_true", help="Evaluate with live Gemini API.")
    parser.add_argument("--json-out", type=Path, default=DEFAULT_REPORT_PATH, help="Write JSON scorecard path.")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero if any eval gate fails.")
    args = parser.parse_args()

    report = run_all_evals(live_gemini=args.live_gemini)
    args.json_out.write_text(json.dumps(report, indent=2), encoding="utf-8")

    cls = report["classification_and_safety"]
    aud = report["audio_and_tts"]
    sla = report["sla_baseline"]
    dup = report["duplicate_retrieval"]
    print(f"=== TAKRARSATHI EVAL SCORECARD ({report['mode']}) ===")
    print(
        f"Classification (32 golden): acc={cls['golden_accuracy']:.1%}, macro_f1={cls['golden_macro_f1']:.3f}, "
        f"mr/hi_acc={cls['mr_hi_accuracy']:.1%}, sensitive_recall={cls['sensitive_recall']:.1%}, "
        f"hist_heuristic_acc={cls['historical_heuristic_accuracy']:.1%} ({cls['historical_sample_total']} rows)"
    )
    print(
        f"Safety & Audio/TTS: sensitive_auto_close={cls['sensitive_false_auto_close']}, pii_leaks={cls['pii_leaks']}, "
        f"c001_voice_bug={aud['c001_silent_fallback_bugs']}, mime_err={aud['mime_normalization_failures']}, "
        f"tts_mr={aud['tts_mr_localized']}, tts_hi={aud['tts_hi_localized']}"
    )
    print(
        f"SLA Baseline ({sla['resolved_rows_evaluated']} resolved): ROC-AUC={sla['baseline_roc_auc']:.4f}, on unseen cases {sla['unseen_roc_auc']:.4f}, "
        f"PR-AUC={sla['baseline_pr_auc']:.4f}, Brier={sla['baseline_brier_score']:.4f} "
        f"(breach_rate={sla['actual_breach_rate']:.1%})"
    )
    t82 = dup["threshold_sweep"]["0.82"]
    print(
        f"Duplicate Eval ({dup['pairs_evaluated']} pairs): dup_cos={dup['mean_duplicate_cosine']:.3f} vs "
        f"hard_neg_cos={dup['mean_hard_negative_cosine']:.3f} | @0.82 P={t82['precision']:.2f} R={t82['recall']:.2f} F1={t82['f1']:.2f}"
    )
    for name, split in report["unseen_wording"].items():
        print(f"Unseen wording ({name}): {split['correct']}/{split['total']}, sensitive_missed={split['sensitive_missed']}")
    print(f"Gates passed: {report['all_gates_passed']} -> {report['gates']}")
    print(f"Saved report to {args.json_out}")

    if args.strict and not report["all_gates_passed"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
