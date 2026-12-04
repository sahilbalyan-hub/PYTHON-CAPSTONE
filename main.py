"""Modern dark-navy Tkinter desktop GUI for the Windows Website Blocker."""

from __future__ import annotations

import ctypes
import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Callable

from analytics import compute_analytics, render_charts_into_widget
from blocker import (
    BlockerError,
    DuplicateDomainError,
    InvalidDomainError,
    WebsiteBlocker,
)
from storage import (
    DEFAULT_WINDOWS_HOSTS_PATH,
    BackupFileNotFoundError,
    HostsFileNotFoundError,
    HostsPermissionError,
    HostsStorage,
    HostsStorageError,
    admin_explanation,
    is_admin,
)

APP_DIR = Path(__file__).resolve().parent
SAMPLE_HOSTS_PATH = APP_DIR / "sample_hosts.txt"
SAMPLE_BACKUP_PATH = APP_DIR / "hosts.bak"

# Dark Navy & Blue Palette
COLORS = {
    "bg_main": "#0B1120",
    "bg_sidebar": "#0F172A",
    "bg_card": "#162032",
    "bg_elevated": "#1E293B",
    "border": "#26354D",
    "accent": "#3B82F6",
    "accent_hover": "#2563EB",
    "cyan": "#38BDF8",
    "success": "#10B981",
    "success_bg": "#064E3B",
    "warning": "#F59E0B",
    "warning_bg": "#451A03",
    "danger": "#EF4444",
    "danger_hover": "#DC2626",
    "danger_bg": "#450A0A",
    "info_bg": "#172554",
    "text_primary": "#F8FAFC",
    "text_secondary": "#94A3B8",
    "text_muted": "#64748B",
}


class PlaceholderEntry(tk.Entry):
    """Tkinter Entry with clean placeholder handling that never leaks placeholder text."""

    def __init__(
        self,
        master: tk.Misc,
        placeholder: str,
        **kwargs: object,
    ) -> None:
        super().__init__(master, **kwargs)  # type: ignore[arg-type]
        self.placeholder = placeholder
        self._showing_placeholder = False
        self._normal_fg = str(kwargs.get("fg", COLORS["text_primary"]))
        self._placeholder_fg = COLORS["text_muted"]

        self.bind("<FocusIn>", self._on_focus_in, add="+")
        self.bind("<FocusOut>", self._on_focus_out, add="+")
        self._show_placeholder()

    def _show_placeholder(self) -> None:
        if not super().get():
            self._showing_placeholder = True
            self.configure(fg=self._placeholder_fg)
            self.insert(0, self.placeholder)

    def _on_focus_in(self, _event: tk.Event[tk.Entry]) -> None:
        if self._showing_placeholder:
            self.delete(0, tk.END)
            self.configure(fg=self._normal_fg)
            self._showing_placeholder = False

    def _on_focus_out(self, _event: tk.Event[tk.Entry]) -> None:
        if not super().get():
            self._show_placeholder()

    def get_value(self) -> str:
        """Return actual user input, or empty string if placeholder is active."""
        if self._showing_placeholder:
            return ""
        return super().get().strip()

    def clear_value(self) -> None:
        """Reset the entry field back to empty/placeholder state."""
        self.delete(0, tk.END)
        self._showing_placeholder = False
        if self.focus_get() != self:
            self._show_placeholder()
        else:
            self.configure(fg=self._normal_fg)


class HoverButton(tk.Button):
    """Flat modern button with smooth hover color feedback."""

    def __init__(
        self,
        master: tk.Misc,
        bg_color: str,
        hover_color: str,
        **kwargs: object,
    ) -> None:
        super().__init__(
            master,
            bg=bg_color,
            activebackground=hover_color,
            activeforeground=str(kwargs.get("fg", COLORS["text_primary"])),
            bd=0,
            relief="flat",
            cursor="hand2",
            **kwargs,  # type: ignore[arg-type]
        )
        self._bg_color = bg_color
        self._hover_color = hover_color
        self.bind("<Enter>", lambda _e: self.configure(bg=self._hover_color), add="+")
        self.bind("<Leave>", lambda _e: self.configure(bg=self._bg_color), add="+")


