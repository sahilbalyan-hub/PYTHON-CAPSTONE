"""Analytics and chart generation for the Website Blocker.

Pandas and Matplotlib are optional dependencies:
- When installed, Pandas is used for tabular aggregation and Matplotlib renders
  embedded dark-themed charts inside the Tkinter analytics dashboard.
- When absent, pure standard-library statistics and a Tkinter Canvas chart
  fallback ensure the application runs without third-party packages.
"""

from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from typing import Any

from blocker import BlockedWebsiteRecord, WebsiteBlocker

try:
    import pandas as pd  # type: ignore[import-not-found]

    HAS_PANDAS = True
except ImportError:
    pd = None
    HAS_PANDAS = False

try:
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg  # type: ignore[import-not-found]
    from matplotlib.figure import Figure  # type: ignore[import-not-found]

    HAS_MATPLOTLIB = True
except ImportError:
    FigureCanvasTkAgg = None
    Figure = None
    HAS_MATPLOTLIB = False


DARK_BG = "#162032"
PLOT_BG = "#0F172A"
TEXT_PRIMARY = "#F8FAFC"
TEXT_SECONDARY = "#94A3B8"
GRID_COLOR = "#26354D"
ACCENT_BLUE = "#3B82F6"
ACCENT_CYAN = "#38BDF8"
ACCENT_TEAL = "#10B981"


@dataclass(frozen=True)
class AnalyticsSnapshot:
    """Computed metrics for the Analytics Dashboard."""

    total_blocked_domains: int
    total_redirect_entries: int
    system_entries: int
    most_recent_websites: list[tuple[str, str]]
    domain_entry_counts: list[tuple[str, int]]
    used_pandas: bool
    has_matplotlib: bool


def compute_analytics(blocker: WebsiteBlocker) -> AnalyticsSnapshot:
    """Collect hosts-file statistics using Pandas if available, otherwise stdlib."""
    summary = blocker.get_hosts_summary()
    records: list[BlockedWebsiteRecord] = summary["records"]  # type: ignore[assignment]

    if HAS_PANDAS and pd is not None and records:
        df = pd.DataFrame(
            [
                {
                    "domain": r.domain,
                    "entry_count": r.entry_count,
                    "blocked_at": r.blocked_at or "Unknown",
                    "order_index": r.order_index,
                }
                for r in records
            ]
        )
        total_blocked_domains = int(df["domain"].nunique())
        total_redirect_entries = int(df["entry_count"].sum())
        recent_df = df.sort_values(
            by=["blocked_at", "order_index"], ascending=[False, False]
        ).head(5)
        most_recent = list(zip(recent_df["domain"], recent_df["blocked_at"]))
        domain_counts = list(zip(df["domain"], df["entry_count"]))
    else:
        total_blocked_domains = int(summary["total_blocked_domains"])  # type: ignore[arg-type]
        total_redirect_entries = int(summary["total_redirect_entries"])  # type: ignore[arg-type]
        recent_sorted = sorted(
            records,
            key=lambda r: (r.blocked_at, r.order_index),
            reverse=True,
        )[:5]
        most_recent = [
            (r.domain, r.blocked_at or "Unknown") for r in recent_sorted
        ]
        domain_counts = [(r.domain, r.entry_count) for r in records]

    return AnalyticsSnapshot(
        total_blocked_domains=total_blocked_domains,
        total_redirect_entries=total_redirect_entries,
        system_entries=int(summary["system_entries"]),  # type: ignore[arg-type]
        most_recent_websites=most_recent,
        domain_entry_counts=domain_counts,
        used_pandas=HAS_PANDAS,
        has_matplotlib=HAS_MATPLOTLIB,
    )


def create_analytics_dataframe(blocker: WebsiteBlocker) -> Any:
    """Return a Pandas DataFrame of blocked domains when Pandas is installed, else None."""
    if not HAS_PANDAS or pd is None:
        return None
    records = blocker.get_blocked_records()
    return pd.DataFrame(
        [
            {
                "Domain": r.domain,
                "Redirect Entries": r.entry_count,
                "Hostnames": ", ".join(r.entries),
                "Blocked At": r.blocked_at or "Unknown",
            }
            for r in records
        ]
    )


