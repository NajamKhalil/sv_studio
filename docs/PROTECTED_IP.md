# Protected / encrypted IP (missing)

IEEE 1735 encrypted HDL is **not supported**. Active Verilog/SystemVerilog
`` `pragma protect `` and VHDL `` `protect `` directives fail with
source-located errors, including protected SV include files. This prevents
the former silent preprocessor drop of `` `pragma protect `` directives
from making an encrypted module appear to compile with an empty body.
Inactive `ifdef branches and commented-out directives are not errors.
Detection and rejection are **not** decryption or simulation support.

Real protected-IP support requires an authorized private key matching a
`key_keyowner`/`key_keyname` envelope, correct IEEE 1735 version-specific RSA
session-key handling and AES data-block processing, integrity/rights and
license enforcement, and preserving plaintext confidentiality during
compile, logs, snapshots and debug. Vendor-protected VCS IP cannot be
decrypted with the public key alone; we do not ship or attempt to extract
Synopsys private keys. No plaintext fallback or encryption-themed wrapper
is counted as implementation.

References for future authorized implementation:

- [IEEE 1735 overview and Aldec interoperability notes](https://support.aldec.com/en/support/resources/documentation/articles/1650)
- [Intel documentation for IEEE 1735 v1 interoperability](https://www.intel.com/content/www/us/en/docs/programmable/683463/25-3/support-for-the-ieee-1735-encryption.html)
- [Microchip secure IP flow: envelope examples](https://ww1.microchip.com/downloads/aemDocuments/documents/FPGA/swdocs/libero/libero_soc_secure_ip_ug_2025_1.pdf)

The reference VCS release and authorized test-key fixture have not been
selected. Next implementation requires a key pair owned by this project
(not another vendor's private key), test vectors and a vetted cryptographic
backend distributed with the Windows installer. Installed-product validation
is outstanding.
