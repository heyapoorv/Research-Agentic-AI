"""
Report and Citation Engine.
"""
import re
import structlog
from typing import Any
from pydantic import BaseModel, Field

from app.llm.base import LLMProvider
from app.llm.schemas import LLMMessage, MessageRole, LLMRequest
from app.agent.prompts.reporter import REPORTER_SYSTEM_PROMPT
from app.agent.synthesizer import ResearchSynthesis

logger = structlog.get_logger(__name__)


# ── Schemas ───────────────────────────────────────────────────────────────────

class ReportCitation(BaseModel):
    index: int = Field(..., description="The citation index (e.g. 1 for [1])")
    source_id: str = Field(..., description="The UUID of the original source")
    url: str | None = Field(None, description="URL of the source if available")
    title: str | None = Field(None, description="Title of the source")


class FinalReport(BaseModel):
    markdown: str = Field(..., description="The narrative markdown report without bibliography")


# ── Core Logic ────────────────────────────────────────────────────────────────

def _build_citation_index(
    synthesis: ResearchSynthesis,
    claims: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
    sources: list[dict[str, Any]]
) -> tuple[list[ReportCitation], dict[str, list[int]]]:
    """
    Maps SynthesisStatement -> claim_id -> evidence_id -> source_id.
    Returns:
      1. A list of ReportCitations (the bibliography).
      2. A dictionary mapping each claim_id to a list of citation indices.
    """
    # 1. Map claim_id -> list of source_ids
    claim_to_sources = {}
    
    # Pre-build lookup for fast access
    evidence_by_id = {e.get("evidence_id"): e for e in evidence}
    source_by_id = {s.get("id"): s for s in sources}
    
    for claim in claims:
        cid = claim.get("claim_id")
        # In a real database, there's a join table. For state, claims hold related_evidence_ids or we match manually.
        # Based on extractor.py, claims have `related_evidence_ids`
        rel_ev_ids = claim.get("related_evidence_ids", [])
        src_ids = []
        for eid in rel_ev_ids:
            ev = evidence_by_id.get(eid)
            if ev and ev.get("source_id"):
                src_ids.append(ev.get("source_id"))
        claim_to_sources[cid] = list(set(src_ids))
        
    # 2. Collect unique source_ids used in the synthesis
    used_source_ids = []
    
    def extract_sources(statements):
        for stmt in statements:
            for cid in stmt.source_claim_ids:
                s_ids = claim_to_sources.get(cid, [])
                for s_id in s_ids:
                    if s_id not in used_source_ids:
                        used_source_ids.append(s_id)
                        
    extract_sources(synthesis.key_findings)
    extract_sources(synthesis.patterns)
    extract_sources(synthesis.agreements)
    extract_sources(synthesis.disagreements)
    extract_sources(synthesis.limitations)
    extract_sources(synthesis.conclusions)
    
    # 3. Create citations array mapping index (1-based) to source metadata
    citations = []
    for idx, s_id in enumerate(used_source_ids, start=1):
        src_meta = source_by_id.get(s_id, {})
        citations.append(ReportCitation(
            index=idx,
            source_id=s_id,
            url=src_meta.get("url"),
            title=src_meta.get("title", "Unknown Source")
        ))
        
    # 4. Map claim_id to citation indices
    source_id_to_index = {c.source_id: c.index for c in citations}
    claim_to_indices = {}
    for cid, s_ids in claim_to_sources.items():
        indices = [source_id_to_index[sid] for sid in s_ids if sid in source_id_to_index]
        claim_to_indices[cid] = sorted(list(set(indices)))
        
    return citations, claim_to_indices


