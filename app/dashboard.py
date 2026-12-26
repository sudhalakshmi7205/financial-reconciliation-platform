"""Interactive Streamlit Executive Dashboard for Financial Reconciliation & Settlement Analytics."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MASTER_PATH = PROJECT_ROOT / "data" / "processed" / "reconciled_master.csv"
SCORECARD_PATH = PROJECT_ROOT / "outputs" / "tables" / "merchant_risk_scorecard.csv"

NAVY = "#0F2942"
EMERALD = "#10B981"
CRIMSON = "#EF4444"
AMBER = "#F59E0B"
PURPLE = "#6366F1"
AGING_ORDER = ["0-2 Days", "3-5 Days", "6-10 Days", "10+ Days / Unsettled"]

st.set_page_config(
    page_title="Financial Reconciliation & Settlement Analytics",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data
def load_master_data() -> pd.DataFrame:
    """Load the enriched reconciled master dataset."""
    df = pd.read_csv(MASTER_PATH)
    df["txn_date_dt"] = pd.to_datetime(df["txn_date"])
    return df


@st.cache_data
def load_merchant_scorecard() -> pd.DataFrame:
    """Load the precomputed merchant risk scorecard."""
    return pd.read_csv(SCORECARD_PATH)


def style_risk_tier(val: str) -> str:
    """Apply FinTech color badges to merchant risk tiers."""
    if val == "High Risk":
        return "background-color: #FEE2E2; color: #991B1B; font-weight: bold;"
    if val == "Medium Risk":
        return "background-color: #FEF3C7; color: #92400E; font-weight: bold;"
    return "background-color: #D1FAE5; color: #065F46; font-weight: bold;"


def main() -> None:
    """Render the Streamlit executive dashboard."""
    st.title("Financial Transaction Reconciliation & Settlement Analytics")
    st.caption(
        "Three-way deterministic reconciliation across Merchant Ledger, Payment Gateways, and Bank Settlements"
    )

    master_df = load_master_data()
    scorecard_df = load_merchant_scorecard()

    # -------------------------------------------------------------------------
    # Sidebar Filters
    # -------------------------------------------------------------------------
    st.sidebar.header("Pipeline Filters")
    min_date = master_df["txn_date_dt"].min().date()
    max_date = master_df["txn_date_dt"].max().date()
    date_range = st.sidebar.date_input(
        "Transaction Date Range",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
    )

    gateways = sorted(master_df["gateway_name"].dropna().unique().tolist())
    selected_gateways = st.sidebar.multiselect("Gateway", gateways, default=gateways)

    methods = sorted(master_df["payment_method"].dropna().unique().tolist())
    selected_methods = st.sidebar.multiselect("Payment Method", methods, default=methods)

    categories = sorted(master_df["merchant_category"].dropna().unique().tolist())
    selected_categories = st.sidebar.multiselect(
        "Merchant Category", categories, default=categories
    )

    statuses = sorted(master_df["recon_status"].dropna().unique().tolist())
    selected_statuses = st.sidebar.multiselect("Recon Status", statuses, default=statuses)

    if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
        start_dt, end_dt = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[1])
    else:
        start_dt, end_dt = pd.Timestamp(min_date), pd.Timestamp(max_date)

    filtered = master_df.loc[
        (master_df["txn_date_dt"] >= start_dt)
        & (master_df["txn_date_dt"] <= end_dt)
        & (master_df["gateway_name"].isin(selected_gateways))
        & (master_df["payment_method"].isin(selected_methods))
        & (master_df["merchant_category"].isin(selected_categories))
        & (master_df["recon_status"].isin(selected_statuses))
    ].copy()

    if filtered.empty:
        st.warning("No transactions match the current sidebar filters. Adjust filters to view data.")
        return

    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "Executive Overview",
            "Exception Investigation",
            "Settlement SLA & Aging",
            "Merchant Risk Scorecard",
        ]
    )

    # -------------------------------------------------------------------------
    # Tab 1: Executive Overview
    # -------------------------------------------------------------------------
    with tab1:
        total_txns = len(filtered)
        matched_txns = int((filtered["recon_status"] == "Matched").sum())
        recon_rate = (matched_txns / total_txns * 100.0) if total_txns else 0.0
        total_volume = float(filtered["gross_amount"].sum())
        total_risk = float(filtered["amount_at_risk"].sum())
        sla_compliance = float((filtered["sla_status"] == "On-Time (<=2 Days)").mean() * 100.0)
        avg_lag = float(filtered["settlement_lag_days"].mean())

        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("Reconciliation Rate", f"{recon_rate:.2f}%", f"{matched_txns:,} / {total_txns:,}")
        k2.metric("Total Gross Volume", f"${total_volume:,.2f}")
        k3.metric("Total Amount at Risk", f"${total_risk:,.2f}")
        k4.metric("SLA Compliance (<=2d)", f"{sla_compliance:.2f}%")
        k5.metric("Avg Settlement Lag", f"{avg_lag:.2f} days" if pd.notna(avg_lag) else "N/A")

        st.divider()
        col_left, col_right = st.columns([1.35, 1.0])

        with col_left:
            daily = (
                filtered.groupby("txn_date", as_index=False)
                .agg(
                    recon_rate=("recon_status", lambda s: (s == "Matched").mean() * 100.0),
                    exposure=("amount_at_risk", "sum"),
                )
                .sort_values("txn_date")
            )
            daily["rolling_7d"] = daily["recon_rate"].rolling(7, min_periods=1).mean()

            fig_trend = make_subplots(specs=[[{"secondary_y": True}]])
            fig_trend.add_trace(
                go.Scatter(
                    x=daily["txn_date"],
                    y=daily["rolling_7d"],
                    name="7D Rolling Recon Rate (%)",
                    line=dict(color=EMERALD, width=2.5),
                ),
                secondary_y=False,
            )
            fig_trend.add_trace(
                go.Bar(
                    x=daily["txn_date"],
                    y=daily["exposure"],
                    name="Daily Exposure ($)",
                    marker_color=CRIMSON,
                    opacity=0.35,
                ),
                secondary_y=True,
            )
            fig_trend.update_layout(
                title="Daily Reconciliation Rate (%) & Exposure ($ at Risk)",
                height=400,
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                margin=dict(l=20, r=20, t=55, b=20),
            )
            fig_trend.update_yaxes(title_text="Recon Rate (%)", range=[80, 100], secondary_y=False)
            fig_trend.update_yaxes(title_text="Exposure (USD)", secondary_y=True)
            st.plotly_chart(fig_trend, use_container_width=True)

        with col_right:
            status_df = (
                filtered.groupby("recon_status", as_index=False)
                .agg(txn_count=("txn_id", "count"), exposure=("amount_at_risk", "sum"))
                .sort_values("txn_count", ascending=True)
            )
            color_map = {
                "Matched": EMERALD,
                "Missing in Bank (Unsettled)": CRIMSON,
                "Missing in Gateway": NAVY,
                "Amount Discrepancy": AMBER,
                "Duplicate Entry": PURPLE,
            }
            fig_status = px.bar(
                status_df,
                x="txn_count",
                y="recon_status",
                orientation="h",
                color="recon_status",
                color_discrete_map=color_map,
                text="txn_count",
                title="Transaction Breakdown by Reconciliation Status",
                hover_data={"exposure": ":$,.2f"},
            )
            fig_status.update_layout(
                height=400,
                showlegend=False,
                xaxis_title="Transaction Count",
                yaxis_title="",
                margin=dict(l=20, r=20, t=55, b=20),
            )
            st.plotly_chart(fig_status, use_container_width=True)

    # -------------------------------------------------------------------------
    # Tab 2: Exception Investigation
    # -------------------------------------------------------------------------
    with tab2:
        exc_df = filtered.loc[filtered["recon_status"] != "Matched"].copy()
        st.subheader(f"Exception Investigation ({len(exc_df):,} Exceptions)")

        exc_types = sorted(exc_df["recon_status"].unique().tolist())
        chosen_exc = st.multiselect(
            "Filter Exception Types",
            exc_types,
            default=exc_types,
            key="exc_type_filter",
        )
        exc_view = exc_df.loc[exc_df["recon_status"].isin(chosen_exc)].sort_values(
            "amount_at_risk", ascending=False
        )

        csv_bytes = exc_view.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="Download Filtered Exceptions CSV",
            data=csv_bytes,
            file_name="filtered_reconciliation_exceptions.csv",
            mime="text/csv",
        )

        c_heat, c_table = st.columns([1.0, 1.4])
        with c_heat:
            if not exc_view.empty:
                heat_pivot = pd.crosstab(exc_view["gateway_name"], exc_view["recon_status"])
                fig_heat = px.imshow(
                    heat_pivot,
                    text_auto=True,
                    color_continuous_scale="Reds",
                    title="Gateway × Exception Type Heatmap",
                    aspect="auto",
                )
                fig_heat.update_layout(height=380, margin=dict(l=20, r=20, t=50, b=20))
                st.plotly_chart(fig_heat, use_container_width=True)

        with c_table:
            display_cols = [
                "txn_id",
                "txn_date",
                "merchant_name",
                "gateway_name",
                "payment_method",
                "gross_amount",
                "settled_amount",
                "bank_variance",
                "amount_at_risk",
                "recon_status",
            ]
            st.dataframe(
                exc_view[display_cols].head(500),
                use_container_width=True,
                height=380,
            )

    # -------------------------------------------------------------------------
    # Tab 3: Settlement SLA & Aging
    # -------------------------------------------------------------------------
    with tab3:
        sim_threshold = st.slider(
            "SLA Threshold Simulator (Days)",
            min_value=1,
            max_value=5,
            value=2,
            help="Adjust the T+N settlement threshold to simulate SLA Compliance % in real time.",
        )

        lag = filtered["settlement_lag_days"]
        sim_on_time = int(((lag.notna()) & (lag <= sim_threshold)).sum())
        sim_breach = int(((lag.notna()) & (lag > sim_threshold)).sum())
        sim_unsettled = int(lag.isna().sum())
        sim_compliance_pct = (sim_on_time / len(filtered) * 100.0) if len(filtered) else 0.0

        s1, s2, s3, s4 = st.columns(4)
        s1.metric(f"Simulated SLA Compliance (<=T+{sim_threshold})", f"{sim_compliance_pct:.2f}%")
        s2.metric("On-Time Settlements", f"{sim_on_time:,}")
        s3.metric(f"Delayed (>T+{sim_threshold})", f"{sim_breach:,}")
        s4.metric("Unsettled (Pending)", f"{sim_unsettled:,}")

        st.divider()
        col_a, col_b = st.columns(2)

        with col_a:
            aging = (
                filtered.groupby("aging_bucket", as_index=False)
                .agg(
                    txn_count=("txn_id", "count"),
                    exposure=("amount_at_risk", "sum"),
                )
            )
            aging["aging_bucket"] = pd.Categorical(
                aging["aging_bucket"], categories=AGING_ORDER, ordered=True
            )
            aging = aging.sort_values("aging_bucket")
            fig_aging = px.bar(
                aging,
                x="aging_bucket",
                y="exposure",
                text="txn_count",
                color="aging_bucket",
                color_discrete_sequence=[EMERALD, AMBER, "#F97316", CRIMSON],
                title="Financial Exposure ($) by Aging Bucket",
            )
            fig_aging.update_traces(texttemplate="%{text:,} txns", textposition="outside")
            fig_aging.update_layout(
                height=400,
                showlegend=False,
                xaxis_title="Aging Bucket",
                yaxis_title="Amount at Risk (USD)",
            )
            st.plotly_chart(fig_aging, use_container_width=True)

        with col_b:
            gw_sla = (
                filtered.assign(on_time=((lag.notna()) & (lag <= sim_threshold)).astype(int))
                .groupby("gateway_name", as_index=False)
                .agg(
                    sla_compliance=("on_time", lambda s: s.mean() * 100.0),
                    avg_lag=("settlement_lag_days", "mean"),
                )
            )
            fig_gw = make_subplots(specs=[[{"secondary_y": True}]])
            fig_gw.add_trace(
                go.Bar(
                    x=gw_sla["gateway_name"],
                    y=gw_sla["sla_compliance"],
                    name="SLA Compliance (%)",
                    marker_color=NAVY,
                ),
                secondary_y=False,
            )
            fig_gw.add_trace(
                go.Scatter(
                    x=gw_sla["gateway_name"],
                    y=gw_sla["avg_lag"],
                    name="Avg Lag (Days)",
                    mode="lines+markers",
                    line=dict(color=AMBER, width=3),
                    marker=dict(size=10),
                ),
                secondary_y=True,
            )
            fig_gw.update_layout(
                title=f"Gateway SLA Compliance (T+{sim_threshold}) vs. Avg Lag",
                height=400,
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            )
            fig_gw.update_yaxes(title_text="SLA Compliance (%)", range=[0, 105], secondary_y=False)
            fig_gw.update_yaxes(title_text="Avg Lag (Days)", secondary_y=True)
            st.plotly_chart(fig_gw, use_container_width=True)

    # -------------------------------------------------------------------------
    # Tab 4: Merchant Risk Scorecard
    # -------------------------------------------------------------------------
    with tab4:
        search_term = st.text_input(
            "Search Merchant (Name or ID)",
            placeholder="e.g., MetroRail or MERCH_019",
        ).strip()

        sc_view = scorecard_df.copy()
        if search_term:
            mask = sc_view["merchant_name"].str.contains(
                search_term, case=False, na=False
            ) | sc_view["merchant_id"].str.contains(search_term, case=False, na=False)
            sc_view = sc_view.loc[mask]

        col_m1, col_m2 = st.columns([1.35, 1.0])
        with col_m1:
            st.subheader("Merchant Risk Scorecard")
            styled = sc_view.style.map(style_risk_tier, subset=["risk_tier"]).format(
                {
                    "reconciliation_rate_pct": "{:.2f}%",
                    "exception_rate_pct": "{:.2f}%",
                    "sla_breach_rate_pct": "{:.2f}%",
                    "avg_settlement_lag_days": "{:.2f}",
                    "total_volume_usd": "${:,.2f}",
                    "total_amount_at_risk": "${:,.2f}",
                }
            )
            st.dataframe(styled, use_container_width=True, height=450)

        with col_m2:
            top10 = scorecard_df.nlargest(10, "total_amount_at_risk").sort_values(
                "total_amount_at_risk", ascending=True
            )
            fig_top10 = px.bar(
                top10,
                x="total_amount_at_risk",
                y="merchant_name",
                orientation="h",
                color="risk_tier",
                color_discrete_map={
                    "High Risk": CRIMSON,
                    "Medium Risk": AMBER,
                    "Low Risk": EMERALD,
                },
                title="Top 10 Merchants by Financial Exposure ($ at Risk)",
                text="total_amount_at_risk",
            )
            fig_top10.update_traces(texttemplate="$%{text:,.0f}", textposition="outside")
            fig_top10.update_layout(
                height=450,
                xaxis_title="Amount at Risk (USD)",
                yaxis_title="",
                margin=dict(l=20, r=40, t=55, b=20),
            )
            st.plotly_chart(fig_top10, use_container_width=True)


if __name__ == "__main__":
    main()
