"""Native desktop simulation debugger. No browser or HTML runtime."""

from __future__ import annotations

import io
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from .compiler import compile_sources
from .kernel import Kernel


class Debugger:
    def __init__(self, root, compilation, options=None):
        self.root = root
        self.compilation = compilation
        self.options = options or {}
        self.running = False
        self.target = None
        self.job = None
        self.selected = []
        self.watched = []
        self.zoom = 1
        self.cursor_time = None
        self.signal_groups = {}
        root.title("sv_studio — Native Simulation Debugger")
        root.geometry("1280x800")
        root.protocol("WM_DELETE_WINDOW", self.close)
        menu = tk.Menu(root)
        file_menu = tk.Menu(menu, tearoff=False)
        file_menu.add_command(label="Save Session", command=self.save_session_dialog)
        file_menu.add_command(label="Load Session", command=self.load_session_dialog)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.close)
        menu.add_cascade(label="File", menu=file_menu)
        edit = tk.Menu(menu, tearoff=False)
        edit.add_command(label="Find in Hierarchy", command=self.focus_filter)
        menu.add_cascade(label="Edit", menu=edit)
        view = tk.Menu(menu, tearoff=False)
        view.add_command(label="Zoom In", command=lambda: self.resize_wave(2))
        view.add_command(label="Zoom Out", command=lambda: self.resize_wave(.5))
        view.add_command(label="Zoom Full", command=lambda: self.resize_wave(0))
        menu.add_cascade(label="View", menu=view)
        simulator = tk.Menu(menu, tearoff=False)
        simulator.add_command(label="Run", command=self.run, accelerator="F5")
        simulator.add_command(label="Pause", command=self.pause, accelerator="F6")
        simulator.add_command(label="Step Time", command=self.step, accelerator="F10")
        simulator.add_command(label="Step Source", command=self.step_source, accelerator="F11")
        simulator.add_command(label="Restart", command=self.restart)
        menu.add_cascade(label="Simulator", menu=simulator)
        signals = tk.Menu(menu, tearoff=False)
        signals.add_command(label="Add Selected to Waves", command=self.add_wave)
        signals.add_command(label="Add Scope to Waves", command=self.add_scope_waves)
        signals.add_command(label="Remove Last Wave", command=self.remove_wave)
        signals.add_separator()
        signals.add_command(label="Add to Watches", command=self.add_watch)
        signals.add_command(label="Remove Selected Watch", command=self.remove_watch)
        menu.add_cascade(label="Signal", menu=signals)
        scope = tk.Menu(menu, tearoff=False)
        scope.add_command(label="Show Source", command=self.focus_source)
        scope.add_command(label="Add to Waves", command=self.add_scope_waves)
        menu.add_cascade(label="Scope", menu=scope)
        window = tk.Menu(menu, tearoff=False)
        window.add_command(label="Source View", command=self.focus_source)
        window.add_command(label="Wave View", command=self.focus_wave)
        menu.add_cascade(label="Window", menu=window)
        root.configure(menu=menu)
        root.bind("<F5>", lambda event: self.run())
        root.bind("<F6>", lambda event: self.pause())
        root.bind("<F10>", lambda event: self.step())
        root.bind("<F11>", lambda event: self.step_source())
        toolbar = ttk.Frame(root, padding=4)
        toolbar.pack(fill="x")
        for label, command in (("Run", self.run), ("Pause", self.pause),
                               ("Step time", self.step), ("Step source", self.step_source),
                               ("Restart", self.restart)):
            ttk.Button(toolbar, text=label, command=command).pack(side="left", padx=2)
        self.step_size = tk.StringVar(value="1")
        ttk.Entry(toolbar, textvariable=self.step_size, width=8).pack(side="left")
        self.status = tk.StringVar(value="Ready")
        panes = ttk.Panedwindow(root, orient="horizontal")
        panes.pack(fill="both", expand=True)
        hierarchy_frame = ttk.Frame(panes)
        panes.add(hierarchy_frame, weight=1)
        ttk.Label(hierarchy_frame, text="Hierarchy").pack(anchor="w")
        self.scope_filter = tk.StringVar()
        filter_row = ttk.Frame(hierarchy_frame)
        filter_row.pack(fill="x")
        ttk.Label(filter_row, text="Filter").pack(side="left")
        self.filter_entry = ttk.Entry(filter_row, textvariable=self.scope_filter)
        self.filter_entry.pack(side="left", fill="x", expand=True)
        self.scope_filter.trace_add("write", lambda *_: self.filter_hierarchy())
        self.hierarchy = ttk.Treeview(hierarchy_frame, show="tree", height=12)
        self.hierarchy.pack(fill="both", expand=True)
        self.hierarchy.bind("<<TreeviewSelect>>", self.show_scope)
        objects_frame = ttk.Frame(panes)
        panes.add(objects_frame, weight=1)
        self.data_tabs = ttk.Notebook(objects_frame)
        self.data_tabs.pack(fill="both", expand=True)
        data_frame = ttk.Frame(self.data_tabs)
        self.data_tabs.add(data_frame, text="Data")
        self.objects = ttk.Treeview(data_frame, columns=("value", "width"), height=12,
                                    selectmode="extended")
        self.objects.heading("#0", text="Signal")
        self.objects.heading("value", text="Binary value")
        self.objects.heading("width", text="Width")
        self.objects.column("#0", width=150)
        self.objects.column("value", width=120)
        self.objects.column("width", width=50)
        self.objects.pack(fill="both", expand=True)
        self.objects.bind("<Double-1>", self.add_wave)
        watch_frame = ttk.Frame(self.data_tabs)
        self.watch = ttk.Treeview(watch_frame, columns=("value", "scope"),
                                  selectmode="extended")
        self.watch.heading("#0", text="Signal")
        self.watch.heading("value", text="Value")
        self.watch.heading("scope", text="Scope")
        self.watch.column("#0", width=110)
        self.watch.column("value", width=90)
        self.watch.column("scope", width=110)
        self.watch.pack(fill="both", expand=True)
        self.data_tabs.add(watch_frame, text="Watch")
        self.data_tabs.hide(watch_frame)
        self.objects_menu = tk.Menu(root, tearoff=False)
        self.objects_menu.add_command(label="Add to Waves", command=self.add_wave)
        self.objects_menu.add_command(label="Add to Watches", command=self.add_watch)
        self.objects.bind("<Button-3>", self.show_objects_menu)
        right = ttk.Panedwindow(panes, orient="vertical")
        panes.add(right, weight=4)
        self.views = ttk.Notebook(right)
        right.add(self.views, weight=4)
        source_frame = ttk.Frame(self.views)
        ttk.Label(source_frame, text="Source — selected instance").pack(anchor="w")
        self.source = tk.Text(source_frame, height=12, wrap="none", font=("Consolas", 10))
        self.source.pack(fill="both", expand=True)
        self.source.tag_configure("module", background="#fff2bd")
        self.source.tag_configure("current", background="#bce9ff")
        self.views.add(source_frame, text="Source")
        wave_frame = ttk.Frame(self.views)
        ttk.Label(wave_frame, text="Waves — select objects and use Signal > Add to Waves").pack(
            anchor="w")
        self.wave = tk.Canvas(wave_frame, background="#101010", height=250)
        horizontal = ttk.Scrollbar(wave_frame, orient="horizontal", command=self.wave.xview)
        scroll = ttk.Scrollbar(wave_frame, orient="vertical", command=self.wave.yview)
        self.wave.configure(yscrollcommand=scroll.set, xscrollcommand=horizontal.set)
        horizontal.pack(side="bottom", fill="x")
        scroll.pack(side="right", fill="y")
        self.wave.pack(fill="both", expand=True)
        self.wave.bind("<Configure>", lambda event: self.draw())
        self.wave.bind("<Button-1>", self.place_cursor)
        self.views.add(wave_frame, text="Wave")
        self.views.hide(wave_frame)
        console_frame = ttk.Frame(right)
        self.console_tabs = ttk.Notebook(console_frame)
        self.console_tabs.pack(fill="both", expand=True)
        self.console = tk.Text(self.console_tabs, height=8, state="disabled",
                               font=("Consolas", 10))
        self.console_tabs.add(self.console, text="Log")
        self.command_history = tk.Listbox(self.console_tabs, font=("Consolas", 10))
        self.console_tabs.add(self.command_history, text="History")
        self.command = ttk.Entry(console_frame)
        self.command.pack(fill="x")
        self.command.bind("<Return>", self.execute)
        right.add(console_frame, weight=1)
        status_bar = ttk.Frame(root, padding=(6, 2))
        status_bar.pack(fill="x")
        self.active_scope = tk.StringVar(value="")
        ttk.Label(status_bar, text="Active scope:").pack(side="left")
        ttk.Label(status_bar, textvariable=self.active_scope).pack(side="left", padx=4)
        ttk.Label(status_bar, textvariable=self.status).pack(side="right")
        self.initialize()
        self.log("Commands: run, step, source-step, break line|signal|time, deposit|force|release, group, session save|load, source SCRIPT, get, add, where\n")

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
        self.filter_hierarchy()
        self.watch.delete(*self.watch.get_children())
        self.watched = [path for path in self.watched
                        if self.kernel.design.signal_by_path(path) is not None]
        for path in self.watched:
            self.insert_watch(path)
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
                                  text=f"{instance.name} ({instance.module.name})", open=True)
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
        instance = self.instances[selection[0]]
        self.active_scope.set(instance.path)
        self.objects.delete(*self.objects.get_children())
        for signal in instance.signals.values():
            self.objects.insert("", "end", iid=signal.path, text=signal.name,
                                values=(str(signal.value), signal.width))
        self.source.configure(state="normal")
        self.source.delete("1.0", "end")
        location = instance.module.loc
        filename = location.file if location else None
        lines = self.compilation.raw_sources.get(filename)
        if lines is None:
            self.source.insert("end", f"Source unavailable for {instance.module.name}\n")
        else:
            self.source.insert("end", f"// {filename} — {instance.path}\n")
            for n, line in enumerate(lines, 1):
                tag = ("module",) if location and n == location.line else ()
                self.source.insert("end", f"{n:5}  {line}\n", tag)
            if location:
                self.source.see(f"{location.line + 1}.0")
            stopped = self.debug_control.location
            if stopped is not None and stopped.file == filename:
                self.source.tag_add("current", f"{stopped.line + 1}.0", f"{stopped.line + 1}.end")
                self.source.see(f"{stopped.line + 1}.0")
        self.source.configure(state="disabled")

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
                              values=(str(signal.value), path.rpartition(".")[0]))

    def add_watch(self):
        paths = self.objects.selection() or self.hierarchy.selection()
        for path in paths:
            signal = self.kernel.design.signal_by_path(path)
            if signal is not None and path not in self.watched:
                self.watched.append(path)
                self.insert_watch(path)
        if self.watched:
            self.data_tabs.add(self.watch.master, text="Watch")
            self.data_tabs.select(self.watch.master)

    def remove_watch(self):
        for path in self.watch.selection():
            self.watched.remove(path)
            self.watch.delete(path)
        if not self.watched:
            self.data_tabs.hide(self.watch.master)

    def focus_source(self):
        self.views.select(self.views.tabs()[0])
        self.source.focus_set()

    def focus_wave(self):
        self.views.add(self.wave.master, text="Wave")
        self.views.select(self.wave.master)

    def remove_wave(self):
        if self.selected:
            self.selected.pop()
            self.draw()

    def resize_wave(self, factor):
        self.zoom = max(1, min(64, self.zoom * factor)) if factor else 1
        self.draw()

    def place_cursor(self, event):
        x = self.wave.canvasx(event.x)
        end = max(self.kernel.now, self.kernel.time_unit_fs)
        self.cursor_time = max(0, min(end, (x - 210) / self.wave_scale))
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
            self.objects.item(name, values=(str(signal.value), signal.width))
        for name in self.watched:
            signal = self.kernel.design.signal_by_path(name)
            self.watch.item(name, values=(str(signal.value), name.rpartition(".")[0]))
        state = "Finished" if self.kernel.finished or self.kernel.finish_requested else (
            "Running" if self.running else "Paused")
        if self.debug_control.paused:
            state = f"Breakpoint: {self.debug_control.reason}"
        self.status.set(f"{state} | {self.kernel.now / self.kernel.time_unit_fs:g} {self.kernel.design.time_unit}")
        self.draw()

    def draw(self):
        self.wave.delete("all")
        viewport = max(self.wave.winfo_width(), 400)
        width = viewport * self.zoom
        end = max(self.kernel.now, self.kernel.time_unit_fs)
        scale = (width - 230) / end
        self.wave_scale = scale
        self.wave.configure(scrollregion=(0, 0, width, 40 + 45 * len(self.selected)))
        for tick in range(11):
            x = 210 + (width - 230) * tick / 10
            self.wave.create_text(x, 12, text=f"{end * tick / 10 / self.kernel.time_unit_fs:g}",
                                   fill="#bbbbbb")
            self.wave.create_line(x, 28, x, 40 + 45 * len(self.selected),
                                  fill="#303030")
        for row, name in enumerate(self.selected):
            y = 45 + row * 45
            self.wave.create_text(8, y, text=name, anchor="w", fill="white")
            entries = self.history.get(name, [])
            for index, (time, value) in enumerate(entries):
                stop = entries[index + 1][0] if index + 1 < len(entries) else end
                x1, x2 = 210 + time * scale, 210 + stop * scale
                color = "#ff5555" if "x" in value.lower() else "#60df80"
                level = y - 10 if value == "1" else y + 10
                if len(value) == 1:
                    self.wave.create_line(x1, level, x2, level, fill=color, width=2)
                    if index:
                        self.wave.create_line(x1, y - 10, x1, y + 10, fill=color)
                else:
                    self.wave.create_rectangle(x1, y - 10, x2, y + 10, outline=color)
                    if x2 - x1 > 40:
                        self.wave.create_text((x1 + x2) / 2, y, text=value, fill=color)
        if self.cursor_time is not None:
            x = 210 + self.cursor_time * scale
            self.wave.create_line(x, 28, x, 40 + 45 * len(self.selected),
                                  fill="#f7d55e", tags="cursor")
            self.wave.create_text(x + 5, 30, anchor="nw",
                                  text=f"{self.cursor_time / self.kernel.time_unit_fs:g} "
                                       f"{self.kernel.design.time_unit}",
                                  fill="#f7d55e", tags="cursor")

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

    def close(self):
        self.pause()
        self.kernel.close()
        self.root.destroy()


