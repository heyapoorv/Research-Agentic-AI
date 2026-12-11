"""
Idempotent PostgreSQL persistence for LangGraph research run state.
"""
from __future__ import annotations

import json
import uuid
from typing import Any
from urllib.parse import urlparse

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.claims import Claim, ClaimEvidence, Evidence, Verification
from app.models.enums import (
    AgentEventType,
    ClaimStatus,
    ReportStatus,
    RunStatus,
    SourceType,
    TaskStatus,
    VerificationStatus,
)
from app.models.observability import AgentEvent
from app.models.reports import Citation, Report
from app.models.research import ResearchTask
from app.models.sources import Source
from app.repositories import ReportRepository, ResearchRunRepository

logger = structlog.get_logger(__name__)

_NODE_TO_RUN_STATUS: dict[str, RunStatus] = {
    "initialize": RunStatus.PLANNING,
    "planner": RunStatus.PLANNING,
    "task_dispatcher": RunStatus.RESEARCHING,
    "research": RunStatus.RESEARCHING,
    "extraction": RunStatus.RESEARCHING,
    "claim_extraction": RunStatus.RESEARCHING,
    "verification": RunStatus.VERIFYING,
    "contradiction_detection": RunStatus.VERIFYING,
    "completeness_check": RunStatus.VERIFYING,
    "synthesis": RunStatus.SYNTHESIZING,
    "human_approval": RunStatus.REPORTING,
    "report_generation": RunStatus.REPORTING,
    "citation_validation": RunStatus.REPORTING,
}

_VERIF_TO_CLAIM_STATUS: dict[str, ClaimStatus] = {
    "SUPPORTED": ClaimStatus.VERIFIED,
    "PARTIALLY_SUPPORTED": ClaimStatus.VERIFIED,
    "CONTRADICTED": ClaimStatus.CONTRADICTED,
    "INSUFFICIENT_EVIDENCE": ClaimStatus.UNVERIFIABLE,
    "UNVERIFIED": ClaimStatus.UNVERIFIABLE,
}

_VERIF_TO_ENUM: dict[str, VerificationStatus] = {
    "SUPPORTED": VerificationStatus.CONFIRMED,
    "PARTIALLY_SUPPORTED": VerificationStatus.UNCERTAIN,
    "CONTRADICTED": VerificationStatus.CONTRADICTED,
    "INSUFFICIENT_EVIDENCE": VerificationStatus.UNCERTAIN,
    "UNVERIFIED": VerificationStatus.UNCERTAIN,
}


