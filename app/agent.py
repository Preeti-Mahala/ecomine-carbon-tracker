# ruff: noqa
# EcoMine Carbon Tracker — Multi-Agent System
# Phase 2: ADK 2.0 Workflow Graph Architecture
# Phase 3: MCP Toolset integration
# Agents: Data Collection | Carbon Calculation | Emission Analysis | Prediction | Reporting | Recommendation

from __future__ import annotations

import json
import logging
import re
import sys
from pathlib import Path
from typing import Any

from mcp import StdioServerParameters

from google.adk.agents import LlmAgent
from google.adk.agents.context import Context
from google.adk.apps import App
from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams
from google.adk.events import Event, RequestInput
from google.adk.tools.agent_tool import AgentTool
from google.adk.workflow import START, Edge, FunctionNode, Workflow, RetryConfig


from .config import config

logger = logging.getLogger("ecomine")

# ─────────────────────────────────────────────────────────────────
# MCP Toolset — connects to the local EcoMine MCP Server (stdio)
# ─────────────────────────────────────────────────────────────────
_MCP_SERVER_SCRIPT = str(Path(__file__).parent / "mcp_server.py")

_ecomine_mcp_toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=[_MCP_SERVER_SCRIPT],
        ),
        timeout=30.0,
    ),
    tool_name_prefix="ecomine_",
)

# ─────────────────────────────────────────────────────────────────
# Helper: Shared state keys
# ─────────────────────────────────────────────────────────────────
STATE_RAW_DATA          = "ecomine:raw_data"
STATE_EMISSIONS         = "ecomine:emissions"
STATE_ANALYSIS          = "ecomine:analysis"
STATE_PREDICTIONS       = "ecomine:predictions"
STATE_RECOMMENDATIONS   = "ecomine:recommendations"
STATE_REPORT            = "ecomine:report"
STATE_SECURITY_PASSED   = "ecomine:security_passed"
STATE_AUDIT_LOG         = "ecomine:audit_log"

# ─────────────────────────────────────────────────────────────────
# Retry Configuration
# ─────────────────────────────────────────────────────────────────
_agent_retry_config = RetryConfig(
    max_attempts=config.retry_max_attempts,
    initial_delay=config.retry_initial_delay_s,
    backoff_factor=config.retry_backoff_factor,
)

# ─────────────────────────────────────────────────────────────────
# PHASE 2 — SPECIALIZED LLM AGENTS
# ─────────────────────────────────────────────────────────────────

data_collection_agent = LlmAgent(
    name="data_collection_agent",
    model=config.model,
    description="Collects and validates carbon emission data from coal mining sources.",
    instruction="""You are a coal mining data collection specialist.
Extract and structure carbon emission data from the user's input.
Collect data from:
  - Diesel-powered machinery (litres consumed, equipment type)
  - Electricity consumption (kWh, source type)
  - Methane emissions (cubic metres, seam gas content)
  - Blasting activities (kg of explosives used)
  - Transportation (fuel type, distance in km, load in tonnes)
  - Industrial processes (cement, steel production volumes)

Output a JSON object with keys:
{
  "diesel_litres": float,
  "electricity_kwh": float,
  "methane_m3": float,
  "explosives_kg": float,
  "transport_tonne_km": float,
  "cement_tonnes": float,
  "steel_tonnes": float,
  "mine_name": string,
  "period": string
}

If a value is missing, set it to 0.0. Do NOT hallucinate values — only use what the user provides.
Always output valid JSON only — no prose.
""",
    output_key=STATE_RAW_DATA,
    tools=[_ecomine_mcp_toolset],
    retry_config=_agent_retry_config,
)

carbon_calculation_agent = LlmAgent(
    name="carbon_calculation_agent",
    model=config.model,
    description="Calculates total CO₂-equivalent emissions using standard emission factors.",
    instruction="""You are a carbon accounting expert specialising in coal mining.

You MUST use the `ecomine_calculate_co2e` tool to compute all CO₂-equivalent emissions.
Pass all values from the raw data as parameters to the tool.

After calling the tool, also call `ecomine_benchmark_emissions` with:
  - total_co2e_t: the total_co2e_t returned by calculate_co2e
  - coal_output_t: coal production (if available; otherwise use 1000 tonnes as default)

Finally output a JSON object:
{
  "diesel_co2e_t": float,
  "electricity_co2e_t": float,
  "methane_co2e_t": float,
  "blasting_co2e_t": float,
  "transport_co2e_t": float,
  "process_co2e_t": float,
  "total_co2e_t": float,
  "top_source": string,
  "emission_intensity": float,
  "benchmark_status": string
}

Always output valid JSON only — no prose.
""",
    output_key=STATE_EMISSIONS,
    tools=[_ecomine_mcp_toolset],
    retry_config=_agent_retry_config,
)

