#!/usr/bin/env python3
# EcoMine Carbon Tracker — MCP Server
# Phase 3: 5 domain-specific tools for coal mining carbon tracking
# Transport: stdio (standard MCP pattern)

from __future__ import annotations

import json
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import CallToolResult, TextContent, Tool


server = Server("ecomine-mcp-server")

# ─────────────────────────────────────────────────────────────────
# Emission Factor Database (IPCC / EPA / BEE India)
# ─────────────────────────────────────────────────────────────────
EMISSION_FACTORS = {
    "diesel_litre":        2.68,   # kg CO2e / litre
    "electricity_kwh":     0.82,   # kg CO2e / kWh (India coal grid, CEA 2023)
    "methane_m3":          20.076, # kg CO2e / m³ (CH4 GWP 28, density 0.717 kg/m³)
    "anfo_kg":             0.23,   # kg CO2e / kg (ammonium nitrate fuel oil)
    "transport_tonne_km":  0.096,  # kg CO2e / tonne-km (diesel HGV)
    "cement_kg":           0.83,   # kg CO2e / kg cement
    "steel_kg":            1.85,   # kg CO2e / kg steel
}

# Carbon credit price (INR/tonne CO2e, Indian Voluntary Carbon Market)
CARBON_PRICE_INR = 400.0

# Indian coal mine emission benchmarks (kg CO2e / tonne of coal)
BENCHMARK_INDIA_AVG = 22.0
BENCHMARK_GLOBAL_BEST = 10.0