def _validate_citations(markdown: str, valid_indices: set[int], total_claims_expected: int) -> tuple[bool, float, float]:
    """
    Checks that inline citations exist and calculates metrics.
    Returns (is_valid, correctness, completeness)
    """
    matches = re.findall(r'\[([\d,\s]+)\]', markdown)
    
    total_inline = 0
    valid_inline = 0
    unique_cited = set()
    
    for match in matches:
        try:
            indices = [int(x.strip()) for x in match.split(',')]
            for idx in indices:
                total_inline += 1
                if idx in valid_indices:
                    valid_inline += 1
                    unique_cited.add(idx)
                else:
                    logger.error("invalid_citation_marker", hallucinated_index=idx)
        except ValueError:
            pass
            
    is_valid = (total_inline > 0 and valid_inline == total_inline)
    correctness = valid_inline / total_inline if total_inline > 0 else 0.0
    
    # Heuristic for completeness: ratio of unique cited sources vs total expected claims/sources
    # In a perfect world, we'd map text back to claims perfectly, but here we estimate.
    completeness = len(unique_cited) / total_claims_expected if total_claims_expected > 0 else 0.0
    
    return is_valid, correctness, completeness


async def execute_report_generation(
    synthesis: ResearchSynthesis,
    claims: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
    sources: list[dict[str, Any]],
    llm: LLMProvider
) -> tuple[str, list[dict[str, Any]], bool, float, float]:
    """
    Executes the report generation and validates citations.
    Returns (report_markdown, citations_list, is_valid, correctness, completeness)
    """
    logger.info("report_generation_start")
    
    # 1. Build Citation Engine Mappings
    citations, claim_to_indices = _build_citation_index(synthesis, claims, evidence, sources)
    
    # 2. Prepare payload for LLM
    def format_statements(statements):
        lines = []
        for stmt in statements:
            indices = []
            for cid in stmt.source_claim_ids:
                indices.extend(claim_to_indices.get(cid, []))
            indices = sorted(list(set(indices)))
            citation_str = f" [{', '.join(map(str, indices))}]" if indices else ""
            lines.append(f"- {stmt.statement}{citation_str}")
        return "\n".join(lines)

    synthesis_text = (
        f"Key Findings:\n{format_statements(synthesis.key_findings)}\n\n"
        f"Patterns:\n{format_statements(synthesis.patterns)}\n\n"
        f"Agreements:\n{format_statements(synthesis.agreements)}\n\n"
        f"Disagreements:\n{format_statements(synthesis.disagreements)}\n\n"
        f"Limitations:\n{format_statements(synthesis.limitations)}\n\n"
        f"Conclusions:\n{format_statements(synthesis.conclusions)}"
    )

    messages = [
        LLMMessage(role=MessageRole.SYSTEM, content=REPORTER_SYSTEM_PROMPT),
        LLMMessage(role=MessageRole.USER, content=f"Synthesized Data with Citations:\n\n{synthesis_text}")
    ]
    req = LLMRequest(messages=messages, temperature=0.2)
    
    try:
        raw_report, _ = await llm.generate_structured(req, FinalReport)
        markdown = raw_report.markdown
    except Exception as exc:
        logger.error("report_generation_failed", error=str(exc))
        markdown = "Report generation failed."
        
    # 3. Post-generation validation & Metrics
    valid_indices = {c.index for c in citations}
    # Expected claims is basically the number of unique claims provided in the synthesis
    total_expected = len(claim_to_indices)
    is_valid, correctness, completeness = _validate_citations(markdown, valid_indices, total_expected)
    
    # 4. Inject bibliography into Section 10
    bib_lines = []
    for c in citations:
        url_part = f" - {c.url}" if c.url else ""
        bib_lines.append(f"[{c.index}] {c.title}{url_part}")
    
    bibliography = "\n".join(bib_lines)
    
    # Replace "# 10. References" with the actual references
    if "# 10. References" in markdown:
        markdown = markdown.replace("# 10. References", f"# 10. References\n\n{bibliography}")
    else:
        markdown += f"\n\n# 10. References\n\n{bibliography}"
    
    # Convert citations back to dicts for state
    citations_dict = [c.model_dump() for c in citations]
    
    return markdown, citations_dict, is_valid, correctness, completeness