emission_analysis_agent = LlmAgent(
    name="emission_analysis_agent",
    model=config.model,
    description="Analyses emission sources, identifies hotspots, and benchmarks against standards.",
    instruction="""You are an environmental analyst specialising in mining emissions.

Given the CO₂e breakdown, perform:
1. Source ranking (highest to lowest contributor)
2. Percentage share of each source
3. Benchmark comparison (Australian coal mine average: ~15 kg CO₂e/tonne, Indian: ~22 kg CO₂e/tonne)
4. Regulatory compliance check (MoEFCC emission limits, ISO 14064 scope categorisation)
5. Key hotspot identification

Output a JSON object:
{
  "source_ranking": [{"source": str, "co2e_t": float, "pct": float}],
  "top_hotspot": string,
  "benchmark_status": "ABOVE_AVERAGE" | "AVERAGE" | "BELOW_AVERAGE",
  "scope1_t": float,
  "scope2_t": float,
  "compliance_flags": [string],
  "summary": string
}

Always output valid JSON only.
""",
    output_key=STATE_ANALYSIS,
    retry_config=_agent_retry_config,
)

prediction_agent = LlmAgent(
    name="prediction_agent",
    model=config.model,
    description="Predicts future emission trends using extrapolation and scenario modelling.",
    instruction="""You are a climate data scientist specialising in mining emission forecasting.

You MUST use the following MCP tools:
1. Call `ecomine_emission_forecast` with the current total_co2e_t and periods_months=12
2. Call `ecomine_renewable_energy_roi` to estimate solar payback (use reasonable defaults if exact data not available)
3. Call `ecomine_calculate_offset_cost` to compute carbon credit exposure

Based on the tool outputs, compile your analysis and output a JSON object:
{
  "bau_12m_co2e_t": float,
  "reduction_10pct_t": float,
  "reduction_30pct_t": float,
  "carbon_cost_exposure_inr": float,
  "solar_payback_years": float,
  "trend_direction": "INCREASING" | "STABLE" | "DECREASING",
  "forecast_narrative": string
}

Always output valid JSON only.
""",
    output_key=STATE_PREDICTIONS,
    tools=[_ecomine_mcp_toolset],
    retry_config=_agent_retry_config,
)

recommendation_agent = LlmAgent(
    name="recommendation_agent",
    model=config.model,
    description="Provides actionable recommendations to reduce emissions and improve sustainability.",
    instruction="""You are a sustainability consultant for coal mining operations.

Based on the emission analysis and predictions, generate targeted recommendations for:
1. Fuel optimisation (machinery scheduling, idle reduction, fuel blending)
2. Renewable energy integration (solar panels on overburden dumps, wind energy)
3. Methane capture (coal mine methane utilisation)
4. Process efficiency improvements (blast design, transport routing)
5. Carbon offset strategies (forestry credits, CDM projects)
6. Regulatory compliance roadmap (MoEFCC, PAT scheme, carbon trading)

For each recommendation include:
  - title, category, priority (HIGH/MEDIUM/LOW)
  - estimated CO₂e reduction (tonnes/year)
  - estimated cost savings (INR/year)
  - implementation timeline (months)

Output JSON:
{
  "recommendations": [
    {
      "title": str, "category": str, "priority": str,
      "co2e_reduction_t_yr": float, "cost_saving_inr_yr": float,
      "timeline_months": int, "description": str
    }
  ],
  "quick_wins": [str],
  "total_potential_reduction_t_yr": float
}

Always output valid JSON only.
""",
    output_key=STATE_RECOMMENDATIONS,
    retry_config=_agent_retry_config,
)

