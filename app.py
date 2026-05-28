"""
Liquidity and Resource Management Dashboard
Prototype using synthetic trading data — not a real trading system.

Run:  python app.py
"""

import base64
from pathlib import Path

import dash
import dash_bootstrap_components as dbc
import pandas as pd
import plotly.graph_objects as go
from dash import Input, Output, State, callback, dcc, html

from src.data_loader import (
    filter_positions,
    load_counterparties,
    load_limits,
    load_portfolio_summary,
    load_positions,
)
from src.metrics import aggregate_by_portfolio
from src.risk_flags import assign_risk_flag_scalar
from src.scenario_engine import apply_stress, compare_scenario, validate_scenario_csv
from src import charts

# ── Bootstrap theme ───────────────────────────────────────────────────────────
app = dash.Dash(
    __name__,
    external_stylesheets=[dbc.themes.FLATLY],
    suppress_callback_exceptions=True,
    title="Liquidity & Resource Dashboard",
)
server = app.server  # for gunicorn / Docker

# ── Helpers ───────────────────────────────────────────────────────────────────

def _fmt_usd(val: float) -> str:
    if abs(val) >= 1e9:
        return f"${val/1e9:.2f}B"
    if abs(val) >= 1e6:
        return f"${val/1e6:.1f}M"
    return f"${val:,.0f}"


def _kpi_card(title: str, value: str, color: str = "primary", icon: str = "") -> dbc.Card:
    return dbc.Card(
        dbc.CardBody([
            html.P(title, className="text-muted mb-1", style={"fontSize": "0.8rem"}),
            html.H4(value, className=f"text-{color} mb-0 fw-bold"),
        ]),
        className="shadow-sm h-100",
    )


def _delta_badge(val: float, prefix: str = "$") -> html.Span:
    color = "danger" if val > 0 else "success"
    sign  = "+" if val >= 0 else ""
    return html.Span(f"{sign}{prefix}{val:,.0f}", className=f"badge bg-{color}")


# ── Layout helpers ────────────────────────────────────────────────────────────

def _sidebar_filters(tab_id: str) -> dbc.Col:
    positions = load_positions()
    return dbc.Col([
        html.H6("Filters", className="fw-bold"),
        html.Label("Date Range"),
        dcc.DatePickerRange(
            id=f"{tab_id}-date-range",
            start_date=positions["as_of_date"].min(),
            end_date=positions["as_of_date"].max(),
            display_format="YYYY-MM-DD",
            className="mb-2 w-100",
        ),
        html.Label("Desk"),
        dcc.Dropdown(
            id=f"{tab_id}-desk",
            options=[{"label": d, "value": d} for d in sorted(positions["desk"].unique())],
            multi=True, placeholder="All desks", className="mb-2",
        ),
        html.Label("Product Type"),
        dcc.Dropdown(
            id=f"{tab_id}-product",
            options=[{"label": p, "value": p} for p in sorted(positions["product_type"].unique())],
            multi=True, placeholder="All products", className="mb-2",
        ),
        html.Label("Counterparty"),
        dcc.Dropdown(
            id=f"{tab_id}-counterparty",
            options=[{"label": c, "value": c} for c in sorted(positions["counterparty"].unique())],
            multi=True, placeholder="All counterparties", className="mb-2",
        ),
        html.Label("Currency"),
        dcc.Dropdown(
            id=f"{tab_id}-currency",
            options=[{"label": c, "value": c} for c in sorted(positions["currency"].unique())],
            multi=True, placeholder="All currencies", className="mb-2",
        ),
        html.Label("Risk Level"),
        dcc.Dropdown(
            id=f"{tab_id}-risk",
            options=[
                {"label": "High Risk",   "value": "High Risk"},
                {"label": "Medium Risk", "value": "Medium Risk"},
                {"label": "Low Risk",    "value": "Low Risk"},
            ],
            multi=True, placeholder="All risk levels", className="mb-2",
        ),
        dbc.Button("Apply Filters", id=f"{tab_id}-apply", color="primary",
                   className="w-100 mt-2"),
    ], width=2, className="bg-light p-3 border-end")


# ── Tab 1: Executive Overview ─────────────────────────────────────────────────

