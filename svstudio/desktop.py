"""Native desktop simulation debugger. No browser or HTML runtime.

The layout, menus, toolbars, icons, panes and dialogs follow the supplied
Synopsys DVE reference screenshots, implemented with native Tk widgets only.
It is a DVE-style native debugger, not a pixel-exact or complete DVE replica.
"""

from __future__ import annotations

import fnmatch
import io
import json
import os
import re
import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox, filedialog, simpledialog

from .compiler import CompilationOptions, compile_sources
from .dve_style import (
    BUS_FILL, DVE_BG, DVE_DARK, DVE_FONT, DVE_FONT_BOLD, DVE_LIGHT, DVE_MONO,
    IconCache, PANEL_BG, TRACE_CYAN, TRACE_GRAY, TRACE_GREEN, TRACE_RED, WAVE_BG,
    configure_dve_style, dve_menu, tool_button,
)
from .kernel import Kernel
from .logic import Bits
from .wave_controls import (
    Markers, RADICES, BitRange, compile_wave_expression, find_transition,
    format_value, wave_expression_refs, _parse_bit_range,
)

WAVE_MARGIN = 12
WAVE_ROW = 26
DVE_KEYWORDS = (
    "always", "always_comb", "always_ff", "always_latch", "assert", "assign",
    "automatic", "begin", "bit", "byte", "case", "casex", "casez", "class",
    "clocking", "cover", "default", "defparam", "disable", "do", "else",
    "end", "endcase", "endclass", "endfunction", "endgenerate", "endmodule",
    "endpackage", "endprogram", "endtask", "enum", "event", "final", "for",
    "force", "forever", "fork", "function", "generate", "genvar", "if",
    "import", "initial", "inout", "input", "int", "integer", "interface",
    "join", "join_any", "join_none", "localparam", "logic", "longint",
    "mailbox", "modport", "module", "new", "null", "output", "package",
    "parameter", "program", "property", "rand", "randc", "real", "realtime",
    "reg", "release", "repeat", "return", "semaphore", "sequence", "shortint",
    "signed", "static", "string", "struct", "super", "task", "this", "time",
    "typedef", "union", "unsigned", "virtual", "void", "wait", "while", "wire",
)
_KEYWORD_PATTERN = re.compile(r"\b(" + "|".join(DVE_KEYWORDS) + r")\b")
_COMMENT_PATTERN = re.compile(r"//.*$")
_STRING_PATTERN = re.compile(r'"[^"\n]*"')
_NUMBER_PATTERN = re.compile(r"\b\d+'[bBoOdDhH][0-9a-fA-FxXzZ_]+|\b\d+\b")