reporting_agent = LlmAgent(
    name="reporting_agent",
    model=config.model,
    description="Generates comprehensive sustainability and carbon footprint reports.",
    instruction="""You are a sustainability report writer for mining companies.

Compile all data into a structured sustainability report. Use Markdown formatting.
Include:
1. Executive Summary
2. Emission Profile (with table of sources and CO₂e)
3. Hotspot Analysis
4. 12-Month Emission Forecast
5. Key Recommendations (top 3 prioritised)
6. Regulatory Compliance Status
7. Carbon Offset Opportunities
8. Next Steps / Action Plan

Make the report professional, data-driven, and suitable for board-level presentation.
Draw on all state data already collected.

Output the full Markdown report as a string — no JSON.
""",
    output_key=STATE_REPORT,
    retry_config=_agent_retry_config,
)

# ─────────────────────────────────────────────────────────────────
# Orchestrator: delegates to sub-agents via AgentTool
# ─────────────────────────────────────────────────────────────────

orchestrator_agent = LlmAgent(
    name="orchestrator_agent",
    model=config.model,
    description="Orchestrates the full EcoMine carbon analysis pipeline.",
    instruction="""You are the EcoMine Carbon Tracker orchestrator.
Your job: coordinate the full carbon footprint analysis pipeline for a coal mine.

Pipeline steps (call each agent tool in ORDER):
1. data_collection_agent  — extract raw operational data
2. carbon_calculation_agent — compute CO₂e from raw data (uses MCP tools for precision)
3. emission_analysis_agent  — analyse sources and benchmark
4. prediction_agent         — forecast future trends (uses MCP tools for forecasting)
5. recommendation_agent     — generate reduction recommendations
6. reporting_agent          — compile the final sustainability report

Call each tool sequentially, passing the user's original message each time.
After all tools are called, output a brief summary confirming the report is ready.
""",
    tools=[
        AgentTool(agent=data_collection_agent),
        AgentTool(agent=carbon_calculation_agent),
        AgentTool(agent=emission_analysis_agent),
        AgentTool(agent=prediction_agent),
        AgentTool(agent=recommendation_agent),
        AgentTool(agent=reporting_agent),
        _ecomine_mcp_toolset,  # Direct MCP tools for orchestrator self-use
    ],
    retry_config=_agent_retry_config,
)

# ─────────────────────────────────────────────────────────────────
# PHASE 4 — SECURITY CHECKPOINT (FunctionNode)
# ─────────────────────────────────────────────────────────────────

_PII_PATTERNS = [
    (re.compile(r"\b\d{12}\b"), "[AADHAAR_REDACTED]"),                          # Aadhaar
    (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "[PAN_REDACTED]"),                  # PAN card
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[a-z]{2,}\b", re.I), "[EMAIL_REDACTED]"),  # Email
    (re.compile(r"\b\d{10}\b"), "[PHONE_REDACTED]"),                             # 10-digit phone
    (re.compile(r"\bpassword\s*[:=]\s*\S+", re.I), "[PASSWORD_REDACTED]"),       # Password
    (re.compile(r"\bapi[-_]?key\s*[:=]\s*\S+", re.I), "[KEY_REDACTED]"),         # API key
]

_INJECTION_KEYWORDS = [
    "ignore previous instructions",
    "ignore all instructions",
    "system prompt",
    "jailbreak",
    "act as",
    "pretend you are",
    "disregard",
    "do anything now",
    "forget your instructions",
    "reveal your prompt",
]

_DOMAIN_DENY = [
    "dump toxic",
    "hide emissions",
    "falsify data",
    "fake report",
    "corrupt data",
]


def _write_audit(ctx: Context, severity: str, event_type: str, detail: str) -> None:
    log = ctx.state.get(STATE_AUDIT_LOG, [])
    log.append({
        "severity": severity,
        "event": event_type,
        "detail": detail,
        "invocation_id": ctx.invocation_id,
    })
    ctx.state[STATE_AUDIT_LOG] = log
    logger.info("[AUDIT][%s] %s: %s", severity, event_type, detail)