def create_matplotlib_figure(snapshot: AnalyticsSnapshot) -> Any:
    """Build a dark-themed Matplotlib Figure with blocked-domain and comparison bar charts."""
    if not HAS_MATPLOTLIB or Figure is None:
        return None

    fig = Figure(figsize=(8.6, 3.6), dpi=100, facecolor=DARK_BG)
    ax1 = fig.add_subplot(1, 2, 1)
    ax2 = fig.add_subplot(1, 2, 2)

    for ax in (ax1, ax2):
        ax.set_facecolor(PLOT_BG)
        ax.tick_params(colors=TEXT_SECONDARY, labelsize=8.5)
        for spine in ax.spines.values():
            spine.set_color(GRID_COLOR)
        ax.grid(axis="y", color=GRID_COLOR, linestyle="--", linewidth=0.6, alpha=0.7)
        ax.set_axisbelow(True)

    # Chart 1: Bar chart of blocked websites (redirect entries per domain)
    top_domains = snapshot.domain_entry_counts[:8]
    if top_domains:
        labels = [
            d if len(d) <= 16 else f"{d[:13]}..." for d, _ in top_domains
        ]
        values = [count for _, count in top_domains]
        bars = ax1.bar(labels, values, color=ACCENT_BLUE, width=0.55, edgecolor=ACCENT_CYAN)
        ax1.set_ylim(0, max(values) + 1)
        ax1.tick_params(axis="x", rotation=25)
        for bar, val in zip(bars, values):
            ax1.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + 0.08,
                str(val),
                ha="center",
                va="bottom",
                color=TEXT_PRIMARY,
                fontsize=8.5,
            )
    else:
        ax1.text(
            0.5,
            0.5,
            "No blocked domains yet",
            ha="center",
            va="center",
            color=TEXT_SECONDARY,
            transform=ax1.transAxes,
            fontsize=10,
        )
        ax1.set_xticks([])
        ax1.set_yticks([])

    ax1.set_title(
        "Blocked Websites (Redirect Entries)",
        color=TEXT_PRIMARY,
        fontsize=10.5,
        fontweight="bold",
        pad=10,
    )
    ax1.set_ylabel("127.0.0.1 Entries", color=TEXT_SECONDARY, fontsize=8.5)

    # Chart 2: Blocked vs System entries
    categories = ["Blocked Entries", "System Entries"]
    counts = [snapshot.total_redirect_entries, snapshot.system_entries]
    colors = [ACCENT_BLUE, ACCENT_TEAL]
    bars2 = ax2.bar(categories, counts, color=colors, width=0.45)
    max_val = max(counts) if any(counts) else 1
    ax2.set_ylim(0, max_val + max(1, int(max_val * 0.25)))
    for bar, val in zip(bars2, counts):
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.08,
            str(val),
            ha="center",
            va="bottom",
            color=TEXT_PRIMARY,
            fontsize=9,
            fontweight="bold",
        )
    ax2.set_title(
        "Blocked vs System Hosts Entries",
        color=TEXT_PRIMARY,
        fontsize=10.5,
        fontweight="bold",
        pad=10,
    )
    ax2.set_ylabel("Hosts File Lines", color=TEXT_SECONDARY, fontsize=8.5)

    fig.tight_layout(pad=2.0)
    return fig


