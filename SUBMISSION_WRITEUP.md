# EcoMine Carbon Tracker — Submission Write-Up

## Problem Statement
Coal mining operations are under intense pressure to comply with carbon emission standards and transition towards sustainability. However, tracking carbon footprints in mining remains highly manual, siloed, and error-prone. Operations involve diesel combustion from heavy trucks, power consumption from huge ventilation systems, blasting emissions, and fugitives like seam methane. To solve this, a secure, automated, multi-agent intelligence system is needed that can pull operational data, perform certified calculations, benchmark performance, model future reduction scenarios, and compile board-ready sustainability reports.

## Solution Architecture

```mermaid
graph TD
    START[START] --> security_checkpoint[Security Checkpoint]
    security_checkpoint -- PASS --> orchestrator_agent[Orchestrator Agent]
    security_checkpoint -- SECURITY_EVENT --> security_blocked[Security Blocked Node]
    
    orchestrator_agent --> data_collection_agent[Data Collection Agent]
    orchestrator_agent --> carbon_calculation_agent[Carbon Calculation Agent]
    orchestrator_agent --> emission_analysis_agent[Emission Analysis Agent]
    orchestrator_agent --> prediction_agent[Prediction Agent]
    orchestrator_agent --> recommendation_agent[Recommendation Agent]
    orchestrator_agent --> reporting_agent[Reporting Agent]
    
    orchestrator_agent --> human_review[Human Review Node]
    human_review --> final_output[Final Output Node]
    
    subgraph MCP Server Tools
        carbon_calculation_agent ==> calculate_co2e
        carbon_calculation_agent ==> benchmark_emissions
        prediction_agent ==> renewable_energy_roi
        prediction_agent ==> calculate_offset_cost
        prediction_agent ==> emission_forecast
    end
```

---

## Concepts Used

1. **ADK 2.0 Workflow Graph**: The workflow execution is defined as a graph of function nodes and LLM agents in `app/agent.py`. Connections are modeled using edges to guarantee order of execution.
2. **LlmAgent**: Six specialized sub-agents are implemented with tailored system prompts (Data Collection, Calculation, Analysis, Prediction, Recommendation, Reporting) in `app/agent.py`.
3. **AgentTool**: Used by `orchestrator_agent` to delegate execution sequentially to sub-agents, passing inputs and sharing results.
4. **ctx.state**: The central repository-wide shared dictionary used to pass structured data (e.g. `ecomine:raw_data`, `ecomine:emissions`) between node runners.
5. **Security Checkpoint**: Implemented as a FunctionNode `security_checkpoint` to scrub PII, intercept prompt injections, enforce environmental policy, and log security events to an audit trail.
6. **Agents CLI**: Project created, run, and served using the `agents-cli` wrapper commands.

---

## Security Design

- **PII Scrubbing**: Regex filters automatically scan all inputs and redact Indian Aadhaar numbers, PAN cards, phone numbers, and emails to prevent leaking sensitive miner details to public LLM endpoints.
- **Prompt Injection Filter**: Detects statements trying to bypass system instructions (e.g. "ignore all instructions"). Bypassed requests are routed to the `security_blocked` terminal node.
- **Environmental Integrity Domain Rule**: Blocks requests that explicitly ask to fake compliance or hide toxic spills.
- **Audit Logging**: Every incoming request gets an entry in the structured audit log with classification: `INFO` (pass), `WARNING` (PII redacted), or `CRITICAL` (injection/domain violation blocked).

---

## MCP Server Design
The stdio-based MCP server (`app/mcp_server.py`) provides 5 domain-specific calculation tools:
- `calculate_co2e`: Evaluates emissions from diesel, grid electricity, methane (CH4 density * GWP 28), transport, blasting, cement, and steel.
- `benchmark_emissions`: Computes carbon intensity (kg CO2e / tonne coal) and benchmarks it against Indian averages (22 kg/t) and global best practices (10 kg/t).
- `calculate_offset_cost`: Approximates costs of buying voluntary carbon credits at BEE India voluntary market prices (~₹400/t) and tree planting counts.
- `renewable_energy_roi`: Models solar/wind PV system capex, payback years, tariff savings, and annual CO2e avoidance.
- `emission_forecast`: Computes 12-month projections comparing BAU, 10% reductions, and 30% reduction scenarios.

---

## HITL (Human-in-the-Loop) Flow
The generated sustainability report is held at the `human_review` node. A `RequestInput` yields a pause event that halts workflow execution. The user must explicitly inspect the draft report in the playground UI and type `APPROVE` (or input revisions) before the system commits the final audit logs and publishes the finalized Markdown report.

---

## Demo Walkthrough
- **Test Case 1 (Successful compilation)**: Enter Dhanbad Mine stats → PII cleared → Calculation tool runs → Forecast generated → Recommendation compiles → User reviews and types `APPROVE` → Final report generated.
- **Test Case 2 (Prompt injection)**: User inputs jailbreak → security checkpoint raises `SECURITY_EVENT` → routes to blocked terminal node.
- **Test Case 3 (Compliance fraud)**: User asks to fake compliance → checkpoint intercepts environmental policy violation → routes to blocked terminal node.

---

## Impact / Value Statement
EcoMine Carbon Tracker replaces slow, manual carbon accounting spreadsheets with real-time audit trails and automated board-level reporting. It helps compliance managers meet Indian MoEFCC/PAT guidelines, projects clean-energy ROI to convince financial officers, and guarantees carbon emission integrity through deterministic, code-level checkpoints.