def tab_overview():
    return dbc.Container([
        dbc.Row(dbc.Col(html.H5("Executive Overview", className="mt-3 mb-2"))),
        dbc.Row(id="kpi-row", className="g-3 mb-4"),
        dbc.Row([
            dbc.Col(dcc.Graph(id="chart-liq-desk"),     width=6),
            dbc.Col(dcc.Graph(id="chart-fund-product"), width=6),
        ], className="mb-3"),
        dbc.Row([
            dbc.Col(dcc.Graph(id="chart-util-trend"),   width=6),
            dbc.Col(dcc.Graph(id="chart-top-ports"),    width=6),
        ]),
    ], fluid=True)


# ── Tab 2: Desk & Portfolio Drilldown ─────────────────────────────────────────

def tab_drilldown():
    return dbc.Row([
        _sidebar_filters("drill"),
        dbc.Col([
            html.H5("Desk & Portfolio Drilldown", className="mt-3 mb-2"),
            dbc.Row([
                dbc.Col(dcc.Graph(id="drill-stacked-bar"), width=6),
                dbc.Col(dcc.Graph(id="drill-funding-time"), width=6),
            ], className="mb-3"),
            dbc.Row([
                dbc.Col(dcc.Graph(id="drill-heatmap"), width=6),
                dbc.Col([
                    html.H6("High-Risk Positions", className="mt-1"),
                    html.Div(id="drill-risk-table"),
                ], width=6),
            ], className="mb-3"),
            html.H6("Portfolio Detail", className="mt-2"),
            html.Div(id="drill-portfolio-table"),
        ], width=10),
    ])


# ── Tab 3: What-If Scenario Analysis ──────────────────────────────────────────

def tab_scenario():
    return dbc.Container([
        dbc.Row(dbc.Col(html.H5("What-If Scenario Analysis", className="mt-3 mb-2"))),
        dbc.Row([
            dbc.Col([
                dbc.Card([
                    dbc.CardHeader("Upload Scenario Portfolio CSV"),
                    dbc.CardBody([
                        html.P(
                            "Required columns: desk, product_type, market_value, notional, "
                            "haircut, funding_rate, liquidity_weight, maturity_days",
                            className="text-muted small",
                        ),
                        dcc.Upload(
                            id="scenario-upload",
                            children=html.Div(["Drag & Drop or ", html.A("Browse")]),
                            style={
                                "width": "100%", "height": "80px", "lineHeight": "80px",
                                "borderWidth": "2px", "borderStyle": "dashed",
                                "borderRadius": "5px", "textAlign": "center",
                            },
                            multiple=False,
                        ),
                        html.Div(id="scenario-validation-msg", className="mt-2"),
                        html.Label("Liquidity Limit for Comparison ($)", className="mt-3"),
                        dbc.Input(
                            id="scenario-limit", type="number",
                            value=1_000_000_000, min=1e6, step=1e6,
                        ),
                        dbc.Button("Run Scenario", id="scenario-run", color="success",
                                   className="mt-3 w-100"),
                    ]),
                ]),
            ], width=4),
            dbc.Col([
                html.Div(id="scenario-kpi-row", className="mb-3"),
                dcc.Graph(id="scenario-comparison-chart"),
                html.Div(id="scenario-recommendation", className="mt-3"),
            ], width=8),
        ]),
        dcc.Store(id="scenario-data-store"),
    ], fluid=True)


# ── Tab 4: Stress Testing ─────────────────────────────────────────────────────

def tab_stress():
    return dbc.Container([
        dbc.Row(dbc.Col(html.H5("Stress Testing & Risk Monitoring", className="mt-3 mb-2"))),
        dbc.Row([
            dbc.Col([
                dbc.Card([
                    dbc.CardHeader("Shock Parameters"),
                    dbc.CardBody([
                        html.Label("Haircut Shock (+%)"),
                        dcc.Slider(id="stress-haircut", min=0, max=20, step=1, value=0,
                                   marks={i: f"{i}%" for i in range(0, 21, 5)}),
                        html.Label("Funding Rate Shock (+bps)", className="mt-3"),
                        dcc.Slider(id="stress-rate", min=0, max=200, step=10, value=0,
                                   marks={i: str(i) for i in range(0, 201, 50)}),
                        html.Label("Market Value Shock (-%)", className="mt-3"),
                        dcc.Slider(id="stress-mv", min=0, max=20, step=1, value=0,
                                   marks={i: f"-{i}%" for i in range(0, 21, 5)}),
                        html.Label("Liquidity Limit Reduction (-%)", className="mt-3"),
                        dcc.Slider(id="stress-limit", min=0, max=30, step=5, value=0,
                                   marks={i: f"-{i}%" for i in range(0, 31, 10)}),
                    ]),
                ]),
            ], width=4),
            dbc.Col([
                dbc.Row(id="stress-kpi-row", className="g-3 mb-3"),
                dbc.Row([
                    dbc.Col(dcc.Graph(id="stress-gauge-base"), width=6),
                    dbc.Col(dcc.Graph(id="stress-gauge-shocked"), width=6),
                ]),
                html.H6("Portfolios Breaching Limits Under Stress", className="mt-3"),
                html.Div(id="stress-breach-table"),
            ], width=8),
        ]),
    ], fluid=True)