def _stable_uuid(run_id: str, key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{run_id}:{key}"))


def _format_synthesis_preview(synthesis_raw: str | dict[str, Any] | None) -> str:
    if not synthesis_raw:
        return "## Draft Synthesis\n\nResearch synthesis is ready for review."
    try:
        data = json.loads(synthesis_raw) if isinstance(synthesis_raw, str) else synthesis_raw
    except Exception:
        return str(synthesis_raw)

    sections = [
        ("Key Findings", data.get("key_findings", [])),
        ("Patterns", data.get("patterns", [])),
        ("Agreements", data.get("agreements", [])),
        ("Disagreements", data.get("disagreements", [])),
        ("Limitations", data.get("limitations", [])),
        ("Conclusions", data.get("conclusions", [])),
    ]
    lines = ["# Synthesis Preview (Awaiting Approval)\n"]
    for heading, items in sections:
        if not items:
            continue
        lines.append(f"## {heading}")
        for item in items:
            stmt = item.get("statement", "") if isinstance(item, dict) else str(item)
            if stmt:
                lines.append(f"- {stmt}")
        lines.append("")
    return "\n".join(lines).strip()


def status_for_node(node_name: str) -> RunStatus | None:
    return _NODE_TO_RUN_STATUS.get(node_name)


async def record_node_event(
    session: AsyncSession,
    run_id: str,
    node_name: str,
    state_update: dict[str, Any] | Any,
) -> None:
    """Persist an AgentEvent and update RunStatus when transitioning phases."""
    run_repo = ResearchRunRepository(session)
    new_status = status_for_node(node_name)
    if new_status is not None:
        await run_repo.update_status(run_id, new_status)

    agent_name = "system"
    payload: dict[str, Any] = {}
    if isinstance(state_update, dict):
        agent_name = str(state_update.get("current_agent") or node_name)
        for k, v in state_update.items():
            if k not in ("documents", "chunks", "report"):
                payload[k] = v

    event = AgentEvent(
        run_id=run_id,
        agent_name=agent_name,
        event_type=AgentEventType.STATE_TRANSITION,
        node_name=node_name,
        payload_json=json.dumps(payload, default=str)[:8000],
    )
    session.add(event)
    await session.commit()


async def persist_run_snapshot(
    session: AsyncSession,
    run_id: str,
    values: dict[str, Any],
    *,
    awaiting_review: bool = False,
    final: bool = False,
) -> None:
    """
    Idempotently persist tasks, sources, evidence, claims, verifications,
    report, citations, and final RunStatus for a LangGraph run snapshot.
    """
    completed_ids = set(values.get("completed_tasks", []))
    failed_ids = set(values.get("failed_tasks", []))

    # 1. Tasks
    for idx, task in enumerate(values.get("tasks", [])):
        raw_tid = str(task.get("task_id") or f"task_{idx}")
        db_tid = _stable_uuid(run_id, f"task:{raw_tid}")
        if raw_tid in completed_ids:
            t_status = TaskStatus.COMPLETED
        elif raw_tid in failed_ids:
            t_status = TaskStatus.FAILED
        else:
            t_status = TaskStatus.PENDING

        existing = await session.get(ResearchTask, db_tid)
        desc = str(task.get("description") or task.get("question") or "")
        if existing:
            existing.status = t_status
            existing.description = desc
        else:
            session.add(
                ResearchTask(
                    id=db_tid,
                    run_id=run_id,
                    task_index=idx,
                    description=desc,
                    status=t_status,
                )
            )

    # 2. Sources
    source_id_map: dict[str, str] = {}
    for idx, src in enumerate(values.get("sources", [])):
        raw_sid = str(src.get("id") or src.get("url") or f"src_{idx}")
        db_sid = _stable_uuid(run_id, f"source:{raw_sid}")
        source_id_map[raw_sid] = db_sid
        if src.get("url"):
            source_id_map[str(src["url"])] = db_sid

        url = str(src.get("url") or "")
        domain = urlparse(url).netloc if url else None
        raw_score = src.get("score")
        rel_score = (
            min(float(raw_score) / 100.0, 1.0)
            if isinstance(raw_score, (int, float)) and raw_score > 1
            else (float(raw_score) if isinstance(raw_score, (int, float)) else None)
        )
        src_type = SourceType.PDF if url.lower().endswith(".pdf") else SourceType.WEB

        existing = await session.get(Source, db_sid)
        if not existing:
            session.add(
                Source(
                    id=db_sid,
                    run_id=run_id,
                    url=url,
                    title=(src.get("title") or "")[:1024] or None,
                    source_type=src_type,
                    domain=(domain or "")[:255] or None,
                    raw_content=src.get("snippet"),
                    relevance_score=rel_score,
                )
            )

    await session.flush()

    # 3. Evidence
    evidence_id_map: dict[str, str] = {}
    for idx, ev in enumerate(values.get("evidence", [])):
        raw_eid = str(ev.get("evidence_id") or f"ev_{idx}")
        db_eid = _stable_uuid(run_id, f"evidence:{raw_eid}")
        raw_sid = str(ev.get("source_id") or "")
        db_sid = source_id_map.get(raw_sid)
        if not db_sid:
            continue
        evidence_id_map[raw_eid] = db_eid
        if not await session.get(Evidence, db_eid):
            session.add(
                Evidence(
                    id=db_eid,
                    source_id=db_sid,
                    chunk_id=None,
                    text=str(ev.get("evidence_text") or ""),
                )
            )

    await session.flush()

    # 4. Claims + Verification status
    verif_by_claim: dict[str, dict[str, Any]] = {
        str(v.get("claim_id")): v
        for v in values.get("verification_results", [])
        if v.get("claim_id")
    }
    claim_id_map: dict[str, str] = {}

    for idx, cl in enumerate(values.get("claims", [])):
        raw_cid = str(cl.get("claim_id") or f"claim_{idx}")
        db_cid = _stable_uuid(run_id, f"claim:{raw_cid}")
        claim_id_map[raw_cid] = db_cid

        verif = verif_by_claim.get(raw_cid)
        v_status_str = str(verif.get("status", "")) if verif else ""
        c_status = _VERIF_TO_CLAIM_STATUS.get(v_status_str, ClaimStatus.EXTRACTED)
        conf_raw = verif.get("confidence") if verif else None
        conf = (
            min(float(conf_raw) / 100.0, 1.0)
            if isinstance(conf_raw, (int, float)) and conf_raw > 1
            else (float(conf_raw) if isinstance(conf_raw, (int, float)) else None)
        )

        existing_claim = await session.get(Claim, db_cid)
        if existing_claim:
            existing_claim.status = c_status
            existing_claim.confidence_score = conf
        else:
            session.add(
                Claim(
                    id=db_cid,
                    run_id=run_id,
                    text=str(cl.get("claim_text") or ""),
                    status=c_status,
                    confidence_score=conf,
                )
            )

        await session.flush()

        for raw_eid in cl.get("related_evidence_ids", []):
            db_eid = evidence_id_map.get(str(raw_eid))
            if not db_eid:
                continue
            existing_link = (
                await session.execute(
                    select(ClaimEvidence).where(
                        ClaimEvidence.claim_id == db_cid,
                        ClaimEvidence.evidence_id == db_eid,
                    )
                )
            ).scalar_one_or_none()
            if not existing_link:
                session.add(
                    ClaimEvidence(claim_id=db_cid, evidence_id=db_eid, supports=True)
                )

        if verif:
            raw_vid = str(verif.get("verification_id") or f"verif_{raw_cid}")
            db_vid = _stable_uuid(run_id, f"verif:{raw_vid}")
            if not await session.get(Verification, db_vid):
                session.add(
                    Verification(
                        id=db_vid,
                        claim_id=db_cid,
                        status=_VERIF_TO_ENUM.get(v_status_str, VerificationStatus.UNCERTAIN),
                        confidence_score=conf or 0.0,
                        reasoning=verif.get("reasoning"),
                    )
                )

    # 5. Report & Citations
    report_repo = ReportRepository(session)
    report_row = await report_repo.get_by_run(run_id)
    report_text = values.get("report")
    if not report_text and awaiting_review:
        report_text = _format_synthesis_preview(values.get("synthesis"))

    if report_text:
        target_status = (
            ReportStatus.PUBLISHED
            if final
            else (ReportStatus.PENDING_REVIEW if awaiting_review else ReportStatus.DRAFT)
        )
        if report_row is None:
            report_row = Report(
                id=_stable_uuid(run_id, "report:v1"),
                run_id=run_id,
                version=1,
                title=str(values.get("research_plan") or values.get("user_query") or "Research Report")[:1024],
                executive_summary=report_text,
                status=target_status,
                citation_completeness=values.get("citation_completeness"),
                citation_correctness=values.get("citation_correctness"),
            )
            session.add(report_row)
        else:
            report_row.executive_summary = report_text
            report_row.status = target_status
            report_row.citation_completeness = values.get("citation_completeness")
            report_row.citation_correctness = values.get("citation_correctness")

        await session.flush()

        # Persist Citations linking claims to sources where resolvable
        for cit in values.get("citations", []):
            raw_sid = str(cit.get("source_id") or "")
            db_sid = source_id_map.get(raw_sid)
            if not db_sid:
                continue
            # Link to first verified claim associated with this source if available
            matching_claim_id = None
            for cl in values.get("claims", []):
                for eid in cl.get("related_evidence_ids", []):
                    ev_match = next(
                        (e for e in values.get("evidence", []) if e.get("evidence_id") == eid and e.get("source_id") == raw_sid),
                        None,
                    )
                    if ev_match:
                        matching_claim_id = claim_id_map.get(str(cl.get("claim_id")))
                        break
                if matching_claim_id:
                    break

            if matching_claim_id:
                db_cit_id = _stable_uuid(run_id, f"citation:{cit.get('index')}:{db_sid}")
                if not await session.get(Citation, db_cit_id):
                    title = cit.get("title") or "Source"
                    url = cit.get("url") or ""
                    session.add(
                        Citation(
                            id=db_cit_id,
                            report_id=report_row.id,
                            claim_id=matching_claim_id,
                            source_id=db_sid,
                            formatted_citation=f"[{cit.get('index')}] {title} - {url}".strip(),
                        )
                    )

    # 6. RunStatus transition
    run_repo = ResearchRunRepository(session)
    if final:
        await run_repo.update_status(run_id, RunStatus.COMPLETED)
    elif awaiting_review:
        await run_repo.update_status(run_id, RunStatus.AWAITING_REVIEW)

    await session.commit()
    logger.info(
        "persisted_run_snapshot",
        run_id=run_id,
        awaiting_review=awaiting_review,
        final=final,
        sources=len(source_id_map),
        claims=len(claim_id_map),
    )