class Debugger:
    def __init__(self, root, compilation, options=None):
        self.root = root
        self.compilation = compilation
        self.options = options or {}
        configure_dve_style(root)
        self.icons = IconCache(root)
        self.running = False
        self.target = None
        self.job = None
        self.selected = []
        self.watched = []
        self.list_signals = []
        self.zoom = 1
        self.cursor_time = None
        self.markers = Markers()
        self.radices = {}
        self.signal_groups = {}
        self.expanded_buses = set()
        self.virtual_waves = {}  # name -> expression text
        self.line_breakpoints = set()
        self.signal_breakpoints = set()
        self.time_breakpoints = set()
        self.child_windows = []
        self.dump_writer = None
        self.source_file = None
        self.collapsed_groups = set()
        self.wave_row_names = {}
        self.hint = tk.StringVar(value="Ready")
        self.status = tk.StringVar(value="Ready")
        self.time_var = tk.StringVar(value="0")
        self.state_var = tk.StringVar(value="stopped")
        self.active_scope = tk.StringVar(value="")
        self.step_size = tk.StringVar(value="1")
        self.search_kind = tk.StringVar(value="Any Edge")
        self.measurement = tk.StringVar(value="A/B: unset")
        self.radix_choice = tk.StringVar(value="Binary")
        self.scope_filter = tk.StringVar()
        self.memory_path = tk.StringVar(value="")
        self.memory_radix_choice = tk.StringVar(value="Binary")
        self.memory_choices = {}
        self.inspect_processes_rows = []
        self.inspect_objects_rows = {}
        self.object_iids = {}
        self.search_value = None  # created in _build_toolbars
        self.console_visible = True
        self.hierarchy_visible = True
        self.objects_visible = True
        root.geometry("1280x800")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self._build_menus()
        self._build_toolbars()
        self._build_layout()
        self._bind_keys()
        self.initialize()
        self.log("Commands: run, step, source-step, break, deposit|force|release, marker A|B [time], delta, find NAME edge|rise|fall|value [VALUE] [after], radix NAME binary|hex|octal|unsigned|signed, expand SIGNAL, slice SIGNAL [msb:lsb], virtual NAME EXPR, group, session, source, get, add, memory list|show|get|set, threads, objects, object set\n")

    # ------------------------------------------------------------------ #
    # DVE-style chrome: menus, toolbars, layout and context menus
    # ------------------------------------------------------------------ #
    def _menu_command(self, menu, label, command, accelerator=None, state=None):
        kwargs = {"label": label}
        if command is not None:
            kwargs["command"] = command
        if accelerator:
            kwargs["accelerator"] = accelerator
        if state:
            kwargs["state"] = state
        menu.add_command(**kwargs)

    def _force_menu(self, parent):
        menu = dve_menu(parent)
        menu.add_command(label="Force...", command=lambda: self.force_dialog("force"))
        menu.add_command(label="Deposit...", command=lambda: self.force_dialog("deposit"))
        menu.add_command(label="Release", command=lambda: self.force_dialog("release"))
        return menu

    def _radix_menu(self, parent):
        menu = dve_menu(parent)
        for label, radix in (("Binary", "binary"), ("Octal", "octal"),
                             ("Unsigned", "unsigned"), ("Signed", "signed"),
                             ("Hexadecimal", "hex")):
            menu.add_command(label=label,
                             command=lambda r=radix: self.radix_selected(r))
        return menu

    def _build_menus(self):
        menu = self.menu = dve_menu(self.root)

        file_menu = dve_menu(self.root)
        self._menu_command(file_menu, "Open Database...", self.open_database_dialog, "Ctrl+O")
        self._menu_command(file_menu, "Open File...", self.open_file_dialog)
        file_menu.add_separator()
        self._menu_command(file_menu, "Load Session...", self.load_session_dialog)
        self._menu_command(file_menu, "Save Session...", self.save_session_dialog)
        self._menu_command(file_menu, "Save Current View (Wave.1)...",
                           self.save_current_view_dialog)
        self._menu_command(file_menu, "Execute Tcl Script...", self.execute_script_dialog)
        file_menu.add_separator()
        self._menu_command(file_menu, "Recent Sessions", None, state="disabled")
        file_menu.add_separator()
        self._menu_command(file_menu, "Close View/Pane", self.close_current_view, "Ctrl+W")
        self._menu_command(file_menu, "Exit", self.close)
        menu.add_cascade(label="File", menu=file_menu)

        edit_menu = dve_menu(self.root)
        self._menu_command(edit_menu, "Search for Signals/Instances...",
                           self.open_search_dialog, "Ctrl+F")
        self._menu_command(edit_menu, "Find in Hierarchy", self.focus_filter)
        edit_menu.add_separator()
        self._menu_command(edit_menu, "Copy", self.copy_selection)
        self._menu_command(edit_menu, "Clear Console", self.clear_console)
        menu.add_cascade(label="Edit", menu=edit_menu)

        view_menu = dve_menu(self.root)
        self._menu_command(view_menu, "Zoom In", lambda: self.resize_wave(2))
        self._menu_command(view_menu, "Zoom Out", lambda: self.resize_wave(.5))
        self._menu_command(view_menu, "Zoom Full", lambda: self.resize_wave(0))
        view_menu.add_separator()
        self._menu_command(view_menu, "Show/Hide Console", self.toggle_console)
        self._menu_command(view_menu, "Show/Hide Hierarchy", self.toggle_hierarchy)
        self._menu_command(view_menu, "Show/Hide Variables", self.toggle_objects)
        view_menu.add_separator()
        self._menu_command(view_menu, "Refresh", self.refresh)
        menu.add_cascade(label="View", menu=view_menu)

        sim_menu = dve_menu(self.root)
        self._menu_command(sim_menu, "Setup...", self.simulator_setup_dialog)
        self._menu_command(sim_menu, "Restart", self.restart, "Ctrl+F5")
        sim_menu.add_separator()
        self._menu_command(sim_menu, "Start/Continue", self.run, "F5")
        self._menu_command(sim_menu, "Stop", self.pause, "F6")
        self._menu_command(sim_menu, "Step", self.step_source, "F11")
        self._menu_command(sim_menu, "Step Time", self.step, "F10")
        sim_menu.add_separator()
        self._menu_command(sim_menu, "Breakpoints...", self.breakpoints_dialog)
        sim_menu.add_cascade(label="Force Value", menu=self._force_menu(self.root))
        self._menu_command(sim_menu, "Start VCD Dump...", self.add_dump_dialog)
        self._menu_command(sim_menu, "Stop VCD Dump", self.stop_dump)
        menu.add_cascade(label="Simulator", menu=sim_menu)

        signal_menu = dve_menu(self.root)
        wave_sub = dve_menu(self.root)
        wave_sub.add_command(label="New Wave View",
                             command=lambda: (self.add_wave(), self.focus_wave()))
        wave_sub.add_command(label="Add To New Wave View  Ctrl+4",
                             command=lambda: (self.add_wave(), self.focus_wave()))
        wave_sub.add_command(label="Remove Last Wave", command=self.remove_wave)
        wave_sub.add_separator()
        wave_sub.add_command(label="Create new group...",
                             command=self.create_group_from_selection_dialog)
        signal_menu.add_cascade(label="Add To Waves", menu=wave_sub)
        self._menu_command(signal_menu, "Add To Lists", self.add_to_list)
        self._menu_command(signal_menu, "Add To Groups...", self.add_to_groups_dialog)
        self._menu_command(signal_menu, "Add To Watches", self.add_watch)
        signal_menu.add_separator()
        self._menu_command(signal_menu, "Show Source", self.focus_source)
        self._menu_command(signal_menu, "Show Schematic", self.show_schematic)
        self._menu_command(signal_menu, "Expand All", self.expand_all)
        self._menu_command(signal_menu, "Collapse All", self.collapse_all)
        self._menu_command(signal_menu, "Select All", self.select_all)
        signal_menu.add_separator()
        signal_menu.add_cascade(label="Set Radix", menu=self._radix_menu(self.root))
        self._menu_command(signal_menu, "Set Bus...", self.set_bus_dialog)
        self._menu_command(signal_menu, "Set Expressions...", self.set_expressions_dialog)
        self._menu_command(signal_menu, "Signal Groups...", self.signal_groups_dialog)
        self._menu_command(signal_menu, "Compare...", self.compare_dialog)
        signal_menu.add_separator()
        self._menu_command(signal_menu, "Delete All Breakpoints",
                           self.delete_all_breakpoints)
        self._menu_command(signal_menu, "Set Breakpoint...", self.set_breakpoint_dialog)
        signal_menu.add_cascade(label="Force Value", menu=self._force_menu(self.root))
        menu.add_cascade(label="Signal", menu=signal_menu)

        scope_menu = dve_menu(self.root)
        self._menu_command(scope_menu, "Find in Hierarchy", self.focus_filter)
        self._menu_command(scope_menu, "Expand All", self.expand_all)
        self._menu_command(scope_menu, "Collapse All", self.collapse_all)
        scope_menu.add_separator()
        self._menu_command(scope_menu, "Add Scope to Waves", self.add_scope_waves)
        self._menu_command(scope_menu, "Show Source", self.focus_source)
        self._menu_command(scope_menu, "Show Schematic", self.show_schematic)
        self._menu_command(scope_menu, "Search for Signals/Instances...",
                           self.open_search_dialog)
        menu.add_cascade(label="Scope", menu=scope_menu)

        trace_menu = dve_menu(self.root)
        self._menu_command(trace_menu, "Trace Drivers", lambda: self.trace_selected("drivers"))
        self._menu_command(trace_menu, "Trace Loads", lambda: self.trace_selected("loads"))
        self._menu_command(trace_menu, "Trace Value Change",
                           lambda: self.trace_selected("change"))
        menu.add_cascade(label="Trace", menu=trace_menu)

        window_menu = dve_menu(self.root)
        self._menu_command(window_menu, "Source View", self.focus_source)
        self._menu_command(window_menu, "Wave View", self.focus_wave)
        self._menu_command(window_menu, "Schematic View", self.show_schematic)
        self._menu_command(window_menu, "Assertions View", self.show_assertions)
        self._menu_command(window_menu, "List View", self.show_list)
        self._menu_command(window_menu, "Memory View", self.show_memory)
        self._menu_command(window_menu, "Thread View", self.show_threads)
        self._menu_command(window_menu, "Object View", self.show_objects)
        window_menu.add_separator()
        self._menu_command(window_menu, "Toggle Console", self.toggle_console)
        self._menu_command(window_menu, "Toggle Hierarchy", self.toggle_hierarchy)
        self._menu_command(window_menu, "Toggle Variables", self.toggle_objects)
        menu.add_cascade(label="Window", menu=window_menu)

        help_menu = dve_menu(self.root)
        self._menu_command(help_menu, "Help Contents", self.show_help_dialog)
        self._menu_command(help_menu, "About SV Studio", self.show_about_dialog)
        menu.add_cascade(label="Help", menu=help_menu)

        self.root.configure(menu=menu)

    def _toolbar_separator(self, parent):
        tk.Frame(parent, width=2, bg=DVE_DARK, bd=1, relief="sunken").pack(
            side="left", fill="y", padx=3, pady=2)

    def _build_toolbars(self):
        self.toolbar = tk.Frame(self.root, bg=DVE_BG, bd=1, relief="raised")
        self.toolbar.pack(side="top", fill="x")
        row1 = tk.Frame(self.toolbar, bg=DVE_BG)
        row1.pack(fill="x", padx=2, pady=1)
        add = lambda icon, cmd, tip, **kw: tool_button(
            row1, self.icons, icon, cmd, tip, self.hint, **kw).pack(side="left", padx=1)
        add("play", self.run, "Start/Continue (F5)")
        add("stop", self.pause, "Stop (F6)")
        add("step_source", self.step_source, "Step source statement (F11)")
        add("step", self.step, "Step simulation time (F10)")
        add("restart", self.restart, "Restart simulation (Ctrl+F5)")
        self._toolbar_separator(row1)
        ttk.Label(row1, text="Time:").pack(side="left", padx=(3, 1))
        ttk.Label(row1, textvariable=self.time_var, style="Status.TLabel",
                  width=13).pack(side="left")
        ttk.Label(row1, text="Step:").pack(side="left", padx=(5, 1))
        self.step_entry = ttk.Entry(row1, textvariable=self.step_size, width=5)
        self.step_entry.pack(side="left")
        self._toolbar_separator(row1)
        tool_button(row1, self.icons, "marker", lambda: self.marker_from_cursor("A"),
                    "Set marker A at cursor", self.hint, text="A").pack(side="left", padx=1)
        tool_button(row1, self.icons, "marker", lambda: self.marker_from_cursor("B"),
                    "Set marker B at cursor", self.hint, text="B").pack(side="left", padx=1)
        ttk.Label(row1, textvariable=self.measurement).pack(side="left", padx=4)
        self._toolbar_separator(row1)
        tool_button(row1, self.icons, "zoom_in", lambda: self.resize_wave(2),
                    "Zoom in waveform", self.hint).pack(side="left", padx=1)
        tool_button(row1, self.icons, "zoom_out", lambda: self.resize_wave(.5),
                    "Zoom out waveform", self.hint).pack(side="left", padx=1)
        tool_button(row1, self.icons, "zoom_full", lambda: self.resize_wave(0),
                    "Fit waveform", self.hint).pack(side="left", padx=1)

        row2 = tk.Frame(self.toolbar, bg=DVE_BG)
        row2.pack(fill="x", padx=2, pady=1)
        ttk.Label(row2, text="Search:").pack(side="left", padx=(2, 2))
        self.search_kind_box = ttk.Combobox(
            row2, textvariable=self.search_kind,
            values=("Any Edge", "Rise", "Fall", "Value"), width=9, state="readonly")
        self.search_kind_box.pack(side="left")
        self.search_value = ttk.Entry(row2, width=12)
        self.search_value.pack(side="left", padx=2)
        tool_button(row2, self.icons, "search", self.find_wave_next,
                    "Find next matching transition", self.hint).pack(side="left", padx=1)
        self._toolbar_separator(row2)
        ttk.Label(row2, text="Radix:").pack(side="left", padx=(2, 2))
        self.radix_box = ttk.Combobox(
            row2, textvariable=self.radix_choice,
            values=("Binary", "Octal", "Hexadecimal", "Unsigned", "Signed"),
            width=11, state="readonly")
        self.radix_box.pack(side="left")
        ttk.Button(row2, text="Apply", command=self.apply_toolbar_radix,
                   padding=(4, 0)).pack(side="left", padx=2)
        self._toolbar_separator(row2)
        for icon, cmd, tip in (
            ("open", self.open_database_dialog, "Open Database..."),
            ("save", self.save_session_dialog, "Save Session..."),
            ("search", self.open_search_dialog, "Search for Signals/Instances..."),
            ("wave", self.focus_wave, "Wave view"),
            ("schematic", self.show_schematic, "Schematic view"),
            ("assertion", self.show_assertions, "Assertions view"),
            ("list", self.show_list, "List view"),
            ("memory", self.show_memory, "Memory / MDA view"),
            ("thread", self.show_threads, "Process / thread view"),
            ("object", self.show_objects, "Testbench object view"),
            ("watch", self.add_watch, "Add selected to Watches"),
        ):
            tool_button(row2, self.icons, icon, cmd, tip, self.hint).pack(side="left", padx=1)

    def _pair_tree(self, parent, tree, vertical=True, horizontal=False):
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        yscroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=yscroll.set)
        if horizontal:
            xscroll = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
            tree.configure(xscrollcommand=xscroll.set)
            xscroll.pack(side="bottom", fill="x")
        yscroll.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        return frame

    def _build_layout(self):
        status_bar = tk.Frame(self.root, bg=DVE_BG, bd=1, relief="raised")
        status_bar.pack(side="bottom", fill="x")
        self.status_bar = status_bar
        ttk.Label(status_bar, textvariable=self.hint, style="Status.TLabel",
                  width=28, anchor="w").pack(side="left")
        ttk.Label(status_bar, textvariable=self.active_scope, style="Status.TLabel",
                  width=22, anchor="w").pack(side="left")
        ttk.Label(status_bar, textvariable=self.state_var, style="Status.TLabel",
                  width=11, anchor="w").pack(side="right")
        ttk.Label(status_bar, textvariable=self.status, style="Status.TLabel",
                  anchor="e").pack(side="right")
        ttk.Label(status_bar, textvariable=self.time_var, style="Status.TLabel",
                  width=14, anchor="e").pack(side="right")

        self.command_bar = tk.Frame(self.root, bg=DVE_BG, pady=1)
        self.command_bar.pack(side="bottom", fill="x")
        tk.Label(self.command_bar, text="dve>", bg=DVE_BG, fg="#000000",
                 font=DVE_FONT_BOLD).pack(side="left", padx=(4, 2))
        self.command = ttk.Entry(self.command_bar)
        self.command.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.command.bind("<Return>", self.execute)

        self.console_frame = ttk.Frame(self.root, style="Panel.TFrame")
        self.console_frame.pack(side="bottom", fill="x")
        self.console_tabs = ttk.Notebook(self.console_frame, style="Pane.TNotebook")
        self.console_tabs.pack(fill="both", expand=True)
        self.console = tk.Text(self.console_tabs, height=7, state="disabled",
                               font=DVE_MONO, bg=PANEL_BG, relief="sunken",
                               wrap="word", bd=1)
        self.console_tabs.add(self.console, text="Log")
        self.command_history = tk.Listbox(self.console_tabs, font=DVE_MONO,
                                          bg=PANEL_BG, relief="sunken")
        self.console_tabs.add(self.command_history, text="History")
        self.command_history.bind("<Double-1>", self.recall_history)

        self.workspace = ttk.Panedwindow(self.root, orient="horizontal")
        self.workspace.pack(side="top", fill="both", expand=True)

        hierarchy_frame = ttk.Frame(self.workspace, padding=1)
        self.hierarchy_frame = hierarchy_frame
        self.workspace.add(hierarchy_frame, weight=1)
        hierarchy_header = tk.Frame(hierarchy_frame, bg=DVE_BG)
        hierarchy_header.pack(fill="x")
        ttk.Label(hierarchy_header, text="Hierarchy", style="Header.TLabel").pack(
            side="left", padx=2)
        ttk.Label(hierarchy_header, text="Type").pack(side="right", padx=2)
        filter_row = ttk.Frame(hierarchy_frame)
        filter_row.pack(fill="x")
        ttk.Label(filter_row, text="Filter").pack(side="left")
        self.filter_entry = ttk.Entry(filter_row, textvariable=self.scope_filter)
        self.filter_entry.pack(side="left", fill="x", expand=True, padx=2)
        self.scope_filter.trace_add("write", lambda *_: self.filter_hierarchy())
        self.hierarchy = ttk.Treeview(hierarchy_frame, show="tree headings",
                                      columns=("type",), height=12,
                                      selectmode="browse")
        self.hierarchy.heading("#0", text="Hierarchy", anchor="w")
        self.hierarchy.heading("type", text="Type", anchor="w")
        self.hierarchy.column("#0", width=150, stretch=True)
        self.hierarchy.column("type", width=80, stretch=False)
        self._pair_tree(hierarchy_frame, self.hierarchy, horizontal=True)
        self.hierarchy.bind("<<TreeviewSelect>>", self.show_scope)
        self.hierarchy.bind("<Button-3>", self.show_hierarchy_menu)

        objects_frame = ttk.Frame(self.workspace, padding=1)
        self.objects_frame = objects_frame
        self.workspace.add(objects_frame, weight=1)
        self.data_tabs = ttk.Notebook(objects_frame, style="Pane.TNotebook")
        self.data_tabs.pack(fill="both", expand=True)
        data_frame = ttk.Frame(self.data_tabs)
        self.data_tabs.add(data_frame, text="Data")
        self.objects = ttk.Treeview(data_frame, columns=("value", "width"), height=12,
                                    selectmode="extended", show="tree headings")
        self.objects.heading("#0", text="Variable", anchor="w")
        self.objects.heading("value", text="Value", anchor="w")
        self.objects.heading("width", text="Width", anchor="w")
        self.objects.column("#0", width=150, stretch=True)
        self.objects.column("value", width=105, stretch=False)
        self.objects.column("width", width=45, stretch=False)
        self.objects.configure(displaycolumns=("value",))
        self._pair_tree(data_frame, self.objects, horizontal=True)
        self.objects.bind("<Double-1>", self.add_wave)
        self.objects.bind("<Button-3>", self.show_objects_menu)
        watch_frame = ttk.Frame(self.data_tabs)
        self.watch = ttk.Treeview(watch_frame, columns=("value", "scope"),
                                  selectmode="extended", show="tree headings")
        self.watch.heading("#0", text="Signal", anchor="w")
        self.watch.heading("value", text="Value", anchor="w")
        self.watch.heading("scope", text="Scope", anchor="w")
        self.watch.column("#0", width=105, stretch=True)
        self.watch.column("value", width=85, stretch=False)
        self.watch.column("scope", width=105, stretch=False)
        self.watch.configure(displaycolumns=("value",))
        self._pair_tree(watch_frame, self.watch)
        self.data_tabs.add(watch_frame, text="Watch")
        self.data_tabs.hide(watch_frame)
        self.data_tabs.bind("<<NotebookTabChanged>>",
                            lambda event: self.update_title())

        right = ttk.Frame(self.workspace, padding=1)
        self.workspace.add(right, weight=4)
        self.views = ttk.Notebook(right, style="Pane.TNotebook")
        self.views.pack(fill="both", expand=True)

        source_frame = ttk.Frame(self.views)
        self.source = tk.Text(source_frame, height=12, wrap="none", font=DVE_MONO,
                              bg=PANEL_BG, fg="#000000", relief="sunken", bd=1,
                              insertbackground="black")
        xscroll = ttk.Scrollbar(source_frame, orient="horizontal", command=self.source.xview)
        yscroll = ttk.Scrollbar(source_frame, orient="vertical", command=self.source.yview)
        self.source.configure(xscrollcommand=xscroll.set, yscrollcommand=yscroll.set)
        xscroll.pack(side="bottom", fill="x")
        yscroll.pack(side="right", fill="y")
        self.source.pack(side="left", fill="both", expand=True)
        self.source.tag_configure("lineno", foreground="#808080")
        self.source.tag_configure("module", background="#fff2bd")
        self.source.tag_configure("current", background="#2244aa", foreground="#ffffff")
        self.source.tag_configure("keyword", foreground="#0000c0")
        self.source.tag_configure("comment", foreground="#008000")
        self.source.tag_configure("string", foreground="#a00050")
        self.source.tag_configure("number", foreground="#806000")
        self.source.tag_configure("bpmark", foreground="#d02020")
        self.source.bind("<Button-1>", self.source_clicked)
        self.source.bind("<Button-3>", self.show_source_menu)
        self.views.add(source_frame, text="Source")

        wave_frame = ttk.Frame(self.views)
        wave_tools = tk.Frame(wave_frame, bg=DVE_BG)
        wave_tools.pack(side="top", fill="x")
        for icon, cmd, tip in (
            ("zoom_in", lambda: self.resize_wave(2), "Zoom in"),
            ("zoom_out", lambda: self.resize_wave(.5), "Zoom out"),
            ("zoom_full", lambda: self.resize_wave(0), "Zoom full"),
        ):
            tool_button(wave_tools, self.icons, icon, cmd, tip, self.hint).pack(
                side="left", padx=1)
        ttk.Label(wave_tools, text="  Name / Value").pack(side="left", padx=4)
        self.wave_table = ttk.Treeview(wave_frame, columns=("value",), show="tree headings",
                                       height=12, selectmode="extended")
        self.wave_table.heading("#0", text="Name", anchor="w")
        self.wave_table.heading("value", text="Value", anchor="w")
        self.wave_table.column("#0", width=185, stretch=False)
        self.wave_table.column("value", width=95, stretch=False)
        self.wave_table.tag_configure("group", font=DVE_FONT_BOLD)
        self.wave_table.tag_configure("placeholder", foreground="#707070")
        self.wave_table.pack(side="left", fill="y")
        self.wave_table.bind("<Button-3>", self.show_wave_table_menu)
        self.wave_table.bind("<Double-1>", self.wave_table_double_click)
        self.wave = tk.Canvas(wave_frame, background=WAVE_BG, height=250,
                              highlightthickness=0)
        horizontal = ttk.Scrollbar(wave_frame, orient="horizontal", command=self.wave.xview)
        scroll = ttk.Scrollbar(wave_frame, orient="vertical", command=self.wave.yview)
        self.wave.configure(yscrollcommand=scroll.set, xscrollcommand=horizontal.set)
        horizontal.pack(side="bottom", fill="x")
        scroll.pack(side="right", fill="y")
        self.wave.pack(side="left", fill="both", expand=True)
        self.wave.bind("<Configure>", lambda event: self.draw())
        self.wave.bind("<Button-1>", self.place_cursor)
        self.wave.bind("<Button-3>", self.show_wave_menu)
        self.views.add(wave_frame, text="Wave")
        self.views.hide(wave_frame)

        schematic_frame = ttk.Frame(self.views)
        self.schematic_canvas = tk.Canvas(schematic_frame, background="#101010",
                                          highlightthickness=0)
        sx = ttk.Scrollbar(schematic_frame, orient="horizontal",
                           command=self.schematic_canvas.xview)
        sy = ttk.Scrollbar(schematic_frame, orient="vertical",
                           command=self.schematic_canvas.yview)
        self.schematic_canvas.configure(xscrollcommand=sx.set, yscrollcommand=sy.set)
        sx.pack(side="bottom", fill="x")
        sy.pack(side="right", fill="y")
        self.schematic_canvas.pack(side="left", fill="both", expand=True)
        self.schematic_canvas.bind("<Button-1>", self.schematic_clicked)
        self.schematic_frame = schematic_frame
        self.views.add(schematic_frame, text="Schematic")
        self.views.hide(schematic_frame)

        assertion_frame = ttk.Frame(self.views)
        design_row = tk.Frame(assertion_frame, bg=DVE_BG)
        design_row.pack(fill="x")
        ttk.Label(design_row, text="Design:").pack(side="left", padx=2)
        self.assertion_design = ttk.Entry(design_row, width=32)
        self.assertion_design.insert(0, "svstudio-native")
        self.assertion_design.configure(state="readonly")
        self.assertion_design.pack(side="left", fill="x", expand=True, padx=2, pady=1)
        self.assertion_tabs = ttk.Notebook(assertion_frame, style="Pane.TNotebook")
        self.assertion_tabs.pack(fill="both", expand=True)
        failure_frame = ttk.Frame(self.assertion_tabs)
        self.assertion_table = ttk.Treeview(
            failure_frame,
            columns=("time", "started", "delta", "instance", "assertion", "offending"),
            show="headings", selectmode="browse")
        for column, title, width in (
            ("time", "First Fail Ended", 100), ("started", "First Fail Started", 110),
            ("delta", "Delta", 50), ("instance", "Instance", 120),
            ("assertion", "Assertion", 100), ("offending", "Offending", 260),
        ):
            self.assertion_table.heading(column, text=title)
            self.assertion_table.column(column, width=width, stretch=(column == "offending"))
        self._pair_tree(failure_frame, self.assertion_table, horizontal=True)
        self.assertion_tabs.add(failure_frame, text="Assertion Failure Summary")
        summary_frame = ttk.Frame(self.assertion_tabs)
        self.assertion_summary = ttk.Treeview(
            summary_frame, columns=("name", "pass", "fail", "status"),
            show="headings", selectmode="browse")
        for column, title, width in (
            ("name", "Assertion", 170), ("pass", "Pass", 80),
            ("fail", "Fail", 80), ("status", "Status", 120),
        ):
            self.assertion_summary.heading(column, text=title)
            self.assertion_summary.column(column, width=width, stretch=(column == "name"))
        self._pair_tree(summary_frame, self.assertion_summary)
        self.assertion_tabs.add(summary_frame, text="Assertions")
        self.assertion_frame = assertion_frame
        self.views.add(assertion_frame, text="Assertions")
        self.views.hide(assertion_frame)

        list_frame = ttk.Frame(self.views)
        list_hint = ttk.Label(list_frame, text="List — select objects and use Signal > Add To Lists")
        list_hint.pack(anchor="w")
        self.list_table = ttk.Treeview(list_frame, columns=("time",), show="headings",
                                       selectmode="browse")
        self.list_table.heading("time", text="Time")
        self.list_table.column("time", width=90, stretch=False)
        self._pair_tree(list_frame, self.list_table, horizontal=True)
        self.list_frame = list_frame
        self.views.add(list_frame, text="List")
        self.views.hide(list_frame)

        memory_frame = ttk.Frame(self.views)
        memory_tools = tk.Frame(memory_frame, bg=DVE_BG)
        memory_tools.pack(side="top", fill="x")
        ttk.Label(memory_tools, text="Memory:").pack(side="left", padx=(2, 2))
        self.memory_box = ttk.Combobox(memory_tools, textvariable=self.memory_path,
                                       values=(), width=28, state="readonly")
        self.memory_box.pack(side="left", padx=2, pady=1)
        self.memory_box.bind("<<ComboboxSelected>>",
                             lambda event: self.refresh_memory())
        ttk.Label(memory_tools, text="Radix:").pack(side="left", padx=(6, 2))
        self.memory_radix_box = ttk.Combobox(
            memory_tools, textvariable=self.memory_radix_choice,
            values=("Binary", "Octal", "Hexadecimal", "Unsigned", "Signed"),
            width=11, state="readonly")
        self.memory_radix_box.pack(side="left", padx=2)
        self.memory_radix_box.bind("<<ComboboxSelected>>",
                                   lambda event: self.refresh_memory())
        ttk.Button(memory_tools, text="Edit Cell...",
                   command=self.edit_memory_cell_dialog).pack(side="left", padx=2)
        ttk.Button(memory_tools, text="Refresh",
                   command=self.refresh_memory).pack(side="left", padx=2)
        memory_hint = ttk.Label(
            memory_frame,
            text="Memory / MDA — double-click a cell to edit (bounded native memory arrays)")
        memory_hint.pack(anchor="w")
        self.memory_table = ttk.Treeview(
            memory_frame, columns=("index", "value", "width"),
            show="headings", selectmode="browse")
        for column, title, width in (
            ("index", "Address", 90), ("value", "Value", 220), ("width", "Width", 60),
        ):
            self.memory_table.heading(column, text=title)
            self.memory_table.column(column, width=width, stretch=(column == "value"))
        self._pair_tree(memory_frame, self.memory_table, horizontal=True)
        self.memory_table.bind("<Double-1>", lambda event: self.edit_memory_cell_dialog())
        self.memory_frame = memory_frame
        self.views.add(memory_frame, text="Memory")
        self.views.hide(memory_frame)

        threads_frame = ttk.Frame(self.views)
        threads_tools = tk.Frame(threads_frame, bg=DVE_BG)
        threads_tools.pack(side="top", fill="x")
        ttk.Label(threads_tools,
                  text="Processes / Threads — native kernel coroutines (not VCS/UVM IDs)").pack(
            side="left", padx=2)
        ttk.Button(threads_tools, text="Refresh",
                   command=self.refresh_threads).pack(side="right", padx=2)
        self.threads_table = ttk.Treeview(
            threads_frame,
            columns=("id", "name", "region", "partition", "state", "wait", "location", "steps"),
            show="headings", selectmode="browse")
        for column, title, width in (
            ("id", "ID", 40), ("name", "Process", 180), ("region", "Region", 70),
            ("partition", "Part", 45), ("state", "State", 70), ("wait", "Wait", 130),
            ("location", "Location", 190), ("steps", "Steps", 55),
        ):
            self.threads_table.heading(column, text=title)
            self.threads_table.column(column, width=width, stretch=(column == "location"))
        self._pair_tree(threads_frame, self.threads_table, horizontal=True)
        self.threads_frame = threads_frame
        self.views.add(threads_frame, text="Threads")
        self.views.hide(threads_frame)

        objects_view_frame = ttk.Frame(self.views)
        objects_tools = tk.Frame(objects_view_frame, bg=DVE_BG)
        objects_tools.pack(side="top", fill="x")
        ttk.Label(objects_tools,
                  text="Testbench Objects — reachable native class handles").pack(
            side="left", padx=2)
        ttk.Button(objects_tools, text="Edit Field...",
                   command=self.edit_object_field_dialog).pack(side="right", padx=2)
        ttk.Button(objects_tools, text="Refresh",
                   command=self.refresh_objects).pack(side="right", padx=2)
        self.inspect_objects_tree = ttk.Treeview(
            objects_view_frame, columns=("class", "value", "width"),
            show="tree headings", selectmode="browse")
        self.inspect_objects_tree.heading("#0", text="Object / Field", anchor="w")
        self.inspect_objects_tree.heading("class", text="Class", anchor="w")
        self.inspect_objects_tree.heading("value", text="Value", anchor="w")
        self.inspect_objects_tree.heading("width", text="Width", anchor="w")
        self.inspect_objects_tree.column("#0", width=190, stretch=True)
        self.inspect_objects_tree.column("class", width=110, stretch=False)
        self.inspect_objects_tree.column("value", width=140, stretch=False)
        self.inspect_objects_tree.column("width", width=50, stretch=False)
        self._pair_tree(objects_view_frame, self.inspect_objects_tree, horizontal=True)
        self.inspect_objects_tree.bind(
            "<Double-1>", lambda event: self.edit_object_field_dialog())
        self.objects_view_frame = objects_view_frame
        self.views.add(objects_view_frame, text="Objects")
        self.views.hide(objects_view_frame)

        self.views.bind("<<NotebookTabChanged>>", lambda event: self.update_title())

        self._build_context_menus()

    def _build_context_menus(self):
        root = self.root
        self.objects_menu = dve_menu(root)
        self.objects_menu.add_command(label="Cut", state="disabled")
        self.objects_menu.add_command(label="Copy", command=self.copy_selection)
        self.objects_menu.add_separator()
        self.objects_menu.add_command(label="Show Source", command=self.focus_source)
        self.objects_menu.add_command(label="Show Schematic", command=self.show_schematic)
        self.objects_menu.add_separator()
        wave_sub = dve_menu(root)
        wave_sub.add_command(label="New Wave View",
                             command=lambda: (self.add_wave(), self.focus_wave()))
        wave_sub.add_command(label="Add To New Wave View  Ctrl+4",
                             command=lambda: (self.add_wave(), self.focus_wave()))
        wave_sub.add_command(label="Create new group...",
                             command=self.create_group_from_selection_dialog)
        self.objects_menu.add_cascade(label="Add To Waves", menu=wave_sub)
        self.objects_menu.add_command(label="Add To Lists", command=self.add_to_list)
        self.objects_menu.add_command(label="Add To Groups...",
                                      command=self.add_to_groups_dialog)
        self.objects_menu.add_command(label="Add To Watches", command=self.add_watch)
        self.objects_menu.add_separator()
        self.objects_menu.add_command(label="Expand All", command=self.expand_all)
        self.objects_menu.add_command(label="Collapse All", command=self.collapse_all)
        self.objects_menu.add_command(label="Select All", command=self.select_all)
        self.objects_menu.add_separator()
        self.objects_menu.add_cascade(label="Set Radix", menu=self._radix_menu(root))
        self.objects_menu.add_command(label="Set Bus...", command=self.set_bus_dialog)
        self.objects_menu.add_command(label="Set Expressions...",
                                      command=self.set_expressions_dialog)
        self.objects_menu.add_command(label="Set Breakpoint...",
                                      command=self.set_breakpoint_dialog)
        self.objects_menu.add_cascade(label="Force Value", menu=self._force_menu(root))

        self.hierarchy_menu = dve_menu(root)
        self.hierarchy_menu.add_command(label="Show Source", command=self.focus_source)
        self.hierarchy_menu.add_command(label="Show Schematic", command=self.show_schematic)
        self.hierarchy_menu.add_command(label="Add Scope to Waves", command=self.add_scope_waves)
        self.hierarchy_menu.add_separator()
        self.hierarchy_menu.add_command(label="Expand All", command=self.expand_all)
        self.hierarchy_menu.add_command(label="Collapse All", command=self.collapse_all)
        self.hierarchy_menu.add_command(label="Search for Signals/Instances...",
                                        command=self.open_search_dialog)

        self.source_menu = dve_menu(root)
        self.source_menu.add_command(label="Toggle Breakpoint",
                                     command=self.toggle_source_breakpoint_at_cursor)
        self.source_menu.add_command(label="Set Breakpoint...",
                                     command=self.set_breakpoint_dialog)
        self.source_menu.add_command(label="Delete All Breakpoints",
                                     command=self.delete_all_breakpoints)
        self.source_menu.add_separator()
        self.source_menu.add_command(label="Add Selected Scope to Waves",
                                     command=self.add_scope_waves)
        self.source_menu.add_command(label="Show Schematic", command=self.show_schematic)
        self.source_menu.add_separator()
        self.source_menu.add_command(label="Copy", command=self.copy_selection)

        self.wave_menu = dve_menu(root)
        self.wave_menu.add_command(label="Zoom In", command=lambda: self.resize_wave(2))
        self.wave_menu.add_command(label="Zoom Out", command=lambda: self.resize_wave(.5))
        self.wave_menu.add_command(label="Zoom Full", command=lambda: self.resize_wave(0))
        self.wave_menu.add_separator()
        self.wave_menu.add_command(label="Set Marker A", command=lambda: self.marker_from_cursor("A"))
        self.wave_menu.add_command(label="Set Marker B", command=lambda: self.marker_from_cursor("B"))
        self.wave_menu.add_separator()
        self.wave_menu.add_command(label="Set Bus...", command=self.set_bus_dialog)
        self.wave_menu.add_command(label="Set Expressions...",
                                   command=self.set_expressions_dialog)
        self.wave_menu.add_command(label="Remove Selected Wave", command=self.remove_wave)
        self.wave_menu.add_cascade(label="Set Radix", menu=self._radix_menu(root))
        self.wave_menu.add_separator()
        self.wave_menu.add_command(label="Compare...", command=self.compare_dialog)

        self.wave_table_menu = dve_menu(root)
        self.wave_table_menu.add_command(label="Add To Lists", command=self.add_to_list)
        self.wave_table_menu.add_command(label="Add To Watches", command=self.add_watch)
        self.wave_table_menu.add_command(label="Remove Selected Wave", command=self.remove_wave)
        self.wave_table_menu.add_separator()
        self.wave_table_menu.add_cascade(label="Set Radix", menu=self._radix_menu(root))
        self.wave_table_menu.add_command(label="Set Bus...", command=self.set_bus_dialog)
        self.wave_table_menu.add_command(label="Set Expressions...",
                                         command=self.set_expressions_dialog)
        self.wave_table_menu.add_command(label="Show Schematic", command=self.show_schematic)
        self.wave_table_menu.add_separator()
        self.wave_table_menu.add_command(label="Zoom In", command=lambda: self.resize_wave(2))
        self.wave_table_menu.add_command(label="Zoom Out", command=lambda: self.resize_wave(.5))
        self.wave_table_menu.add_command(label="Zoom Full", command=lambda: self.resize_wave(0))

    def _bind_keys(self):
        self.root.bind("<F5>", lambda event: self.run())
        self.root.bind("<F6>", lambda event: self.pause())
        self.root.bind("<F10>", lambda event: self.step())
        self.root.bind("<F11>", lambda event: self.step_source())
        self.root.bind("<Control-F5>", lambda event: self.restart())
        self.root.bind("<Control-o>", lambda event: self.open_database_dialog())
        self.root.bind("<Control-f>", lambda event: self.open_search_dialog())
        self.root.bind("<Control-w>", lambda event: self.close_current_view())

    def update_title(self):
        if not hasattr(self, "views") or not self.views.tabs():
            return
        try:
            selected = self.views.select()
            view = self.views.tab(selected, "text") if selected else "Source"
        except tk.TclError:
            view = "Source"
        if view == "Source":
            detail = "Source.1"
            if self.source_file:
                detail += f" - {Path(self.source_file).name}"
            elif hasattr(self, "instances"):
                detail += f" - {self.kernel.design.top.module.name}"
        elif view == "Wave":
            detail = "Wave.1"
        elif view == "Schematic":
            detail = "Schematic.1"
        elif view == "Assertions":
            detail = "Assertion.1"
        elif view == "List":
            detail = "List.1"
        elif view == "Memory":
            detail = "Memory.1"
        elif view == "Threads":
            detail = "Threads.1"
        elif view == "Objects":
            detail = "Objects.1"
        else:
            detail = f"{view}.1"
        try:
            self.root.title(f"DVE - TopLevel.1 - [{detail}]")
        except tk.TclError:
            pass

    def initialize(self):
        self.output = io.StringIO()
        self.output_offset = 0
        self.kernel = Kernel(self.compilation.design, self.options, stdout=self.output)
        from .debug_control import DebugController
        self.debug_control = DebugController(self.kernel)
        for file, line in getattr(self, "line_breakpoints", set()):
            self.debug_control.add_line(file, line)
        for path in getattr(self, "signal_breakpoints", set()):
            self.debug_control.add_signal(path)
        for tick in getattr(self, "time_breakpoints", set()):
            self.debug_control.add_time(tick)
        self.history = {s.path: [(0, str(s.value))] for s in self.kernel.design.all_signals}
        for signal in self.kernel.design.all_signals:
            signal.add_listener(lambda s=signal: self.record(s))
        self.instances = {i.path: i for i in self.kernel.design.instances}
        self.dump_writer = self.kernel.vcd
        self.filter_hierarchy()
        self.watch.delete(*self.watch.get_children())
        self.watched = [path for path in self.watched
                        if self.kernel.design.signal_by_path(path) is not None]
        for path in self.watched:
            self.insert_watch(path)
        self.list_signals = [path for path in self.list_signals
                             if self.kernel.design.signal_by_path(path) is not None]
        self.inspect_processes_rows = []
        self.inspect_objects_rows = {}
        self.refresh_memory_choices()
        self.refresh_memory()
        self.refresh_threads()
        self.refresh_objects()
        self.show_scope()
        self.refresh()

    def filter_hierarchy(self):
        if not hasattr(self, "instances"):
            return
        previous = self.hierarchy.selection()
        previous = previous[0] if previous else self.kernel.design.top.path
        query = self.scope_filter.get().strip().casefold()
        self.hierarchy.delete(*self.hierarchy.get_children())
        visible = set()
        for instance in self.kernel.design.instances:
            if query in instance.path.casefold() or query in instance.module.name.casefold():
                current = instance
                while current is not None:
                    visible.add(current.path)
                    current = current.parent

        def insert(instance, parent=""):
            if instance.path not in visible:
                return
            self.hierarchy.insert(parent, "end", iid=instance.path,
                                  text=instance.name, values=(instance.module.name,),
                                  open=True)
            for child in instance.children.values():
                insert(child, instance.path)

        insert(self.kernel.design.top)
        if self.hierarchy.exists(previous):
            self.hierarchy.selection_set(previous)
        elif self.hierarchy.get_children():
            self.hierarchy.selection_set(self.hierarchy.get_children()[0])
        else:
            self.objects.delete(*self.objects.get_children())
            self.active_scope.set("")
            return
        self.show_scope()

    def focus_filter(self):
        self.filter_entry.focus_set()
        self.filter_entry.select_range(0, "end")

    def record(self, signal):
        entries = self.history[signal.path]
        point = (self.kernel.now, str(signal.value))
        if entries[-1][0] == point[0]:
            entries[-1] = point
        elif entries[-1][1] != point[1]:
            entries.append(point)

    def show_scope(self, event=None):
        selection = self.hierarchy.selection()
        if not selection:
            return
        instance = self.instances.get(selection[0])
        if instance is None:
            return
        self.active_scope.set(instance.path)
        self.objects.delete(*self.objects.get_children())
        for signal in instance.signals.values():
            self.objects.insert("", "end", iid=signal.path, text=signal.name,
                                values=(self.display_value(signal), signal.width))
        self.render_source(instance)
        self.update_title()
        try:
            selected = self.views.select()
            if selected and self.views.tab(selected, "text") == "Schematic":
                self.draw_schematic()
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ #
    # Source view (DVE-style line gutter, breakpoints, syntax colors)
    # ------------------------------------------------------------------ #
    def _normal_path(self, filename) -> str:
        try:
            return str(Path(filename).resolve())
        except (OSError, ValueError):
            return str(filename)

    def render_source(self, instance):
        self.source.configure(state="normal")
        self.source.delete("1.0", "end")
        location = instance.module.loc
        filename = location.file if location else None
        self.source_file = filename
        lines = self.compilation.raw_sources.get(filename)
        if lines is None:
            self.source.insert("end", f"Source unavailable for {instance.module.name}\n")
            self.source.configure(state="disabled")
            return
        self.source.insert("end", f"// {filename} — {instance.path}\n")
        stopped = self.debug_control.location
        stopped_file = self._normal_path(stopped.file) if stopped is not None else None
        file_key = self._normal_path(filename)
        for n, line in enumerate(lines, 1):
            text_line = n + 1  # line 1 is the header comment
            if stopped is not None and stopped_file == file_key and stopped.line == n:
                marker = "→"
            elif (file_key, n) in self.debug_control.lines or (filename, n) in self.debug_control.lines:
                marker = "●"
            else:
                marker = " "
            prefix = f"{marker} {n:4}  "
            self.source.insert("end", prefix, "lineno")
            code_start = f"{text_line}.{len(prefix)}"
            is_module = bool(location and n == location.line)
            self.source.insert("end", line + "\n",
                               ("module",) if is_module else ())
            self._highlight_source_line(text_line, len(prefix), line)
            if marker == "●":
                self.source.tag_add("bpmark", f"{text_line}.0", f"{text_line}.1")
            if stopped is not None and stopped_file == file_key and stopped.line == n:
                self.source.tag_add("current", f"{text_line}.0", f"{text_line}.end")
        self.source.tag_raise("current")
        self.source.tag_raise("bpmark")
        if stopped is not None and stopped_file == file_key:
            self.source.see(f"{stopped.line + 1}.0")
        elif location:
            self.source.see(f"{location.line + 1}.0")
        self.source.configure(state="disabled")

    def _highlight_source_line(self, text_line: int, offset: int, line: str):
        def apply(tag: str, start: int, end: int):
            if end > start:
                self.source.tag_add(tag, f"{text_line}.{offset + start}",
                                    f"{text_line}.{offset + end}")

        comment = _COMMENT_PATTERN.search(line)
        code_end = comment.start() if comment else len(line)
        for match in _STRING_PATTERN.finditer(line, 0, code_end):
            apply("string", match.start(), match.end())
        for match in _KEYWORD_PATTERN.finditer(line, 0, code_end):
            apply("keyword", match.start(), match.end())
        for match in _NUMBER_PATTERN.finditer(line, 0, code_end):
            apply("number", match.start(), match.end())
        if comment:
            apply("comment", comment.start(), comment.end())

    def source_clicked(self, event):
        index = self.source.index(f"@{event.x},{event.y}")
        text_line = int(index.split(".")[0])
        if event.x <= 34 and text_line > 1 and self.source_file:
            self.toggle_line_breakpoint(self.source_file, text_line - 1, redraw=True)
            return "break"
        return None

    def toggle_line_breakpoint(self, filename, line, redraw=True):
        key = (self._normal_path(filename), line)
        if key in self.debug_control.lines:
            self.debug_control.lines.discard(key)
            removed = True
        else:
            self.debug_control.lines.add(key)
            removed = False
        # Keep any legacy unresolved keys normalized as well.
        self.debug_control.lines = {
            (self._normal_path(item_file), item_line)
            for item_file, item_line in self.debug_control.lines
        }
        self.line_breakpoints = set(self.debug_control.lines)
        self.log(f"breakpoint {'removed' if removed else 'added'}: line {line}\n")
        if redraw:
            selection = self.hierarchy.selection()
            if selection and selection[0] in self.instances:
                self.render_source(self.instances[selection[0]])

    def toggle_source_breakpoint_at_cursor(self):
        selection = self.hierarchy.selection()
        if not selection or not self.source_file:
            return
        try:
            index = self.source.index("insert")
        except tk.TclError:
            index = "1.0"
        line = int(index.split(".")[0]) - 1
        if line > 0:
            self.toggle_line_breakpoint(self.source_file, line)

    def show_source_menu(self, event):
        try:
            index = self.source.index(f"@{event.x},{event.y}")
            self.source.mark_set("insert", index)
        except tk.TclError:
            pass
        self.source_menu.tk_popup(event.x_root, event.y_root)
        self.source_menu.grab_release()

    def add_wave(self, event=None):
        changed = False
        for name in self.objects.selection():
            if name not in self.selected:
                self.selected.append(name)
                changed = True
        if changed:
            self.focus_wave()
        self.draw()

    def add_scope_waves(self):
        changed = False
        for name in self.objects.get_children():
            if name not in self.selected:
                self.selected.append(name)
                changed = True
        if changed:
            self.focus_wave()
        self.draw()

    def show_objects_menu(self, event):
        row = self.objects.identify_row(event.y)
        if row and row not in self.objects.selection():
            self.objects.selection_set(row)
        if row:
            self.objects_menu.tk_popup(event.x_root, event.y_root)
            self.objects_menu.grab_release()

    def insert_watch(self, path):
        signal = self.kernel.design.signal_by_path(path)
        if signal is not None:
            self.watch.insert("", "end", iid=path, text=signal.name,
                              values=(self.display_value(signal), path.rpartition(".")[0]))

    def display_value(self, signal):
        return format_value(str(signal.value), self.radices.get(signal.path, "binary"))

    def wave_selected_names(self):
        names = []
        for iid in self.wave_table.selection():
            name = self.wave_row_names.get(iid, iid)
            if name and name != "__new_group__" and name not in names:
                names.append(name)
        return names

    def radix_selected(self, radix):
        paths = list(self.objects.selection()) or self.wave_selected_names()
        if not paths:
            paths = self.wave_selected_names()
        if not paths:
            paths = self.selected[:1]
        if not paths:
            return
        for path in paths:
            try:
                self.set_radix(path, radix)
            except ValueError as exc:
                self.log(f"error: {exc}\n")

    def set_radix(self, path, radix):
        if radix not in RADICES:
            raise ValueError(f"unsupported radix: {radix}")
        kind = self._parse_wave_name(path)
        if kind[0] == "signal" and self.kernel.design.signal_by_path(path) is None:
            raise ValueError(f"unknown signal: {path}")
        if kind[0] == "slice":
            self._resolve_wave_target(path)
        if kind[0] == "expr":
            self._resolve_wave_target(path)
        self.radices[path] = radix
        self.refresh()

    def set_marker(self, name, tick=None):
        if tick is None:
            if self.cursor_time is None:
                raise ValueError("click waveform first or provide marker time")
            tick = round(self.cursor_time)
        self.markers.set(name, tick, self.kernel.now)
        if len(self.markers.points) == 2:
            self.measurement.set(
                f"B - A: {self.markers.delta() / self.kernel.time_unit_fs:g} "
                f"{self.kernel.design.time_unit}")
        else:
            self.measurement.set(f"{name}: {tick / self.kernel.time_unit_fs:g} "
                                 f"{self.kernel.design.time_unit}")
        self.draw()

    def marker_from_cursor(self, name):
        try:
            self.set_marker(name)
        except ValueError as exc:
            self.log(f"error: {exc}\n")

    def add_watch(self):
        paths = list(self.objects.selection()) or self.wave_selected_names() or list(
            self.hierarchy.selection())
        for path in paths:
            signal = self.kernel.design.signal_by_path(path)
            if signal is not None and path not in self.watched:
                self.watched.append(path)
                self.insert_watch(path)
        if self.watched:
            self.data_tabs.add(self.watch.master, text="Watch")
            self.data_tabs.select(self.watch.master)

    def _parse_wave_name(self, name: str):
        if name.startswith("expr:"):
            return ("expr", name[5:])
        if "[" in name and name.endswith("]"):
            path, _, suffix = name.rpartition("[")
            try:
                bit_range = _parse_bit_range("[" + suffix)
            except Exception:
                return ("signal", name)
            if self.kernel.design.signal_by_path(path) is not None:
                return ("slice", path, bit_range)
        return ("signal", name)

    def _ensure_history(self, path: str):
        if path not in self.history:
            signal = self.kernel.design.signal_by_path(path)
            if signal is None:
                raise ValueError(f"unknown waveform signal: {path}")
            self.history[path] = [(0, str(signal.value))]
        return self.history[path]

    def _resolve_wave_target(self, name: str):
        kind = self._parse_wave_name(name)
        if kind[0] == "signal":
            signal = self.kernel.design.signal_by_path(name)
            if signal is None:
                raise ValueError(f"unknown waveform signal: {name}")
            return name, signal.signed, None
        if kind[0] == "slice":
            _, path, bit_range = kind
            signal = self.kernel.design.signal_by_path(path)
            if signal is None:
                raise ValueError(f"unknown waveform signal: {path}")
            bit_range.slice_bits(Bits("0" * signal.width))
            return path, False, bit_range
        expr_name = kind[1]
        if expr_name not in self.virtual_waves:
            raise ValueError(f"unknown virtual signal: {expr_name}")
        return None, False, None

    def wave_label(self, name: str) -> str:
        kind = self._parse_wave_name(name)
        if kind[0] == "expr":
            return f"{kind[1]} = {self.virtual_waves.get(kind[1], '?')}"
        return name

    def wave_width(self, name: str) -> int:
        kind = self._parse_wave_name(name)
        if kind[0] == "signal":
            signal = self.kernel.design.signal_by_path(name)
            return signal.width if signal is not None else 1
        if kind[0] == "slice":
            return kind[2].width()
        expr = compile_wave_expression(self.virtual_waves[kind[1]])
        sample = {}
        for ref in expr.refs():
            signal = self.kernel.design.signal_by_path(ref)
            if signal is None:
                raise ValueError(f"unknown waveform signal: {ref}")
            sample[ref] = signal.value
        return expr.eval(sample).width

    def wave_changes(self, name: str):
        kind = self._parse_wave_name(name)
        if kind[0] == "signal":
            return self._ensure_history(name)
        if kind[0] == "slice":
            _, path, bit_range = kind
            entries = self._ensure_history(path)
            changes = []
            for time, value in entries:
                rendered = str(bit_range.slice_bits(Bits(value.lower())))
                if not changes or changes[-1][1] != rendered:
                    if changes and changes[-1][0] == time:
                        changes[-1] = (time, rendered)
                    else:
                        changes.append((time, rendered))
            return changes
        expr_name = kind[1]
        if expr_name not in self.virtual_waves:
            raise ValueError(f"unknown virtual signal: {expr_name}")
        expr = compile_wave_expression(self.virtual_waves[expr_name])
        refs = sorted(expr.refs())
        histories = {ref: self._ensure_history(ref) for ref in refs}
        states = {ref: histories[ref][0][1] for ref in refs}
        indices = {ref: 0 for ref in refs}
        changes = []

        def render():
            values = {}
            for ref in refs:
                signal = self.kernel.design.signal_by_path(ref)
                values[ref] = Bits(states[ref]).resize(signal.width, signal.signed)
            return str(expr.eval(values))

        def emit(time, rendered):
            if not changes or changes[-1][1] != rendered:
                if changes and changes[-1][0] == time:
                    changes[-1] = (time, rendered)
                else:
                    changes.append((time, rendered))

        emit(0, render())
        while True:
            next_times = [histories[ref][indices[ref] + 1][0]
                          for ref in refs
                          if indices[ref] + 1 < len(histories[ref])]
            if not next_times:
                break
            next_time = min(next_times)
            for ref in refs:
                entries = histories[ref]
                while indices[ref] + 1 < len(entries) and entries[indices[ref] + 1][0] == next_time:
                    indices[ref] += 1
                    states[ref] = entries[indices[ref]][1]
            emit(next_time, render())
        return changes

    def expand_bus(self, path):
        signal = self.kernel.design.signal_by_path(path)
        if signal is None:
            raise ValueError(f"unknown signal: {path}")
        if signal.width <= 1:
            raise ValueError("bus expansion requires a multi-bit signal")
        self.expanded_buses.add(path)
        rows = [path] + [f"{path}[{bit}]" for bit in range(signal.width - 1, -1, -1)]
        if path in self.selected:
            new = []
            for name in self.selected:
                if name == path:
                    for row in rows:
                        if row not in new:
                            new.append(row)
                elif name not in new:
                    new.append(name)
            self.selected = new
        else:
            for row in rows:
                if row not in self.selected:
                    self.selected.append(row)
        self.focus_wave()
        self.draw()

    def add_bus_slice(self, path, bit_range_text):
        signal = self.kernel.design.signal_by_path(path)
        if signal is None:
            raise ValueError(f"unknown signal: {path}")
        bit_range = _parse_bit_range(bit_range_text)
        bit_range.slice_bits(Bits("0" * signal.width))  # validates bounds
        name = f"{path}{bit_range.label()}"
        if name not in self.selected:
            self.selected.append(name)
        self.focus_wave()
        self.draw()

    def add_virtual_wave(self, name, expression):
        if not name or not name.replace("_", "").isalnum() or name[0].isdigit():
            raise ValueError("virtual signal name must be an identifier")
        if self.kernel.design.signal_by_path(name) is not None or name in self.virtual_waves:
            raise ValueError(f"wave name already exists: {name}")
        expr = compile_wave_expression(expression)
        for ref in expr.refs():
            if self.kernel.design.signal_by_path(ref) is None:
                raise ValueError(f"unknown waveform signal: {ref}")
        # validate expression can evaluate against current values
        values = {ref: self.kernel.design.signal_by_path(ref).value for ref in expr.refs()}
        expr.eval(values)
        self.virtual_waves[name] = expression
        row = f"expr:{name}"
        if row not in self.selected:
            self.selected.append(row)
        self.focus_wave()
        self.draw()

    def remove_watch(self):
        for path in self.watch.selection():
            self.watched.remove(path)
            self.watch.delete(path)
        if not self.watched:
            self.data_tabs.hide(self.watch.master)

    def focus_source(self):
        source_tab = self.views.tabs()[0]
        try:
            if self.views.tab(source_tab, "state") == "hidden":
                self.views.add(source_tab, text="Source")
        except tk.TclError:
            pass
        self.views.select(source_tab)
        self.source.focus_set()
        self.update_title()

    def focus_wave(self):
        self.views.add(self.wave.master, text="Wave")
        self.views.select(self.wave.master)
        self.update_title()

    def remove_wave(self):
        names = self.wave_selected_names()
        if names:
            for name in names:
                if name in self.selected:
                    self.selected.remove(name)
        elif self.selected:
            self.selected.pop()
        self.draw()

    def resize_wave(self, factor):
        self.zoom = max(1, min(64, self.zoom * factor)) if factor else 1
        self.draw()

    def place_cursor(self, event):
        x = self.wave.canvasx(event.x)
        end = max(self.kernel.now, self.kernel.time_unit_fs)
        self.cursor_time = max(0, min(end, (x - WAVE_MARGIN) / self.wave_scale))
        self.draw()

    def log(self, text):
        self.console.configure(state="normal")
        self.console.insert("end", text)
        self.console.see("end")
        self.console.configure(state="disabled")

    def refresh(self):
        text = self.output.getvalue()
        if len(text) > self.output_offset:
            self.log(text[self.output_offset:])
            self.output_offset = len(text)
        for name in self.objects.get_children():
            signal = self.kernel.design.signal_by_path(name)
            if signal is not None:
                self.objects.item(name, values=(self.display_value(signal), signal.width))
        for name in self.watched:
            signal = self.kernel.design.signal_by_path(name)
            if signal is not None:
                self.watch.item(name, values=(self.display_value(signal),
                                              name.rpartition(".")[0]))
        finished = self.kernel.finished or self.kernel.finish_requested
        if finished:
            state = "Finished"
            state_word = "finished"
        elif self.debug_control.paused:
            state = f"Breakpoint: {self.debug_control.reason}"
            state_word = "stopped"
        elif self.running:
            state = "Running"
            state_word = "running"
        else:
            state = "Paused"
            state_word = "stopped"
        now_text = f"{self.kernel.now / self.kernel.time_unit_fs:g} {self.kernel.design.time_unit}"
        self.time_var.set(now_text)
        self.state_var.set(state_word)
        self.status.set(f"{state} | {now_text}")
        if self.kernel.vcd is not None:
            self.dump_writer = self.kernel.vcd
        self.refresh_assertions()
        try:
            selected_view = self.views.select()
            if selected_view == self.list_frame:
                self.refresh_list()
            elif selected_view == self.memory_frame:
                self.refresh_memory()
            elif selected_view == self.threads_frame:
                self.refresh_threads()
            elif selected_view == self.objects_view_frame:
                self.refresh_objects()
        except tk.TclError:
            pass
        self.draw()
        self.update_title()

    def refresh_assertions(self):
        if not hasattr(self, "assertion_table"):
            return
        self.assertion_table.delete(*self.assertion_table.get_children())
        unit = self.kernel.time_unit_fs
        unit_name = self.kernel.design.time_unit
        records = getattr(self.kernel, "assertion_failure_records", None)
        if records is not None:
            for index, record in enumerate(records):
                time_fs, kind, location, detail = record
                time_text = f"{time_fs / unit:g} {unit_name}"
                self.assertion_table.insert(
                    "", "end", iid=f"fail{index}",
                    values=(time_text, "", "0", location, kind, detail))
        else:
            for index, detail in enumerate(getattr(self.kernel, "assertion_failures", [])):
                match = re.match(r"^(.*):\s*([A-Za-z_]\w*) failed$", str(detail))
                if match:
                    location, kind = match.group(1), match.group(2)
                else:
                    location, kind = "", "assert"
                self.assertion_table.insert(
                    "", "end", iid=f"fail{index}",
                    values=("n/a", "", "0", location, kind, str(detail)))
        self.assertion_summary.delete(*self.assertion_summary.get_children())
        for kind, stats in sorted(self.kernel.assertion_stats.items()):
            status = "Failed" if stats.get("fail", 0) else "Passed"
            self.assertion_summary.insert(
                "", "end", values=(kind, stats.get("pass", 0),
                                   stats.get("fail", 0), status))

    def _history_value_at(self, path: str, time: int) -> str:
        entries = self._ensure_history(path)
        value = entries[0][1] if entries else "x"
        for tick, candidate in entries:
            if tick <= time:
                value = candidate
            else:
                break
        return value

    def refresh_list(self):
        if not hasattr(self, "list_table"):
            return
        paths = [path for path in self.list_signals
                 if self.kernel.design.signal_by_path(path) is not None]
        columns = ["time"] + [f"v{index}" for index in range(len(paths))]
        self.list_table.configure(columns=columns)
        self.list_table.heading("time", text="Time")
        self.list_table.column("time", width=90, stretch=False)
        for index, path in enumerate(paths):
            column = f"v{index}"
            self.list_table.heading(column, text=path)
            self.list_table.column(column, width=110, stretch=True)
        self.list_table.delete(*self.list_table.get_children())
        if not paths:
            return
        histories = {path: self._ensure_history(path) for path in paths}
        times = {0}
        for entries in histories.values():
            for tick, _ in entries:
                if tick <= self.kernel.now:
                    times.add(tick)
        ordered = sorted(times)[-2000:]
        for tick in ordered:
            row = []
            changed = False
            for path in paths:
                entries = histories[path]
                value = entries[0][1] if entries else "x"
                previous = value
                for entry_tick, candidate in entries:
                    if entry_tick <= tick:
                        value = candidate
                    else:
                        break
                if tick > 0 and any(entry_tick == tick for entry_tick, _ in entries):
                    changed = True
                rendered = format_value(value, self.radices.get(path, "binary"))
                row.append(rendered)
            self.list_table.insert("", "end", iid=f"list{tick}",
                                   values=(f"{tick / self.kernel.time_unit_fs:g} "
                                           f"{self.kernel.design.time_unit}", *row),
                                   tags=("changed",) if changed else ())
        self.list_table.tag_configure("changed", foreground="#008000")

    def _wave_value_at(self, name: str, time=None) -> str:
        try:
            entries = self.wave_changes(name)
        except Exception:
            return "?"
        if not entries:
            return "?"
        if time is None:
            return entries[-1][1]
        value = entries[0][1]
        for tick, candidate in entries:
            if tick <= time:
                value = candidate
            else:
                break
        return value

    def format_wave_value(self, name: str, value: str) -> str:
        try:
            return format_value(value, self.radices.get(name, "binary"))
        except Exception:
            return value

    def draw_wave_table(self):
        if not hasattr(self, "wave_table"):
            return
        self.wave_table.delete(*self.wave_table.get_children())
        self.wave_row_names = {}
        group = "Group1"
        group_open = group not in self.collapsed_groups
        self.wave_table.insert("", "end", iid=group, text=group, values=("",),
                               open=group_open, tags=("group",))
        for name in self.selected:
            iid = f"row:{name}"
            self.wave_row_names[iid] = name
            raw = self._wave_value_at(name, self.cursor_time)
            self.wave_table.insert(group, "end", iid=iid, text=self.wave_label(name),
                                   values=(self.format_wave_value(name, raw),))
        self.wave_table.insert("", "end", iid="__new_group__", text="New Group",
                               values=("",), tags=("placeholder",))

    def draw(self):
        self.wave.delete("all")
        try:
            viewport = max(self.wave.winfo_width(), 400)
        except tk.TclError:
            viewport = 400
        width = viewport * self.zoom
        end = max(self.kernel.now, self.kernel.time_unit_fs)
        scale = max(1e-9, (width - 2 * WAVE_MARGIN) / end)
        self.wave_scale = scale
        height = 44 + WAVE_ROW * max(1, len(self.selected))
        self.wave.configure(scrollregion=(0, 0, width, height))
        for tick in range(11):
            x = WAVE_MARGIN + (width - 2 * WAVE_MARGIN) * tick / 10
            self.wave.create_line(x, 24, x, height, fill="#303030")
            self.wave.create_text(x, 10,
                                  text=f"{end * tick / 10 / self.kernel.time_unit_fs:g}",
                                  fill="#c0c0c0", font=("Tahoma", 7))
        self.wave.create_line(WAVE_MARGIN, 24, width - WAVE_MARGIN, 24, fill="#808080")
        for row, name in enumerate(self.selected):
            row_top = 30 + row * WAVE_ROW
            mid = row_top + WAVE_ROW / 2
            self.wave.create_line(WAVE_MARGIN, row_top + WAVE_ROW, width - WAVE_MARGIN,
                                  row_top + WAVE_ROW, fill="#202020")
            try:
                entries = self.wave_changes(name)
            except Exception:
                entries = [(0, "x")]
            for index, (time, value) in enumerate(entries):
                stop = entries[index + 1][0] if index + 1 < len(entries) else end
                x1 = WAVE_MARGIN + time * scale
                x2 = WAVE_MARGIN + stop * scale
                unknown = any(char in value.lower() for char in "xz")
                if len(value) == 1:
                    color = TRACE_RED if unknown else TRACE_GREEN
                    high = value == "1"
                    level = row_top + 5 if high else row_top + WAVE_ROW - 5
                    self.wave.create_line(x1, level, x2, level, fill=color, width=1)
                    if index:
                        self.wave.create_line(x1, row_top + 5, x1,
                                              row_top + WAVE_ROW - 5, fill=color)
                else:
                    if unknown:
                        fill = "#d02020"
                        outline = TRACE_RED
                        text_color = "#ffffff"
                    else:
                        fill = BUS_FILL
                        outline = TRACE_CYAN
                        text_color = "#ffffff"
                    self.wave.create_rectangle(x1, row_top + 5, x2,
                                               row_top + WAVE_ROW - 5,
                                               fill=fill, outline=outline)
                    if x2 - x1 > 30:
                        self.wave.create_text(
                            (x1 + x2) / 2, mid,
                            text=format_value(value, self.radices.get(name, "binary")),
                            fill=text_color, font=("Consolas", 7))
        for name, time in self.markers.points.items():
            x = WAVE_MARGIN + time * scale
            color = "#55aaff" if name == "A" else "#fa77db"
            self.wave.create_line(x, 24, x, height, fill=color, dash=(4, 2),
                                  tags=f"marker_{name}")
            self.wave.create_text(x + 3, 24, text=f"{name}:{time / self.kernel.time_unit_fs:g}",
                                  anchor="nw", fill=color, font=("Tahoma", 7))
        if self.cursor_time is not None:
            x = WAVE_MARGIN + self.cursor_time * scale
            self.wave.create_line(x, 24, x, height, fill="#f7d55e", tags="cursor")
            self.wave.create_text(
                x + 5, 24, anchor="nw",
                text=f"{self.cursor_time / self.kernel.time_unit_fs:g} "
                     f"{self.kernel.design.time_unit}",
                fill="#f7d55e", font=("Tahoma", 7), tags="cursor")
        self.draw_wave_table()

    def run(self):
        if self.running or self.kernel.finished or self.kernel.finish_requested:
            return
        if self.debug_control.paused:
            self.debug_control.resume()
        self.running = True
        self.pump()

    def pump(self):
        self.job = None
        if not self.running:
            return
        try:
            more = self.kernel.advance(self.target, budget=500)
            if self.debug_control.paused:
                self.running = False
                self.target = None
                if self.debug_control.scope and self.hierarchy.exists(self.debug_control.scope):
                    self.hierarchy.selection_set(self.debug_control.scope)
                    self.show_scope()
            if not more:
                self.running = False
                self.target = None
                if self.kernel.finished or self.kernel.finish_requested:
                    self.kernel.close()
            self.refresh()
            if self.running:
                self.job = self.root.after(10, self.pump)
        except Exception as exc:
            self.pause()
            self.log(f"error: {exc}\n")

    def pause(self):
        self.running = False
        if self.job is not None:
            self.root.after_cancel(self.job)
            self.job = None
        self.target = None
        self.refresh()

    def step(self):
        try:
            duration = int(self.step_size.get())
            if duration <= 0:
                raise ValueError("step duration must be a positive integer")
            self.pause()
            self.target = self.kernel.now + duration * self.kernel.time_unit_fs
            self.run()
        except ValueError as exc:
            messagebox.showerror("Step time", str(exc), parent=self.root)

    def step_source(self):
        if self.running or self.kernel.finished:
            return
        self.debug_control.resume(source_step=True)
        self.running = True
        self.pump()

    def restart(self):
        self.pause()
        try:
            compilation = compile_sources(self.compilation.options)
        except Exception as exc:
            self.log(f"restart failed: {exc}\n")
            return
        self.kernel.close()
        self.compilation = compilation
        self.initialize()

    def save_session_dialog(self):
        filename = filedialog.asksaveasfilename(parent=self.root, defaultextension=".json")
        if filename:
            self.execute_text(f"session save {{{filename}}}")

    def load_session_dialog(self):
        filename = filedialog.askopenfilename(parent=self.root)
        if filename:
            self.execute_text(f"session load {{{filename}}}")

    def execute(self, event=None):
        text = self.command.get()
        self.command.delete(0, "end")
        self.execute_text(text)

    def execute_text(self, text, *, allow_source=True, strict=False):
        from .debug_session import parse_command
        self.log(f"> {text}\n")
        self.command_history.insert("end", text)
        self.command_history.see("end")
        try:
            words = parse_command(text, self.root.tk)
            if not words:
                return
            cmd, *args = words
            if cmd in ("run", "step") and len(args) <= 1:
                if args or cmd == "step":
                    self.step_size.set(args[0] if args else "1")
                    self.step()
                else:
                    self.run()
            elif cmd == "stop" and not args:
                self.pause()
            elif cmd == "source-step" and not args:
                self.step_source()
            elif cmd == "break" and len(args) == 2:
                kind, value = args
                if kind == "line":
                    scope = self.hierarchy.selection()[0]
                    file = self.instances[scope].module.loc.file
                    self.debug_control.add_line(file, int(value))
                    self.line_breakpoints = set(self.debug_control.lines)
                elif kind == "signal":
                    self.debug_control.add_signal(value)
                    self.signal_breakpoints = set(self.debug_control.signals)
                elif kind == "time":
                    self.debug_control.add_time(int(value))
                    self.time_breakpoints = set(self.debug_control.times)
                else:
                    raise ValueError("break expects line, signal or time")
                self.log(f"breakpoint added: {kind} {value}\n")
            elif cmd == "where" and not args:
                self.log(f"{self.debug_control.scope} {self.debug_control.location or self.debug_control.reason}\n")
            elif cmd == "marker" and 1 <= len(args) <= 2:
                tick = int(args[1]) * self.kernel.time_unit_fs if len(args) == 2 else None
                self.set_marker(args[0], tick)
            elif cmd == "delta" and not args:
                self.log(f"B - A = {self.markers.delta() / self.kernel.time_unit_fs:g} "
                         f"{self.kernel.design.time_unit}\n")
            elif cmd == "radix" and len(args) == 2:
                self.set_radix(args[0], args[1])
            elif cmd == "find" and len(args) in (2, 3, 4):
                path, kind, *rest = args
                target_path, signed, bit_range = self._resolve_wave_target(path)
                if kind == "value":
                    if not rest:
                        raise ValueError("find value requires a Verilog literal")
                    from .logic import Bits
                    value = str(Bits.parse(rest.pop(0)).resize(self.wave_width(path), signed))
                else:
                    value = None
                if len(rest) > 1:
                    raise ValueError("find expects at most one starting time")
                after = int(rest[0]) * self.kernel.time_unit_fs if rest else (
                    round(self.cursor_time) if self.cursor_time is not None else -1)
                found = find_transition(self.wave_changes(path), after, kind, value)
                if found is None:
                    self.log(f"no matching transition for {path}\n")
                else:
                    self.cursor_time = found
                    self.focus_wave()
                    self.draw()
                    self.log(f"{path} {kind} at {found / self.kernel.time_unit_fs:g} "
                             f"{self.kernel.design.time_unit}\n")
            elif cmd == "expand" and len(args) == 1:
                self.expand_bus(args[0])
            elif cmd == "slice" and len(args) == 2:
                self.add_bus_slice(args[0], args[1])
            elif cmd == "virtual" and len(args) >= 2:
                name = args[0]
                expression = " ".join(args[1:])
                self.add_virtual_wave(name, expression)
                self.log(f"virtual wave added: {name}\n")
            elif cmd in ("deposit", "force") and len(args) == 2:
                self.debug_control.set_signal(cmd, args[0], args[1])
                self.refresh()
            elif cmd == "release" and len(args) == 1:
                self.debug_control.set_signal(cmd, args[0])
                self.refresh()
            elif cmd == "group" and len(args) >= 2:
                operation, name, *paths = args
                if operation == "create" and paths:
                    if name in self.signal_groups:
                        raise ValueError(f"signal group already exists: {name}")
                    for path in paths:
                        if self.kernel.design.signal_by_path(path) is None:
                            raise ValueError(f"unknown signal: {path}")
                    self.signal_groups[name] = list(dict.fromkeys(paths))
                elif operation == "add" and paths and name in self.signal_groups:
                    for path in paths:
                        if self.kernel.design.signal_by_path(path) is None:
                            raise ValueError(f"unknown signal: {path}")
                    self.signal_groups[name] = list(dict.fromkeys([*self.signal_groups[name], *paths]))
                elif operation == "show" and not paths and name in self.signal_groups:
                    self.selected = list(dict.fromkeys([*self.selected, *self.signal_groups[name]]))
                    self.focus_wave()
                    self.draw()
                else:
                    raise ValueError("group create/add NAME SIGNAL... or group show NAME")
            elif cmd == "session" and len(args) == 2:
                from .debug_session import load_session, save_session
                if args[0] == "save":
                    save_session(self, args[1])
                elif args[0] == "load":
                    load_session(self, args[1])
                else:
                    raise ValueError("session expects save or load")
            elif cmd == "memory" and args:
                operation, *rest = args
                if operation == "list" and not rest:
                    memories = self.kernel.design.all_memories
                    if not memories:
                        self.log("no memories in design\n")
                    for memory in memories:
                        lo, hi = sorted((memory.left, memory.right))
                        self.log(f"{memory.path} [{lo}:{hi}] width={memory.width} "
                                 f"size={memory.size}\n")
                elif operation == "show" and len(rest) == 1:
                    memory = self.kernel.design.memory_by_path(rest[0])
                    if memory is None:
                        raise ValueError(f"unknown memory: {rest[0]}")
                    self.show_memory(memory.path)
                    self.log(f"memory view: {memory.path}\n")
                elif operation == "get" and len(rest) == 2:
                    memory = self.kernel.design.memory_by_path(rest[0])
                    if memory is None:
                        raise ValueError(f"unknown memory: {rest[0]}")
                    try:
                        address = int(rest[1])
                    except ValueError as exc:
                        raise ValueError(f"invalid memory address: {rest[1]!r}") from exc
                    if not memory.in_range(address):
                        raise ValueError(f"memory address {address} is out of range")
                    self.log(f"{memory.path}[{address}] = {memory.read(address)}\n")
                elif operation == "set" and len(rest) == 3:
                    self.write_memory_cell(rest[0], rest[1], rest[2])
                else:
                    raise ValueError(
                        "memory expects list | show PATH | get PATH INDEX | set PATH INDEX VALUE")
            elif cmd == "threads" and not args:
                self.refresh_threads()
                if not self.inspect_processes_rows:
                    self.log("no processes yet (run or step to start the kernel)\n")
                for row in self.inspect_processes_rows:
                    wait = f" wait={row['wait']}" if row["wait"] else ""
                    location = f" at {row['location']}" if row["location"] else ""
                    self.log(f"thread {row['id']}: {row['name']} [{row['region']}] "
                             f"partition={row['partition']} state={row['state']}"
                             f"{wait}{location}\n")
            elif cmd == "objects" and not args:
                self.refresh_objects()
                records = list(self.inspect_objects_rows.values())
                if not records:
                    self.log("no reachable class objects\n")
                for record in records:
                    fields = ", ".join(f"{name}={value}"
                                       for name, value in record["fields"].items())
                    self.log(f"object {record['id']}: {record['class_name']} "
                             f"{record['handle']} {{{fields}}}\n")
            elif cmd == "object" and len(args) == 4 and args[0] == "set":
                self.refresh_objects()
                self.write_object_field(args[1], args[2], args[3])
            elif cmd == "source" and len(args) == 1 and allow_source:
                from pathlib import Path
                script = Path(args[0])
                if script.stat().st_size > 65536:
                    raise ValueError("session script exceeds 64 KB")
                lines = script.read_text(encoding="utf-8").splitlines()
                if len(lines) > 1000:
                    raise ValueError("session script exceeds 1000 lines")
                for line in lines:
                    if line.strip() and not line.lstrip().startswith("#"):
                        if parse_command(line, self.root.tk)[:1] in (
                                ["run"], ["step"], ["source-step"], ["restart"]):
                            raise ValueError("simulation-control commands in session scripts are not supported")
                        self.execute_text(line, allow_source=False, strict=True)
            elif cmd == "restart" and not args:
                self.restart()
            elif cmd == "time" and not args:
                self.log(self.status.get() + "\n")
            elif cmd in ("get", "add") and len(args) == 1:
                signal = self.kernel.design.signal_by_path(args[0])
                if signal is None:
                    raise ValueError(f"unknown signal: {args[0]}")
                if cmd == "get":
                    self.log(f"{signal.path} = {signal.value}\n")
                elif signal.path not in self.selected:
                    self.selected.append(signal.path)
                    self.draw()
            else:
                raise ValueError("unsupported command or arguments")
        except (ValueError, OSError, KeyError, TypeError) as exc:
            self.log(f"error: {exc}\n")
            if strict:
                raise

    # ------------------------------------------------------------------ #
    # DVE-style dialogs, context menus and auxiliary views
    # ------------------------------------------------------------------ #
    def _dialog_window(self, title, geometry="440x300"):
        win = tk.Toplevel(self.root)
        win.title(title)
        win.geometry(geometry)
        win.configure(bg=DVE_BG)
        win.option_add("*Font", DVE_FONT)
        return win

    def _report_window(self, title, text, geometry="820x520"):
        win = self._dialog_window(title, geometry)
        footer = tk.Frame(win, bg=DVE_BG)
        footer.pack(side="bottom", fill="x", padx=4, pady=3)
        ttk.Button(footer, text="Close", command=win.destroy).pack(side="right")
        frame = ttk.Frame(win, padding=3)
        frame.pack(fill="both", expand=True)
        box = tk.Text(frame, wrap="none", font=DVE_MONO, bg=PANEL_BG,
                      relief="sunken", bd=1, state="normal")
        yscroll = ttk.Scrollbar(frame, orient="vertical", command=box.yview)
        xscroll = ttk.Scrollbar(frame, orient="horizontal", command=box.xview)
        box.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        yscroll.pack(side="right", fill="y")
        xscroll.pack(side="bottom", fill="x")
        box.pack(side="left", fill="both", expand=True)
        box.insert("1.0", text)
        box.configure(state="disabled")
        return win

    def _selected_signal_paths(self):
        paths = []
        for path in list(self.objects.selection()) + self.wave_selected_names():
            kind = self._parse_wave_name(path)
            if kind[0] == "signal" and self.kernel.design.signal_by_path(path) is not None:
                if path not in paths:
                    paths.append(path)
        if not paths:
            for path in self.selected[:1]:
                kind = self._parse_wave_name(path)
                if kind[0] == "signal" and self.kernel.design.signal_by_path(path) is not None:
                    paths.append(path)
        return paths

    def _redraw_source(self):
        selection = self.hierarchy.selection()
        if selection and selection[0] in self.instances:
            self.render_source(self.instances[selection[0]])

    def _activate_scope(self, scope):
        if scope not in self.instances:
            raise ValueError(f"unknown scope: {scope}")
        if not self.hierarchy.exists(scope):
            self.scope_filter.set("")
            self.filter_hierarchy()
        self.hierarchy.selection_set(scope)
        self.hierarchy.see(scope)
        self.show_scope()

    def apply_toolbar_radix(self):
        radix = self.radix_choice.get().strip().lower()
        if radix == "hexadecimal":
            radix = "hex"
        if radix not in RADICES:
            self.log(f"error: unsupported radix: {radix}\n")
            return
        if not (self.objects.selection() or self.wave_selected_names()):
            self.log("error: select a signal or waveform before applying radix\n")
            return
        self.radix_selected(radix)

    def find_wave_next(self):
        names = self.wave_selected_names()
        if not names:
            name = next((p for p in self.objects.selection()
                         if self.kernel.design.signal_by_path(p) is not None), None)
            if name:
                names = [name]
        if not names:
            self.log("error: select a waveform or signal before searching\n")
            return
        name = names[0]
        kind_text = self.search_kind.get().strip().lower()
        kind = {"any edge": "edge", "edge": "edge", "rise": "rise",
                "fall": "fall", "value": "value"}.get(kind_text, "edge")
        value = self.search_value.get().strip().lower() if kind == "value" else None
        if kind == "value" and not value:
            self.log("error: enter a bit pattern to search\n")
            return
        after = round(self.cursor_time) if self.cursor_time is not None else -1
        try:
            found = find_transition(self.wave_changes(name), after, kind, value)
        except Exception as exc:
            self.log(f"error: {exc}\n")
            return
        if found is None:
            self.log(f"no matching transition for {name}\n")
            return
        self.cursor_time = found
        self.focus_wave()
        self.draw()
        self.log(f"{name} {kind} at {found / self.kernel.time_unit_fs:g} "
                 f"{self.kernel.design.time_unit}\n")

    def recall_history(self, event=None):
        selection = self.command_history.curselection()
        if not selection:
            return
        text = self.command_history.get(selection[0])
        self.command.delete(0, "end")
        self.command.insert(0, text)
        self.command.focus_set()

    def clear_console(self):
        self.console.configure(state="normal")
        self.console.delete("1.0", "end")
        self.console.configure(state="disabled")

    def copy_selection(self):
        text = ""
        try:
            if self.source.tag_ranges("sel"):
                text = self.source.get("sel.first", "sel.last")
        except tk.TclError:
            text = ""
        if not text:
            names = []
            for item in (*self.objects.selection(), *self.wave_selected_names(),
                         *self.hierarchy.selection()):
                if item not in names:
                    names.append(item)
            text = "\n".join(names)
        if not text:
            return
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.log("copied selection to clipboard\n")
        except tk.TclError as exc:
            self.log(f"error: {exc}\n")

    def toggle_console(self):
        if self.console_visible:
            self.console_frame.pack_forget()
        else:
            self.console_frame.pack(side="bottom", fill="x",
                                     before=self.command_bar)
        self.console_visible = not self.console_visible

    def toggle_hierarchy(self):
        if self.hierarchy_visible:
            self.workspace.forget(self.hierarchy_frame)
        else:
            self.workspace.add(self.hierarchy_frame, weight=1)
        self.hierarchy_visible = not self.hierarchy_visible

    def toggle_objects(self):
        if self.objects_visible:
            self.workspace.forget(self.objects_frame)
        else:
            self.workspace.add(self.objects_frame, weight=1)
        self.objects_visible = not self.objects_visible

    def close_current_view(self):
        current = self.views.select()
        source_tab = self.views.tabs()[0]
        if current and current != source_tab:
            self.views.hide(current)
            self.focus_source()
        else:
            self.log("cannot close the primary Source view\n")

    def expand_all(self):
        def expand(item):
            self.hierarchy.item(item, open=True)
            for child in self.hierarchy.get_children(item):
                expand(child)
        for item in self.hierarchy.get_children():
            expand(item)
        self.collapsed_groups.clear()
        self.draw_wave_table()

    def collapse_all(self):
        def collapse(item):
            self.hierarchy.item(item, open=False)
            for child in self.hierarchy.get_children(item):
                collapse(child)
        for item in self.hierarchy.get_children():
            collapse(item)
        self.collapsed_groups.add("Group1")
        self.draw_wave_table()

    def select_all(self):
        rows = self.objects.get_children()
        if rows:
            self.objects.selection_set(rows)

    def show_schematic(self):
        self.views.add(self.schematic_frame, text="Schematic")
        self.views.select(self.schematic_frame)
        self.draw_schematic()
        self.update_title()

    def show_assertions(self):
        self.views.add(self.assertion_frame, text="Assertions")
        self.views.select(self.assertion_frame)
        self.refresh_assertions()
        self.update_title()

    def show_list(self):
        self.views.add(self.list_frame, text="List")
        self.views.select(self.list_frame)
        self.refresh_list()
        self.update_title()

    # ------------------------------------------------------------------ #
    # Memory/MDA and process/class-object inspector views
    # ------------------------------------------------------------------ #
    def refresh_memory_choices(self, preferred=None):
        memories = self.kernel.design.all_memories
        paths = [memory.path for memory in memories]
        self.memory_choices = {memory.path: memory for memory in memories}
        if hasattr(self, "memory_box"):
            self.memory_box.configure(values=paths)
        current = preferred or self.memory_path.get()
        if current not in self.memory_choices:
            current = paths[0] if paths else ""
        self.memory_path.set(current)
        return current

    def _selected_memory(self):
        path = self.memory_path.get()
        memory = self.memory_choices.get(path)
        if memory is None and path:
            memory = self.kernel.design.memory_by_path(path)
        return memory

    def _format_memory_value(self, value, radix=None):
        radix_name = (radix or self.memory_radix_choice.get() or "Binary").lower()
        if radix_name == "hexadecimal":
            radix_name = "hex"
        return format_value(str(value), radix_name)

    def refresh_memory(self):
        if not hasattr(self, "memory_table"):
            return
        self.memory_table.delete(*self.memory_table.get_children())
        if not hasattr(self, "memory_choices") or not self.memory_choices:
            self.refresh_memory_choices()
        memory = self._selected_memory()
        if memory is None:
            return
        lo, hi = sorted((memory.left, memory.right))
        # Bound the rendered window for very large arrays; direct editing is
        # still available by address through write_memory_cell / memory set.
        count = min(hi - lo + 1, 4096)
        for offset in range(count):
            index = lo + offset
            value = memory.read(index)
            self.memory_table.insert(
                "", "end", iid=str(index),
                values=(index, self._format_memory_value(value), memory.width))

    def show_memory(self, path=None):
        self.refresh_memory_choices(preferred=path)
        self.views.add(self.memory_frame, text="Memory")
        self.views.select(self.memory_frame)
        self.refresh_memory()
        self.update_title()

    def write_memory_cell(self, path, index, literal):
        memory = self.kernel.design.memory_by_path(str(path))
        if memory is None:
            raise ValueError(f"unknown memory: {path}")
        try:
            address = int(index)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"invalid memory address: {index!r}") from exc
        if not memory.in_range(address):
            lo, hi = sorted((memory.left, memory.right))
            raise ValueError(
                f"memory address {address} is outside [{lo}:{hi}] for {memory.path}")
        try:
            from .debug_inspect import parse_debug_literal
            value = parse_debug_literal(str(literal), memory.width)
        except ValueError as exc:
            raise ValueError(f"invalid memory value {literal!r}: {exc}") from exc
        memory.write(address, value)
        rendered = memory.read(address)
        if self.memory_path.get() == memory.path:
            self.refresh_memory()
        self.log(f"memory {memory.path}[{address}] = {rendered}\n")
        return rendered

    def refresh_threads(self):
        if not hasattr(self, "threads_table"):
            return
        from .debug_inspect import inspect_processes
        self.inspect_processes_rows = inspect_processes(self.kernel)
        self.threads_table.delete(*self.threads_table.get_children())
        for row in self.inspect_processes_rows:
            self.threads_table.insert(
                "", "end", iid=f"p{row['id']}",
                values=(row["id"], row["name"], row["region"], row["partition"],
                        row["state"], row["wait"], row["location"], row["steps"]))

    def show_threads(self):
        self.views.add(self.threads_frame, text="Threads")
        self.views.select(self.threads_frame)
        self.refresh_threads()
        self.update_title()

    def refresh_objects(self):
        if not hasattr(self, "inspect_objects_tree"):
            return
        from .debug_inspect import inspect_objects
        records = inspect_objects(self.kernel)
        self.inspect_objects_rows = {record["id"]: record for record in records}
        self.object_iids = {}
        self.inspect_objects_tree.delete(*self.inspect_objects_tree.get_children())
        for record in records:
            object_id = record["id"]
            parent = f"obj:{object_id}"
            self.inspect_objects_tree.insert(
                "", "end", iid=parent, text=record["handle"], open=True,
                values=(record["class_name"], "", ""))
            self.object_iids[parent] = (object_id, None)
            for field, value in record["fields"].items():
                child = f"obj:{object_id}:{field}"
                self.inspect_objects_tree.insert(
                    parent, "end", iid=child, text=field,
                    values=("", value, record["field_widths"].get(field, "")))
                self.object_iids[child] = (object_id, field)

    def show_objects(self):
        self.views.add(self.objects_view_frame, text="Objects")
        self.views.select(self.objects_view_frame)
        self.refresh_objects()
        self.update_title()

    def write_object_field(self, object_id, field, literal):
        from .debug_inspect import set_object_field
        record = self.inspect_objects_rows.get(object_id)
        if record is None and isinstance(object_id, str) and object_id.isdigit():
            record = self.inspect_objects_rows.get(int(object_id))
        if record is None:
            # Accept a unique handle match for console/script use.
            matches = [item for item in self.inspect_objects_rows.values()
                       if object_id in item["handles"]]
            if len(matches) == 1:
                record = matches[0]
        if record is None:
            raise ValueError(f"unknown object: {object_id}")
        value = set_object_field(record, str(field), str(literal))
        self.refresh_objects()
        self.log(f"object {record['handle']}.{field} = {value}\n")
        return value

    def edit_memory_cell_dialog(self):
        memory = self._selected_memory()
        if memory is None:
            self.log("error: no memory selected\n")
            return
        selected = self.memory_table.selection()
        default_index = selected[0] if selected else str(min(memory.left, memory.right))
        win = self._dialog_window("Edit Memory Cell", "420x190")
        index_var = tk.StringVar(value=default_index)
        value_var = tk.StringVar(
            value=str(memory.read(int(default_index))) if default_index.lstrip("-").isdigit()
            else "")
        body = ttk.Frame(win, padding=10)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=f"Memory: {memory.path}  [{memory.left}:{memory.right}] "
                             f"width={memory.width}").pack(anchor="w", pady=(0, 6))
        row = ttk.Frame(body)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="Address:").pack(side="left")
        ttk.Entry(row, textvariable=index_var, width=12).pack(side="left", padx=4)
        row = ttk.Frame(body)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="Value:").pack(side="left")
        value_entry = ttk.Entry(row, textvariable=value_var, width=30)
        value_entry.pack(side="left", padx=4)
        status = tk.StringVar(value="")
        ttk.Label(body, textvariable=status).pack(anchor="w", pady=3)

        def apply():
            try:
                self.write_memory_cell(memory.path, index_var.get().strip(),
                                       value_var.get().strip())
                status.set("written")
            except ValueError as exc:
                status.set(f"error: {exc}")
                self.log(f"error: {exc}\n")

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(4, 0))
        ttk.Button(buttons, text="Apply", command=apply).pack(side="right", padx=2)
        ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right", padx=2)
        value_entry.focus_set()
        return win

    def edit_object_field_dialog(self):
        selected = self.inspect_objects_tree.selection()
        object_id = None
        field = None
        if selected:
            object_id, field = self.object_iids.get(selected[0], (None, None))
        if object_id is None:
            records = list(self.inspect_objects_rows.values())
            if not records:
                self.log("error: no class objects are reachable\n")
                return None
            object_id = records[0]["id"]
        record = self.inspect_objects_rows.get(object_id)
        if record is None:
            self.log("error: selected object is no longer available\n")
            return None
        fields = list(record["fields"])
        if field is None and fields:
            field = fields[0]
        win = self._dialog_window("Edit Object Field", "420x200")
        object_var = tk.StringVar(value=str(object_id))
        field_var = tk.StringVar(value=field or "")
        value_var = tk.StringVar(
            value=record["fields"].get(field, "") if field else "")
        body = ttk.Frame(win, padding=10)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=f"Object: {record['handle']} ({record['class_name']})").pack(
            anchor="w", pady=(0, 6))
        row = ttk.Frame(body)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="Object ID:").pack(side="left")
        ttk.Entry(row, textvariable=object_var, width=22).pack(side="left", padx=4)
        row = ttk.Frame(body)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="Field:").pack(side="left")
        ttk.Combobox(row, textvariable=field_var, values=fields,
                     width=20, state="readonly").pack(side="left", padx=4)
        row = ttk.Frame(body)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="Value:").pack(side="left")
        value_entry = ttk.Entry(row, textvariable=value_var, width=30)
        value_entry.pack(side="left", padx=4)
        status = tk.StringVar(value="")
        ttk.Label(body, textvariable=status).pack(anchor="w", pady=3)

        def apply():
            try:
                raw_id = object_var.get().strip()
                resolved = int(raw_id) if raw_id.isdigit() else raw_id
                self.write_object_field(resolved, field_var.get().strip(),
                                        value_var.get().strip())
                status.set("written")
            except ValueError as exc:
                status.set(f"error: {exc}")
                self.log(f"error: {exc}\n")

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(4, 0))
        ttk.Button(buttons, text="Apply", command=apply).pack(side="right", padx=2)
        ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right", padx=2)
        value_entry.focus_set()
        return win

    def draw_schematic(self):
        canvas = self.schematic_canvas
        canvas.delete("all")
        positions = {}
        counters = {}
        boxes = []
        order = []
        for instance in self.kernel.design.instances:
            depth = instance.path.count(".")
            col = counters.get(depth, 0)
            counters[depth] = col + 1
            x1 = 40 + col * 230
            y1 = 44 + depth * 92
            positions[instance.path] = (x1, y1)
            order.append(instance)
        selected_scope = self.hierarchy.selection()[0] if self.hierarchy.selection() else ""
        for instance in order:
            x1, y1 = positions[instance.path]
            x2, y2 = x1 + 172, y1 + 50
            outline = TRACE_GREEN if instance.path == selected_scope else TRACE_CYAN
            canvas.create_rectangle(x1, y1, x2, y2, fill="#1c2430",
                                    outline=outline, width=1)
            canvas.create_text(x1 + 8, y1 + 17, anchor="w",
                               text=instance.name, fill="#ffffff",
                               font=DVE_FONT_BOLD)
            canvas.create_text(x1 + 8, y1 + 35, anchor="w",
                               text=instance.module.name, fill="#9fd8ff",
                               font=DVE_FONT)
            boxes.append((x1, y1, x2, y2, instance.path))
            if instance.parent is not None:
                px1, py1 = positions.get(instance.parent.path, (x1, y1))
                canvas.create_line(px1 + 86, py1 + 50, x1 + 86, y1,
                                   fill=TRACE_GRAY, width=1)
        max_x = max((x2 for x1, y1, x2, y2, path in boxes for x2 in [x2]), default=260)
        max_y = max((y2 for x1, y1, x2, y2, path in boxes), default=120)
        canvas.create_text(12, 14, anchor="w",
                           text=f"Schematic — {self.kernel.design.top.module.name}",
                           fill="#c0c0c0", font=DVE_FONT)
        probe_y = max_y + 30
        if self.selected:
            canvas.create_text(12, probe_y, anchor="w", text="Probed signals:",
                               fill="#c0c0c0", font=DVE_FONT)
            probe_y += 20
            for name in self.selected:
                raw = self._wave_value_at(name, self.cursor_time)
                text = (f"{self.wave_label(name)} = "
                        f"{self.format_wave_value(name, raw)}")
                canvas.create_text(24, probe_y, anchor="w", text=text,
                                   fill=TRACE_GREEN, font=DVE_MONO)
                probe_y += 18
        canvas.configure(scrollregion=(0, 0, max(360, max_x + 40),
                                       max(180, probe_y + 20)))
        self.schematic_hitboxes = boxes

    def schematic_clicked(self, event):
        x = self.schematic_canvas.canvasx(event.x)
        y = self.schematic_canvas.canvasy(event.y)
        for x1, y1, x2, y2, path in getattr(self, "schematic_hitboxes", []):
            if x1 <= x <= x2 and y1 <= y <= y2:
                self._activate_scope(path)
                self.draw_schematic()
                return

    def add_to_list(self):
        paths = self._selected_signal_paths()
        if not paths:
            self.log("error: select a signal before adding to Lists\n")
            return
        for path in paths:
            if path not in self.list_signals:
                self.list_signals.append(path)
        self.show_list()
        self.log(f"added to list: {', '.join(paths)}\n")

    def set_bus_dialog(self):
        win = self._dialog_window("Set Bus", "460x230")
        default_path = next(iter(self._selected_signal_paths()), "")
        path_var = tk.StringVar(value=default_path)
        range_var = tk.StringVar(value="[0:0]")
        body = ttk.Frame(win, padding=10)
        body.pack(fill="both", expand=True)
        row = ttk.Frame(body)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text="Bus signal:").pack(side="left")
        ttk.Entry(row, textvariable=path_var, width=30).pack(side="left", padx=4)
        row = ttk.Frame(body)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text="Bit range:").pack(side="left")
        ttk.Entry(row, textvariable=range_var, width=14).pack(side="left", padx=4)
        ttk.Label(body, text="Range examples: [7:0], [3], [0:3]").pack(anchor="w", pady=3)
        status = tk.StringVar(value="")

        def expand():
            try:
                self.expand_bus(path_var.get().strip())
                status.set("expanded bus")
            except Exception as exc:
                status.set(f"error: {exc}")
                self.log(f"error: {exc}\n")

        def add_slice():
            try:
                self.add_bus_slice(path_var.get().strip(), range_var.get().strip())
                status.set("slice added")
            except Exception as exc:
                status.set(f"error: {exc}")
                self.log(f"error: {exc}\n")

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=8)
        ttk.Button(buttons, text="Expand Bus", command=expand).pack(side="left", padx=2)
        ttk.Button(buttons, text="Add Slice", command=add_slice).pack(side="left", padx=2)
        ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right", padx=2)
        ttk.Label(body, textvariable=status).pack(anchor="w")

    def set_expressions_dialog(self):
        win = self._dialog_window("Set Expressions", "620x420")
        body = ttk.Frame(win, padding=6)
        body.pack(fill="both", expand=True)
        table = ttk.Treeview(body, columns=("name", "expression"), show="headings",
                             height=8, selectmode="browse")
        table.heading("name", text="Name")
        table.heading("expression", text="Expression")
        table.column("name", width=150, stretch=False)
        table.column("expression", width=360, stretch=True)
        table.pack(fill="both", expand=True)

        def populate():
            table.delete(*table.get_children())
            for name in sorted(self.virtual_waves):
                table.insert("", "end", iid=name, values=(name, self.virtual_waves[name]))

        form = ttk.Frame(body)
        form.pack(fill="x", pady=4)
        ttk.Label(form, text="Name:").pack(side="left")
        name_var = tk.StringVar()
        ttk.Entry(form, textvariable=name_var, width=16).pack(side="left", padx=3)
        ttk.Label(form, text="Expression:").pack(side="left")
        expr_var = tk.StringVar()
        ttk.Entry(form, textvariable=expr_var, width=36).pack(side="left", padx=3,
                                                              fill="x", expand=True)
        status = tk.StringVar(value="")

        def add():
            try:
                self.add_virtual_wave(name_var.get().strip(), expr_var.get().strip())
                name_var.set("")
                expr_var.set("")
                status.set("expression added")
                populate()
            except Exception as exc:
                status.set(f"error: {exc}")
                self.log(f"error: {exc}\n")

        def remove():
            selection = table.selection()
            if not selection:
                return
            for name in selection:
                self.virtual_waves.pop(name, None)
                for row in (f"expr:{name}",):
                    if row in self.selected:
                        self.selected.remove(row)
                self.radices.pop(f"expr:{name}", None)
            table.delete(*selection)
            status.set("expression removed")
            self.draw()

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=4)
        ttk.Button(buttons, text="Add", command=add).pack(side="left", padx=2)
        ttk.Button(buttons, text="Remove Selected", command=remove).pack(side="left", padx=2)
        ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right", padx=2)
        ttk.Label(body, textvariable=status).pack(anchor="w")
        populate()

    def create_group_from_selection_dialog(self):
        paths = self._selected_signal_paths()
        if not paths:
            messagebox.showinfo("Create Signal Group", "Select one or more signals first.",
                                parent=self.root)
            return None
        initial = f"Group{len(self.signal_groups) + 1}"
        name = simpledialog.askstring("Create Signal Group", "Group name:",
                                      initialvalue=initial, parent=self.root)
        if not name:
            return None
        name = name.strip()
        if not name:
            return None
        if name in self.signal_groups:
            messagebox.showerror("Create Signal Group",
                                 f"signal group already exists: {name}",
                                 parent=self.root)
            return None
        self.signal_groups[name] = list(dict.fromkeys(paths))
        self.log(f"group created: {name} ({len(paths)} signal(s))\n")
        return name

    def add_to_groups_dialog(self):
        paths = self._selected_signal_paths()
        if not paths:
            messagebox.showinfo("Add to Groups", "Select one or more signals first.",
                                parent=self.root)
            return
        initial = next(iter(self.signal_groups), f"Group{len(self.signal_groups) + 1}")
        name = simpledialog.askstring("Add to Groups",
                                      "Existing group name or a new group name:",
                                      initialvalue=initial, parent=self.root)
        if not name or not name.strip():
            return
        name = name.strip()
        group = self.signal_groups.setdefault(name, [])
        group.extend(path for path in paths if path not in group)
        self.log(f"added {len(paths)} signal(s) to group {name}\n")

    def signal_groups_dialog(self):
        win = self._dialog_window("Signal Groups", "640x420")
        body = ttk.Frame(win, padding=6)
        body.pack(fill="both", expand=True)
        table = ttk.Treeview(body, columns=("members",), show="tree headings",
                             height=10, selectmode="browse")
        table.heading("#0", text="Group")
        table.heading("members", text="Signals")
        table.column("#0", width=150, stretch=False)
        table.column("members", width=430, stretch=True)
        table.pack(fill="both", expand=True)
        status = tk.StringVar(value="")

        def populate():
            table.delete(*table.get_children())
            for name in sorted(self.signal_groups):
                table.insert("", "end", iid=name, text=name,
                             values=(", ".join(self.signal_groups[name]),))

        def new_group():
            if self.create_group_from_selection_dialog():
                populate()

        def add_selected():
            selection = table.selection()
            if not selection:
                status.set("select a group first")
                return
            paths = self._selected_signal_paths()
            if not paths:
                status.set("select one or more signals in the Variables pane")
                return
            name = selection[0]
            group = self.signal_groups.setdefault(name, [])
            group.extend(path for path in paths if path not in group)
            populate()
            table.selection_set(name)
            status.set(f"added to {name}")

        def show_group():
            selection = table.selection()
            if not selection:
                return
            name = selection[0]
            for path in self.signal_groups.get(name, []):
                if path not in self.selected:
                    self.selected.append(path)
            self.focus_wave()
            self.draw()
            status.set(f"showing {name}")

        def delete_group():
            selection = table.selection()
            for name in selection:
                self.signal_groups.pop(name, None)
            populate()
            status.set("group removed")

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=4)
        ttk.Button(buttons, text="New Group...", command=new_group).pack(side="left", padx=2)
        ttk.Button(buttons, text="Add Selected Signals", command=add_selected).pack(
            side="left", padx=2)
        ttk.Button(buttons, text="Show Group", command=show_group).pack(side="left", padx=2)
        ttk.Button(buttons, text="Delete Group", command=delete_group).pack(side="left", padx=2)
        ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right", padx=2)
        ttk.Label(body, textvariable=status).pack(anchor="w")
        populate()

    def set_breakpoint_dialog(self):
        win = self._dialog_window("Set Breakpoint", "500x270")
        body = ttk.Frame(win, padding=10)
        body.pack(fill="both", expand=True)
        kind_var = tk.StringVar(value="line")
        default_file = self.source_file or ""
        file_var = tk.StringVar(value=default_file)
        line_var = tk.StringVar(value="1")
        signal_var = tk.StringVar(
            value=next(iter(self._selected_signal_paths()), ""))
        try:
            insert_line = int(self.source.index("insert").split(".")[0]) - 1
        except (tk.TclError, ValueError):
            insert_line = 1
        line_var.set(str(max(1, insert_line)))
        time_var = tk.StringVar(
            value=str(self.kernel.now // self.kernel.time_unit_fs + 1))
        for value, label in (("line", "Source line breakpoint"),
                             ("signal", "Signal change breakpoint"),
                             ("time", "Simulation time breakpoint")):
            ttk.Radiobutton(body, text=label, value=value,
                            variable=kind_var).pack(anchor="w", pady=1)
        grid = ttk.Frame(body)
        grid.pack(fill="x", pady=4)
        ttk.Label(grid, text="File:").grid(row=0, column=0, sticky="w", pady=1)
        ttk.Entry(grid, textvariable=file_var, width=44).grid(row=0, column=1,
                                                             sticky="ew", pady=1)
        ttk.Label(grid, text="Line:").grid(row=1, column=0, sticky="w", pady=1)
        ttk.Entry(grid, textvariable=line_var, width=10).grid(row=1, column=1,
                                                             sticky="w", pady=1)
        ttk.Label(grid, text="Signal:").grid(row=2, column=0, sticky="w", pady=1)
        ttk.Entry(grid, textvariable=signal_var, width=44).grid(row=2, column=1,
                                                               sticky="ew", pady=1)
        ttk.Label(grid, text="Time (ticks):").grid(row=3, column=0, sticky="w", pady=1)
        ttk.Entry(grid, textvariable=time_var, width=10).grid(row=3, column=1,
                                                             sticky="w", pady=1)
        grid.columnconfigure(1, weight=1)
        status = tk.StringVar(value="")

        def add():
            try:
                kind = kind_var.get()
                if kind == "line":
                    filename = file_var.get().strip()
                    if not filename:
                        raise ValueError("source file is required")
                    line = int(line_var.get())
                    self.debug_control.add_line(filename, line)
                    self.line_breakpoints = set(self.debug_control.lines)
                    self._redraw_source()
                    message = f"breakpoint added: line {filename}:{line}"
                elif kind == "signal":
                    path = signal_var.get().strip()
                    self.debug_control.add_signal(path)
                    self.signal_breakpoints = set(self.debug_control.signals)
                    message = f"breakpoint added: signal {path}"
                else:
                    tick = int(time_var.get())
                    self.debug_control.add_time(tick)
                    self.time_breakpoints = set(self.debug_control.times)
                    message = f"breakpoint added: time {tick}"
                status.set(message)
                self.log(message + "\n")
            except Exception as exc:
                status.set(f"error: {exc}")
                self.log(f"error: {exc}\n")

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=4)
        ttk.Button(buttons, text="Add Breakpoint", command=add).pack(side="left", padx=2)
        ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right", padx=2)
        ttk.Label(body, textvariable=status).pack(anchor="w")

    def breakpoints_dialog(self):
        win = self._dialog_window("Breakpoints", "620x380")
        body = ttk.Frame(win, padding=6)
        body.pack(fill="both", expand=True)
        table = ttk.Treeview(body, columns=("type", "location"), show="headings",
                             height=11, selectmode="extended")
        table.heading("type", text="Type")
        table.heading("location", text="Location")
        table.column("type", width=80, stretch=False)
        table.column("location", width=490, stretch=True)
        table.pack(fill="both", expand=True)
        mapping = {}
        status = tk.StringVar(value="")
        unit = self.kernel.time_unit_fs

        def populate():
            table.delete(*table.get_children())
            mapping.clear()
            for filename, line in sorted(self.debug_control.lines):
                iid = f"line:{len(mapping)}"
                mapping[iid] = ("line", filename, line)
                table.insert("", "end", iid=iid,
                             values=("Line", f"{Path(filename).name}:{line}  ({filename})"))
            for path in sorted(self.debug_control.signals):
                iid = f"signal:{len(mapping)}"
                mapping[iid] = ("signal", path)
                table.insert("", "end", iid=iid, values=("Signal", path))
            for tick in sorted(self.debug_control.times):
                iid = f"time:{len(mapping)}"
                mapping[iid] = ("time", tick)
                display = tick
                if tick * unit >= self.kernel.now:
                    display = f"{tick * unit / unit:g} {self.kernel.design.time_unit}"
                table.insert("", "end", iid=iid,
                             values=("Time", f"{tick} ticks ({display})"))

        def delete_selected():
            changed_lines = False
            for iid in table.selection():
                item = mapping.get(iid)
                if item is None:
                    continue
                if item[0] == "line":
                    self.debug_control.lines.discard((item[1], item[2]))
                    changed_lines = True
                elif item[0] == "signal":
                    self.debug_control.signals.discard(item[1])
                elif item[0] == "time":
                    self.debug_control.times.discard(item[1])
            self.line_breakpoints = set(self.debug_control.lines)
            self.signal_breakpoints = set(self.debug_control.signals)
            self.time_breakpoints = set(self.debug_control.times)
            if changed_lines:
                self._redraw_source()
            populate()
            status.set("selected breakpoints removed")

        def delete_all():
            self.delete_all_breakpoints()
            populate()
            status.set("all breakpoints removed")

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=4)
        ttk.Button(buttons, text="Delete Selected", command=delete_selected).pack(
            side="left", padx=2)
        ttk.Button(buttons, text="Delete All", command=delete_all).pack(side="left", padx=2)
        ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right", padx=2)
        ttk.Label(body, textvariable=status).pack(anchor="w")
        populate()

    def delete_all_breakpoints(self):
        self.debug_control.lines.clear()
        self.debug_control.signals.clear()
        self.debug_control.times.clear()
        self.line_breakpoints.clear()
        self.signal_breakpoints.clear()
        self.time_breakpoints.clear()
        self._redraw_source()
        self.log("all breakpoints deleted\n")

    def force_dialog(self, operation):
        title = {"force": "Force Value", "deposit": "Deposit Value",
                 "release": "Release Value"}.get(operation, "Force Value")
        win = self._dialog_window(title, "480x200")
        body = ttk.Frame(win, padding=10)
        body.pack(fill="both", expand=True)
        path_var = tk.StringVar(
            value=", ".join(self._selected_signal_paths()))
        value_var = tk.StringVar(value="0")
        row = ttk.Frame(body)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text="Signal:").pack(side="left")
        ttk.Entry(row, textvariable=path_var, width=40).pack(side="left", padx=4,
                                                                fill="x", expand=True)
        row = ttk.Frame(body)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text="Value:").pack(side="left")
        value_entry = ttk.Entry(row, textvariable=value_var, width=24)
        value_entry.pack(side="left", padx=4)
        if operation == "release":
            value_entry.configure(state="disabled")
        ttk.Label(body, text="Multiple signals may be separated by commas.").pack(anchor="w")
        status = tk.StringVar(value="")

        def apply():
            targets = [part.strip() for part in re.split(r"[,\s]+", path_var.get())
                       if part.strip()]
            if not targets:
                status.set("error: enter a signal path")
                return
            try:
                literal = value_var.get().strip()
                if operation != "release" and not literal:
                    raise ValueError("value is required")
                for path in targets:
                    self.debug_control.set_signal(
                        operation, path, literal if operation != "release" else None)
                self.refresh()
                message = f"{operation}: {', '.join(targets)}"
                if operation != "release":
                    message += f" = {literal}"
                self.log(message + "\n")
                status.set(message)
            except Exception as exc:
                status.set(f"error: {exc}")
                self.log(f"error: {exc}\n")

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=4)
        ttk.Button(buttons, text="Apply", command=apply).pack(side="left", padx=2)
        ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right", padx=2)
        ttk.Label(body, textvariable=status).pack(anchor="w")

    def add_dump_dialog(self):
        path = filedialog.asksaveasfilename(
            parent=self.root, title="Start VCD Dump", defaultextension=".vcd",
            filetypes=[("VCD waveform", "*.vcd"), ("All files", "*.*")])
        if not path:
            return
        if Path(path).suffix.lower() in (".vpd", ".fsdb", ".fst"):
            messagebox.showerror(
                "Start VCD Dump",
                "Native VPD/FSDB/FST dump output is not implemented; use a .vcd path.",
                parent=self.root)
            return
        if self.kernel.vcd is not None:
            self.stop_dump()
        if self.kernel.started:
            from .vcd import VCDWriter
            try:
                writer = VCDWriter(path, self.kernel.design, self.kernel.time_unit_fs)
                writer.dump_header()
                writer.dump_values(self.kernel.now, self.kernel.design.all_signals)
            except Exception as exc:
                messagebox.showerror("Start VCD Dump", str(exc), parent=self.root)
                return
            self.kernel.vcd = writer
            self.dump_writer = writer
            self.options["vcd"] = path
            self.kernel.options["vcd"] = path
            self.log(f"VCD dump started: {path}\n")
        else:
            self.options["vcd"] = path
            self.kernel.options["vcd"] = path
            self.dump_writer = None
            self.log(f"VCD dump configured: {path}\n")

    def stop_dump(self):
        if self.kernel.vcd is None and not self.options.get("vcd"):
            self.log("no VCD dump is active\n")
            return
        if self.kernel.vcd is not None:
            try:
                self.kernel.vcd.close()
            except Exception as exc:
                self.log(f"error closing VCD dump: {exc}\n")
            self.kernel.vcd = None
        self.dump_writer = None
        self.options.pop("vcd", None)
        self.kernel.options.pop("vcd", None)
        self.log("VCD dump stopped\n")

    def simulator_setup_dialog(self):
        win = self._dialog_window("Simulator Setup", "600x430")
        body = ttk.Frame(win, padding=6)
        body.pack(fill="both", expand=True)
        tabs = ttk.Notebook(body)
        tabs.pack(fill="both", expand=True)
        design_tab = ttk.Frame(tabs, padding=6)
        tabs.add(design_tab, text="Design")
        ttk.Label(design_tab, text="Top module:").pack(anchor="w")
        top_entry = ttk.Entry(design_tab, width=40)
        top_entry.insert(0, self.kernel.design.top.module.name)
        top_entry.configure(state="readonly")
        top_entry.pack(fill="x", pady=2)
        ttk.Label(design_tab, text="Source files:").pack(anchor="w", pady=(8, 2))
        files_box = tk.Listbox(design_tab, height=10, font=DVE_MONO, bg=PANEL_BG,
                               relief="sunken")
        files_box.pack(fill="both", expand=True)
        for filename in self.compilation.raw_sources:
            files_box.insert("end", str(filename))
        sim_tab = ttk.Frame(tabs, padding=6)
        tabs.add(sim_tab, text="Simulation")
        grid = ttk.Frame(sim_tab)
        grid.pack(fill="x")
        max_time_var = tk.StringVar(
            value="" if self.options.get("max_time") is None else str(self.options["max_time"]))
        seed_var = tk.StringVar(value=str(self.options.get("seed", 1)))
        xprop_var = tk.StringVar(value=str(self.options.get("xprop", "vmerge")))
        vcd_var = tk.StringVar(value=str(self.options.get("vcd") or ""))
        assert_var = tk.BooleanVar(value=bool(self.options.get("assert_exit", False)))
        rows = (("Max time (0 = unlimited):", max_time_var),
                ("Random seed:", seed_var))
        for index, (label, variable) in enumerate(rows):
            ttk.Label(grid, text=label).grid(row=index, column=0, sticky="w", pady=2)
            ttk.Entry(grid, textvariable=variable, width=18).grid(row=index, column=1,
                                                                  sticky="w", padx=4, pady=2)
        ttk.Label(grid, text="X propagation:").grid(row=2, column=0, sticky="w", pady=2)
        ttk.Combobox(grid, textvariable=xprop_var,
                     values=("vmerge", "tmerge", "xmerge"), width=14,
                     state="readonly").grid(row=2, column=1, sticky="w", padx=4, pady=2)
        ttk.Label(grid, text="VCD dump file:").grid(row=3, column=0, sticky="w", pady=2)
        vcd_row = ttk.Frame(grid)
        vcd_row.grid(row=3, column=1, sticky="ew", padx=4, pady=2)
        ttk.Entry(vcd_row, textvariable=vcd_var, width=32).pack(side="left", fill="x",
                                                               expand=True)

        def browse_vcd():
            path = filedialog.asksaveasfilename(
                parent=win, title="Select VCD dump file", defaultextension=".vcd",
                filetypes=[("VCD waveform", "*.vcd"), ("All files", "*.*")])
            if path:
                vcd_var.set(path)

        ttk.Button(vcd_row, text="...", width=3, command=browse_vcd).pack(side="left", padx=2)
        ttk.Checkbutton(sim_tab, text="Exit with non-zero status on assertion failure",
                        variable=assert_var).pack(anchor="w", pady=8)
        ttk.Label(sim_tab,
                  text="Changes apply on the next Restart (new kernel).").pack(anchor="w")
        status = tk.StringVar(value="")

        def apply():
            try:
                updated = dict(self.options)
                raw_max = max_time_var.get().strip()
                if raw_max:
                    max_value = float(raw_max)
                    if max_value < 0:
                        raise ValueError("max time must not be negative")
                    if max_value == 0:
                        updated.pop("max_time", None)
                    else:
                        updated["max_time"] = max_value
                else:
                    updated.pop("max_time", None)
                updated["seed"] = int(seed_var.get().strip())
                updated["xprop"] = xprop_var.get().strip()
                if updated["xprop"] not in ("vmerge", "tmerge", "xmerge"):
                    raise ValueError("unsupported xprop mode")
                vcd_path = vcd_var.get().strip()
                if vcd_path:
                    updated["vcd"] = vcd_path
                else:
                    updated.pop("vcd", None)
                if assert_var.get():
                    updated["assert_exit"] = True
                else:
                    updated.pop("assert_exit", None)
                self.options = updated
                status.set("setup updated; restart simulation to apply")
                self.log("simulator setup updated; restart to apply\n")
            except Exception as exc:
                status.set(f"error: {exc}")
                self.log(f"error: {exc}\n")

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(6, 0))
        ttk.Button(buttons, text="OK", command=apply).pack(side="left", padx=2)
        ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right", padx=2)
        ttk.Label(body, textvariable=status).pack(anchor="w")

    def compare_dialog(self):
        win = self._dialog_window("Compare Waveforms", "620x260")
        body = ttk.Frame(win, padding=10)
        body.pack(fill="both", expand=True)
        ref_var = tk.StringVar()
        actual_var = tk.StringVar()
        signals_var = tk.StringVar()

        def add_row(label, variable, title):
            row = ttk.Frame(body)
            row.pack(fill="x", pady=3)
            ttk.Label(row, text=label, width=13).pack(side="left")
            ttk.Entry(row, textvariable=variable).pack(side="left", fill="x",
                                                        expand=True, padx=3)

            def browse():
                path = filedialog.askopenfilename(
                    parent=win, title=title,
                    filetypes=[("VCD waveform", "*.vcd"), ("All files", "*.*")])
                if path:
                    variable.set(path)

            ttk.Button(row, text="...", width=3, command=browse).pack(side="left")

        add_row("Reference VCD:", ref_var, "Select reference VCD")
        add_row("Actual VCD:", actual_var, "Select actual VCD")
        add_row("Signals:", signals_var, "")
        ttk.Label(body, text="Signals: optional comma-separated list (blank compares all common).").pack(
            anchor="w")
        status = tk.StringVar(value="")

        def run_compare():
            ref_path = ref_var.get().strip()
            actual_path = actual_var.get().strip()
            if not ref_path or not actual_path:
                status.set("error: select both reference and actual VCD files")
                return
            try:
                from .waveform import (compare_wave_databases,
                                       format_compare_report, read_vcd)
                names = [item.strip() for item in signals_var.get().split(",")
                         if item.strip()] or None
                report = compare_wave_databases(
                    read_vcd(ref_path), read_vcd(actual_path), signals=names,
                    ref_path=ref_path, actual_path=actual_path)
                text = format_compare_report(report)
                self._report_window("Waveform Compare Report", text,
                                    "900x540")
                status.set("compare complete: " +
                           ("MATCH" if report.ok else
                            f"{len(report.differences)} difference(s)"))
            except Exception as exc:
                status.set(f"error: {exc}")
                self.log(f"error: {exc}\n")

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=8)
        ttk.Button(buttons, text="Compare", command=run_compare).pack(side="left", padx=2)
        ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right", padx=2)
        ttk.Label(body, textvariable=status).pack(anchor="w")

    def _search_match(self, query, text):
        query = query.casefold()
        text = text.casefold()
        if any(char in query for char in "*?["):
            return fnmatch.fnmatchcase(text, query)
        return query in text

    def open_search_dialog(self):
        win = self._dialog_window("Search for Signals/Instances",
                                  "680x460")
        body = ttk.Frame(win, padding=6)
        body.pack(fill="both", expand=True)
        top = ttk.Frame(body)
        top.pack(fill="x")
        target_var = tk.StringVar(value="Signals")
        pattern_var = tk.StringVar(value="*")
        scope_var = tk.StringVar()
        case_var = tk.BooleanVar(value=False)
        ttk.Label(top, text="Search:").pack(side="left")
        ttk.Combobox(top, textvariable=target_var, values=("Signals", "Instances"),
                     width=10, state="readonly").pack(side="left", padx=2)
        pattern_entry = ttk.Entry(top, textvariable=pattern_var, width=22)
        pattern_entry.pack(side="left", padx=2)
        ttk.Label(top, text="Scope:").pack(side="left", padx=(6, 1))
        ttk.Entry(top, textvariable=scope_var, width=16).pack(side="left", padx=2)
        second = ttk.Frame(body)
        second.pack(fill="x", pady=3)
        ttk.Checkbutton(second, text="Case sensitive",
                        variable=case_var).pack(side="left")
        ttk.Label(second, text="Wildcards: * ? [..] or substring").pack(side="left",
                                                                     padx=8)
        results = ttk.Treeview(body, columns=("kind", "path", "scope"),
                               show="headings", selectmode="extended", height=12)
        results.heading("kind", text="Type")
        results.heading("path", text="Name")
        results.heading("scope", text="Scope")
        results.column("kind", width=120, stretch=False)
        results.column("path", width=300, stretch=True)
        results.column("scope", width=180, stretch=False)
        results.pack(fill="both", expand=True)
        store = {}

        def match(query, text):
            if case_var.get():
                if any(char in query for char in "*?["):
                    return fnmatch.fnmatchcase(text, query)
                return query in text
            return self._search_match(query, text)

        def run_search(event=None):
            results.delete(*results.get_children())
            store.clear()
            query = pattern_var.get().strip() or "*"
            prefix = scope_var.get().strip()
            if target_var.get() == "Signals":
                candidates = self.kernel.design.all_signals
                for signal in candidates:
                    path = signal.path
                    if prefix and not (path == prefix or path.startswith(prefix + ".")):
                        continue
                    if not (match(query, path) or match(query, signal.name)):
                        continue
                    iid = f"r{len(store)}"
                    store[iid] = ("signal", path)
                    results.insert("", "end", iid=iid,
                                   values=(f"Signal ({signal.width})", path,
                                           path.rpartition(".")[0]))
            else:
                for instance in self.kernel.design.instances:
                    path = instance.path
                    if prefix and not (path == prefix or path.startswith(prefix + ".")):
                        continue
                    if not (match(query, path) or match(query, instance.name) or
                            match(query, instance.module.name)):
                        continue
                    iid = f"r{len(store)}"
                    store[iid] = ("instance", path)
                    results.insert("", "end", iid=iid,
                                   values=(f"Instance ({instance.module.name})", path,
                                           path.rpartition(".")[0]))
            status.set(f"{len(store)} match(es)")

        def selected_items():
            return [store[iid] for iid in results.selection() if iid in store]

        def select_scope():
            items = selected_items()
            if not items:
                return
            kind, path = items[0]
            scope = path if kind == "instance" else path.rpartition(".")[0]
            try:
                self._activate_scope(scope)
                status.set(f"scope selected: {scope}")
            except Exception as exc:
                status.set(f"error: {exc}")

        def add_waves():
            changed = False
            for kind, path in selected_items():
                if kind == "signal":
                    if path not in self.selected:
                        self.selected.append(path)
                        changed = True
                else:
                    instance = self.instances.get(path)
                    if instance is not None:
                        for signal in instance.signals.values():
                            if signal.path not in self.selected:
                                self.selected.append(signal.path)
                                changed = True
            if changed:
                self.focus_wave()
                self.draw()
            status.set("added to waves" if changed else "no signal results selected")

        def add_list():
            paths = [path for kind, path in selected_items() if kind == "signal"]
            if not paths:
                status.set("select signal results first")
                return
            for path in paths:
                if path not in self.list_signals:
                    self.list_signals.append(path)
            self.show_list()
            status.set(f"added {len(paths)} signal(s) to list")

        def add_watch():
            paths = [path for kind, path in selected_items() if kind == "signal"]
            if not paths:
                status.set("select signal results first")
                return
            for path in paths:
                if path not in self.watched:
                    self.watched.append(path)
                    self.insert_watch(path)
            if self.watched:
                self.data_tabs.add(self.watch.master, text="Watch")
                self.data_tabs.select(self.watch.master)
            status.set(f"added {len(paths)} signal(s) to watches")

        def activate_result(event=None):
            items = selected_items()
            if not items:
                return
            kind, path = items[0]
            if kind == "signal":
                if path not in self.selected:
                    self.selected.append(path)
                self.focus_wave()
                self.draw()
                scope = path.rpartition(".")[0]
                if scope in self.instances:
                    self._activate_scope(scope)
                    self.focus_wave()
            else:
                self._activate_scope(path)

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=4)
        ttk.Button(buttons, text="Search", command=run_search).pack(side="left", padx=2)
        ttk.Button(buttons, text="Select Scope", command=select_scope).pack(side="left", padx=2)
        ttk.Button(buttons, text="Add to Waves", command=add_waves).pack(side="left", padx=2)
        ttk.Button(buttons, text="Add to Lists", command=add_list).pack(side="left", padx=2)
        ttk.Button(buttons, text="Add to Watches", command=add_watch).pack(side="left", padx=2)
        ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right", padx=2)
        status = tk.StringVar(value="")
        ttk.Label(body, textvariable=status).pack(anchor="w")
        pattern_entry.bind("<Return>", run_search)
        results.bind("<Double-1>", activate_result)
        run_search()

    def open_database_dialog(self):
        path = filedialog.askopenfilename(
            parent=self.root, title="Open Database",
            filetypes=[("VCD waveform", "*.vcd"), ("All files", "*.*")])
        if not path:
            return
        try:
            win = tk.Toplevel(self.root)
            win.title(f"DVE - Waveform - {Path(path).name}")
            win.geometry("1040x680")
            WaveViewer(win, path)
            self.child_windows.append(win)
            self.log(f"opened waveform database: {path}\n")
        except Exception as exc:
            messagebox.showerror("Open Database", str(exc), parent=self.root)

    def open_file_dialog(self):
        path = filedialog.askopenfilename(
            parent=self.root, title="Open File",
            filetypes=[("Verilog / SystemVerilog", "*.sv *.v"),
                       ("VCD waveform", "*.vcd"), ("All files", "*.*")])
        if not path:
            return
        if Path(path).suffix.lower() == ".vcd":
            try:
                win = tk.Toplevel(self.root)
                win.title(f"DVE - Waveform - {Path(path).name}")
                win.geometry("1040x680")
                WaveViewer(win, path)
                self.child_windows.append(win)
            except Exception as exc:
                messagebox.showerror("Open File", str(exc), parent=self.root)
            return
        try:
            content = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            messagebox.showerror("Open File", str(exc), parent=self.root)
            return
        win = self._dialog_window(f"DVE - File - {Path(path).name}", "900x640")
        footer = tk.Frame(win, bg=DVE_BG)
        footer.pack(side="bottom", fill="x", padx=4, pady=3)
        ttk.Button(footer, text="Close", command=win.destroy).pack(side="right")
        frame = ttk.Frame(win, padding=3)
        frame.pack(fill="both", expand=True)
        box = tk.Text(frame, wrap="none", font=DVE_MONO, bg=PANEL_BG,
                      relief="sunken", bd=1)
        yscroll = ttk.Scrollbar(frame, orient="vertical", command=box.yview)
        xscroll = ttk.Scrollbar(frame, orient="horizontal", command=box.xview)
        box.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        yscroll.pack(side="right", fill="y")
        xscroll.pack(side="bottom", fill="x")
        box.pack(side="left", fill="both", expand=True)
        for number, line in enumerate(content.splitlines(), 1):
            box.insert("end", f"{number:5}  {line}\n")
        box.configure(state="disabled")

    def execute_script_dialog(self):
        path = filedialog.askopenfilename(
            parent=self.root, title="Execute Tcl Script",
            filetypes=[("Tcl script", "*.tcl *.do"), ("All files", "*.*")])
        if not path:
            return
        if "}" in path or "{" in path:
            self.log("error: script path may not contain braces\n")
            return
        self.execute_text(f"source {{{path}}}")

    def save_current_view_dialog(self):
        filename = filedialog.asksaveasfilename(
            parent=self.root, title="Save Current View",
            defaultextension=".json", initialfile="wave_view.json",
            filetypes=[("SV Studio view", "*.json"), ("All files", "*.*")])
        if not filename:
            return
        data = {
            "format": "svstudio-dve-view-v1",
            "time_ticks": self.kernel.now // self.kernel.time_unit_fs,
            "time_unit": self.kernel.design.time_unit,
            "cursor_time": self.cursor_time,
            "zoom": self.zoom,
            "signals": list(self.selected),
            "markers": dict(self.markers.points),
            "radices": dict(self.radices),
            "groups": dict(self.signal_groups),
            "virtual_waves": dict(self.virtual_waves),
        }
        try:
            Path(filename).write_text(json.dumps(data, indent=2) + "\n",
                                      encoding="utf-8")
            self.log(f"saved current view: {filename}\n")
        except OSError as exc:
            messagebox.showerror("Save Current View", str(exc), parent=self.root)

    def _ast_nodes(self, node):
        from dataclasses import fields, is_dataclass
        if is_dataclass(node):
            yield node
            for field in fields(node):
                yield from self._ast_nodes(getattr(node, field.name))
        elif isinstance(node, (list, tuple)):
            for item in node:
                yield from self._ast_nodes(item)
        else:
            yield node

    def _target_base_name(self, node):
        from . import ast as A
        while isinstance(node, (A.Select, A.Slice)):
            node = node.base
        return node.name if isinstance(node, A.Identifier) else None

    def trace_selected(self, kind):
        from . import ast as A
        paths = self._selected_signal_paths()
        if not paths:
            self.log("error: select a signal before tracing\n")
            return
        target_path = paths[0]
        traced = []
        seen = set()

        def resolve(instance, name):
            if not name:
                return None
            candidates = []
            if "." in name:
                candidates.append(f"{instance.path}.{name}")
                candidates.append(name)
            else:
                candidates.append(f"{instance.path}.{name}" if instance.path else name)
                candidates.append(name)
            for candidate in candidates:
                if self.kernel.design.signal_by_path(candidate) is not None:
                    return candidate
            return None

        def add(relation, path, where, detail="continuous assign"):
            if path is None or path == target_path:
                return
            key = (relation, path, where)
            if key in seen:
                return
            seen.add(key)
            traced.append((relation, path, where, detail))

        def inspect(instance, target, value, where, detail):
            target_name = self._target_base_name(target)
            target_path = resolve(instance, target_name)
            ids = [node.name for node in self._ast_nodes(value)
                   if isinstance(node, A.Identifier)]
            rhs_paths = [resolve(instance, name) for name in ids]
            rhs_paths = [path for path in rhs_paths if path is not None]
            if kind in ("drivers", "change") and target_path == paths_target:
                for path in rhs_paths:
                    add("driver", path, where, detail)
            if kind in ("loads", "change"):
                if paths_target in rhs_paths and target_path is not None:
                    add("load", target_path, where, detail)

        for selected_path in paths:
            paths_target = selected_path
            for instance in self.kernel.design.instances:
                for assign in instance.continuous_assigns:
                    where = str(assign.loc) if getattr(assign, "loc", None) else instance.path
                    inspect(instance, assign.target, assign.value, where, "continuous assign")
                for block in instance.procedural_blocks:
                    for node in self._ast_nodes(block.body):
                        if isinstance(node, A.Assign):
                            where = str(node.loc) if getattr(node, "loc", None) else (
                                f"{instance.path} {block.kind}")
                            inspect(instance, node.target, node.value, where,
                                    f"{block.kind} block")
                        elif isinstance(node, A.ForceStmt):
                            where = str(node.loc) if getattr(node, "loc", None) else instance.path
                            inspect(instance, node.target, node.value, where, "force")
        title_kind = {"drivers": "Drivers", "loads": "Loads", "change": "Value Change"}
        title = f"Trace {title_kind.get(kind, kind)} — {', '.join(paths)}"
        if not traced:
            text = f"No traced {title_kind.get(kind, kind).lower()} found for: " + \
                   ", ".join(paths) + "\n"
            self.log(f"no traced {kind} for {', '.join(paths)}\n")
        else:
            lines = [title, ""]
            for relation, path, where, detail in traced:
                lines.append(f"{relation:6}  {path}  <- {detail}  @ {where}")
            text = "\n".join(lines) + "\n"
            self.log(f"trace {kind}: {len(traced)} reference(s) for {', '.join(paths)}\n")
        window = self._dialog_window(title, "760x400")
        table = ttk.Treeview(window, columns=("relation", "signal", "detail", "where"),
                             show="headings", selectmode="browse")
        for column, label, width in (("relation", "Relation", 70),
                                     ("signal", "Signal", 210),
                                     ("detail", "Kind", 120),
                                     ("where", "Source", 320)):
            table.heading(column, text=label)
            table.column(column, width=width, stretch=(column in ("signal", "where")))
        table.pack(fill="both", expand=True, padx=4, pady=4)
        for relation, path, where, detail in traced:
            table.insert("", "end", values=(relation, path, detail, where))
        if not traced:
            table.insert("", "end", values=("", f"none for {', '.join(paths)}", "", ""))
        ttk.Button(window, text="Close", command=window.destroy).pack(
            anchor="e", padx=4, pady=(0, 4))

    def show_hierarchy_menu(self, event):
        row = self.hierarchy.identify_row(event.y)
        if row and row not in self.hierarchy.selection():
            self.hierarchy.selection_set(row)
            self.show_scope()
        if row:
            self.hierarchy_menu.tk_popup(event.x_root, event.y_root)
            self.hierarchy_menu.grab_release()

    def show_wave_menu(self, event):
        self.wave_menu.tk_popup(event.x_root, event.y_root)
        self.wave_menu.grab_release()

    def show_wave_table_menu(self, event):
        row = self.wave_table.identify_row(event.y)
        if row and row not in self.wave_table.selection():
            self.wave_table.selection_set(row)
        self.wave_table_menu.tk_popup(event.x_root, event.y_root)
        self.wave_table_menu.grab_release()

    def wave_table_double_click(self, event):
        row = self.wave_table.identify_row(event.y)
        if not row:
            return
        if row in ("Group1", "New Group", "__new_group__"):
            if row == "Group1":
                if row in self.collapsed_groups:
                    self.collapsed_groups.discard(row)
                else:
                    self.collapsed_groups.add(row)
                self.draw_wave_table()
            else:
                self.create_group_from_selection_dialog()
            return
        name = self.wave_row_names.get(row, row)
        kind = self._parse_wave_name(name)
        if kind[0] == "signal":
            scope = name.rpartition(".")[0]
            if scope in self.instances:
                self._activate_scope(scope)
        elif kind[0] == "slice":
            scope = kind[1].rpartition(".")[0]
            if scope in self.instances:
                self._activate_scope(scope)

    def show_help_dialog(self):
        text = (
            "SV Studio — DVE-style native debugger\n\n"
            "Menus\n"
            "  File     Open Database, Open File, session save/load, view save,\n"
            "           Tcl script execution, close view, exit.\n"
            "  Edit     Search signals/instances, find hierarchy, copy, clear log.\n"
            "  View     Wave zoom, show/hide panes, refresh.\n"
            "  Simulator  Setup, restart, run, stop, step time/source, breakpoints,\n"
            "           force/deposit/release, VCD dump.\n"
            "  Signal   Add to waves/lists/groups/watches, radix, bus slices,\n"
            "           expressions, compare, breakpoints, force.\n"
            "  Scope    Hierarchy filter, expand/collapse, scope waves, source,\n"
            "           schematic, search.\n"
            "  Trace    Drivers, loads and value-change references (conservative\n"
            "           native subset using design assigns and statements).\n"
            "  Window   Source, Wave, Schematic, Assertions, List, Memory,\n"
            "           Threads, Objects, pane toggles.\n"
            "  Help     This help and About.\n\n"
            "Console commands\n"
            "  run, step [N], source-step, stop, restart\n"
            "  break line|signal|time VALUE, where\n"
            "  marker A|B [TIME], delta, time\n"
            "  radix NAME binary|hex|octal|unsigned|signed\n"
            "  find NAME edge|rise|fall|value VALUE [AFTER]\n"
            "  expand SIGNAL, slice SIGNAL [msb:lsb], virtual NAME EXPR\n"
            "  group create|add|show NAME SIGNAL..., force/deposit/release\n"
            "  session save|load FILE, source FILE, get/add SIGNAL\n"
            "  memory list|show PATH|get PATH INDEX|set PATH INDEX VALUE\n"
            "  threads, objects, object set ID FIELD VALUE\n\n"
            "Notes\n"
            "  This is a native Tk DVE-style UI, not a pixel-exact or complete\n"
            "  Synopsys DVE replica. VPD/FSDB/FST dump and true Tcl/UCLI command\n"
            "  execution are not implemented; VCD is the supported waveform dump.\n"
        )
        self._report_window("DVE Help — SV Studio Native Debugger", text, "780x620")

    def show_about_dialog(self):
        messagebox.showinfo(
            "About SV Studio",
            "SV Studio — native SystemVerilog simulator and DVE-style debugger\n\n"
            "Native Tk desktop interface. Not affiliated with or endorsed by Synopsys.\n"
            "VCS/DVE names are referenced for interoperability and UI parity work only.",
            parent=self.root)

    def close(self):
        self.pause()
        self.kernel.close()
        self.dump_writer = None
        self.root.destroy()