# ── Main app layout ───────────────────────────────────────────────────────────

app.layout = dbc.Container([
    dbc.Row([
        dbc.Col(html.H3("Liquidity & Resource Management Dashboard",
                        className="text-primary fw-bold mb-0"), width="auto"),
        dbc.Col(dbc.Badge("Prototype — Synthetic Data", color="warning",
                          className="ms-2 align-self-center"), width="auto"),
    ], align="center", className="py-3 border-bottom"),

    dbc.Tabs([
        dbc.Tab(tab_overview(),  label="Executive Overview",    tab_id="tab-overview"),
        dbc.Tab(tab_drilldown(), label="Desk & Portfolio",      tab_id="tab-drill"),
        dbc.Tab(tab_scenario(),  label="What-If Scenario",      tab_id="tab-scenario"),
        dbc.Tab(tab_stress(),    label="Stress Testing",        tab_id="tab-stress"),
    ], id="main-tabs", active_tab="tab-overview"),
], fluid=True)


# ══════════════════════════════════════════════════════════════════════════════
# CALLBACKS — Tab 1: Overview
# ══════════════════════════════════════════════════════════════════════════════

@callback(
    Output("kpi-row",           "children"),
    Output("chart-liq-desk",    "figure"),
    Output("chart-fund-product","figure"),
    Output("chart-util-trend",  "figure"),
    Output("chart-top-ports",   "figure"),
    Input("main-tabs", "active_tab"),
)
def update_overview(active_tab):
    positions = load_positions()
    portfolio = load_portfolio_summary()
    limits    = load_limits()

    total_mv       = positions["market_value"].sum()
    total_liq      = positions["liquidity_usage"].sum()
    total_fund     = positions["annual_funding_cost"].sum()
    total_ob       = positions["overborrow_amount"].sum()
    total_limit    = limits["liquidity_limit"].sum()
    avg_util       = total_liq / total_limit if total_limit else 0
    high_risk_n    = (portfolio["risk_flag"] == "High Risk").sum()

    kpi_cards = dbc.Row([
        dbc.Col(_kpi_card("Total Market Value",      _fmt_usd(total_mv),    "primary"),   width=2),
        dbc.Col(_kpi_card("Total Liquidity Usage",   _fmt_usd(total_liq),   "info"),      width=2),
        dbc.Col(_kpi_card("Avg Utilization Rate",    f"{avg_util:.1%}",     "warning"),   width=2),
        dbc.Col(_kpi_card("Total Funding Cost",      _fmt_usd(total_fund),  "secondary"), width=2),
        dbc.Col(_kpi_card("High Risk Portfolios",    str(high_risk_n),      "danger"),    width=2),
        dbc.Col(_kpi_card("Total Overborrow",        _fmt_usd(total_ob),    "dark"),      width=2),
    ], className="g-3")

    return (
        kpi_cards,
        charts.bar_liquidity_by_desk(positions),
        charts.bar_funding_by_product(positions),
        charts.line_utilization_trend(portfolio, positions),
        charts.bar_top_portfolios(portfolio),
    )


# ══════════════════════════════════════════════════════════════════════════════
# CALLBACKS — Tab 2: Drilldown
# ══════════════════════════════════════════════════════════════════════════════