def launch(compilation, options=None):
    root = tk.Tk()
    app = Debugger(root, compilation, options)
    root.mainloop()
    failures = sum(stats.get("fail", 0) for stats in app.kernel.assertion_stats.values())
    return 1 if app.options.get("assert_exit") and failures else app.kernel.exit_code


class WaveViewer:
    """Native post-processing window, with signal selection and zoom."""

    def __init__(self, root, path):
        from .waveform import read_vcd
        self.db = read_vcd(path)
        self.root = root
        self.zoom = 1
        root.title(f"sv_studio — Waveforms — {path}")
        root.geometry("1200x700")
        bar = ttk.Frame(root)
        bar.pack(fill="x")
        ttk.Label(bar, text=f"Timescale: {self.db.timescale}").pack(side="left")
        for text, factor in (("Zoom in", 2), ("Zoom out", .5), ("Fit", 0)):
            ttk.Button(bar, text=text, command=lambda f=factor: self.resize(f)).pack(side="left")
        panes = ttk.Panedwindow(root, orient="horizontal")
        panes.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(panes, selectmode="extended")
        self.tree.heading("#0", text="Signals (select to display)")
        panes.add(self.tree, weight=1)
        frame = ttk.Frame(panes)
        panes.add(frame, weight=4)
        self.canvas = tk.Canvas(frame, background="#101010")
        horizontal = ttk.Scrollbar(frame, orient="horizontal", command=self.canvas.xview)
        vertical = ttk.Scrollbar(frame, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=horizontal.set, yscrollcommand=vertical.set)
        horizontal.pack(side="bottom", fill="x")
        vertical.pack(side="right", fill="y")
        self.canvas.pack(fill="both", expand=True)
        for name in self.db.widths:
            self.tree.insert("", "end", iid=name, text=name)
        self.tree.bind("<<TreeviewSelect>>", lambda event: self.draw())
        self.canvas.bind("<Configure>", lambda event: self.draw())
        self.canvas.bind("<Button-1>", self.cursor)

    def resize(self, factor):
        self.zoom = max(1, min(64, self.zoom * factor)) if factor else 1
        self.draw()

    def cursor(self, event):
        x = self.canvas.canvasx(event.x)
        self.canvas.delete("cursor")
        time = max(0, (x - 200) / self.scale)
        self.canvas.create_line(x, 0, x, self.height, fill="yellow", tags="cursor")
        self.canvas.create_text(x + 5, 12, anchor="w", text=f"{time:g} ticks",
                                fill="yellow", tags="cursor")

    def draw(self):
        self.canvas.delete("all")
        width = max(400, self.canvas.winfo_width()) * self.zoom
        self.scale = (width - 220) / max(1, self.db.end)
        names = self.tree.selection()
        self.height = max(100, 40 + 40 * len(names))
        self.canvas.configure(scrollregion=(0, 0, width, self.height))
        for row, name in enumerate(names):
            y = 40 + row * 40
            self.canvas.create_text(5, y, anchor="w", text=name, fill="white")
            changes = self.db.changes[name]
            for index, (time, value) in enumerate(changes):
                stop = changes[index + 1][0] if index + 1 < len(changes) else self.db.end
                x1, x2 = 200 + time * self.scale, 200 + stop * self.scale
                color = "#ff5555" if "x" in value else "#60df80"
                if self.db.widths[name] == 1:
                    level = y - 10 if value == "1" else y + 10
                    self.canvas.create_line(x1, level, x2, level, fill=color, width=2)
                    if index:
                        self.canvas.create_line(x1, y - 10, x1, y + 10, fill=color)
                else:
                    self.canvas.create_rectangle(x1, y - 10, x2, y + 10, outline=color)
                    if x2 - x1 > 40:
                        self.canvas.create_text((x1 + x2) / 2, y, text=value, fill=color)


def launch_waveform(path):
    root = tk.Tk()
    WaveViewer(root, path)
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
