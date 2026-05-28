"""
Reusable Plotly figure factories for the dashboard.
"""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

PALETTE = px.colors.qualitative.Bold
RISK_COLOR_MAP = {
    "High Risk":   "#d9534f",
    "Medium Risk": "#f0ad4e",
    "Low Risk":    "#5cb85c",
}

_LAYOUT = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="Inter, Arial, sans-serif", size=12),
    margin=dict(l=40, r=20, t=40, b=40),
)


def bar_liquidity_by_desk(df: pd.DataFrame) -> go.Figure:
    agg = df.groupby("desk")["liquidity_usage"].sum().reset_index().sort_values("liquidity_usage")
    fig = px.bar(
        agg, x="liquidity_usage", y="desk", orientation="h",
        title="Liquidity Usage by Desk",
        labels={"liquidity_usage": "Liquidity Usage ($)", "desk": ""},
        color_discrete_sequence=[PALETTE[0]],
    )
    fig.update_layout(**_LAYOUT)
    return fig


def bar_funding_by_product(df: pd.DataFrame) -> go.Figure:
    agg = df.groupby("product_type")["annual_funding_cost"].sum().reset_index()
    fig = px.bar(
        agg, x="product_type", y="annual_funding_cost",
        title="Annual Funding Cost by Product Type",
        labels={"annual_funding_cost": "Funding Cost ($)", "product_type": "Product"},
        color="product_type",
        color_discrete_sequence=PALETTE,
    )
    fig.update_layout(**_LAYOUT, showlegend=False)
    return fig


def line_utilization_trend(portfolio_df: pd.DataFrame, positions_df: pd.DataFrame) -> go.Figure:
    daily = (
        positions_df.groupby("as_of_date")["liquidity_usage"]
        .sum()
        .reset_index()
        .rename(columns={"liquidity_usage": "total_usage"})
    )
    total_limit = portfolio_df["liquidity_limit"].sum()
    daily["utilization"] = daily["total_usage"] / total_limit

    fig = px.line(
        daily, x="as_of_date", y="utilization",
        title="Portfolio-Wide Utilization Rate Trend",
        labels={"as_of_date": "Date", "utilization": "Utilization Rate"},
    )
    fig.add_hline(y=0.90, line_dash="dash", line_color="#d9534f",
                  annotation_text="High Risk (90%)")
    fig.add_hline(y=0.75, line_dash="dot", line_color="#f0ad4e",
                  annotation_text="Medium Risk (75%)")
    fig.update_layout(**_LAYOUT)
    return fig


def bar_top_portfolios(portfolio_df: pd.DataFrame, n: int = 10) -> go.Figure:
    top = portfolio_df.nlargest(n, "total_liquidity_usage")
    fig = px.bar(
        top, x="portfolio_id", y="total_liquidity_usage",
        color="risk_flag",
        color_discrete_map=RISK_COLOR_MAP,
        title=f"Top {n} Resource-Consuming Portfolios",
        labels={"total_liquidity_usage": "Liquidity Usage ($)", "portfolio_id": "Portfolio"},
    )
    fig.update_layout(**_LAYOUT)
    return fig


def stacked_bar_desk_product(df: pd.DataFrame) -> go.Figure:
    agg = df.groupby(["desk", "product_type"])["liquidity_usage"].sum().reset_index()
    fig = px.bar(
        agg, x="desk", y="liquidity_usage", color="product_type",
        barmode="stack",
        title="Liquidity Usage by Desk and Product Type",
        labels={"liquidity_usage": "Liquidity Usage ($)", "desk": "Desk"},
        color_discrete_sequence=PALETTE,
    )
    fig.update_layout(**_LAYOUT)
    return fig


def line_funding_over_time(df: pd.DataFrame) -> go.Figure:
    agg = df.groupby(["as_of_date", "desk"])["annual_funding_cost"].sum().reset_index()
    fig = px.line(
        agg, x="as_of_date", y="annual_funding_cost", color="desk",
        title="Funding Cost Over Time by Desk",
        labels={"annual_funding_cost": "Funding Cost ($)", "as_of_date": "Date"},
        color_discrete_sequence=PALETTE,
    )
    fig.update_layout(**_LAYOUT)
    return fig


def heatmap_desk_product(df: pd.DataFrame, portfolio_df: pd.DataFrame) -> go.Figure:
    pivot = (
        df.groupby(["desk", "product_type"])["liquidity_usage"]
        .sum()
        .unstack(fill_value=0)
    )
    total_limit = portfolio_df.groupby("desk")["liquidity_limit"].sum()
    util_pivot  = pivot.div(total_limit, axis=0).fillna(0)

    fig = px.imshow(
        util_pivot,
        color_continuous_scale="RdYlGn_r",
        title="Utilization Heatmap: Desk vs Product",
        labels=dict(color="Utilization"),
        zmin=0, zmax=1,
        aspect="auto",
    )
    fig.update_layout(**_LAYOUT)
    return fig


def scenario_comparison_bar(result) -> go.Figure:
    metrics = ["Liquidity Usage", "Funding Cost", "Overborrow"]
    base_vals = [result.base_liquidity_usage, result.base_funding_cost, result.base_overborrow]
    scen_vals = [result.scen_liquidity_usage, result.scen_funding_cost, result.scen_overborrow]

    fig = go.Figure(data=[
        go.Bar(name="Base Case", x=metrics, y=base_vals, marker_color="#4c78a8"),
        go.Bar(name="Scenario",  x=metrics, y=scen_vals, marker_color="#f58518"),
    ])
    fig.update_layout(
        barmode="group",
        title="Base Case vs Scenario Comparison",
        yaxis_title="USD ($)",
        **_LAYOUT,
    )
    return fig


def stress_gauge(utilization: float, title: str = "Utilization Rate") -> go.Figure:
    color = (
        "#d9534f" if utilization >= 0.90 else
        "#f0ad4e" if utilization >= 0.75 else
        "#5cb85c"
    )
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=utilization * 100,
        title={"text": title},
        number={"suffix": "%"},
        gauge={
            "axis": {"range": [0, 100]},
            "bar":  {"color": color},
            "steps": [
                {"range": [0, 75],   "color": "#e8f5e9"},
                {"range": [75, 90],  "color": "#fff8e1"},
                {"range": [90, 100], "color": "#ffebee"},
            ],
            "threshold": {"line": {"color": "#d9534f", "width": 3}, "value": 90},
        },
    ))
    fig.update_layout(height=220, **_LAYOUT)
    return fig
