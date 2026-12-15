# Protected / encrypted IP (partial, project-owned profile)

`sv_studio` can compile and simulate an **authorized, project-owned** protected
block using a restricted IEEE 1735 version-1-shaped envelope. The tested
profile uses `key_keyowner="SVStudio"`, `key_keyname` matching a supplied
private-key name, `key_method="rsa"` (RSA PKCS#1 v1.5 wrapping a 16-byte
session key), `data_method="aes128-cbc"` (16-byte IV prefix and PKCS#7
padding), and base64 `key_block` and `data_block`. The private key is a
project-owned, unencrypted PEM. A matching envelope can be placed inside a
SystemVerilog module or a VHDL architecture; supported decrypted HDL is
compiled by the existing language frontends.

```text
svstudio run tb.sv --protect-key TEST=owner-private.pem
vcs tb.sv --protect-key TEST=owner-private.pem -o simv
simv --protect-key TEST=owner-private.pem
```

The snapshot records the **encrypted source path only**, not the private key,
its path, or decrypted source. The source and key must remain available at
runtime. `cryptography>=45,<47` is required and included as a Windows build
dependency. Key mismatch, malformed base64, unknown metadata and rights
directives fail closed. Active protected sources without an authorized key
still fail with source-located diagnostics. The separate `--native` backend
rejects `--protect-key` because generated C/object files may expose plaintext.

**Important limits:** This is *not* verified IEEE 1735 or Synopsys VCS
interoperability. The profile has no authenticated payload or rights/license
enforcement; AES-CBC v1 does not establish integrity against tampering.
Never use it to enforce confidentiality or licensing against an untrusted
user who controls the simulator. The current frontend handles only one
project-owned key block per matching key name and limited metadata; it cannot
decrypt vendor-protected IP and never attempts to obtain vendor private keys.
Plaintext is not intentionally written to disk, but it exists in Python
memory and may appear in compiler diagnostics, debugger state, process dumps,
or other outputs. Do not use this workflow for confidential IP until those
surfaces, cryptographic authenticity and policy enforcement are audited.
The installed Windows app has **not** been rebuilt or audited.

References for future interoperability and security work:

- [IEEE 1735 overview and Aldec interoperability notes](https://support.aldec.com/en/support/resources/documentation/articles/1650)
- [Intel documentation for IEEE 1735 v1 interoperability](https://www.intel.com/content/www/us/en/docs/programmable/683463/25-3/support-for-the-ieee-1735-encryption.html)
- [Analysis of weaknesses in P1735 cryptographic design](https://acmccs.github.io/papers/p1533-chhotarayA.pdf)

The reference VCS release has not been chosen. Next: use authorized
interoperability vectors, implement an authenticated/rights-aware profile,
audit plaintext exposure, and verify a standalone Windows installation.