# ─────────────────────────────────────────────────────────────────
# TOOL 1: Calculate CO₂e emissions
# ─────────────────────────────────────────────────────────────────
@server.call_tool()
async def calculate_co2e(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    """Calculate CO₂-equivalent emissions for a given set of inputs."""
    diesel_litres        = float(arguments.get("diesel_litres", 0))
    electricity_kwh      = float(arguments.get("electricity_kwh", 0))
    methane_m3           = float(arguments.get("methane_m3", 0))
    explosives_kg        = float(arguments.get("explosives_kg", 0))
    transport_tonne_km   = float(arguments.get("transport_tonne_km", 0))
    cement_tonnes        = float(arguments.get("cement_tonnes", 0))
    steel_tonnes         = float(arguments.get("steel_tonnes", 0))

    results = {
        "diesel_co2e_kg":         diesel_litres        * EMISSION_FACTORS["diesel_litre"],
        "electricity_co2e_kg":    electricity_kwh      * EMISSION_FACTORS["electricity_kwh"],
        "methane_co2e_kg":        methane_m3           * EMISSION_FACTORS["methane_m3"],
        "blasting_co2e_kg":       explosives_kg        * EMISSION_FACTORS["anfo_kg"],
        "transport_co2e_kg":      transport_tonne_km   * EMISSION_FACTORS["transport_tonne_km"],
        "cement_co2e_kg":         cement_tonnes * 1000 * EMISSION_FACTORS["cement_kg"],
        "steel_co2e_kg":          steel_tonnes  * 1000 * EMISSION_FACTORS["steel_kg"],
    }

    total_kg = sum(results.values())
    results["total_co2e_kg"]  = total_kg
    results["total_co2e_t"]   = total_kg / 1000.0

    return [TextContent(type="text", text=json.dumps(results, indent=2))]


# ─────────────────────────────────────────────────────────────────
# TOOL 2: Benchmark against industry standards
# ─────────────────────────────────────────────────────────────────
@server.call_tool()
async def benchmark_emissions(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    """Compare mine's emission intensity against industry benchmarks."""
    total_co2e_t   = float(arguments.get("total_co2e_t", 0))
    coal_output_t  = float(arguments.get("coal_output_t", 1))  # avoid division by zero

    intensity = (total_co2e_t * 1000) / coal_output_t  # kg CO2e / tonne coal

    if intensity <= BENCHMARK_GLOBAL_BEST:
        status = "WORLD_CLASS"
        percentile = "Top 10%"
    elif intensity <= BENCHMARK_INDIA_AVG * 0.75:
        status = "BELOW_AVERAGE"
        percentile = "Top 25%"
    elif intensity <= BENCHMARK_INDIA_AVG:
        status = "AVERAGE"
        percentile = "50th Percentile"
    else:
        status = "ABOVE_AVERAGE"
        percentile = "Bottom 50%"

    gap_to_best  = max(0, intensity - BENCHMARK_GLOBAL_BEST)
    gap_to_india = intensity - BENCHMARK_INDIA_AVG

    result = {
        "intensity_kg_co2e_per_tonne_coal": round(intensity, 2),
        "india_avg_kg_co2e_per_tonne":      BENCHMARK_INDIA_AVG,
        "global_best_kg_co2e_per_tonne":    BENCHMARK_GLOBAL_BEST,
        "benchmark_status":                 status,
        "industry_percentile":              percentile,
        "gap_to_global_best_kg_per_t":      round(gap_to_best, 2),
        "gap_to_india_avg_kg_per_t":        round(gap_to_india, 2),
    }
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


# ─────────────────────────────────────────────────────────────────
# TOOL 3: Carbon offset cost calculator
# ─────────────────────────────────────────────────────────────────
@server.call_tool()
async def calculate_offset_cost(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    """Calculate cost of carbon offsets for a given CO₂e quantity."""
    total_co2e_t        = float(arguments.get("total_co2e_t", 0))
    price_per_tonne_inr = float(arguments.get("price_per_tonne_inr", CARBON_PRICE_INR))
    offset_pct          = float(arguments.get("offset_percentage", 100)) / 100.0

    tonnes_to_offset = total_co2e_t * offset_pct
    total_cost_inr   = tonnes_to_offset * price_per_tonne_inr

    # Forestry offset equivalents
    trees_needed = int(tonnes_to_offset * 100 / 0.021)  # avg tree absorbs ~21 kg CO2/yr

    result = {
        "total_co2e_t":          total_co2e_t,
        "offset_percentage":     offset_pct * 100,
        "tonnes_to_offset":      round(tonnes_to_offset, 2),
        "price_per_tonne_inr":   price_per_tonne_inr,
        "total_offset_cost_inr": round(total_cost_inr, 2),
        "equivalent_trees_100yr":trees_needed,
        "note": "Indian Voluntary Carbon Market (BEE PAT scheme) pricing used.",
    }
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


# ─────────────────────────────────────────────────────────────────
# TOOL 4: Renewable energy ROI calculator
# ─────────────────────────────────────────────────────────────────
@server.call_tool()
async def renewable_energy_roi(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    """Calculate ROI for solar/wind energy investment at a mine site."""
    annual_kwh_demand    = float(arguments.get("annual_kwh_demand", 0))
    solar_capacity_kw    = float(arguments.get("solar_capacity_kw", 0))
    capex_per_kw_inr     = float(arguments.get("capex_per_kw_inr", 45000))   # INR/kW installed
    grid_tariff_inr_kwh  = float(arguments.get("grid_tariff_inr_kwh", 7.5))  # INR/kWh
    solar_pv_factor      = 0.20  # capacity factor (4.8 hr/day avg India)

    annual_solar_kwh     = solar_capacity_kw * solar_pv_factor * 8760
    annual_savings_inr   = annual_solar_kwh * grid_tariff_inr_kwh
    total_capex          = solar_capacity_kw * capex_per_kw_inr
    payback_years        = total_capex / annual_savings_inr if annual_savings_inr > 0 else 999
    co2e_avoided_t       = (annual_solar_kwh * EMISSION_FACTORS["electricity_kwh"]) / 1000

    result = {
        "solar_capacity_kw":      solar_capacity_kw,
        "annual_solar_gen_kwh":   round(annual_solar_kwh, 0),
        "annual_demand_kwh":      annual_kwh_demand,
        "grid_replacement_pct":   round(min(100, annual_solar_kwh / annual_kwh_demand * 100), 1),
        "annual_cost_savings_inr":round(annual_savings_inr, 0),
        "total_capex_inr":        round(total_capex, 0),
        "payback_years":          round(payback_years, 1),
        "co2e_avoided_t_yr":      round(co2e_avoided_t, 2),
        "irr_25yr_approx_pct":    round((annual_savings_inr / total_capex) * 100, 1),
    }
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


# ─────────────────────────────────────────────────────────────────
# TOOL 5: Emission forecast model
# ─────────────────────────────────────────────────────────────────
@server.call_tool()
async def emission_forecast(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    """Forecast future emissions under BAU, moderate, and ambitious scenarios."""
    current_co2e_t    = float(arguments.get("current_co2e_t", 0))
    periods           = int(arguments.get("periods_months", 12))
    production_growth = float(arguments.get("production_growth_pct", 0)) / 100.0

    # Efficiency improvement rates per scenario
    bau_rate        = production_growth       # flat efficiency
    moderate_rate   = production_growth - 0.10  # 10% annual reduction
    ambitious_rate  = production_growth - 0.30  # 30% annual reduction

    monthly_factor = 1 / 12

    forecasts: dict[str, list[float]] = {
        "BAU": [],
        "MODERATE_10PCT_REDUCTION": [],
        "AMBITIOUS_30PCT_REDUCTION": [],
    }

    for month in range(1, periods + 1):
        fraction = month * monthly_factor
        forecasts["BAU"].append(round(current_co2e_t * (1 + bau_rate * fraction), 2))
        forecasts["MODERATE_10PCT_REDUCTION"].append(
            round(current_co2e_t * (1 + moderate_rate * fraction), 2)
        )
        forecasts["AMBITIOUS_30PCT_REDUCTION"].append(
            round(max(0, current_co2e_t * (1 + ambitious_rate * fraction)), 2)
        )

    savings_moderate  = forecasts["BAU"][-1] - forecasts["MODERATE_10PCT_REDUCTION"][-1]
    savings_ambitious = forecasts["BAU"][-1] - forecasts["AMBITIOUS_30PCT_REDUCTION"][-1]

    result = {
        "current_co2e_t":         current_co2e_t,
        "forecast_periods_months":periods,
        "monthly_forecasts":      forecasts,
        "end_state": {
            "BAU_co2e_t":              forecasts["BAU"][-1],
            "MODERATE_co2e_t":         forecasts["MODERATE_10PCT_REDUCTION"][-1],
            "AMBITIOUS_co2e_t":        forecasts["AMBITIOUS_30PCT_REDUCTION"][-1],
            "MODERATE_savings_t":      round(savings_moderate, 2),
            "AMBITIOUS_savings_t":     round(savings_ambitious, 2),
            "MODERATE_savings_INR":    round(savings_moderate * CARBON_PRICE_INR, 0),
            "AMBITIOUS_savings_INR":   round(savings_ambitious * CARBON_PRICE_INR, 0),
        },
    }
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


# ─────────────────────────────────────────────────────────────────
# Tool manifest
# ─────────────────────────────────────────────────────────────────
@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="calculate_co2e",
            description="Calculate CO₂-equivalent emissions from coal mining activities (diesel, electricity, methane, blasting, transport, cement, steel).",
            inputSchema={
                "type": "object",
                "properties": {
                    "diesel_litres":       {"type": "number"},
                    "electricity_kwh":     {"type": "number"},
                    "methane_m3":          {"type": "number"},
                    "explosives_kg":       {"type": "number"},
                    "transport_tonne_km":  {"type": "number"},
                    "cement_tonnes":       {"type": "number"},
                    "steel_tonnes":        {"type": "number"},
                },
            },
        ),
        Tool(
            name="benchmark_emissions",
            description="Compare mine emission intensity (kg CO₂e/tonne coal) against India average and global best-practice benchmarks.",
            inputSchema={
                "type": "object",
                "required": ["total_co2e_t", "coal_output_t"],
                "properties": {
                    "total_co2e_t":  {"type": "number"},
                    "coal_output_t": {"type": "number"},
                },
            },
        ),
        Tool(
            name="calculate_offset_cost",
            description="Calculate cost (INR) to offset mine CO₂e emissions using Indian carbon credit market pricing.",
            inputSchema={
                "type": "object",
                "required": ["total_co2e_t"],
                "properties": {
                    "total_co2e_t":        {"type": "number"},
                    "price_per_tonne_inr": {"type": "number"},
                    "offset_percentage":   {"type": "number"},
                },
            },
        ),
        Tool(
            name="renewable_energy_roi",
            description="Calculate solar/wind energy ROI, payback period, and CO₂e avoidance for a coal mine site.",
            inputSchema={
                "type": "object",
                "required": ["annual_kwh_demand", "solar_capacity_kw"],
                "properties": {
                    "annual_kwh_demand":   {"type": "number"},
                    "solar_capacity_kw":   {"type": "number"},
                    "capex_per_kw_inr":    {"type": "number"},
                    "grid_tariff_inr_kwh": {"type": "number"},
                },
            },
        ),
        Tool(
            name="emission_forecast",
            description="Forecast monthly emission trends under BAU, 10% reduction, and 30% reduction scenarios.",
            inputSchema={
                "type": "object",
                "required": ["current_co2e_t"],
                "properties": {
                    "current_co2e_t":       {"type": "number"},
                    "periods_months":       {"type": "integer"},
                    "production_growth_pct":{"type": "number"},
                },
            },
        ),
    ]


# ─────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────
async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