def launch(compilation, options=None):
    root = tk.Tk()
    app = Debugger(root, compilation, options)
    root.mainloop()
    failures = sum(stats.get("fail", 0) for stats in app.kernel.assertion_stats.values())
    return 1 if app.options.get("assert_exit") and failures else app.kernel.exit_code


class WaveViewer:
    """Native DVE-style VCD post-processing window with signal selection and zoom."""

    def __init__(self, root, path):
        from .waveform import read_vcd
        self.db = read_vcd(path)
        self.path = str(path)
        self.root = root
        configure_dve_style(root)
        self.icons = IconCache(root)
        self.zoom = 1
        self.markers = Markers()
        self.cursor_time = None
        self.radices = {}
        self.measurement = tk.StringVar(value="A/B: unset")
        self.hint = tk.StringVar(value="Ready")
        self.search_kind = tk.StringVar(value="edge")
        self.radix = tk.StringVar(value="binary")
        root.title(f"DVE - TopLevel.1 - [Wave.1 - {Path(path).name}]")
        root.geometry("1200x700")
        self._build_menus()
        self._build_toolbar()
        status_bar = tk.Frame(root, bg=DVE_BG, bd=1, relief="raised")
        status_bar.pack(side="bottom", fill="x")
        ttk.Label(status_bar, textvariable=self.hint, style="Status.TLabel",
                  width=30, anchor="w").pack(side="left")
        ttk.Label(status_bar, text=f"Timescale: {self.db.timescale}",
                  style="Status.TLabel", width=24, anchor="w").pack(side="left")
        ttk.Label(status_bar, textvariable=self.measurement, style="Status.TLabel",
                  anchor="e").pack(side="right")
        panes = ttk.Panedwindow(root, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=2, pady=2)
        left = ttk.Frame(panes)
        panes.add(left, weight=1)
        header = tk.Frame(left, bg=DVE_BG)
        header.pack(fill="x")
        ttk.Label(header, text="Signals", style="Header.TLabel").pack(side="left", padx=2)
        self.tree = ttk.Treeview(left, columns=("value",), show="tree headings",
                                 selectmode="extended")
        self.tree.heading("#0", text="Name", anchor="w")
        self.tree.heading("value", text="Value", anchor="w")
        self.tree.column("#0", width=215, stretch=True)
        self.tree.column("value", width=95, stretch=False)
        tree_scroll = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=tree_scroll.set)
        tree_scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        frame = ttk.Frame(panes)
        panes.add(frame, weight=4)
        self.canvas = tk.Canvas(frame, background=WAVE_BG, highlightthickness=0)

        def scroll_x(*args):
            self.canvas.xview(*args)
            # Viewport-limited rendering needs a redraw when the horizontal
            # window moves so newly visible transitions are drawn.
            self.draw()

        horizontal = ttk.Scrollbar(frame, orient="horizontal", command=scroll_x)
        vertical = ttk.Scrollbar(frame, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=horizontal.set, yscrollcommand=vertical.set)
        horizontal.pack(side="bottom", fill="x")
        vertical.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        for name in self.db.widths:
            self.tree.insert("", "end", iid=name, text=name, values=("",))
        self.tree.bind("<<TreeviewSelect>>", lambda event: self.draw())
        self.canvas.bind("<Configure>", lambda event: self.draw())
        self.canvas.bind("<Button-1>", self.cursor)
        self.canvas.bind("<Button-3>", self.show_wave_menu)

    def _build_menus(self):
        menu = dve_menu(self.root)
        file_menu = dve_menu(self.root)
        file_menu.add_command(label="Open Database...", command=self.open_database_dialog)
        file_menu.add_separator()
        file_menu.add_command(label="Compare...", command=self.compare_vcd)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.close)
        menu.add_cascade(label="File", menu=file_menu)
        edit_menu = dve_menu(self.root)
        edit_menu.add_command(label="Copy Selection", command=self.copy_selection)
        edit_menu.add_command(label="Find Next", command=self.find_next)
        menu.add_cascade(label="Edit", menu=edit_menu)
        view_menu = dve_menu(self.root)
        view_menu.add_command(label="Zoom In", command=lambda: self.resize(2))
        view_menu.add_command(label="Zoom Out", command=lambda: self.resize(.5))
        view_menu.add_command(label="Zoom Full", command=lambda: self.resize(0))
        view_menu.add_separator()
        view_menu.add_command(label="Value History", command=self.show_history)
        menu.add_cascade(label="View", menu=view_menu)
        signal_menu = dve_menu(self.root)
        for name in ("A", "B"):
            signal_menu.add_command(label=f"Set Marker {name}",
                                    command=lambda n=name: self.set_marker(n))
        signal_menu.add_separator()
        radix_menu = dve_menu(self.root)
        for radix in ("binary", "octal", "hex", "unsigned", "signed"):
            radix_menu.add_command(
                label=radix.title(),
                command=lambda r=radix: self._choose_radix(r))
        signal_menu.add_cascade(label="Set Radix", menu=radix_menu)
        signal_menu.add_command(label="Value History", command=self.show_history)
        signal_menu.add_command(label="Compare...", command=self.compare_vcd)
        menu.add_cascade(label="Signal", menu=signal_menu)
        window_menu = dve_menu(self.root)
        window_menu.add_command(label="Value History", command=self.show_history)
        window_menu.add_command(label="Compare Report", command=self.compare_vcd)
        menu.add_cascade(label="Window", menu=window_menu)
        help_menu = dve_menu(self.root)
        help_menu.add_command(label="About SV Studio", command=self.show_about_dialog)
        menu.add_cascade(label="Help", menu=help_menu)
        self.root.configure(menu=menu)

    def _build_toolbar(self):
        bar = tk.Frame(self.root, bg=DVE_BG, bd=1, relief="raised")
        bar.pack(fill="x", padx=2)
        def add(icon, command, tip, **kw):
            tool_button(bar, self.icons, icon, command, tip, self.hint,
                        **kw).pack(side="left", padx=1)
        add("open", self.open_database_dialog, "Open VCD database...")
        tk.Frame(bar, width=2, bg=DVE_DARK, bd=1, relief="sunken").pack(
            side="left", fill="y", padx=3, pady=2)
        add("zoom_in", lambda: self.resize(2), "Zoom in")
        add("zoom_out", lambda: self.resize(.5), "Zoom out")
        add("zoom_full", lambda: self.resize(0), "Zoom full")
        tk.Frame(bar, width=2, bg=DVE_DARK, bd=1, relief="sunken").pack(
            side="left", fill="y", padx=3, pady=2)
        add("marker", lambda: self.set_marker("A"), "Set marker A at cursor", text="A")
        add("marker", lambda: self.set_marker("B"), "Set marker B at cursor", text="B")
        tk.Frame(bar, width=2, bg=DVE_DARK, bd=1, relief="sunken").pack(
            side="left", fill="y", padx=3, pady=2)
        ttk.Label(bar, text="Search:").pack(side="left", padx=(2, 2))
        ttk.Combobox(bar, textvariable=self.search_kind,
                     values=("edge", "rise", "fall", "value"),
                     width=7, state="readonly").pack(side="left")
        self.search_value = ttk.Entry(bar, width=11)
        self.search_value.pack(side="left", padx=2)
        add("search", self.find_next, "Find next matching transition")
        tk.Frame(bar, width=2, bg=DVE_DARK, bd=1, relief="sunken").pack(
            side="left", fill="y", padx=3, pady=2)
        ttk.Label(bar, text="Radix:").pack(side="left", padx=(2, 2))
        radix_box = ttk.Combobox(bar, textvariable=self.radix,
                                 values=sorted(RADICES), width=9, state="readonly")
        radix_box.pack(side="left")
        radix_box.bind("<<ComboboxSelected>>", self.set_radix)
        tk.Frame(bar, width=2, bg=DVE_DARK, bd=1, relief="sunken").pack(
            side="left", fill="y", padx=3, pady=2)
        ttk.Button(bar, text="Value history", command=self.show_history,
                   padding=(4, 0)).pack(side="left", padx=2)
        ttk.Button(bar, text="Compare...", command=self.compare_vcd,
                   padding=(4, 0)).pack(side="left", padx=2)

    def _choose_radix(self, radix):
        self.radix.set(radix)
        self.set_radix()

    def copy_selection(self):
        names = list(self.tree.selection())
        if not names:
            return
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append("\n".join(names))
            self.hint.set(f"copied {len(names)} signal(s)")
        except tk.TclError:
            pass

    def open_database_dialog(self):
        path = filedialog.askopenfilename(
            parent=self.root, title="Open Database",
            filetypes=[("VCD waveform", "*.vcd"), ("All files", "*.*")])
        if not path:
            return
        try:
            win = tk.Toplevel(self.root)
            win.title(f"DVE - TopLevel.1 - [Wave.1 - {Path(path).name}]")
            win.geometry("1040x680")
            WaveViewer(win, path)
        except Exception as exc:
            messagebox.showerror("Open Database", str(exc), parent=self.root)

    def show_wave_menu(self, event):
        menu = dve_menu(self.root)
        menu.add_command(label="Zoom In", command=lambda: self.resize(2))
        menu.add_command(label="Zoom Out", command=lambda: self.resize(.5))
        menu.add_command(label="Zoom Full", command=lambda: self.resize(0))
        menu.add_separator()
        menu.add_command(label="Set Marker A", command=lambda: self.set_marker("A"))
        menu.add_command(label="Set Marker B", command=lambda: self.set_marker("B"))
        menu.add_command(label="Value History", command=self.show_history)
        menu.add_command(label="Compare...", command=self.compare_vcd)
        menu.tk_popup(event.x_root, event.y_root)
        menu.grab_release()

    def show_about_dialog(self):
        messagebox.showinfo(
            "About SV Studio",
            "SV Studio — native VCD waveform viewer\n\n"
            "DVE-style native Tk window. VCD post-processing only.",
            parent=self.root)

    def close(self):
        self.root.destroy()

    def apply_session_data(self, data: dict) -> None:
        """Apply the bounded native-session subset shared with the debugger.

        Select matching waveform rows, restore zoom and radices. Session fields
        that only exist in a live design are ignored in a VCD viewer.
        """
        waves = [name for name in data.get("waves", [])
                 if isinstance(name, str) and self.tree.exists(name)]
        if waves:
            self.tree.selection_set(waves)
        zoom = data.get("zoom", 1)
        if type(zoom) in (int, float) and 1 <= zoom <= 64:
            self.zoom = zoom
        radices = data.get("radices", {})
        if isinstance(radices, dict):
            self.radices.update({
                name: radix for name, radix in radices.items()
                if name in self.db.widths and radix in RADICES
            })
        self.draw()

    def _refresh_values(self):
        from .waveform import value_at
        for name in self.db.widths:
            changes = self.db.changes.get(name, [])
            if not changes:
                text = ""
            else:
                if self.cursor_time is None:
                    value = changes[-1][1]
                else:
                    value = value_at(changes, self.cursor_time)
                    if value is None:
                        value = changes[0][1]
                try:
                    text = format_value(value, self.radices.get(name, "binary"))
                except Exception:
                    text = value
            if self.tree.exists(name):
                self.tree.item(name, values=(text,))

    def resize(self, factor):
        self.zoom = max(1, min(64, self.zoom * factor)) if factor else 1
        self.draw()

    def cursor(self, event):
        x = self.canvas.canvasx(event.x)
        scale = getattr(self, "scale", 1) or 1
        self.cursor_time = max(0, min(self.db.end,
                                      round((x - WAVE_MARGIN) / scale)))
        self.draw()

    def set_marker(self, name, tick=None):
        try:
            if tick is None:
                if self.cursor_time is None:
                    raise ValueError("click waveform before setting marker")
                tick = self.cursor_time
            self.markers.set(name, tick, self.db.end)
            self.measurement.set(f"B - A: {self.markers.delta()} ticks"
                                 if len(self.markers.points) == 2 else f"{name}: {tick} ticks")
            self.draw()
        except ValueError as exc:
            self.measurement.set(str(exc))

    def find_next(self):
        names = self.tree.selection()
        if not names:
            self.measurement.set("select a signal before searching")
            return
        name = names[0]
        kind = self.search_kind.get()
        value = self.search_value.get().strip().lower() if kind == "value" else None
        if kind == "value" and not value:
            self.measurement.set("enter bit-pattern to search")
            return
        try:
            found = find_transition(self.db.changes[name],
                                    self.cursor_time if self.cursor_time is not None else -1,
                                    kind, value)
        except ValueError as exc:
            self.measurement.set(str(exc))
            return
        if found is None:
            self.measurement.set("no matching transition")
            return
        self.cursor_time = found
        self.measurement.set(f"{name} {kind}: {found} ticks")
        self.draw()

    def set_radix(self, event=None):
        for name in self.tree.selection():
            self.radices[name] = self.radix.get()
        self.draw()

    def show_history(self):
        names = self.tree.selection()
        if not names:
            self.measurement.set("select signals before opening value history")
            return
        win = tk.Toplevel(self.root)
        win.title(f"Value history — ticks of {self.db.timescale}")
        win.geometry("800x500")
        win.configure(bg=DVE_BG)
        win.option_add("*Font", DVE_FONT)
        table = ttk.Treeview(win, columns=("time", "signal", "value"), show="headings")
        for column, width in (("time", 110), ("signal", 300), ("value", 240)):
            table.heading(column, text=column.title())
            table.column(column, width=width, stretch=(column != "time"))
        scrollbar = ttk.Scrollbar(win, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        table.pack(fill="both", expand=True, padx=3, pady=3)
        # Keep same-tick records in source order within each signal.
        records = sorted((tick, name, index, value)
                         for name in names
                         for index, (tick, value) in enumerate(self.db.changes[name]))
        for tick, name, _, value in records:
            table.insert("", "end", values=(tick, name, value))
        return table

    def compare_vcd_paths(self, paths):
        """Compare this VCD against one or more selected VCD files."""
        from .waveform import (
            compare_wave_database_set, format_compare_set, read_vcd,
        )
        paths = [str(path) for path in paths if path]
        if not paths:
            raise ValueError("no comparison VCD selected")
        names = list(self.tree.selection()) or None
        others = [(path, read_vcd(path)) for path in paths]
        report = compare_wave_database_set(
            self.path, self.db, others, signals=names)
        return report, format_compare_set(report)

    def compare_vcd(self):
        from tkinter import filedialog, messagebox
        selected = filedialog.askopenfilenames(
            parent=self.root, title="Select one or more VCDs to compare against",
            filetypes=[("VCD waveform", "*.vcd"), ("All files", "*.*")])
        if isinstance(selected, str):
            selected = (selected,) if selected else ()
        if not selected:
            return
        try:
            report, text = self.compare_vcd_paths(selected)
        except Exception as exc:
            messagebox.showerror("Waveform compare", str(exc), parent=self.root)
            return
        win = tk.Toplevel(self.root)
        win.title("Waveform compare report")
        win.geometry("900x500")
        win.configure(bg=DVE_BG)
        win.option_add("*Font", DVE_FONT)
        footer = tk.Frame(win, bg=DVE_BG)
        footer.pack(side="bottom", fill="x", padx=4, pady=3)
        ttk.Button(footer, text="Close", command=win.destroy).pack(side="right")
        frame = ttk.Frame(win, padding=3)
        frame.pack(fill="both", expand=True)
        box = tk.Text(frame, wrap="none", font=DVE_MONO, bg=PANEL_BG,
                      relief="sunken", bd=1)
        y = ttk.Scrollbar(frame, orient="vertical", command=box.yview)
        x = ttk.Scrollbar(frame, orient="horizontal", command=box.xview)
        box.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        y.pack(side="right", fill="y")
        x.pack(side="bottom", fill="x")
        box.pack(side="left", fill="both", expand=True)
        box.insert("1.0", text)
        box.configure(state="disabled")
        self.measurement.set(f"compare: {'MATCH' if report.ok else report.differences} diff(s)")

    def draw(self):
        from bisect import bisect_right
        self.canvas.delete("all")
        viewport_width = max(400, self.canvas.winfo_width())
        width = viewport_width * self.zoom
        end = max(self.db.end, 1)
        left = WAVE_MARGIN
        plot_width = max(1.0, width - 2 * left)
        self.scale = plot_width / end
        # Only materialize canvas items for transitions intersecting the
        # currently visible horizontal viewport. Scrolling/zooming redraws.
        scroll_left = self.canvas.canvasx(0)
        visible_start = max(0.0, (scroll_left - left) / self.scale)
        visible_stop = min(float(end), (scroll_left + viewport_width - left) / self.scale)
        names = self.tree.selection()
        height = 44 + WAVE_ROW * max(1, len(names))
        self.height = height
        self.canvas.configure(scrollregion=(0, 0, width, height))
        for tick in range(11):
            x = left + plot_width * tick / 10
            self.canvas.create_line(x, 24, x, height, fill="#303030")
            self.canvas.create_text(x, 10, text=f"{end * tick / 10:g}",
                                    fill="#c0c0c0", font=("Tahoma", 7))
        self.canvas.create_line(left, 24, width - left, 24, fill="#808080")
        if not names:
            self.canvas.create_text(
                width / 2, 90,
                text="Select signals in the Signals pane to display waveforms",
                fill="#808080", font=DVE_FONT)
        for row, name in enumerate(names):
            row_top = 30 + row * WAVE_ROW
            mid = row_top + WAVE_ROW / 2
            self.canvas.create_line(left, row_top + WAVE_ROW, width - left,
                                    row_top + WAVE_ROW, fill="#202020")
            changes = self.db.changes.get(name, [])
            width_bits = self.db.widths.get(name, 1)
            if not changes:
                continue
            first_index = max(0, bisect_right(
                changes, visible_start, key=lambda item: item[0]) - 1)
            last_index = bisect_right(
                changes, visible_stop, key=lambda item: item[0])
            for index in range(first_index, last_index):
                time, value = changes[index]
                stop = changes[index + 1][0] if index + 1 < len(changes) else self.db.end
                x1 = left + time * self.scale
                x2 = left + stop * self.scale
                unknown = any(char in str(value).lower() for char in "xz")
                if width_bits == 1:
                    color = TRACE_RED if unknown else TRACE_GREEN
                    level = row_top + 5 if value == "1" else row_top + WAVE_ROW - 5
                    self.canvas.create_line(x1, level, x2, level, fill=color, width=1)
                    if index:
                        self.canvas.create_line(x1, row_top + 5, x1,
                                                row_top + WAVE_ROW - 5, fill=color)
                else:
                    if unknown:
                        fill, outline = "#d02020", TRACE_RED
                    else:
                        fill, outline = BUS_FILL, TRACE_CYAN
                    self.canvas.create_rectangle(x1, row_top + 5, x2,
                                                 row_top + WAVE_ROW - 5,
                                                 fill=fill, outline=outline)
                    if x2 - x1 > 30:
                        text = (format_value(value, self.radices.get(name, "binary"))
                                if set(str(value).lower()) <= set("01xz") else str(value))
                        self.canvas.create_text((x1 + x2) / 2, mid, text=text,
                                                fill="#ffffff", font=("Consolas", 7))
        for name, tick in self.markers.points.items():
            x = left + tick * self.scale
            color = "#55aaff" if name == "A" else "#fa77db"
            self.canvas.create_line(x, 24, x, height, fill=color, dash=(4, 2),
                                    tags=f"marker_{name}")
            self.canvas.create_text(x + 3, 24, anchor="nw",
                                    text=f"{name}:{tick}", fill=color,
                                    font=("Tahoma", 7))
        if self.cursor_time is not None:
            x = left + self.cursor_time * self.scale
            self.canvas.create_line(x, 24, x, height, fill="#f7d55e", tags="cursor")
            self.canvas.create_text(x + 5, 24, anchor="nw",
                                    text=f"{self.cursor_time} {self.db.timescale}",
                                    fill="#f7d55e", font=("Tahoma", 7),
                                    tags="cursor")
        self._refresh_values()


def launch_waveform(path, session_data=None):
    root = tk.Tk()
    viewer = WaveViewer(root, path)
    if session_data:
        viewer.apply_session_data(session_data)
    root.mainloop()


def launch_home():
    """Installed desktop entry point; projects are chosen independently of CWD."""
    from tkinter import filedialog
    from .compiler import CompilationOptions
    from .product import example_files
    root = tk.Tk()
    root.title("SV Studio")
    root.geometry("600x320")
    frame = ttk.Frame(root, padding=24)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="SV Studio", font=("Segoe UI", 22)).pack(anchor="w")
    ttk.Label(frame, text="SystemVerilog simulation and native debugging").pack(anchor="w", pady=8)
    row = ttk.Frame(frame)
    row.pack(fill="x", pady=8)
    ttk.Label(row, text="Top module (optional):").pack(side="left")
    top = ttk.Entry(row)
    top.pack(side="left", padx=8)
    chosen = {}

    def open_design(demo=False):
        paths = example_files() if demo else filedialog.askopenfilenames(
            parent=root, title="Select design and testbench sources",
            filetypes=[("Verilog / SystemVerilog", "*.sv *.v"), ("All files", "*")])
        if not paths:
            return
        try:
            compilation = compile_sources(CompilationOptions(
                files=list(paths), top="tb" if demo else (top.get().strip() or None)))
        except Exception as exc:
            messagebox.showerror("Compilation failed", str(exc), parent=root)
            return
        chosen["compilation"] = compilation
        root.destroy()

    def open_database():
        path = filedialog.askopenfilename(parent=root, filetypes=[("VCD waveform", "*.vcd")])
        if path:
            chosen["waveform"] = path
            root.destroy()

    ttk.Button(frame, text="Open design sources…", command=open_design).pack(fill="x", pady=4)
    ttk.Button(frame, text="Open VCD waveform…", command=open_database).pack(fill="x", pady=4)
    ttk.Button(frame, text="Open bundled counter demo", command=lambda: open_design(True)).pack(fill="x", pady=4)
    root.mainloop()
    if "compilation" in chosen:
        return launch(chosen["compilation"])
    if "waveform" in chosen:
        launch_waveform(chosen["waveform"])
    return 0