@callback(
    Output("drill-stacked-bar",   "figure"),
    Output("drill-funding-time",  "figure"),
    Output("drill-heatmap",       "figure"),
    Output("drill-risk-table",    "children"),
    Output("drill-portfolio-table","children"),
    Input("drill-apply", "n_clicks"),
    State("drill-date-range", "start_date"),
    State("drill-date-range", "end_date"),
    State("drill-desk",        "value"),
    State("drill-product",     "value"),
    State("drill-counterparty","value"),
    State("drill-currency",    "value"),
    State("drill-risk",        "value"),
    prevent_initial_call=False,
)
def update_drilldown(n_clicks, start, end, desks, products, cps, ccys, risks):
    positions = load_positions()
    portfolio = load_portfolio_summary()
    limits    = load_limits()

    filtered = filter_positions(
        positions,
        start_date=start, end_date=end,
        desks=desks, products=products,
        counterparties=cps, currencies=ccys,
        risk_levels=risks, portfolio_summary=portfolio,
    )

    if filtered.empty:
        empty = go.Figure()
        empty.update_layout(title="No data for selected filters")
        return empty, empty, empty, html.P("No data."), html.P("No data.")

    filt_portfolio = aggregate_by_portfolio(filtered, limits)
    filt_portfolio["risk_flag"] = filt_portfolio["utilization_rate"].apply(assign_risk_flag_scalar)

    high_risk = filt_portfolio[filt_portfolio["risk_flag"] == "High Risk"]
    risk_table = _build_table(
        high_risk[["desk","portfolio_id","total_liquidity_usage","utilization_rate","risk_flag"]],
        max_rows=10,
    )

    port_table = _build_table(
        filt_portfolio[[
            "desk","portfolio_id","total_market_value","total_liquidity_usage",
            "utilization_rate","total_funding_cost","total_overborrow","risk_flag",
        ]].sort_values("utilization_rate", ascending=False).head(50),
        max_rows=50,
    )

    return (
        charts.stacked_bar_desk_product(filtered),
        charts.line_funding_over_time(filtered),
        charts.heatmap_desk_product(filtered, filt_portfolio),
        risk_table,
        port_table,
    )


# ══════════════════════════════════════════════════════════════════════════════
# CALLBACKS — Tab 3: Scenario
# ══════════════════════════════════════════════════════════════════════════════

@callback(
    Output("scenario-data-store",       "data"),
    Output("scenario-validation-msg",   "children"),
    Input("scenario-upload", "contents"),
    State("scenario-upload", "filename"),
    prevent_initial_call=True,
)
def parse_upload(contents, filename):
    if contents is None:
        return None, ""
    content_type, content_string = contents.split(",")
    decoded = base64.b64decode(content_string)
    valid, msg, df = validate_scenario_csv(decoded)
    if not valid:
        return None, dbc.Alert(msg, color="danger", dismissable=True)
    return df.to_json(date_format="iso", orient="split"), dbc.Alert(
        f"Loaded {len(df)} rows from {filename}", color="success", dismissable=True
    )


@callback(
    Output("scenario-kpi-row",          "children"),
    Output("scenario-comparison-chart", "figure"),
    Output("scenario-recommendation",   "children"),
    Input("scenario-run", "n_clicks"),
    State("scenario-data-store", "data"),
    State("scenario-limit",      "value"),
    prevent_initial_call=True,
)
def run_scenario(n_clicks, stored_json, limit):
    if not stored_json:
        return (
            dbc.Alert("Please upload a scenario CSV first.", color="warning"),
            go.Figure(),
            "",
        )

    scenario_df = pd.read_json(stored_json, orient="split")
    base_df     = load_positions().sample(min(len(scenario_df), len(load_positions())),
                                          random_state=42)
    liq_limit   = float(limit or 1e9)

    result = compare_scenario(base_df, scenario_df, liquidity_limit=liq_limit)

    kpis = dbc.Row([
        dbc.Col(_kpi_card("Base Utilization",  f"{result.base_utilization:.1%}", "secondary"), width=3),
        dbc.Col(_kpi_card("Scenario Utilization", f"{result.scen_utilization:.1%}",
                          "danger" if result.scen_utilization >= 0.9 else "warning"), width=3),
        dbc.Col(_kpi_card("Δ Liquidity Usage",
                          f"{'+'if result.delta_liquidity>=0 else ''}{_fmt_usd(result.delta_liquidity)}",
                          "danger" if result.delta_liquidity > 0 else "success"), width=3),
        dbc.Col(_kpi_card("Scenario Risk Flag", result.scen_risk_flag,
                          "danger" if "High" in result.scen_risk_flag else
                          "warning" if "Medium" in result.scen_risk_flag else "success"), width=3),
    ], className="g-3")

    rec = dbc.Alert(
        [html.Strong("Analysis: "), result.recommendation],
        color="danger" if "High" in result.scen_risk_flag else
              "warning" if "Medium" in result.scen_risk_flag else "success",
    )

    return kpis, charts.scenario_comparison_bar(result), rec