class WebsiteBlockerApp:
    """Main Tkinter desktop application controller."""

    def __init__(
        self,
        root: tk.Tk,
        use_sample_hosts: bool = False,
    ) -> None:
        self.root = root
        self.root.title("NetShield — Windows Website Blocker")
        self.root.geometry("1160x740")
        self.root.minsize(960, 640)
        self.root.configure(bg=COLORS["bg_main"])

        self.admin_privileges = is_admin()
        self.use_sample_hosts = use_sample_hosts
        self.blocker = self._build_blocker()
        self._toast_after_id: str | None = None
        self._active_page = "dashboard"

        self._nav_buttons: dict[str, tk.Button] = {}
        self._nav_indicators: dict[str, tk.Frame] = {}
        self._pages: dict[str, tk.Frame] = {}

        self._configure_ttk_styles()
        self._build_layout()
        self._switch_page("dashboard")
        self.refresh_all()

        if not self.admin_privileges and not self.use_sample_hosts:
            self.show_notification(
                "Running without Administrator privileges. Viewing works, but modifying the "
                "Windows hosts file requires Admin rights (or switch to Sample Hosts mode).",
                level="warning",
                duration_ms=9000,
            )

    def _build_blocker(self) -> WebsiteBlocker:
        if self.use_sample_hosts:
            storage = HostsStorage(
                hosts_path=SAMPLE_HOSTS_PATH,
                backup_path=SAMPLE_BACKUP_PATH,
            )
        else:
            storage = HostsStorage(hosts_path=DEFAULT_WINDOWS_HOSTS_PATH)
        return WebsiteBlocker(storage)

    def _configure_ttk_styles(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")

        style.configure(
            "Dark.Treeview",
            background=COLORS["bg_elevated"],
            foreground=COLORS["text_primary"],
            fieldbackground=COLORS["bg_elevated"],
            bordercolor=COLORS["border"],
            borderwidth=0,
            rowheight=34,
            font=("Segoe UI", 10),
        )
        style.map(
            "Dark.Treeview",
            background=[("selected", COLORS["accent"])],
            foreground=[("selected", COLORS["text_primary"])],
        )
        style.configure(
            "Dark.Treeview.Heading",
            background=COLORS["bg_sidebar"],
            foreground=COLORS["text_secondary"],
            relief="flat",
            borderwidth=0,
            font=("Segoe UI", 9, "bold"),
            padding=(10, 8),
        )
        style.map(
            "Dark.Treeview.Heading",
            background=[("active", COLORS["bg_elevated"])],
            foreground=[("active", COLORS["text_primary"])],
        )
        style.configure(
            "Dark.Vertical.TScrollbar",
            background=COLORS["bg_elevated"],
            troughcolor=COLORS["bg_card"],
            bordercolor=COLORS["bg_card"],
            arrowcolor=COLORS["text_secondary"],
            relief="flat",
        )

    def _build_layout(self) -> None:
        self.root.grid_columnconfigure(0, weight=0)
        self.root.grid_columnconfigure(1, weight=1)
        self.root.grid_rowconfigure(0, weight=1)

        self._build_sidebar()

        # Right main workspace
        main_area = tk.Frame(self.root, bg=COLORS["bg_main"])
        main_area.grid(row=0, column=1, sticky="nsew")
        main_area.grid_columnconfigure(0, weight=1)
        main_area.grid_rowconfigure(1, weight=1)

        # Inline notification banner
        self.toast_frame = tk.Frame(
            main_area,
            bg=COLORS["info_bg"],
            highlightthickness=1,
            highlightbackground=COLORS["accent"],
        )
        self.toast_label = tk.Label(
            self.toast_frame,
            text="",
            bg=COLORS["info_bg"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 10),
            anchor="w",
            justify="left",
            wraplength=760,
        )
        self.toast_label.pack(side="left", fill="x", expand=True, padx=(14, 8), pady=8)

        self.toast_close = tk.Button(
            self.toast_frame,
            text="✕",
            command=self._hide_notification,
            bg=COLORS["info_bg"],
            fg=COLORS["text_secondary"],
            activebackground=COLORS["info_bg"],
            activeforeground=COLORS["text_primary"],
            bd=0,
            cursor="hand2",
            font=("Segoe UI", 10, "bold"),
            padx=10,
        )
        self.toast_close.pack(side="right", pady=4)

        # Content container
        self.content_container = tk.Frame(main_area, bg=COLORS["bg_main"])
        self.content_container.grid(row=1, column=0, sticky="nsew", padx=24, pady=20)
        self.content_container.grid_columnconfigure(0, weight=1)
        self.content_container.grid_rowconfigure(0, weight=1)

        self._build_dashboard_page()
        self._build_analytics_page()
        self._build_hosts_page()

    def _build_sidebar(self) -> None:
        sidebar = tk.Frame(
            self.root,
            bg=COLORS["bg_sidebar"],
            width=236,
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        sidebar.grid(row=0, column=0, sticky="ns")
        sidebar.grid_propagate(False)

        # Brand Header
        brand_frame = tk.Frame(sidebar, bg=COLORS["bg_sidebar"])
        brand_frame.pack(fill="x", padx=18, pady=(22, 18))

        tk.Label(
            brand_frame,
            text="🛡️  NetShield",
            bg=COLORS["bg_sidebar"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 15, "bold"),
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            brand_frame,
            text="Windows Website Blocker",
            bg=COLORS["bg_sidebar"],
            fg=COLORS["cyan"],
            font=("Segoe UI", 9),
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

        tk.Frame(sidebar, bg=COLORS["border"], height=1).pack(fill="x", padx=16, pady=(0, 14))

        tk.Label(
            sidebar,
            text="NAVIGATION",
            bg=COLORS["bg_sidebar"],
            fg=COLORS["text_muted"],
            font=("Segoe UI", 8, "bold"),
            anchor="w",
        ).pack(fill="x", padx=20, pady=(0, 8))

        nav_items = [
            ("dashboard", "🏠   Dashboard"),
            ("analytics", "📊   Analytics"),
            ("hosts", "⚙️   Hosts & Backup"),
        ]
        for key, label in nav_items:
            row = tk.Frame(sidebar, bg=COLORS["bg_sidebar"])
            row.pack(fill="x", padx=10, pady=3)

            indicator = tk.Frame(row, bg=COLORS["bg_sidebar"], width=4)
            indicator.pack(side="left", fill="y")

            btn = tk.Button(
                row,
                text=label,
                command=lambda k=key: self._switch_page(k),
                bg=COLORS["bg_sidebar"],
                fg=COLORS["text_secondary"],
                activebackground=COLORS["bg_elevated"],
                activeforeground=COLORS["text_primary"],
                bd=0,
                relief="flat",
                anchor="w",
                font=("Segoe UI", 11),
                padx=14,
                pady=10,
                cursor="hand2",
            )
            btn.pack(side="left", fill="x", expand=True)
            self._nav_buttons[key] = btn
            self._nav_indicators[key] = indicator

        # Bottom status cards in sidebar
        bottom_box = tk.Frame(sidebar, bg=COLORS["bg_sidebar"])
        bottom_box.pack(side="bottom", fill="x", padx=14, pady=18)

        # Target Mode Indicator + quick toggle
        mode_card = tk.Frame(
            bottom_box,
            bg=COLORS["bg_card"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        mode_card.pack(fill="x", pady=(0, 10))

        tk.Label(
            mode_card,
            text="ACTIVE TARGET",
            bg=COLORS["bg_card"],
            fg=COLORS["text_muted"],
            font=("Segoe UI", 8, "bold"),
            anchor="w",
        ).pack(fill="x", padx=12, pady=(10, 2))

        self.sidebar_target_label = tk.Label(
            mode_card,
            text="",
            bg=COLORS["bg_card"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        )
        self.sidebar_target_label.pack(fill="x", padx=12)

        self.sidebar_toggle_btn = HoverButton(
            mode_card,
            text="Switch Target Mode",
            command=self.toggle_target_mode,
            bg_color=COLORS["bg_elevated"],
            hover_color=COLORS["border"],
            fg=COLORS["cyan"],
            font=("Segoe UI", 9, "bold"),
            pady=5,
        )
        self.sidebar_toggle_btn.pack(fill="x", padx=12, pady=(8, 10))

        # Admin status pill
        admin_bg = COLORS["success_bg"] if self.admin_privileges else COLORS["warning_bg"]
        admin_fg = COLORS["success"] if self.admin_privileges else COLORS["warning"]
        admin_text = (
            "🔓  Administrator Active"
            if self.admin_privileges
            else "🔒  Standard User Mode"
        )
        self.sidebar_admin_label = tk.Label(
            bottom_box,
            text=admin_text,
            bg=admin_bg,
            fg=admin_fg,
            font=("Segoe UI", 9, "bold"),
            pady=8,
            padx=10,
            anchor="w",
        )
        self.sidebar_admin_label.pack(fill="x")

        if not self.admin_privileges:
            HoverButton(
                bottom_box,
                text="⚡ Relaunch as Admin",
                command=self.relaunch_as_admin,
                bg_color=COLORS["accent"],
                hover_color=COLORS["accent_hover"],
                fg=COLORS["text_primary"],
                font=("Segoe UI", 9, "bold"),
                pady=7,
            ).pack(fill="x", pady=(8, 0))

    def _create_stat_card(
        self,
        parent: tk.Misc,
        column: int,
        icon: str,
        title: str,
        subtitle: str,
        accent_color: str,
    ) -> tuple[tk.Label, tk.Label]:
        card = tk.Frame(
            parent,
            bg=COLORS["bg_card"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        card.grid(
            row=0,
            column=column,
            sticky="nsew",
            padx=(0 if column == 0 else 8, 0 if column == 3 else 8),
        )

        top_bar = tk.Frame(card, bg=accent_color, height=3)
        top_bar.pack(fill="x")

        body = tk.Frame(card, bg=COLORS["bg_card"])
        body.pack(fill="both", expand=True, padx=16, pady=14)

        tk.Label(
            body,
            text=f"{icon}  {title}",
            bg=COLORS["bg_card"],
            fg=COLORS["text_secondary"],
            font=("Segoe UI", 10, "bold"),
            anchor="w",
        ).pack(fill="x")

        value_label = tk.Label(
            body,
            text="0",
            bg=COLORS["bg_card"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 22, "bold"),
            anchor="w",
        )
        value_label.pack(fill="x", pady=(6, 2))

        sub_label = tk.Label(
            body,
            text=subtitle,
            bg=COLORS["bg_card"],
            fg=COLORS["text_muted"],
            font=("Segoe UI", 9),
            anchor="w",
        )
        sub_label.pack(fill="x")
        return value_label, sub_label

    def _build_dashboard_page(self) -> None:
        page = tk.Frame(self.content_container, bg=COLORS["bg_main"])
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(3, weight=1)
        self._pages["dashboard"] = page

        # Page header
        header = tk.Frame(page, bg=COLORS["bg_main"])
        header.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        header.grid_columnconfigure(0, weight=1)

        title_col = tk.Frame(header, bg=COLORS["bg_main"])
        title_col.grid(row=0, column=0, sticky="w")
        tk.Label(
            title_col,
            text="Dashboard",
            bg=COLORS["bg_main"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 20, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_col,
            text="Manage distracting websites safely via 127.0.0.1 hosts redirection.",
            bg=COLORS["bg_main"],
            fg=COLORS["text_secondary"],
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(2, 0))

        HoverButton(
            header,
            text="↻  Refresh",
            command=self.refresh_all,
            bg_color=COLORS["bg_elevated"],
            hover_color=COLORS["border"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 10, "bold"),
            padx=14,
            pady=8,
        ).grid(row=0, column=1, sticky="e")

        # KPI Cards Row
        cards_row = tk.Frame(page, bg=COLORS["bg_main"])
        cards_row.grid(row=1, column=0, sticky="ew", pady=(0, 16))
        for col in range(4):
            cards_row.grid_columnconfigure(col, weight=1, uniform="dash_kpi")

        self.kpi_blocked_val, _ = self._create_stat_card(
            cards_row, 0, "🚫", "Blocked Websites", "Unique domains blocked", COLORS["accent"]
        )
        self.kpi_entries_val, _ = self._create_stat_card(
            cards_row, 1, "🔀", "Redirect Entries", "127.0.0.1 root & www lines", COLORS["cyan"]
        )
        self.kpi_system_val, _ = self._create_stat_card(
            cards_row, 2, "🖥️", "System Entries", "Preserved hosts mappings", COLORS["success"]
        )
        self.kpi_backup_val, self.kpi_backup_sub = self._create_stat_card(
            cards_row, 3, "💾", "Backup Status", "hosts.bak snapshot", COLORS["warning"]
        )

        # Quick Action Card
        action_card = tk.Frame(
            page,
            bg=COLORS["bg_card"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        action_card.grid(row=2, column=0, sticky="ew", pady=(0, 16))
        action_inner = tk.Frame(action_card, bg=COLORS["bg_card"])
        action_inner.pack(fill="x", padx=18, pady=16)
        action_inner.grid_columnconfigure(0, weight=1)

        tk.Label(
            action_inner,
            text="Block or Unblock Website",
            bg=COLORS["bg_card"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 12, "bold"),
            anchor="w",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))

        self.domain_entry = PlaceholderEntry(
            action_inner,
            placeholder="Enter domain or URL (e.g., https://www.youtube.com/watch?v=...)",
            bg=COLORS["bg_elevated"],
            fg=COLORS["text_primary"],
            insertbackground=COLORS["text_primary"],
            relief="flat",
            font=("Segoe UI", 11),
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            highlightcolor=COLORS["accent"],
        )
        self.domain_entry.grid(row=1, column=0, sticky="ew", ipady=9, padx=(0, 10))
        self.domain_entry.bind("<Return>", lambda _e: self.handle_block_website())

        HoverButton(
            action_inner,
            text="⛔  Block Website",
            command=self.handle_block_website,
            bg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 10, "bold"),
            padx=18,
            pady=9,
        ).grid(row=1, column=1, padx=(0, 8))

        HoverButton(
            action_inner,
            text="✅  Unblock Website",
            command=self.handle_unblock_input,
            bg_color=COLORS["bg_elevated"],
            hover_color=COLORS["border"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 10, "bold"),
            padx=16,
            pady=9,
        ).grid(row=1, column=2)

        tk.Label(
            action_inner,
            text="Automatically strips http://, https://, www., and paths. Blocks both root and www variants.",
            bg=COLORS["bg_card"],
            fg=COLORS["text_muted"],
            font=("Segoe UI", 9),
            anchor="w",
        ).grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))

        # Blocked Websites Table Card
        table_card = tk.Frame(
            page,
            bg=COLORS["bg_card"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        table_card.grid(row=3, column=0, sticky="nsew")
        table_card.grid_columnconfigure(0, weight=1)
        table_card.grid_rowconfigure(1, weight=1)

        toolbar = tk.Frame(table_card, bg=COLORS["bg_card"])
        toolbar.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 10))
        toolbar.grid_columnconfigure(1, weight=1)

        tk.Label(
            toolbar,
            text="Blocked Websites",
            bg=COLORS["bg_card"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 12, "bold"),
        ).grid(row=0, column=0, sticky="w", padx=(0, 16))

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_args: self._populate_table())

        search_box = tk.Frame(
            toolbar,
            bg=COLORS["bg_elevated"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        search_box.grid(row=0, column=1, sticky="ew", padx=(0, 12))
        tk.Label(
            search_box,
            text="🔍",
            bg=COLORS["bg_elevated"],
            fg=COLORS["text_muted"],
            font=("Segoe UI", 10),
            padx=8,
        ).pack(side="left")
        self.search_entry = tk.Entry(
            search_box,
            textvariable=self.search_var,
            bg=COLORS["bg_elevated"],
            fg=COLORS["text_primary"],
            insertbackground=COLORS["text_primary"],
            bd=0,
            font=("Segoe UI", 10),
        )
        self.search_entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 6))

        HoverButton(
            toolbar,
            text="Unblock Selected",
            command=self.handle_unblock_selected,
            bg_color=COLORS["bg_elevated"],
            hover_color=COLORS["border"],
            fg=COLORS["cyan"],
            font=("Segoe UI", 10, "bold"),
            padx=14,
            pady=7,
        ).grid(row=0, column=2, padx=(0, 8))

        HoverButton(
            toolbar,
            text="🗑️  Clear All",
            command=self.handle_clear_all,
            bg_color=COLORS["danger"],
            hover_color=COLORS["danger_hover"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 10, "bold"),
            padx=14,
            pady=7,
        ).grid(row=0, column=3)

        tree_wrap = tk.Frame(table_card, bg=COLORS["bg_card"])
        tree_wrap.grid(row=1, column=0, sticky="nsew", padx=18, pady=(0, 16))
        tree_wrap.grid_columnconfigure(0, weight=1)
        tree_wrap.grid_rowconfigure(0, weight=1)

        columns = ("index", "domain", "hosts", "count", "blocked_at")
        self.tree = ttk.Treeview(
            tree_wrap,
            columns=columns,
            show="headings",
            style="Dark.Treeview",
            selectmode="extended",
        )
        self.tree.heading("index", text="#")
        self.tree.heading("domain", text="Website Domain")
        self.tree.heading("hosts", text="Redirected Hosts (127.0.0.1)")
        self.tree.heading("count", text="Entries")
        self.tree.heading("blocked_at", text="Blocked At")

        self.tree.column("index", width=48, minwidth=40, anchor="center", stretch=False)
        self.tree.column("domain", width=210, minwidth=150, anchor="w")
        self.tree.column("hosts", width=310, minwidth=200, anchor="w")
        self.tree.column("count", width=75, minwidth=65, anchor="center", stretch=False)
        self.tree.column("blocked_at", width=165, minwidth=130, anchor="center")

        scrollbar = ttk.Scrollbar(
            tree_wrap,
            orient="vertical",
            command=self.tree.yview,
            style="Dark.Vertical.TScrollbar",
        )
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.bind("<Double-1>", self._on_table_double_click)

    def _build_analytics_page(self) -> None:
        page = tk.Frame(self.content_container, bg=COLORS["bg_main"])
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(2, weight=1)
        self._pages["analytics"] = page

        header = tk.Frame(page, bg=COLORS["bg_main"])
        header.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        header.grid_columnconfigure(0, weight=1)

        tk.Label(
            header,
            text="Analytics Dashboard",
            bg=COLORS["bg_main"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 20, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        tk.Label(
            header,
            text="Visual insights into blocked domains, redirect counts, and system entries.",
            bg=COLORS["bg_main"],
            fg=COLORS["text_secondary"],
            font=("Segoe UI", 10),
            anchor="w",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        HoverButton(
            header,
            text="↻  Refresh Charts",
            command=self.refresh_all,
            bg_color=COLORS["bg_elevated"],
            hover_color=COLORS["border"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 10, "bold"),
            padx=14,
            pady=8,
        ).grid(row=0, column=1, rowspan=2, sticky="e")

        # Analytics KPI Row
        kpi_row = tk.Frame(page, bg=COLORS["bg_main"])
        kpi_row.grid(row=1, column=0, sticky="ew", pady=(0, 16))
        for col in range(4):
            kpi_row.grid_columnconfigure(col, weight=1, uniform="ana_kpi")

        self.ana_domains_val, _ = self._create_stat_card(
            kpi_row, 0, "🌐", "Total Blocked Domains", "Unique root sites", COLORS["accent"]
        )
        self.ana_redirects_val, _ = self._create_stat_card(
            kpi_row, 1, "↪️", "Redirect Entries", "Active 127.0.0.1 lines", COLORS["cyan"]
        )
        self.ana_recent_val, self.ana_recent_sub = self._create_stat_card(
            kpi_row, 2, "🕒", "Most Recently Blocked", "Latest added site", COLORS["warning"]
        )
        self.ana_ratio_val, self.ana_ratio_sub = self._create_stat_card(
            kpi_row, 3, "⚖️", "Blocked vs System", "Entry comparison", COLORS["success"]
        )

        # Charts Container Card
        chart_card = tk.Frame(
            page,
            bg=COLORS["bg_card"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        chart_card.grid(row=2, column=0, sticky="nsew", pady=(0, 14))
        chart_card.grid_columnconfigure(0, weight=1)
        chart_card.grid_rowconfigure(0, weight=1)

        self.chart_host_frame = tk.Frame(chart_card, bg=COLORS["bg_card"])
        self.chart_host_frame.grid(row=0, column=0, sticky="nsew", padx=14, pady=14)

        # Recent blocked websites strip
        recent_card = tk.Frame(
            page,
            bg=COLORS["bg_card"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        recent_card.grid(row=3, column=0, sticky="ew")

        tk.Label(
            recent_card,
            text="Most Recently Blocked Websites",
            bg=COLORS["bg_card"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 11, "bold"),
            anchor="w",
        ).pack(fill="x", padx=16, pady=(12, 4))

        self.recent_list_label = tk.Label(
            recent_card,
            text="No websites blocked yet.",
            bg=COLORS["bg_card"],
            fg=COLORS["text_secondary"],
            font=("Segoe UI", 10),
            anchor="w",
            justify="left",
            wraplength=820,
        )
        self.recent_list_label.pack(fill="x", padx=16, pady=(0, 12))

    def _build_hosts_page(self) -> None:
        page = tk.Frame(self.content_container, bg=COLORS["bg_main"])
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(2, weight=1)
        self._pages["hosts"] = page

        header = tk.Frame(page, bg=COLORS["bg_main"])
        header.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        header.grid_columnconfigure(0, weight=1)

        tk.Label(
            header,
            text="Hosts File & Backup Safety",
            bg=COLORS["bg_main"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 20, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        tk.Label(
            header,
            text="Inspect the active hosts file, manage hosts.bak backups, and configure administrator privileges.",
            bg=COLORS["bg_main"],
            fg=COLORS["text_secondary"],
            font=("Segoe UI", 10),
            anchor="w",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        # Top two side-by-side cards
        top_grid = tk.Frame(page, bg=COLORS["bg_main"])
        top_grid.grid(row=1, column=0, sticky="ew", pady=(0, 16))
        top_grid.grid_columnconfigure(0, weight=1, uniform="hosts_cards")
        top_grid.grid_columnconfigure(1, weight=1, uniform="hosts_cards")

        # Backup & Restore Card
        backup_card = tk.Frame(
            top_grid,
            bg=COLORS["bg_card"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        backup_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        tk.Label(
            backup_card,
            text="💾  Backup & Restore (hosts.bak)",
            bg=COLORS["bg_card"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 11, "bold"),
            anchor="w",
        ).pack(fill="x", padx=16, pady=(14, 6))

        self.backup_details_label = tk.Label(
            backup_card,
            text="",
            bg=COLORS["bg_card"],
            fg=COLORS["text_secondary"],
            font=("Segoe UI", 9),
            anchor="w",
            justify="left",
            wraplength=400,
        )
        self.backup_details_label.pack(fill="x", padx=16, pady=(0, 12))

        backup_btns = tk.Frame(backup_card, bg=COLORS["bg_card"])
        backup_btns.pack(fill="x", padx=16, pady=(0, 14))

        HoverButton(
            backup_btns,
            text="Create / Update Backup",
            command=self.handle_create_backup,
            bg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 10, "bold"),
            padx=12,
            pady=8,
        ).pack(side="left", padx=(0, 8))

        HoverButton(
            backup_btns,
            text="Restore from Backup",
            command=self.handle_restore_backup,
            bg_color=COLORS["bg_elevated"],
            hover_color=COLORS["border"],
            fg=COLORS["warning"],
            font=("Segoe UI", 10, "bold"),
            padx=12,
            pady=8,
        ).pack(side="left")

        # Admin & Target Card
        admin_card = tk.Frame(
            top_grid,
            bg=COLORS["bg_card"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        admin_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        tk.Label(
            admin_card,
            text="🔐  Administrator & Target Mode",
            bg=COLORS["bg_card"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 11, "bold"),
            anchor="w",
        ).pack(fill="x", padx=16, pady=(14, 6))

        self.admin_details_label = tk.Label(
            admin_card,
            text="",
            bg=COLORS["bg_card"],
            fg=COLORS["text_secondary"],
            font=("Segoe UI", 9),
            anchor="w",
            justify="left",
            wraplength=420,
        )
        self.admin_details_label.pack(fill="x", padx=16, pady=(0, 12))

        mode_btns = tk.Frame(admin_card, bg=COLORS["bg_card"])
        mode_btns.pack(fill="x", padx=16, pady=(0, 14))

        HoverButton(
            mode_btns,
            text="Use Windows Hosts",
            command=lambda: self.set_target_mode(sample_mode=False),
            bg_color=COLORS["bg_elevated"],
            hover_color=COLORS["border"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 9, "bold"),
            padx=12,
            pady=8,
        ).pack(side="left", padx=(0, 8))

        HoverButton(
            mode_btns,
            text="Use Sample Hosts (Safe)",
            command=lambda: self.set_target_mode(sample_mode=True),
            bg_color=COLORS["bg_elevated"],
            hover_color=COLORS["border"],
            fg=COLORS["cyan"],
            font=("Segoe UI", 9, "bold"),
            padx=12,
            pady=8,
        ).pack(side="left")

        # Hosts Preview Card
        preview_card = tk.Frame(
            page,
            bg=COLORS["bg_card"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        preview_card.grid(row=2, column=0, sticky="nsew")
        preview_card.grid_columnconfigure(0, weight=1)
        preview_card.grid_rowconfigure(1, weight=1)

        preview_header = tk.Frame(preview_card, bg=COLORS["bg_card"])
        preview_header.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 8))
        preview_header.grid_columnconfigure(0, weight=1)

        self.preview_path_label = tk.Label(
            preview_header,
            text="Active Hosts File Preview",
            bg=COLORS["bg_card"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 11, "bold"),
            anchor="w",
        )
        self.preview_path_label.grid(row=0, column=0, sticky="w")

        HoverButton(
            preview_header,
            text="↻ Reload File",
            command=self.refresh_all,
            bg_color=COLORS["bg_elevated"],
            hover_color=COLORS["border"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=5,
        ).grid(row=0, column=1, sticky="e")

        text_wrap = tk.Frame(preview_card, bg=COLORS["bg_card"])
        text_wrap.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 14))
        text_wrap.grid_columnconfigure(0, weight=1)
        text_wrap.grid_rowconfigure(0, weight=1)

        self.hosts_preview = tk.Text(
            text_wrap,
            bg=COLORS["bg_sidebar"],
            fg=COLORS["text_primary"],
            font=("Consolas", 10),
            relief="flat",
            bd=0,
            padx=12,
            pady=10,
            wrap="none",
            state="disabled",
        )
        preview_scroll = ttk.Scrollbar(
            text_wrap,
            orient="vertical",
            command=self.hosts_preview.yview,
            style="Dark.Vertical.TScrollbar",
        )
        self.hosts_preview.configure(yscrollcommand=preview_scroll.set)
        self.hosts_preview.grid(row=0, column=0, sticky="nsew")
        preview_scroll.grid(row=0, column=1, sticky="ns")

        self.hosts_preview.tag_configure("blocker", foreground=COLORS["cyan"])
        self.hosts_preview.tag_configure("comment", foreground=COLORS["text_muted"])
        self.hosts_preview.tag_configure("system", foreground=COLORS["success"])

    def _switch_page(self, page_key: str) -> None:
        self._active_page = page_key
        for key, frame in self._pages.items():
            if key == page_key:
                frame.grid(row=0, column=0, sticky="nsew")
            else:
                frame.grid_forget()

        for key, btn in self._nav_buttons.items():
            indicator = self._nav_indicators[key]
            if key == page_key:
                btn.configure(
                    bg=COLORS["bg_elevated"],
                    fg=COLORS["text_primary"],
                    font=("Segoe UI", 11, "bold"),
                )
                indicator.configure(bg=COLORS["accent"])
            else:
                btn.configure(
                    bg=COLORS["bg_sidebar"],
                    fg=COLORS["text_secondary"],
                    font=("Segoe UI", 11),
                )
                indicator.configure(bg=COLORS["bg_sidebar"])

        if page_key == "analytics":
            self._refresh_analytics()

    def show_notification(
        self,
        message: str,
        level: str = "info",
        duration_ms: int = 5500,
    ) -> None:
        """Display a styled inline notification banner at the top of the workspace."""
        palette = {
            "success": (COLORS["success_bg"], COLORS["success"]),
            "error": (COLORS["danger_bg"], COLORS["danger"]),
            "warning": (COLORS["warning_bg"], COLORS["warning"]),
            "info": (COLORS["info_bg"], COLORS["accent"]),
        }
        bg, border = palette.get(level, palette["info"])

        self.toast_frame.configure(bg=bg, highlightbackground=border)
        self.toast_label.configure(text=message, bg=bg)
        self.toast_close.configure(bg=bg, activebackground=bg)
        self.toast_frame.grid(row=0, column=0, sticky="ew", padx=24, pady=(16, 0))

        if self._toast_after_id is not None:
            self.root.after_cancel(self._toast_after_id)
        if duration_ms > 0:
            self._toast_after_id = self.root.after(duration_ms, self._hide_notification)

    def _hide_notification(self) -> None:
        if self._toast_after_id is not None:
            self.root.after_cancel(self._toast_after_id)
            self._toast_after_id = None
        self.toast_frame.grid_forget()

    def _handle_storage_exception(self, exc: Exception) -> None:
        if isinstance(exc, HostsPermissionError):
            self.show_notification(
                "Permission denied: Administrator rights are required to edit the Windows hosts file.",
                level="error",
                duration_ms=8000,
            )
            use_sample = messagebox.askyesno(
                "Administrator Privileges Required",
                f"{exc}\n\nWould you like to switch to Sample Hosts mode (sample_hosts.txt) "
                "to test blocking safely without Administrator privileges?",
            )
            if use_sample:
                self.set_target_mode(sample_mode=True)
        elif isinstance(exc, HostsFileNotFoundError):
            self.show_notification(str(exc), level="error")
            messagebox.showerror("Hosts File Not Found", str(exc))
        elif isinstance(exc, BackupFileNotFoundError):
            self.show_notification(str(exc), level="error")
            messagebox.showerror("Backup Not Found", str(exc))
        elif isinstance(exc, HostsStorageError):
            self.show_notification(str(exc), level="error")
            messagebox.showerror("Storage Error", str(exc))
        else:
            self.show_notification(f"Unexpected error: {exc}", level="error")
            messagebox.showerror("Error", str(exc))

    def handle_block_website(self) -> None:
        raw_input = self.domain_entry.get_value()
        try:
            added = self.blocker.block_website(raw_input)
        except (InvalidDomainError, DuplicateDomainError, BlockerError) as exc:
            self.show_notification(str(exc), level="error")
            return
        except HostsStorageError as exc:
            self._handle_storage_exception(exc)
            return

        self.domain_entry.clear_value()
        self.refresh_all()
        self.show_notification(
            f"Blocked {', '.join(added)} -> 127.0.0.1 (backup ensured in hosts.bak).",
            level="success",
        )

    def handle_unblock_input(self) -> None:
        raw_input = self.domain_entry.get_value()
        if not raw_input:
            selected = self._get_selected_domains()
            if len(selected) == 1:
                raw_input = selected[0]

        try:
            removed = self.blocker.unblock_website(raw_input)
        except BlockerError as exc:
            self.show_notification(str(exc), level="error")
            return
        except HostsStorageError as exc:
            self._handle_storage_exception(exc)
            return

        self.domain_entry.clear_value()
        self.refresh_all()
        self.show_notification(
            f"Unblocked {', '.join(removed)}. Access restored.",
            level="success",
        )

    def handle_unblock_selected(self) -> None:
        selected = self._get_selected_domains()
        if not selected:
            self.show_notification(
                "Select one or more websites from the table to unblock.",
                level="warning",
            )
            return

        if len(selected) > 1:
            confirmed = messagebox.askyesno(
                "Unblock Selected Websites",
                f"Unblock {len(selected)} selected websites?\n\n"
                + "\n".join(f"• {d}" for d in selected[:10]),
            )
            if not confirmed:
                return

        removed_total: list[str] = []
        try:
            for domain in selected:
                removed_total.extend(self.blocker.unblock_website(domain))
        except BlockerError as exc:
            self.show_notification(str(exc), level="error")
            self.refresh_all()
            return
        except HostsStorageError as exc:
            self._handle_storage_exception(exc)
            return

        self.refresh_all()
        self.show_notification(
            f"Unblocked {len(selected)} website(s) ({len(removed_total)} entries removed).",
            level="success",
        )

    def handle_clear_all(self) -> None:
        try:
            current = self.blocker.get_blocked_websites()
        except HostsStorageError as exc:
            self._handle_storage_exception(exc)
            return

        if not current:
            self.show_notification("There are no blocked websites to clear.", level="info")
            return

        confirmed = messagebox.askyesno(
            "Confirm Clear All",
            f"Remove all {len(current)} blocked website(s) created by NetShield?\n\n"
            "Localhost and existing system hosts entries will be preserved.",
            icon="warning",
        )
        if not confirmed:
            return

        try:
            removed_entries = self.blocker.unblock_all()
        except HostsStorageError as exc:
            self._handle_storage_exception(exc)
            return

        self.refresh_all()
        self.show_notification(
            f"Cleared all blocked websites ({removed_entries} redirect entries removed).",
            level="success",
        )

    def handle_create_backup(self) -> None:
        if self.blocker.storage.has_backup():
            confirmed = messagebox.askyesno(
                "Overwrite Existing Backup?",
                f"A backup already exists at:\n{self.blocker.storage.backup_path}\n\n"
                "Overwrite it with the current hosts file?",
            )
            if not confirmed:
                return
        try:
            backup_path = self.blocker.storage.create_backup(overwrite=True)
        except HostsStorageError as exc:
            self._handle_storage_exception(exc)
            return

        self.refresh_all()
        self.show_notification(f"Backup saved to {backup_path}.", level="success")

    def handle_restore_backup(self) -> None:
        if not self.blocker.storage.has_backup():
            self.show_notification(
                f"No backup found at {self.blocker.storage.backup_path}.",
                level="error",
            )
            messagebox.showerror(
                "Backup Missing",
                f"No hosts.bak file was found at:\n{self.blocker.storage.backup_path}",
            )
            return

        confirmed = messagebox.askyesno(
            "Restore Original Hosts File",
            f"Restore hosts file from backup?\n\n"
            f"Source: {self.blocker.storage.backup_path}\n"
            f"Target: {self.blocker.storage.hosts_path}\n\n"
            "This will replace the current hosts file with the saved backup.",
            icon="warning",
        )
        if not confirmed:
            return

        try:
            restored = self.blocker.storage.restore_backup()
        except HostsStorageError as exc:
            self._handle_storage_exception(exc)
            return

        self.refresh_all()
        self.show_notification(f"Restored hosts file from backup ({restored}).", level="success")

    def toggle_target_mode(self) -> None:
        self.set_target_mode(sample_mode=not self.use_sample_hosts)

    def set_target_mode(self, sample_mode: bool) -> None:
        self.use_sample_hosts = sample_mode
        self.blocker = self._build_blocker()
        self.refresh_all()
        mode_name = "Sample Hosts (sample_hosts.txt)" if sample_mode else "Windows System Hosts"
        self.show_notification(f"Switched target to: {mode_name}.", level="info")

    def relaunch_as_admin(self) -> None:
        if os.name != "nt":
            messagebox.showinfo(
                "Not on Windows",
                "UAC elevation is only available on Windows 10/11.",
            )
            return

        script_path = str(Path(__file__).resolve())
        params = f'"{script_path}"'
        if self.use_sample_hosts:
            params += " --sample"

        try:
            result = ctypes.windll.shell32.ShellExecuteW(
                None, "runas", sys.executable, params, str(APP_DIR), 1
            )
            if int(result) > 32:
                self.root.destroy()
            else:
                self.show_notification(
                    "Administrator elevation was cancelled or failed.",
                    level="warning",
                )
        except OSError as exc:
            messagebox.showerror("Elevation Error", f"Could not relaunch as admin: {exc}")

    def _get_selected_domains(self) -> list[str]:
        domains: list[str] = []
        for item_id in self.tree.selection():
            values = self.tree.item(item_id, "values")
            if len(values) >= 2:
                domains.append(str(values[1]))
        return domains

    def _on_table_double_click(self, _event: tk.Event[ttk.Treeview]) -> None:
        selected = self._get_selected_domains()
        if selected:
            self.domain_entry.delete(0, tk.END)
            self.domain_entry._showing_placeholder = False
            self.domain_entry.configure(fg=COLORS["text_primary"])
            self.domain_entry.insert(0, selected[0])

    def _populate_table(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)

        try:
            records = self.blocker.get_blocked_records()
        except HostsStorageError:
            return

        query = self.search_var.get().strip().lower()
        filtered = [
            record
            for record in records
            if not query
            or query in record.domain.lower()
            or any(query in h.lower() for h in record.entries)
        ]

        for idx, record in enumerate(filtered, start=1):
            self.tree.insert(
                "",
                "end",
                values=(
                    idx,
                    record.domain,
                    ", ".join(record.entries),
                    record.entry_count,
                    record.blocked_at or "—",
                ),
            )

    def _refresh_analytics(self) -> None:
        try:
            snapshot = compute_analytics(self.blocker)
        except HostsStorageError:
            return

        self.ana_domains_val.configure(text=str(snapshot.total_blocked_domains))
        self.ana_redirects_val.configure(text=str(snapshot.total_redirect_entries))

        if snapshot.most_recent_websites:
            latest_domain, latest_time = snapshot.most_recent_websites[0]
            self.ana_recent_val.configure(
                text=latest_domain if len(latest_domain) <= 14 else f"{latest_domain[:12]}.."
            )
            self.ana_recent_sub.configure(text=f"Blocked: {latest_time}")
            recent_text = "   •   ".join(
                f"{domain} ({ts})" for domain, ts in snapshot.most_recent_websites
            )
        else:
            self.ana_recent_val.configure(text="None")
            self.ana_recent_sub.configure(text="No sites blocked yet")
            recent_text = "No websites blocked yet."

        self.ana_ratio_val.configure(
            text=f"{snapshot.total_redirect_entries} vs {snapshot.system_entries}"
        )
        engine = "Pandas + Matplotlib" if (snapshot.used_pandas and snapshot.has_matplotlib) else "Standard Library"
        self.ana_ratio_sub.configure(text=f"Engine: {engine}")
        self.recent_list_label.configure(text=recent_text)

        render_charts_into_widget(self.chart_host_frame, snapshot)

    def _refresh_hosts_page(self) -> None:
        backup_info = self.blocker.storage.get_backup_info()
        if backup_info["exists"]:
            self.backup_details_label.configure(
                text=(
                    f"Status: Available\n"
                    f"Path: {backup_info['path']}\n"
                    f"Size: {backup_info['size_bytes']} bytes   |   Updated: {backup_info['modified_at']}"
                )
            )
        else:
            self.backup_details_label.configure(
                text=(
                    "Status: Not created yet (created automatically on your first block/unblock).\n"
                    f"Target Path: {backup_info['path']}"
                )
            )

        mode_desc = (
            f"Target: Sample Hosts ({SAMPLE_HOSTS_PATH.name}) — safe sandbox, no Admin needed."
            if self.use_sample_hosts
            else f"Target: Windows System Hosts ({DEFAULT_WINDOWS_HOSTS_PATH})."
        )
        priv_desc = (
            "Current Process: Administrator privileges detected."
            if self.admin_privileges
            else "Current Process: Standard user. " + admin_explanation().replace("\n\n", " ")
        )
        self.admin_details_label.configure(text=f"{mode_desc}\n\n{priv_desc}")

        self.preview_path_label.configure(
            text=f"Hosts File Preview — {self.blocker.storage.hosts_path}"
        )

        self.hosts_preview.configure(state="normal")
        self.hosts_preview.delete("1.0", tk.END)
        try:
            lines = self.blocker.storage.read_lines()
            for line in lines:
                stripped = line.strip()
                tag = None
                if "WebsiteBlocker" in line:
                    tag = "blocker"
                elif stripped.startswith("#"):
                    tag = "comment"
                elif stripped:
                    tag = "system"
                self.hosts_preview.insert(tk.END, line + "\n", tag if tag else ())
        except HostsStorageError as exc:
            self.hosts_preview.insert(tk.END, f"[Unable to read hosts file: {exc}]\n")
        self.hosts_preview.configure(state="disabled")

    def refresh_all(self) -> None:
        """Synchronize dashboard cards, table, analytics, and hosts-file preview."""
        target_label = "Sample Hosts (Sandbox)" if self.use_sample_hosts else "Windows System Hosts"
        self.sidebar_target_label.configure(text=target_label)

        try:
            summary = self.blocker.get_hosts_summary()
            self.kpi_blocked_val.configure(text=str(summary["total_blocked_domains"]))
            self.kpi_entries_val.configure(text=str(summary["total_redirect_entries"]))
            self.kpi_system_val.configure(text=str(summary["system_entries"]))
        except HostsStorageError as exc:
            self.kpi_blocked_val.configure(text="—")
            self.kpi_entries_val.configure(text="—")
            self.kpi_system_val.configure(text="—")
            self.show_notification(str(exc), level="error")

        backup_info = self.blocker.storage.get_backup_info()
        if backup_info["exists"]:
            self.kpi_backup_val.configure(text="Ready", fg=COLORS["success"])
            self.kpi_backup_sub.configure(text=f"Updated {backup_info['modified_at'] or 'on disk'}")
        else:
            self.kpi_backup_val.configure(text="Pending", fg=COLORS["warning"])
            self.kpi_backup_sub.configure(text="Auto-created on first edit")

        self._populate_table()
        self._refresh_hosts_page()
        if self._active_page == "analytics":
            self._refresh_analytics()


def main(argv: list[str] | None = None) -> int:
    """Launch the Website Blocker Tkinter desktop application."""
    args = argv if argv is not None else sys.argv[1:]
    use_sample = "--sample" in args

    root = tk.Tk()
    WebsiteBlockerApp(root, use_sample_hosts=use_sample)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
