# Agent Principles

## 1. Failure and Retry Principles
- **Transient Failures**: Network timeouts or HTTP 503s from APIs must trigger an automatic exponential backoff retry.
- **Semantic Failures**: If an LLM returns a malformed JSON output, the framework (e.g., using output parsers with retry) must re-prompt the LLM with the validation error.
- **Graceful Degradation**: If the primary Search tool fails after max retries, the agent should document the failure in the research state rather than crashing the entire session.

## 2. Data Lineage and Traceability
- **Every Claim Needs a Home**: Any fact extracted by the Extraction Agent must be paired with its source URL/Document ID.
- **Provenance Tracking**: The LangGraph state will maintain a `collected_sources` dictionary. Verified claims must retain a strict reference to the exact source chunk.
- **No Hallucinated Citations**: The Report Agent is strictly instructed to only use claims present in the `verified_claims` state variable.

## 3. Research Reproducibility
- **Temperature Control**: Agents performing Synthesis and Extraction should operate at low temperature (`T=0` or `0.1`) to ensure deterministic output.
- **Seed Management**: Where supported by the LLM provider, random seeds should be logged to allow replayability of specific generations.
- **State Checkpointing**: LangGraph will checkpoint state after every major node transition, enabling time-travel debugging and restart-from-failure capabilities.
