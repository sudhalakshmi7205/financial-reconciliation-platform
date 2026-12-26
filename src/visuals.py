"""Publication-grade 300-DPI executive visualizations for reconciliation & SLA analytics."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
import seaborn as sns

from src.logger import get_logger

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MASTER_PATH = PROJECT_ROOT / "data" / "processed" / "reconciled_master.csv"
TABLES_DIR = PROJECT_ROOT / "outputs" / "tables"
CHARTS_DIR = PROJECT_ROOT / "outputs" / "charts"

NAVY = "#0F2942"
EMERALD = "#10B981"
CRIMSON = "#EF4444"
AMBER = "#F59E0B"
SLATE = "#64748B"
PURPLE = "#6366F1"
BG_COLOR = "#FFFFFF"
GRID_COLOR = "#E2E8F0"


def _apply_fintech_style() -> None:
    """Configure consistent publication-grade matplotlib styling."""
    plt.rcParams.update(
        {
            "figure.facecolor": BG_COLOR,
            "axes.facecolor": BG_COLOR,
            "axes.edgecolor": "#CBD5E1",
            "axes.labelcolor": NAVY,
            "text.color": NAVY,
            "xtick.color": "#334155",
            "ytick.color": "#334155",
            "axes.grid": True,
            "grid.color": GRID_COLOR,
            "grid.linestyle": "--",
            "grid.linewidth": 0.7,
            "font.size": 10,
            "axes.titlesize": 13,
            "axes.titleweight": "bold",
        }
    )


def plot_recon_status_breakdown(master_df: pd.DataFrame, out_dir: Path) -> Path:
    """01: Horizontal bar chart of transaction count and Amount at Risk ($) by recon_status."""
    summary = (
        master_df.groupby("recon_status", as_index=False)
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
    colors = [color_map.get(s, SLATE) for s in summary["recon_status"]]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.5), dpi=300)
    fig.suptitle(
        "Three-Way Reconciliation Status & Financial Exposure Breakdown",
        fontsize=15,
        fontweight="bold",
        color=NAVY,
        y=0.98,
    )

    bars1 = ax1.barh(summary["recon_status"], summary["txn_count"], color=colors, height=0.6)
    ax1.set_title("Transaction Volume by Status")
    ax1.set_xlabel("Transaction Count")
    ax1.xaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
    ax1.set_xlim(0, summary["txn_count"].max() * 1.18)
    for bar in bars1:
        w = bar.get_width()
        ax1.text(
            w + summary["txn_count"].max() * 0.015,
            bar.get_y() + bar.get_height() / 2,
            f"{int(w):,}",
            va="center",
            fontsize=9,
            fontweight="bold",
        )

    bars2 = ax2.barh(summary["recon_status"], summary["exposure"], color=colors, height=0.6)
    ax2.set_title("Financial Exposure ($ at Risk)")
    ax2.set_xlabel("Amount at Risk (USD)")
    ax2.xaxis.set_major_formatter(mticker.StrMethodFormatter("${x:,.0f}"))
    ax2.set_xlim(0, max(summary["exposure"].max(), 1.0) * 1.22)
    for bar in bars2:
        w = bar.get_width()
        ax2.text(
            w + summary["exposure"].max() * 0.015,
            bar.get_y() + bar.get_height() / 2,
            f"${w:,.0f}",
            va="center",
            fontsize=9,
            fontweight="bold",
        )

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    out_path = out_dir / "01_recon_status_breakdown.png"
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    return out_path


def plot_daily_recon_trend(daily_df: pd.DataFrame, out_dir: Path) -> Path:
    """02: Dual-axis line chart of Daily Reconciliation Rate (%) and Daily Amount at Risk ($)."""
    df = daily_df.copy()
    df["txn_date"] = pd.to_datetime(df["txn_date"])
    df = df.sort_values("txn_date")
    df["rolling_7d_rate"] = df["reconciliation_rate_pct"].rolling(7, min_periods=1).mean()

    fig, ax1 = plt.subplots(figsize=(14, 5.5), dpi=300)
    ax1.plot(
        df["txn_date"],
        df["reconciliation_rate_pct"],
        color=EMERALD,
        alpha=0.35,
        linewidth=1.1,
        label="Daily Recon Rate (%)",
    )
    ax1.plot(
        df["txn_date"],
        df["rolling_7d_rate"],
        color=EMERALD,
        linewidth=2.3,
        label="7-Day Rolling Recon Rate (%)",
    )
    ax1.set_ylabel("Reconciliation Rate (%)", color=EMERALD, fontweight="bold")
    ax1.tick_params(axis="y", labelcolor=EMERALD)
    ax1.set_ylim(85, 100)

    ax2 = ax1.twinx()
    ax2.grid(False)
    ax2.bar(
        df["txn_date"],
        df["total_amount_at_risk"],
        color=CRIMSON,
        alpha=0.25,
        width=0.8,
        label="Daily Exposure ($)",
    )
    ax2.set_ylabel("Daily Amount at Risk (USD)", color=CRIMSON, fontweight="bold")
    ax2.tick_params(axis="y", labelcolor=CRIMSON)
    ax2.yaxis.set_major_formatter(mticker.StrMethodFormatter("${x:,.0f}"))

    ax1.set_title("Daily Reconciliation Rate (%) vs. Financial Exposure ($ at Risk)")
    ax1.set_xlabel("Transaction Date")

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="lower left", frameon=True)

    plt.tight_layout()
    out_path = out_dir / "02_daily_recon_rate_trend.png"
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    return out_path


def plot_gateway_sla_comparison(master_df: pd.DataFrame, out_dir: Path) -> Path:
    """03: Grouped bar chart comparing SLA Compliance (%) and Avg Settlement Lag (Days) by Gateway."""
    gw = (
        master_df.groupby("gateway_name", as_index=False)
        .agg(
            sla_compliance_pct=(
                "sla_status",
                lambda s: (s == "On-Time (<=2 Days)").mean() * 100.0,
            ),
            avg_lag_days=("settlement_lag_days", "mean"),
        )
        .sort_values("sla_compliance_pct", ascending=False)
    )

    x = np.arange(len(gw))
    width = 0.35

    fig, ax1 = plt.subplots(figsize=(10, 5.5), dpi=300)
    bars1 = ax1.bar(
        x - width / 2,
        gw["sla_compliance_pct"],
        width,
        color=NAVY,
        label="SLA Compliance (%)",
    )
    ax1.set_ylabel("SLA Compliance (%)", color=NAVY, fontweight="bold")
    ax1.set_ylim(0, 110)
    ax1.set_xticks(x)
    ax1.set_xticklabels(gw["gateway_name"], fontweight="bold")

    ax2 = ax1.twinx()
    ax2.grid(False)
    bars2 = ax2.bar(
        x + width / 2,
        gw["avg_lag_days"],
        width,
        color=AMBER,
        label="Avg Settlement Lag (Days)",
    )
    ax2.set_ylabel("Avg Settlement Lag (Days)", color=AMBER, fontweight="bold")
    ax2.set_ylim(0, max(gw["avg_lag_days"].max() * 1.4, 3.0))

    for bar in bars1:
        h = bar.get_height()
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            h + 1.5,
            f"{h:.2f}%",
            ha="center",
            fontsize=9,
            fontweight="bold",
            color=NAVY,
        )
    for bar in bars2:
        h = bar.get_height()
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            h + 0.06,
            f"{h:.2f}d",
            ha="center",
            fontsize=9,
            fontweight="bold",
            color="#B45309",
        )

    ax1.set_title("Payment Gateway SLA Compliance (%) vs. Average Settlement Lag")
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper right", frameon=True)

    plt.tight_layout()
    out_path = out_dir / "03_gateway_sla_comparison.png"
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    return out_path


def plot_aging_bucket_exposure(aging_df: pd.DataFrame, out_dir: Path) -> Path:
    """04: Bar chart of Financial Exposure ($) across Aging Buckets."""
    colors = [EMERALD, AMBER, "#F97316", CRIMSON]
    fig, ax = plt.subplots(figsize=(10, 5.5), dpi=300)
    bars = ax.bar(
        aging_df["aging_bucket"],
        aging_df["total_amount_at_risk"],
        color=colors[: len(aging_df)],
        width=0.55,
    )

    ax.set_title("Financial Exposure ($ at Risk) by Settlement Aging Bucket")
    ax.set_xlabel("Settlement Aging Bucket")
    ax.set_ylabel("Total Amount at Risk (USD)")
    ax.yaxis.set_major_formatter(mticker.StrMethodFormatter("${x:,.0f}"))
    ax.set_ylim(0, aging_df["total_amount_at_risk"].max() * 1.18)

    for bar, count in zip(bars, aging_df["transaction_count"]):
        h = bar.get_height()
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            h + aging_df["total_amount_at_risk"].max() * 0.02,
            f"${h:,.0f}\n({count:,} txns)",
            ha="center",
            va="bottom",
            fontsize=9,
            fontweight="bold",
        )

    plt.tight_layout()
    out_path = out_dir / "04_aging_bucket_exposure.png"
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    return out_path


def plot_merchant_risk_heatmap(scorecard_df: pd.DataFrame, out_dir: Path) -> Path:
    """05: Top 15 Merchants heatmap across Exception Rate %, SLA Breach %, and Amount at Risk ($)."""
    top15 = scorecard_df.nlargest(15, "total_amount_at_risk").copy()
    top15 = top15.set_index("merchant_name")

    raw_metrics = top15[
        ["exception_rate_pct", "sla_breach_rate_pct", "total_amount_at_risk"]
    ].rename(
        columns={
            "exception_rate_pct": "Exception Rate (%)",
            "sla_breach_rate_pct": "SLA Breach (%)",
            "total_amount_at_risk": "Amount at Risk ($)",
        }
    )

    # Min-max normalize each column so color intensity reflects relative risk per metric
    norm = (raw_metrics - raw_metrics.min()) / (raw_metrics.max() - raw_metrics.min() + 1e-9)

    annot_labels = raw_metrics.copy().astype(str)
    annot_labels["Exception Rate (%)"] = raw_metrics["Exception Rate (%)"].map(lambda v: f"{v:.2f}%")
    annot_labels["SLA Breach (%)"] = raw_metrics["SLA Breach (%)"].map(lambda v: f"{v:.2f}%")
    annot_labels["Amount at Risk ($)"] = raw_metrics["Amount at Risk ($)"].map(lambda v: f"${v:,.0f}")

    fig, ax = plt.subplots(figsize=(10, 7.5), dpi=300)
    sns.heatmap(
        norm,
        annot=annot_labels,
        fmt="",
        cmap="RdYlGn_r",
        linewidths=0.6,
        linecolor="#FFFFFF",
        cbar_kws={"label": "Relative Risk Intensity (Normalized)"},
        ax=ax,
    )
    ax.set_title("Top 15 High-Risk Merchants: Exception, SLA Breach & Exposure Heatmap")
    ax.set_ylabel("Merchant")
    ax.set_xlabel("Risk Dimension")

    plt.tight_layout()
    out_path = out_dir / "05_merchant_risk_heatmap.png"
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    return out_path


def plot_payment_method_discrepancies(master_df: pd.DataFrame, out_dir: Path) -> Path:
    """06: Stacked bar chart of exception types by Payment Method."""
    exc = master_df.loc[master_df["recon_status"] != "Matched"].copy()
    pivot = pd.crosstab(exc["payment_method"], exc["recon_status"])

    status_order = [
        "Missing in Bank (Unsettled)",
        "Amount Discrepancy",
        "Missing in Gateway",
        "Duplicate Entry",
    ]
    existing_cols = [c for c in status_order if c in pivot.columns]
    pivot = pivot[existing_cols]

    colors = [CRIMSON, AMBER, NAVY, PURPLE][: len(existing_cols)]
    fig, ax = plt.subplots(figsize=(10.5, 5.8), dpi=300)
    pivot.plot(kind="bar", stacked=True, color=colors, width=0.55, ax=ax)

    ax.set_title("Exception Root-Cause Breakdown by Payment Method")
    ax.set_xlabel("Payment Method")
    ax.set_ylabel("Exception Transaction Count")
    ax.set_xticklabels(pivot.index, rotation=0, fontweight="bold")
    ax.yaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
    ax.legend(title="Exception Type", frameon=True, loc="upper right")

    for idx, total in enumerate(pivot.sum(axis=1)):
        ax.text(
            idx,
            total + pivot.sum(axis=1).max() * 0.02,
            f"{int(total):,}",
            ha="center",
            fontsize=9,
            fontweight="bold",
        )
    ax.set_ylim(0, pivot.sum(axis=1).max() * 1.15)

    plt.tight_layout()
    out_path = out_dir / "06_payment_method_discrepancies.png"
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    return out_path


def generate_all_charts(
    master_path: Path = MASTER_PATH,
    tables_dir: Path = TABLES_DIR,
    charts_dir: Path = CHARTS_DIR,
) -> list[Path]:
    """Generate all 6 publication-grade 300-DPI charts in outputs/charts/."""
    logger = get_logger("visuals")
    _apply_fintech_style()
    charts_dir.mkdir(parents=True, exist_ok=True)

    logger.info("Loading reconciled master and summary tables for visualization...")
    master_df = pd.read_csv(master_path)
    daily_df = pd.read_csv(tables_dir / "daily_recon_trends.csv")
    aging_df = pd.read_csv(tables_dir / "aging_bucket_summary.csv")
    scorecard_df = pd.read_csv(tables_dir / "merchant_risk_scorecard.csv")

    generated = [
        plot_recon_status_breakdown(master_df, charts_dir),
        plot_daily_recon_trend(daily_df, charts_dir),
        plot_gateway_sla_comparison(master_df, charts_dir),
        plot_aging_bucket_exposure(aging_df, charts_dir),
        plot_merchant_risk_heatmap(scorecard_df, charts_dir),
        plot_payment_method_discrepancies(master_df, charts_dir),
    ]

    for path in generated:
        logger.info("Generated chart -> %s", path)
    return generated


if __name__ == "__main__":
    generate_all_charts()
