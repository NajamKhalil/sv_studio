"""Native desktop simulation debugger. No browser or HTML runtime."""

from __future__ import annotations

import io
import tkinter as tk
from tkinter import ttk, messagebox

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
        root.title("sv_studio — Native Simulation Debugger")
        root.geometry("1280x800")
        root.protocol("WM_DELETE_WINDOW", self.close)
        toolbar = ttk.Frame(root, padding=4)
        toolbar.pack(fill="x")
        for label, command in (("Run", self.run), ("Pause", self.pause),
                               ("Step time", self.step), ("Restart", self.restart)):
            ttk.Button(toolbar, text=label, command=command).pack(side="left", padx=2)
        self.step_size = tk.StringVar(value="1")
        ttk.Entry(toolbar, textvariable=self.step_size, width=8).pack(side="left")
        self.status = tk.StringVar(value="Ready")
        ttk.Label(toolbar, textvariable=self.status).pack(side="right")
        panes = ttk.Panedwindow(root, orient="horizontal")
        panes.pack(fill="both", expand=True)
        left = ttk.Frame(panes)
        right = ttk.Panedwindow(panes, orient="vertical")
        panes.add(left, weight=1)
        panes.add(right, weight=4)
        ttk.Label(left, text="Design hierarchy").pack(anchor="w")
        self.hierarchy = ttk.Treeview(left, show="tree", height=12)
        self.hierarchy.pack(fill="both", expand=True)
        self.hierarchy.bind("<<TreeviewSelect>>", self.show_scope)
        ttk.Label(left, text="Objects — double-click to add waveform").pack(anchor="w")
        self.objects = ttk.Treeview(left, columns=("value", "width"), height=12)
        self.objects.heading("#0", text="Signal")
        self.objects.heading("value", text="Binary value")
        self.objects.heading("width", text="Width")
        self.objects.column("#0", width=150)
        self.objects.column("value", width=120)
        self.objects.column("width", width=50)
        self.objects.pack(fill="both", expand=True)
        self.objects.bind("<Double-1>", self.add_wave)
        self.source = tk.Text(right, height=12, wrap="none", font=("Consolas", 10))
        right.add(self.source, weight=2)
        wave_frame = ttk.Frame(right)
        self.wave = tk.Canvas(wave_frame, background="#101010", height=250)
        scroll = ttk.Scrollbar(wave_frame, orient="vertical", command=self.wave.yview)
        self.wave.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.wave.pack(fill="both", expand=True)
        self.wave.bind("<Configure>", lambda event: self.draw())
        right.add(wave_frame, weight=3)
        console_frame = ttk.Frame(right)
        self.console = tk.Text(console_frame, height=8, state="disabled", font=("Consolas", 10))
        self.console.pack(fill="both", expand=True)
        self.command = ttk.Entry(console_frame)
        self.command.pack(fill="x")
        self.command.bind("<Return>", self.execute)
        right.add(console_frame, weight=1)
        self.initialize()
        self.log("Commands: run [time], step [time], stop, restart, time, get <signal>, add <signal>\n")

    def initialize(self):
        self.output = io.StringIO()
        self.output_offset = 0
        self.kernel = Kernel(self.compilation.design, self.options, stdout=self.output)
        self.history = {s.path: [(0, str(s.value))] for s in self.kernel.design.all_signals}
        for signal in self.kernel.design.all_signals:
            signal.add_listener(lambda s=signal: self.record(s))
        self.hierarchy.delete(*self.hierarchy.get_children())
        self.instances = {i.path: i for i in self.kernel.design.instances}
        def insert(instance, parent=""):
            self.hierarchy.insert(parent, "end", iid=instance.path, text=instance.name, open=True)
            for child in instance.children.values():
                insert(child, instance.path)
        insert(self.kernel.design.top)
        self.hierarchy.selection_set(self.kernel.design.top.path)
        self.show_scope()
        self.refresh()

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
        self.objects.delete(*self.objects.get_children())
        for signal in instance.signals.values():
            self.objects.insert("", "end", iid=signal.path, text=signal.name,
                                values=(str(signal.value), signal.width))
        self.source.configure(state="normal")
        self.source.delete("1.0", "end")
        for filename, lines in self.compilation.raw_sources.items():
            self.source.insert("end", f"// {filename}\n")
            self.source.insert("end", "\n".join(f"{n:5}  {line}" for n, line in enumerate(lines, 1)) + "\n")
        self.source.configure(state="disabled")

    def add_wave(self, event=None):
        for name in self.objects.selection():
            if name not in self.selected:
                self.selected.append(name)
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
        state = "Finished" if self.kernel.finished or self.kernel.finish_requested else (
            "Running" if self.running else "Paused")
        self.status.set(f"{state} | {self.kernel.now / self.kernel.time_unit_fs:g} {self.kernel.design.time_unit}")
        self.draw()

    def draw(self):
        self.wave.delete("all")
        width = max(self.wave.winfo_width(), 400)
        end = max(self.kernel.now, self.kernel.time_unit_fs)
        scale = (width - 230) / end
        self.wave.configure(scrollregion=(0, 0, width, 40 + 45 * len(self.selected)))
        for tick in range(11):
            x = 210 + (width - 230) * tick / 10
            self.wave.create_text(x, 12, text=f"{end * tick / 10 / self.kernel.time_unit_fs:g}",
                                  fill="#bbbbbb")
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

    def run(self):
        if self.running or self.kernel.finished or self.kernel.finish_requested:
            return
        self.running = True
        self.pump()

    def pump(self):
        self.job = None
        if not self.running:
            return
        try:
            more = self.kernel.advance(self.target, budget=500)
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

    def execute(self, event=None):
        text = self.command.get()
        self.command.delete(0, "end")
        self.log(f"> {text}\n")
        words = text.split()
        if not words:
            return
        try:
            cmd, *args = words
            if cmd in ("run", "step") and len(args) <= 1:
                if args or cmd == "step":
                    self.step_size.set(args[0] if args else "1")
                    self.step()
                else:
                    self.run()
            elif cmd == "stop" and not args:
                self.pause()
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
        except ValueError as exc:
            self.log(f"error: {exc}\n")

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