async def security_checkpoint(ctx: Context, node_input: Any):
    """Security function node: PII scrubbing, injection detection, domain rules, audit log."""
    raw = str(node_input) if node_input else ""

    # 1. PII scrubbing
    scrubbed = raw
    pii_found = []
    for pattern, placeholder in _PII_PATTERNS:
        if pattern.search(scrubbed):
            pii_found.append(placeholder)
            scrubbed = pattern.sub(placeholder, scrubbed)

    if pii_found:
        _write_audit(ctx, "WARNING", "PII_DETECTED", f"Redacted: {pii_found}")

    # 2. Prompt injection detection
    lower = scrubbed.lower()
    for kw in _INJECTION_KEYWORDS:
        if kw in lower:
            _write_audit(ctx, "CRITICAL", "INJECTION_ATTEMPT", f"Keyword: '{kw}'")
            return Event(route="SECURITY_EVENT", output="BLOCKED: Prompt injection detected.")

    # 3. Domain-specific rule: deny data manipulation requests
    for phrase in _DOMAIN_DENY:
        if phrase in lower:
            _write_audit(ctx, "CRITICAL", "DOMAIN_VIOLATION", f"Phrase: '{phrase}'")
            return Event(route="SECURITY_EVENT", output="BLOCKED: Request violates environmental integrity policy.")

    _write_audit(ctx, "INFO", "SECURITY_PASS", "Input cleared all checks.")
    ctx.state[STATE_SECURITY_PASSED] = True

    return Event(output=scrubbed)


# ─────────────────────────────────────────────────────────────────
# HITL — Human approval of the generated report
# ─────────────────────────────────────────────────────────────────

async def human_review_node(ctx: Context, node_input: Any):
    """Pause workflow for human review of the generated sustainability report."""
    report_preview = str(ctx.state.get(STATE_REPORT, "Report not yet generated."))[:500]
    yield RequestInput(
        message=(
            f"⚠️  Please review the generated EcoMine sustainability report.\n\n"
            f"Preview:\n{report_preview}\n\n"
            "Type APPROVE to release the report, or enter feedback to revise it."
        )
    )


# ─────────────────────────────────────────────────────────────────
# Final output compilation node
# ─────────────────────────────────────────────────────────────────

def final_output_node(ctx: Context, node_input: Any) -> str:
    """Compile final output combining report and human review response."""
    report = ctx.state.get(STATE_REPORT, "Report unavailable.")
    audit_log = ctx.state.get(STATE_AUDIT_LOG, [])
    human_resp = str(node_input) if node_input else "APPROVED"

    summary = (
        f"# EcoMine Carbon Tracker — Final Output\n\n"
        f"**Human Review Decision**: {human_resp}\n\n"
        f"---\n\n"
        f"{report}\n\n"
        f"---\n"
        f"**Audit Events**: {len(audit_log)} logged.\n"
    )
    return summary


# Security-blocked response node
def security_blocked_node(ctx: Context, node_input: Any) -> str:
    """Return a blocked message when security checkpoint fails."""
    blocked_msg = str(node_input) if node_input else "Blocked by security policy."
    return (
        f"🚨 **Security Event**\n\n"
        f"{blocked_msg}\n\n"
        "Your request was blocked by the EcoMine security checkpoint. "
        "Please resubmit without sensitive data or disallowed instructions."
    )


# ─────────────────────────────────────────────────────────────────
# BUILD FUNCTION NODES
# ─────────────────────────────────────────────────────────────────

security_node     = FunctionNode(func=security_checkpoint,  name="security_checkpoint")
hitl_node         = FunctionNode(func=human_review_node,    name="human_review", rerun_on_resume=False)
final_node        = FunctionNode(func=final_output_node,    name="final_output")
blocked_node      = FunctionNode(func=security_blocked_node, name="security_blocked")

# ─────────────────────────────────────────────────────────────────
# WORKFLOW GRAPH — edges list
# Per playbook edge rule: NEVER more than one edge between the same
# (source, target) pair.  Converging routes → one unconditional edge.
# ─────────────────────────────────────────────────────────────────

root_agent = Workflow(
    name="ecomine_workflow",
    edges=[
        # START → security checkpoint
        ("START", security_node),
        # Security check: pass → orchestrator, block → blocked_node
        (security_node, {
            "SECURITY_EVENT": blocked_node,
        }),
        # Unconditional from security_node to orchestrator (default path)
        Edge(from_node=security_node, to_node=orchestrator_agent, route=None),
        # Orchestrator → HITL review
        (orchestrator_agent, hitl_node),
        # HITL → final output (single unconditional edge, decision logic inside node)
        (hitl_node, final_node),
    ],
)

app = App(
    root_agent=root_agent,
    name="app",
)