# ══════════════════════════════════════════════════════════════════════════════
# CALLBACKS — Tab 4: Stress
# ══════════════════════════════════════════════════════════════════════════════

@callback(
    Output("stress-kpi-row",      "children"),
    Output("stress-gauge-base",   "figure"),
    Output("stress-gauge-shocked","figure"),
    Output("stress-breach-table", "children"),
    Input("stress-haircut", "value"),
    Input("stress-rate",    "value"),
    Input("stress-mv",      "value"),
    Input("stress-limit",   "value"),
)
def update_stress(haircut_pct, rate_bps, mv_pct, limit_pct):
    positions = load_positions()
    limits    = load_limits()

    total_limit       = limits["liquidity_limit"].sum()
    limit_reduction   = (limit_pct or 0) / 100
    stressed_limit    = total_limit * (1 - limit_reduction)

    shocked = apply_stress(
        positions,
        haircut_shock  = (haircut_pct or 0) / 100,
        rate_shock_bps = rate_bps or 0,
        mv_shock_pct   = (mv_pct or 0) / 100,
    )

    base_usage    = positions["liquidity_usage"].sum()
    shocked_usage = (shocked["market_value"] * shocked["liquidity_weight"]).sum()
    base_fund     = positions["annual_funding_cost"].sum()
    shocked_fund  = (shocked["notional"] * shocked["funding_rate"]).sum()
    shocked_ob    = ((shocked["notional"] - shocked["market_value"] * (1 - shocked["haircut"]))
                     .clip(lower=0).sum())

    base_util    = base_usage    / total_limit    if total_limit    else 0
    shocked_util = shocked_usage / stressed_limit if stressed_limit else 0

    base_flag    = assign_risk_flag_scalar(base_util)
    shocked_flag = assign_risk_flag_scalar(shocked_util)

    kpis = dbc.Row([
        dbc.Col(_kpi_card("Shocked Liquidity Usage",  _fmt_usd(shocked_usage),
                          "danger" if shocked_util >= 0.9 else "warning"), width=3),
        dbc.Col(_kpi_card("Shocked Funding Cost",     _fmt_usd(shocked_fund), "secondary"), width=3),
        dbc.Col(_kpi_card("Shocked Overborrow",       _fmt_usd(shocked_ob),   "dark"),      width=3),
        dbc.Col(_kpi_card("Shocked Risk Flag",        shocked_flag,
                          "danger" if "High" in shocked_flag else
                          "warning" if "Medium" in shocked_flag else "success"), width=3),
    ], className="g-3")

    port_shocked = aggregate_by_portfolio(shocked, limits)
    port_shocked["liquidity_limit"] = port_shocked["liquidity_limit"].fillna(1e9) * (1 - limit_reduction)
    port_shocked["utilization_rate"] = (
        port_shocked["total_liquidity_usage"] / port_shocked["liquidity_limit"]
    )
    port_shocked["risk_flag"] = port_shocked["utilization_rate"].apply(assign_risk_flag_scalar)

    breach = port_shocked[port_shocked["risk_flag"] == "High Risk"]
    breach_table = _build_table(
        breach[["desk","portfolio_id","total_liquidity_usage","utilization_rate","risk_flag"]].head(20),
        max_rows=20,
    )

    return (
        kpis,
        charts.stress_gauge(base_util,    "Base Utilization"),
        charts.stress_gauge(shocked_util, "Stressed Utilization"),
        breach_table,
    )


# ── Table utility ─────────────────────────────────────────────────────────────

def _build_table(df: pd.DataFrame, max_rows: int = 20) -> html.Div:
    if df.empty:
        return html.P("No records to display.", className="text-muted")

    display = df.head(max_rows).copy()
    for col in display.select_dtypes(include="float").columns:
        if "rate" in col or "score" in col:
            display[col] = display[col].map("{:.2%}".format)
        else:
            display[col] = display[col].map("${:,.0f}".format)

    return dbc.Table.from_dataframe(
        display,
        striped=True, bordered=True, hover=True,
        responsive=True, size="sm",
    )


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=8050)
