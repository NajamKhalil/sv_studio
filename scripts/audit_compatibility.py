"""Reproducible, bounded compatibility probes; not a full VCS conformance suite.

Run from any directory with Python, or pass --executable to audit an installed
standalone runtime. Expectations are language/workflow requirements, not outputs
captured from a licensed VCS installation.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


CASES = [
    dict(id="basic_nba", body='logic a; initial begin a=0; a<=1; #1 $display("a=%b",a); $finish; end',
         expected="a=1"),
    dict(id="uninitialized_logic", body='logic a; initial begin $display("a=%b",a); $finish; end',
         expected="a=x"),
    dict(id="integer_types", body='byte b; shortint s; int i; longint l; initial begin $display("widths=%0d,%0d,%0d,%0d",$bits(b),$bits(s),$bits(i),$bits(l)); $finish; end',
         expected="widths=8,16,32,64"),
    dict(id="two_state_coercion", body='bit b; initial begin b=1\'bx; $display("b=%b",b); $finish; end',
         expected="b=0"),
    dict(id="unpacked_memory", body='logic [7:0] mem [0:3]; initial begin $display("bits=%0d",$bits(mem)); $finish; end',
         expected="bits=32"),
    dict(id="separate_initializers", body='logic [3:0] a=1,b=2; initial begin $display("a=%0d b=%0d",a,b); $finish; end',
         expected="a=1 b=2"),
    dict(id="unbased_unsized_fill", body='logic [7:0] a; initial begin a=\'1; $display("a=%b",a); $finish; end',
         expected="a=11111111"),
    dict(id="unknown_ternary_merge", body='logic [3:0] a; initial begin a=1\'bx ? 4\'b1010 : 4\'b1000; $display("matches=%0d",a===4\'b10x0); $finish; end',
         expected="matches=1"),
    dict(id="signed_arithmetic_shift", body='logic signed [7:0] a; initial begin a=8\'h80; $display("a=%b",a>>>1); $finish; end',
         expected="a=11000000"),
    dict(id="final_order", body='initial begin #1 $display("RUN"); $finish; end final $display("FINAL");',
         expected="RUN\nFINAL"),
    dict(id="finish_stops_block", body='initial begin $display("BEFORE"); $finish; $display("AFTER"); end',
         expected="BEFORE", absent="AFTER"),
    dict(id="strobe_postponed", body='logic a; initial begin a=0; a<=1; $strobe("a=%b",a); #1 $finish; end',
         expected="a=1"),
    dict(id="zero_delay_inactive", body='logic a; initial begin a=0; a<=1; #0 $display("a=%b",a); #1 $finish; end',
         expected="a=0"),
    dict(id="task_timing", body='task tick; #5 $display("task_time=%0d",$time); endtask initial begin tick(); $finish; end',
         expected="task_time=5"),
    dict(id="posedge_x_to_one", body='logic clk; integer n=0; always @(posedge clk) n=n+1; initial begin clk=1\'bx; #1 clk=1; #1 $display("n=%0d",n); $finish; end',
         expected="n=1"),
    dict(id="assert_pass_action", body='initial begin assert(0) $display("PASS_ACTION"); $finish; end',
         expected="Assertion failure", absent="PASS_ACTION"),
    dict(id="assert_else_guard", body='initial begin assert(1) else $display("BAD_ELSE"); $display("DONE"); $finish; end',
         expected="DONE", absent="BAD_ELSE"),
    dict(id="fopen_read_preserves_input", body='integer fd; initial begin fd=$fopen("input.txt","r"); $fclose(fd); $finish; end',
         files={"input.txt": "KEEP_INPUT_CONTENT"}, artifact="input.txt",
         artifact_contains="KEEP_INPUT_CONTENT", expected=""),
    dict(id="non_yielding_loop", body='initial forever begin end',
         expect_error=True, expected="Non-yielding process must be bounded/interruptible by this debugger"),
    dict(id="plusarg_prefix", body='initial begin $display("match=%0d",$test$plusargs("FOO")); $finish; end',
         args=["+FOOBAR"], expected="match=1"),
    dict(id="srandom_reseed", source='module tb; initial begin $srandom(42); $display("a=%0d",$urandom()); $srandom(42); $display("b=%0d",$urandom()); $finish; end endmodule',
         expected="a=2746317213\nb=2746317213"),
    dict(id="dpi_import_diagnostic", source='module tb; import "DPI-C" function int c_add(output int a); initial $finish; endmodule',
         expect_error=True, expected="Unsupported DPI signature must be diagnosed"),
    dict(id="protected_ip_rejection", source='module tb;\n`pragma protect begin_protected\n`pragma protect data_block\nAA==\n`pragma protect end_protected\ninitial $finish; endmodule',
         expect_error=True, expected="Encrypted IP must not compile as empty logic"),
    dict(id="protected_ip_authorized", expected="protected=7",
         args=["--protect-key", "AUDIT=owner.pem"]),
    dict(id="mixed_vhdl_gate", source='module tb; bit a=1,b=0; wire y; logic_gate u(.a(a),.b(b),.y(y)); initial begin #1 $display("mixed=%b",y); $finish; end endmodule',
         files={"gate.vhd": "entity logic_gate is port(a,b: in std_logic; y: out std_logic); end logic_gate;\narchitecture rtl of logic_gate is begin y <= a and not b; end rtl;"},
         args=["gate.vhd"], expected="mixed=1"),
    dict(id="timescale_multiplier", source='`timescale 10ns/1ps\nmodule tb; logic a; initial begin $dumpfile("trace.vcd"); a=0; #1 a=1; #1 $finish; end endmodule',
         expected="", artifact="trace.vcd", artifact_contains="#10000"),
    dict(id="unsupported_system_task_diagnostic", body='initial begin $nonexistent_audit_task(); $finish; end',
         expect_error=True, expected="Unsupported system task must be diagnosed"),
    dict(id="missing_memory_file_diagnostic", body='logic [7:0] mem [0:3]; initial begin $readmemh("missing.hex",mem); $finish; end',
         expect_error=True, expected="Missing memory input must be diagnosed"),
    dict(id="readmemh_load", source='module tb; reg [7:0] mem [0:1]; initial begin $readmemh("mem.hex",mem); $display("m0=%0h m1=%0h",mem[0],mem[1]); $finish; end endmodule',
         expected="m0=a m1=1b", files={"mem.hex": "0a\n1b\n"}),
    dict(id="package_import", source='package p; parameter N=7; endpackage\nmodule tb; import p::*; initial begin $display("N=%0d",N); $finish; end endmodule',
         expected="N=7"),
    dict(id="interface", source='interface bus_if; logic a; endinterface\nmodule tb; bus_if b(); initial begin b.a=1; $display("a=%b",b.a); $finish; end endmodule',
         expected="a=1"),
    dict(id="class_randomization", source='class packet; rand bit [7:0] value; constraint c {value==7;} endclass\nmodule tb; packet p; initial begin p=new; if(p.randomize()) $display("value=%0d",p.value); $finish; end endmodule',
          expected="value=7"),
    dict(id="class_handles_virtual", source='class Base; int n; virtual function int get(); return n; endfunction endclass\nclass Child extends Base; function int get(); return n+1; endfunction endclass\nmodule tb; Base b; Child c; initial begin c=new(); c.n=6; b=c; $display("value=%0d",b.get()); $finish; end endmodule',
         expected="value=7"),
    dict(id="uvm_test_phases", source='import uvm_pkg::*;\nclass Smoke extends uvm_test; function void build_phase(uvm_phase phase); $display("build=%0d",$time); endfunction task run_phase(uvm_phase phase); phase.raise_objection(this); #2 $display("run=%0d",$time); phase.drop_objection(this); endtask endclass\nmodule tb; initial run_test("Smoke"); endmodule',
         expected="build=0\nrun=2"),
    dict(id="struct_enum", body='typedef enum {IDLE, BUSY} state_t; typedef struct packed {logic [3:0] a;} word_t; state_t state; word_t word; initial begin state=BUSY; word.a=5; $display("value=%0d",word.a); $finish; end',
         expected="value=5"),
    dict(id="dynamic_array", body='int a[]; initial begin a=new[3]; $display("size=%0d",a.size()); $finish; end',
         expected="size=3"),
    dict(id="queue_operations", body='int q[$]; initial begin q.push_back(2); q.push_front(1); $display("size=%0d first=%0d",q.size(),q.pop_front()); $finish; end',
         expected="size=2 first=1"),
    dict(id="associative_array", body='int a[string]; initial begin a["key"]=7; $display("size=%0d exists=%0d value=%0d",a.num(),a.exists("key"),a["key"]); a.delete("key"); $display("left=%0d",a.num()); $finish; end',
         expected="size=1 exists=1 value=7\nleft=0"),
    dict(id="fork_join", body='initial begin fork #1 $display("A=%0d",$time); #2 $display("B=%0d",$time); join $display("DONE=%0d",$time); $finish; end',
         expected="A=1\nB=2\nDONE=2"),
    dict(id="fork_join_any", body='initial begin fork #1 $display("FAST=%0d",$time); #3 $display("SLOW=%0d",$time); join_any $display("ANY=%0d",$time); #3 $display("END=%0d",$time); $finish; end',
         expected="FAST=1\nANY=1\nSLOW=3\nEND=4"),
    dict(id="fork_join_none", body='initial begin fork #1 $display("CHILD=%0d",$time); #2 $display("CHILD2=%0d",$time); join_none $display("PARENT=%0d",$time); end',
         expected="PARENT=0\nCHILD=1\nCHILD2=2"),
    dict(id="named_event", body='event done; initial begin @(done); $display("WAKE=%0d",$time); $finish; end initial begin #2 ->done; end',
         expected="WAKE=2"),
    dict(id="mailbox_blocking", body='mailbox m=new(1); initial begin m.put(5); m.put(7); $display("PUT=%0d",$time); end initial begin int v; #2 m.get(v); $display("GET=%0d:%0d",$time,v); m.get(v); $display("NEXT=%0d:%0d",$time,v); $finish; end',
         expected="GET=2:5\nPUT=2\nNEXT=2:7"),
    dict(id="semaphore_blocking", body='semaphore s=new(0); initial begin s.get(2); $display("ACQUIRED=%0d",$time); $finish; end initial begin #1 s.put(1); #1 s.put(1); end',
         expected="ACQUIRED=2"),
    dict(id="program_reactive_nba", source='program p; initial begin $display("OBSERVED=%0d",tb.value); $finish; end endprogram\nmodule tb; int value; p monitor(); initial begin value=1; value<=2; end endmodule',
         expected="OBSERVED=2"),
    dict(id="program_reactive_event", source='program p; initial begin @(posedge tb.clk); $display("READ=%0d",tb.value); $finish; end endprogram\nmodule tb; bit clk; int value; p monitor(); always @(posedge clk) value<=9; initial #1 clk=1; endmodule',
         expected="READ=9"),
    dict(id="clocking_block", body='bit clk; clocking cb @(posedge clk); input clk; endclocking initial begin #1 $display("CLOCKING_READY"); $finish; end',
         expected="CLOCKING_READY"),
    dict(id="timing_setup", body='bit data,clk; specify $setup(data,posedge clk,3); endspecify initial begin #2 data=1; #2 clk=1; #1 $finish; end',
         expected="$setup timing violation in tb at 4"),
    dict(id="timing_hold", body='bit data,clk; specify $hold(posedge clk,data,3); endspecify initial begin #2 clk=1; #1 data=1; #1 $finish; end',
         expected="$hold timing violation in tb at 3"),
    dict(id="specify_path", body='bit a,y; specify (a => y) = 2; endspecify initial begin a=1; #3 $display("Y=%b",y); $finish; end',
         expected="Y=1"),
    dict(id="covergroup", body='bit a=0,b=0; covergroup cg; pa: coverpoint a { bins zero={0}; bins one={1}; } pb: coverpoint b { bins zero={0}; bins one={1}; } ab: cross pa,pb; endgroup cg c=new; initial begin c.sample(); a=1; b=1; c.sample(); $display("COVER_READY"); $finish; end',
         artifact="functional_coverage.svstudio.json",
         artifact_contains='"one,one": 1', expected="COVER_READY"),
    dict(id="sva_disable_iff", body='bit clk=0, reset=1, data=0; assert property (@(posedge clk) disable iff(reset) data); initial begin #1 clk=1; #1 clk=0; reset=0; data=1; #1 clk=1; #1 $finish; end',
         args=["--stats", "--assert-exit"], expected="assertions: 1 passed, 0 failed"),
    dict(id="sva_sampled_values", body="bit clk=0, data=0; assert property (@(posedge clk) ($past(data) === 1'bx) || $rose(data)); initial begin #1 clk=1; #1 clk=0; data=1; #1 clk=1; #1 $finish; end",
         args=["--stats", "--assert-exit"], expected="assertions: 2 passed, 0 failed"),
    dict(id="gate_primitive", body='wire a; not n(a,1\'b0); initial begin #1 $display("a=%b",a); $finish; end',
         expected="a=1"),
    dict(id="force_release", body='logic a; initial begin a=0; force a=1; $display("a=%b",a); release a; $finish; end',
         expected="a=1"),
    dict(id="coverage_cli", body='bit a=0; initial begin #1 a=1; $display("DONE"); $finish; end',
         args=["-cm", "line+tgl", "--coverage-db", "coverage.json"],
         artifact="coverage.json", artifact_contains='"0->1": 1', expected="DONE"),
    dict(id="library_cli", body='wire o; cell u(o); initial begin #1 $display("lib=%b",o); $finish; end',
         args=["-y", "."], files={"cell.v": "module cell(output wire o); assign o=1'b1; endmodule"},
         expected="lib=1"),
    dict(id="library_file_cli", body='wire o; cell u(o); initial begin #1 $display("lib=%b",o); $finish; end',
         args=["-v", "library.sv"],
         files={"library.sv": "module cell(output wire o); assign o=1'b1; endmodule"},
         expected="lib=1"),
    dict(id="library_extension_cli", body='wire o; cell u(o); initial begin #1 $display("lib=%b",o); $finish; end',
         args=["-y", ".", "+libext+.sv"],
         files={"cell.sv": "module cell(output wire o); assign o=1'b1; endmodule"},
         expected="lib=1"),
    dict(id="xprop_cli", body='initial begin $display("DONE"); $finish; end',
         args=["-xprop"], expected="DONE"),
    dict(id="ucli_run_boundary", body='initial begin #1 $display("ONE"); #10 $display("ELEVEN"); $finish; end',
         mode="snapshot", args=["-ucli", "-i", "commands.tcl"],
         files={"commands.tcl": "run 1\nquit\n"}, expected="ONE", absent="ELEVEN"),
    dict(id="ucli_script_error", body='initial $finish;', mode="snapshot",
         args=["-ucli", "-i", "commands.tcl"],
         files={"commands.tcl": "definitely_not_a_command\n"}, expect_error=True,
         expected="Invalid UCLI command must be diagnosed"),
    dict(id="dve_session_cli", mode="dve", args=["-session", "session.tcl"],
         files={"session.tcl": ""}, expected="",
         note="Only command acceptance checked; success would not prove session restoration."),
    dict(id="binary_vpd_output", body='logic a; initial begin a=0; #1 a=1; #1 $finish; end',
         args=["-vpd", "trace.vpd"], expect_error=True,
         expected="not implemented", artifact="trace.vpd", artifact_absent=True),
    dict(id="unknown_plus_switch", body='initial begin $display("DONE"); $finish; end',
         args=["+notimingcheck"], expected="DONE", require_option=True,
         note="Acceptance is not evidence of the requested simulator option; inspect CliConfig.plusargs."),
]

if sys.platform == "win32":
    library = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "msvcrt.dll"
    if library.is_file():
        CASES.append(dict(
            id="dpi_c_int_import",
            source='module tb; import "DPI-C" function int abs(input int n); '
                   'initial begin $display("dpi=%0d",abs(-7)); $finish; end endmodule',
            args=["-sv_lib", str(library)],
            expected="dpi=7",
            note="Windows C runtime abs() verifies a native ABI call, not VCS ABI parity"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable", type=Path)
    parser.add_argument("--strict", action="store_true",
                        help="Exit nonzero if any probe is not a match (a compatibility gate)")
    parser.add_argument("--output", type=Path, default=Path("docs/audit/probe_results.json"))
    opts = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(root)
    command = [str(opts.executable.resolve())] if opts.executable else [sys.executable, "-m", "svstudio"]
    results = []
    for case in CASES:
        with tempfile.TemporaryDirectory(prefix="svstudio-audit-") as folder:
            cwd = Path(folder)
            if case["id"] == "protected_ip_authorized":
                import base64
                from cryptography.hazmat.primitives import padding, serialization
                from cryptography.hazmat.primitives.asymmetric import padding as rsa_padding, rsa
                from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
                private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
                (cwd / "owner.pem").write_bytes(private.private_bytes(
                    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption()))
                key = os.urandom(16)
                iv = os.urandom(16)
                padder = padding.PKCS7(128).padder()
                plain = b'initial begin $display("protected=7"); $finish; end'
                padded = padder.update(plain) + padder.finalize()
                encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
                data = iv + encryptor.update(padded) + encryptor.finalize()
                wrapped = private.public_key().encrypt(key, rsa_padding.PKCS1v15())
                source = ('module tb;\n`pragma protect begin_protected\n'
                          '`pragma protect version=1\n'
                          '`pragma protect key_keyowner="SVStudio", key_keyname="AUDIT", key_method="rsa"\n'
                          '`pragma protect key_block\n' + base64.b64encode(wrapped).decode() +
                          '\n`pragma protect data_method="aes128-cbc"\n'
                          '`pragma protect data_block\n' + base64.b64encode(data).decode() +
                          '\n`pragma protect end_protected\nendmodule\n')
            else:
                source = case.get("source", f"module tb;\n{case.get('body', '')}\nendmodule\n")
            (cwd / "tb.sv").write_text(source, encoding="utf-8")
            for name, text in case.get("files", {}).items():
                (cwd / name).write_text(text, encoding="utf-8")
            argv = ["run", "tb.sv", "-s", "tb", *case.get("args", [])]
            if case.get("mode") == "dve":
                argv = ["dve", *case["args"]]
            result = {key: value for key, value in case.items() if key not in ("body", "source")}
            result["source"] = source
            try:
                if case.get("mode") == "snapshot":
                    built = subprocess.run([*command, "vcs", "tb.sv", "-s", "tb", "-o", "simv"],
                                           cwd=cwd, env=env, capture_output=True, text=True, timeout=5)
                    if built.returncode:
                        raise RuntimeError(built.stdout + built.stderr)
                    argv = ["simv", "--snapshot", str(cwd / "simv.svstudio.json"), *case.get("args", [])]
                run = subprocess.run([*command, *argv], cwd=cwd, env=env,
                                     capture_output=True, text=True, timeout=5)
                output = run.stdout + run.stderr
                result.update(returncode=run.returncode, stdout=run.stdout, stderr=run.stderr)
                if case.get("expect_error"):
                    matched = run.returncode != 0 and ("error" in output.lower() or "unsupported" in output.lower())
                else:
                    matched = run.returncode == 0 and case["expected"] in output
                    matched = matched and case.get("absent", "\0") not in output
                if case.get("artifact"):
                    path = cwd / case["artifact"]
                    text = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
                    result["artifact_text"] = text
                    if case.get("artifact_absent"):
                        matched = matched and not path.exists()
                    if "artifact_contains" in case:
                        matched = matched and case["artifact_contains"] in text
                    if "artifact_not_starts" in case:
                        matched = matched and bool(text) and not text.startswith(case["artifact_not_starts"])
                result["status"] = "MATCH" if matched else ("REJECTED" if run.returncode else "MISMATCH")
                if case.get("require_option") and run.returncode == 0:
                    result["status"] = "UNVERIFIED_ACCEPTANCE"
            except subprocess.TimeoutExpired:
                result["status"] = "TIMEOUT"
            except Exception as exc:
                result.update(status="HARNESS_ERROR", error=str(exc))
            results.append(result)
            print(f"{case['id']}: {result['status']}")
    report = {
        "date": datetime.now(timezone.utc).isoformat(),
        "runtime": str(opts.executable) if opts.executable else "source checkout",
        "scope": "Targeted audit probes, not exhaustive conformance or VCS differential testing",
        "summary": dict(Counter(result["status"] for result in results)),
        "results": results,
    }
    opts.output.parent.mkdir(parents=True, exist_ok=True)
    opts.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"]))
    return int(opts.strict and any(result["status"] != "MATCH" for result in results))


if __name__ == "__main__":
    raise SystemExit(main())
