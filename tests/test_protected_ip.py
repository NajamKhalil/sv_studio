"""Protected-source rejection must fail closed, never silently compile a stub."""

import base64
import io
import os
import subprocess
import sys
import unittest
from pathlib import Path

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.diagnostics import DiagnosticError

try:
    from .support import source_files
except ImportError:
    from support import source_files


class ProtectedIPTests(unittest.TestCase):
    @staticmethod
    def encrypted_block(plaintext, private_key):
        from cryptography.hazmat.primitives import padding
        from cryptography.hazmat.primitives.asymmetric import padding as rsa_padding
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        key = os.urandom(16)
        iv = os.urandom(16)
        padder = padding.PKCS7(128).padder()
        padded = padder.update(plaintext.encode()) + padder.finalize()
        encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
        data = iv + encryptor.update(padded) + encryptor.finalize()
        wrapped = private_key.public_key().encrypt(key, rsa_padding.PKCS1v15())
        return "\n".join((
            "`pragma protect begin_protected",
            "`pragma protect version=1",
            '`pragma protect key_keyowner="SVStudio", key_keyname="TEST", key_method="rsa"',
            '`pragma protect encoding=(enctype="base64")',
            "`pragma protect key_block",
            base64.b64encode(wrapped).decode(),
            '`pragma protect data_method="aes128-cbc"',
            "`pragma protect data_block",
            base64.b64encode(data).decode(),
            "`pragma protect end_protected",
        ))

    def test_authorized_verilog_decrypts_and_snapshot_requires_key_again(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = private.private_bytes(serialization.Encoding.PEM,
                                    serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()).decode()
        protected = ("module tb;\n" +
                     self.encrypted_block('initial begin $display("protected=7"); $finish; end',
                                          private) + "\nendmodule\n")
        with source_files({"tb.sv": protected, "owner.pem": pem}) as root:
            env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]))
            command = [sys.executable, "-m", "svstudio"]
            result = subprocess.run([*command, "run", "tb.sv", "-s", "tb",
                                     "--protect-key", "TEST=owner.pem"], cwd=root, env=env,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("protected=7", result.stdout)
            build = subprocess.run([*command, "vcs", "tb.sv", "-s", "tb",
                                    "-o", "simv", "--protect-key", "TEST=owner.pem"],
                                   cwd=root, env=env, capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
            snapshot = (root / "simv.svstudio.json").read_text(encoding="utf-8")
            self.assertNotIn("PRIVATE KEY", snapshot)
            self.assertNotIn("owner.pem", snapshot)
            without_key = subprocess.run([*command, "simv", "--snapshot",
                                          str(root / "simv.svstudio.json")], cwd=root, env=env,
                                         capture_output=True, text=True)
            self.assertNotEqual(without_key.returncode, 0)
            with_key = subprocess.run([*command, "simv", "--snapshot",
                                       str(root / "simv.svstudio.json"),
                                       "--protect-key", "TEST=owner.pem"], cwd=root, env=env,
                                      capture_output=True, text=True)
            self.assertEqual(with_key.returncode, 0, with_key.stdout + with_key.stderr)
            self.assertIn("protected=7", with_key.stdout)

    def test_wrong_key_and_rights_metadata_fail_closed(self):
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.hazmat.primitives import serialization
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        block = self.encrypted_block("initial $finish;", private)
        source = "module tb;\n" + block + "\nendmodule\n"
        wrong_pem = other.private_bytes(serialization.Encoding.PEM,
                                        serialization.PrivateFormat.PKCS8,
                                        serialization.NoEncryption()).decode()
        with source_files({"tb.sv": source, "wrong.pem": wrong_pem}) as root:
            with self.assertRaises(DiagnosticError) as caught:
                compile_sources(CompilationOptions(files=[str(root / "tb.sv")],
                                                    top="tb", protected_keys={"TEST": str(root / "wrong.pem")}))
            self.assertIn("decryption failed", str(caught.exception))
        source = source.replace("`pragma protect version=1",
                                "`pragma protect version=1\n`pragma protect data_usage=simulation")
        with source_files({"tb.sv": source}) as root:
            with self.assertRaises(DiagnosticError) as caught:
                compile_sources(CompilationOptions(files=[str(root / "tb.sv")],
                                                    top="tb", protected_keys={"TEST": "missing.pem"}))
            self.assertIn("IEEE 1735", str(caught.exception))

    def test_tampered_and_duplicate_envelopes_fail_closed(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = private.private_bytes(serialization.Encoding.PEM,
                                    serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()).decode()
        block = self.encrypted_block("initial $finish;", private)
        variants = (
            block.replace("version=1", "version=2"),
            block.replace("version=1", "version=1, version=2"),
            block.replace("version=1", "version=1\n`pragma protect license_expiration=1"),
            block.replace("`pragma protect end_protected", "`pragma protect version=1\n`pragma protect end_protected"),
            block.replace("`pragma protect data_block\n", "`pragma protect data_block\nNOT BASE64!\n"),
        )
        for variant in variants:
            with self.subTest(variant=variant), source_files({
                    "tb.sv": "module tb;\n" + variant + "\nendmodule\n",
                    "owner.pem": pem}) as root:
                with self.assertRaises(DiagnosticError):
                    compile_sources(CompilationOptions(
                        files=[str(root / "tb.sv")], top="tb",
                        protected_keys={"TEST": str(root / "owner.pem")}))

    def test_authorized_vhdl_protected_architecture_in_mixed_design(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from svstudio.kernel import Kernel
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = private.private_bytes(serialization.Encoding.PEM,
                                    serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()).decode()
        envelope = self.encrypted_block("y <= a;", private).replace(
            "`pragma protect", "`protect")
        vhdl = ("entity gate is port(a: in std_logic; y: out std_logic); end gate;\n"
                "architecture rtl of gate is begin\n" + envelope + "\nend rtl;\n")
        sv = ("""module tb; bit a=1; wire y; gate u(.a(a),.y(y));
              initial begin #1 $display("secure=%b",y); $finish; end endmodule""")
        with source_files({"tb.sv": sv, "gate.vhd": vhdl, "key.pem": pem}) as root:
            compilation = compile_sources(CompilationOptions(
                files=[str(root / "tb.sv"), str(root / "gate.vhd")], top="tb",
                protected_keys={"TEST": str(root / "key.pem")}))
            output = io.StringIO()
            code = Kernel(compilation.design, stdout=output).run()
        self.assertEqual(code, 0)
        self.assertIn("secure=1", output.getvalue())

    def test_authorized_protected_include(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from svstudio.kernel import Kernel
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = private.private_bytes(serialization.Encoding.PEM,
                                    serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()).decode()
        block = self.encrypted_block('initial begin $display("included=1"); $finish; end',
                                     private)
        with source_files({
            "tb.sv": 'module tb;\n`include "secure.svh"\nendmodule\n',
            "secure.svh": block + "\n",
            "owner.pem": pem,
        }) as root:
            compilation = compile_sources(CompilationOptions(
                files=[str(root / "tb.sv")], top="tb",
                protected_keys={"TEST": str(root / "owner.pem")}))
            output = io.StringIO()
            code = Kernel(compilation.design, stdout=output).run()
        self.assertEqual(code, 0)
        self.assertIn("included=1", output.getvalue())

    def test_native_backend_rejects_key_before_codegen(self):
        with source_files({"tb.sv": "module tb; initial $finish; endmodule"}) as root:
            result = subprocess.run(
                [sys.executable, "-m", "svstudio", "vcs", "--native", "tb.sv",
                 "--protect-key", "TEST=missing.pem", "-s", "tb"],
                cwd=root,
                env=dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1])),
                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("generated files may expose plaintext", result.stderr)

    def test_active_protected_verilog_block_rejected(self):
        source = """module secret(output wire y);
`pragma protect begin_protected
`pragma protect version=1
`pragma protect key_keyowner="Synopsys", key_method="rsa"
`pragma protect data_method="aes128-cbc"
`pragma protect data_block
U0VDUkVU
`pragma protect end_protected
endmodule
"""
        with source_files({"secret.sv": source}) as root:
            with self.assertRaises(DiagnosticError) as caught:
                compile_sources(CompilationOptions(files=[str(root / "secret.sv")],
                                                   top="secret"))
        diagnostic = caught.exception.diagnostics[0]
        self.assertEqual(diagnostic.location.line, 2)
        self.assertIn("IEEE 1735", diagnostic.message)

    def test_protected_include_is_rejected_at_original_location(self):
        with source_files({
            "tb.sv": '`include "encrypted.svh"\nmodule tb; endmodule\n',
            "encrypted.svh": "`pragma protect begin_protected\n`pragma protect data_block\nAA==\n",
        }) as root:
            with self.assertRaises(DiagnosticError) as caught:
                compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
        self.assertTrue(caught.exception.diagnostics[0].location.file.endswith("encrypted.svh"))

    def test_inactive_and_commented_pragma_does_not_reject(self):
        source = """// `pragma protect data_block
`ifdef MISSING
`pragma protect begin_protected
`endif
module tb; initial $finish; endmodule
"""
        with source_files({"tb.sv": source}) as root:
            compilation = compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
        self.assertEqual(compilation.design.top.name, "tb")

    def test_vhdl_protect_is_diagnosed(self):
        source = """entity tb is port(a: in std_logic; y: out std_logic); end tb;
architecture rtl of tb is begin
`protect begin_protected
`protect data_block
AA==
`protect end_protected
end rtl;
"""
        with source_files({"tb.vhd": source}) as root:
            with self.assertRaises(DiagnosticError) as caught:
                compile_sources(CompilationOptions(files=[str(root / "tb.vhd")], top="tb"))
        self.assertEqual(caught.exception.diagnostics[0].location.line, 3)
        self.assertIn("IEEE 1735", caught.exception.diagnostics[0].message)


if __name__ == "__main__":
    unittest.main()