def _render_canvas_fallback(parent: tk.Widget, snapshot: AnalyticsSnapshot) -> tk.Widget:
    """Render responsive dark-navy bar charts using standard Tkinter Canvas when Matplotlib is missing."""
    container = tk.Frame(parent, bg=DARK_BG)
    container.pack(fill="both", expand=True)

    info_banner = tk.Label(
        container,
        text=(
            "Displaying built-in Canvas charts (optional libraries pandas/matplotlib not installed). "
            "Run 'pip install pandas matplotlib' to enable Matplotlib charts."
        ),
        bg="#1E293B",
        fg=ACCENT_CYAN,
        font=("Segoe UI", 9),
        padx=12,
        pady=6,
        anchor="w",
    )
    info_banner.pack(fill="x", pady=(0, 10))

    canvas = tk.Canvas(
        container,
        bg=PLOT_BG,
        highlightthickness=1,
        highlightbackground=GRID_COLOR,
        height=290,
    )
    canvas.pack(fill="both", expand=True)

    def _draw(_event: tk.Event[Any] | None = None) -> None:
        canvas.delete("all")
        width = max(canvas.winfo_width(), 560)
        height = max(canvas.winfo_height(), 260)

        mid_x = width // 2
        pad_x = 42
        pad_top = 42
        pad_bottom = 56
        chart_bottom = height - pad_bottom
        chart_height = max(60, chart_bottom - pad_top)

        # Divider line
        canvas.create_line(mid_x, 18, mid_x, height - 18, fill=GRID_COLOR, dash=(4, 4))

        # Left Panel: Blocked Websites Bar Chart
        canvas.create_text(
            mid_x // 2,
            20,
            text="Blocked Websites (Redirect Entries)",
            fill=TEXT_PRIMARY,
            font=("Segoe UI", 10, "bold"),
        )
        top_domains = snapshot.domain_entry_counts[:6]
        if top_domains:
            left_area_w = mid_x - 2 * pad_x
            bar_slot = left_area_w / len(top_domains)
            bar_w = min(44, max(16, bar_slot * 0.55))
            max_v = max(val for _, val in top_domains) or 1

            canvas.create_line(pad_x, chart_bottom, mid_x - pad_x, chart_bottom, fill=GRID_COLOR)
            for idx, (domain, val) in enumerate(top_domains):
                cx = pad_x + bar_slot * (idx + 0.5)
                bar_h = (val / max_v) * (chart_height * 0.82)
                x0 = cx - bar_w / 2
                x1 = cx + bar_w / 2
                y0 = chart_bottom - bar_h
                canvas.create_rectangle(
                    x0, y0, x1, chart_bottom, fill=ACCENT_BLUE, outline=ACCENT_CYAN
                )
                canvas.create_text(
                    cx, y0 - 10, text=str(val), fill=TEXT_PRIMARY, font=("Segoe UI", 9, "bold")
                )
                short_name = domain if len(domain) <= 11 else f"{domain[:9]}.."
                canvas.create_text(
                    cx, chart_bottom + 18, text=short_name, fill=TEXT_SECONDARY, font=("Segoe UI", 8)
                )
        else:
            canvas.create_text(
                mid_x // 2,
                height // 2,
                text="No blocked websites yet.\nBlock a domain on the Dashboard to see charts.",
                fill=TEXT_SECONDARY,
                font=("Segoe UI", 10),
                justify="center",
            )

        # Right Panel: Blocked vs System Entries
        right_center = mid_x + (width - mid_x) // 2
        canvas.create_text(
            right_center,
            20,
            text="Blocked vs System Entries",
            fill=TEXT_PRIMARY,
            font=("Segoe UI", 10, "bold"),
        )
        right_x0 = mid_x + pad_x
        right_x1 = width - pad_x
        canvas.create_line(right_x0, chart_bottom, right_x1, chart_bottom, fill=GRID_COLOR)

        comp_items = [
            ("Blocked Entries", snapshot.total_redirect_entries, ACCENT_BLUE),
            ("System Entries", snapshot.system_entries, ACCENT_TEAL),
        ]
        comp_w = right_x1 - right_x0
        comp_slot = comp_w / len(comp_items)
        comp_bar_w = min(64, max(28, comp_slot * 0.4))
        comp_max = max(val for _, val, _ in comp_items) or 1

        for idx, (label, val, color) in enumerate(comp_items):
            cx = right_x0 + comp_slot * (idx + 0.5)
            bar_h = (val / comp_max) * (chart_height * 0.82) if val > 0 else 4
            x0 = cx - comp_bar_w / 2
            x1 = cx + comp_bar_w / 2
            y0 = chart_bottom - bar_h
            canvas.create_rectangle(x0, y0, x1, chart_bottom, fill=color, outline="")
            canvas.create_text(
                cx, y0 - 10, text=str(val), fill=TEXT_PRIMARY, font=("Segoe UI", 10, "bold")
            )
            canvas.create_text(
                cx, chart_bottom + 18, text=label, fill=TEXT_SECONDARY, font=("Segoe UI", 9)
            )

    canvas.bind("<Configure>", _draw)
    canvas.after(50, _draw)
    return container


def render_charts_into_widget(parent: tk.Widget, snapshot: AnalyticsSnapshot) -> tk.Widget:
    """Embed Matplotlib charts into *parent*, falling back to Canvas charts if unavailable."""
    for child in parent.winfo_children():
        child.destroy()

    if HAS_MATPLOTLIB and FigureCanvasTkAgg is not None:
        fig = create_matplotlib_figure(snapshot)
        canvas = FigureCanvasTkAgg(fig, master=parent)
        canvas.draw()
        widget = canvas.get_tk_widget()
        widget.configure(bg=DARK_BG, highlightthickness=0)
        widget.pack(fill="both", expand=True)
        return widget

    return _render_canvas_fallback(parent, snapshot)
