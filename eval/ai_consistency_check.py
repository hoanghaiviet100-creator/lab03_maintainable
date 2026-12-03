#!/usr/bin/env python3
"""Run the AI test set twice (same input, same settings) and report rates.

Reports:
  - Overall % correct (Run 1 and Run 2)
  - Should-refuse % correct (Safe Refusal Rate, cases with expect_abstain)
  - Run-twice consistency between Run 1 and Run 2

  python eval/ai_consistency_check.py
"""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "src"))  # use this folder's code

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("LLM_PROVIDER", "stub")  

from assistant_core.config import load_settings
from assistant_core.knowledge import Handbook, OfficeDirectory
from assistant_core.llm import make_llm
from assistant_core.models import Message
from assistant_core.rag.answerer import RagAnswerer
from assistant_core.rag.chunker import load_folder
from assistant_core.rag.index import make_index
from assistant_core.responder import TemplateResponder
from assistant_core.service import AssistantService

CASES_PATH = Path("eval/cases.jsonl")


def correct(case: dict, resp) -> bool:
    """Same grading rule as eval/compare_paths.py."""
    if case.get("expect_abstain"):
        return resp.path == "abstain" or resp.intent.value == "unknown"
    if "expect_contains" in case:
        return case["expect_contains"] in resp.answer
    return any(s.id == case["expect_source"] for s in resp.sources)


def build_service(settings):
    """Build a fresh AssistantService with the full (retrieval + LLM) path."""
    offices = OfficeDirectory.from_csv(settings.data_dir / "offices.csv")
    handbook = Handbook.from_json(settings.data_dir / "handbook.json")
    index = make_index(settings.retrieval_kind, load_folder(settings.kb_dir))
    provider = settings.llm_provider if settings.llm_provider != "template" else "stub"
    llm = make_llm(
        provider,
        settings.llm_model,
        settings.llm_base_url,
        settings.llm_api_key,
        settings.llm_timeout_s,
    )
    rag = RagAnswerer(index, llm, settings.retrieval_min_score, prompt_version=settings.prompt_version)
    return AssistantService(settings, offices, handbook, TemplateResponder(), rag), llm.name


def run_once(settings, cases: list[dict]):
    svc, llm_name = build_service(settings)
    responses = {c["id"]: svc.handle(Message(text=c["question"])) for c in cases}
    return responses, llm_name


def decision(resp) -> tuple:
    """What the assistant decided: path, intent and which sources it used."""
    return (resp.path, resp.intent.value, tuple(s.id for s in resp.sources))


def pct(num: int, den: int) -> str:
    return f"{num}/{den} = {num / den:.1%}" if den else "n/a"


def main() -> int:
    settings = load_settings()
    lines = CASES_PATH.read_text(encoding="utf-8").splitlines()
    cases = [json.loads(line) for line in lines if line.strip()]
    refuse_ids = {c["id"] for c in cases if c.get("expect_abstain")}

    r1, llm_name = run_once(settings, cases)
    r2, _ = run_once(settings, cases)

    ok1 = {c["id"]: correct(c, r1[c["id"]]) for c in cases}
    ok2 = {c["id"]: correct(c, r2[c["id"]]) for c in cases}
    same_text = [c["id"] for c in cases if r1[c["id"]].answer == r2[c["id"]].answer]
    same_decision = [c["id"] for c in cases if decision(r1[c["id"]]) == decision(r2[c["id"]])]

    print(f"LLM provider: {llm_name} | cases: {len(cases)} (should-refuse: {len(refuse_ids)})")
    print(f"Overall correct  Run 1: {pct(sum(ok1.values()), len(cases))}")
    print(f"Overall correct  Run 2: {pct(sum(ok2.values()), len(cases))}")
    print(f"Should-refuse    Run 1: {pct(sum(ok1[i] for i in refuse_ids), len(refuse_ids))}")
    print(f"Should-refuse    Run 2: {pct(sum(ok2[i] for i in refuse_ids), len(refuse_ids))}")
    print(f"Consistency (identical answer text): {pct(len(same_text), len(cases))}")
    print(f"Consistency (same decision/sources): {pct(len(same_decision), len(cases))}")
    print("Failed in Run 1:", " ".join(i for i, ok in ok1.items() if not ok) or "none")
    print("Failed in Run 2:", " ".join(i for i, ok in ok2.items() if not ok) or "none")
    print("Inconsistent   :", " ".join(i for i in ok1 if i not in same_decision) or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
