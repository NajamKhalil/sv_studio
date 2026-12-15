"""Authorized, restricted IEEE 1735 v1 protected-source envelope decoding."""

from __future__ import annotations

import base64
import binascii
import re
from pathlib import Path

from .diagnostics import DiagnosticBag, SourceLocation

_DIRECTIVE = re.compile(r"^\s*`(?:pragma\s+)?protect\s+(.+?)\s*$", re.I)
_FIELDS = re.compile(r'([a-z_]+)\s*=\s*("[^"]*"|\d+)', re.I)
_SAFE_FIELDS = {"version", "key_keyowner", "key_keyname", "key_method",
                "data_method"}
_MAX_BLOCK = 16 * 1024 * 1024


def _fail(diag: DiagnosticBag, message: str, file: str, line: int) -> None:
    diag.error(f"IEEE 1735: {message}", SourceLocation(file, line, 1))
    diag.raise_if_errors()


def _fields(line: str, diag: DiagnosticBag, file: str, lineno: int) -> dict[str, str]:
    pairs = _FIELDS.findall(line)
    result = {name.lower(): value.strip('"') for name, value in pairs}
    if len(result) != len(pairs):
        _fail(diag, "duplicate protected-source metadata", file, lineno)
    if re.sub(r"[\s,]+", "", _FIELDS.sub("", line)):
        _fail(diag, "malformed protected-source metadata", file, lineno)
    if any(name not in _SAFE_FIELDS for name in result):
        _fail(diag, "rights, licensing or unknown protected-source metadata is unsupported",
              file, lineno)
    return result


def decrypt_envelopes(text: str, filename: str, keys: dict[str, str],
                      diag: DiagnosticBag, *, vhdl: bool = False) -> str:
    """Replace project-owned v1-profile blocks in memory; never write plaintext to disk."""
    lines = text.splitlines(keepends=True)
    result: list[str] = []
    index = 0
    while index < len(lines):
        match = _DIRECTIVE.match(lines[index])
        if not match:
            result.append(lines[index])
            index += 1
            continue
        action = match.group(1).strip().lower()
        if action != "begin_protected":
            _fail(diag, "protected directive outside a supported envelope",
                  filename, index + 1)
        start = index + 1
        if not keys:
            _fail(diag, "no authorized SVStudio private key provided", filename, start)
        index += 1
        fields: dict[str, str] = {}
        key_blocks: list[tuple[str, str, str, bytes]] = []
        data: bytes | None = None
        encoding_seen = False
        while index < len(lines):
            location = index + 1
            directive = _DIRECTIVE.match(lines[index])
            if directive is None:
                _fail(diag, "unexpected content in protected envelope", filename, location)
            action = directive.group(1).strip()
            command = action.lower()
            index += 1
            if command == "end_protected":
                break
            if command in ("key_block", "data_block"):
                if command == "key_block" and (not fields.get("key_keyowner")
                                               or not fields.get("key_keyname")
                                               or fields.get("key_method", "").lower() != "rsa"):
                    _fail(diag, "key block needs owner, name and RSA method", filename, location)
                if command == "data_block" and fields.get("data_method", "").lower() != "aes128-cbc":
                    _fail(diag, "data block needs AES128-CBC method", filename, location)
                encoded: list[str] = []
                while index < len(lines) and not _DIRECTIVE.match(lines[index]):
                    encoded.append(lines[index].strip())
                    index += 1
                raw = "".join(encoded)
                if not raw or len(raw) > _MAX_BLOCK:
                    _fail(diag, "empty or oversized protected block", filename, location)
                try:
                    block = base64.b64decode(raw, validate=True)
                except (ValueError, binascii.Error):
                    _fail(diag, "invalid base64 protected block", filename, location)
                if command == "key_block":
                    key_blocks.append((fields.get("key_keyowner", ""),
                                       fields.get("key_keyname", ""),
                                       fields.get("key_method", "").lower(), block))
                elif data is None:
                    data = block
                else:
                    _fail(diag, "multiple data blocks are unsupported", filename, location)
                continue
            if command.startswith("encoding"):
                if data is not None:
                    _fail(diag, "encoding after data block is unsupported", filename, location)
                if encoding_seen:
                    _fail(diag, "duplicate encoding directive", filename, location)
                encoding_seen = True
                if not re.fullmatch(r'encoding\s*=\s*\(\s*enctype\s*=\s*"base64"'
                                    r'(?:\s*,\s*(?:line_length|bytes)\s*=\s*\d+)*\s*\)',
                                    action, re.I):
                    _fail(diag, "only base64 encoding is supported", filename, location)
                continue
            if data is not None:
                _fail(diag, "metadata after data block is unsupported", filename, location)
            for name, value in _fields(action, diag, filename, location).items():
                if name in fields and fields[name] != value:
                    _fail(diag, f"conflicting protected-source metadata {name!r}",
                          filename, location)
                fields[name] = value
        else:
            _fail(diag, "unterminated protected envelope", filename, start)
        if fields.get("version") != "1" or fields.get("data_method", "").lower() != "aes128-cbc":
            _fail(diag, "only version 1 AES128-CBC is supported", filename, start)
        if data is None or not key_blocks:
            _fail(diag, "missing protected key or data block", filename, start)
        chosen = next(((name, block) for owner, name, method, block in key_blocks
                       if owner == "SVStudio" and method == "rsa" and name in keys), None)
        if chosen is None:
            _fail(diag, "no authorized SVStudio key block or private key", filename, start)
        name, encrypted_key = chosen
        try:
            from cryptography.hazmat.primitives import padding, serialization
            from cryptography.hazmat.primitives.asymmetric import padding as rsa_padding
            from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

            private_key = serialization.load_pem_private_key(
                Path(keys[name]).read_bytes(), password=None)
            session_key = private_key.decrypt(encrypted_key, rsa_padding.PKCS1v15())
            if len(session_key) != 16 or len(data) < 32 or len(data) % 16:
                raise ValueError("invalid protected block size")
            decryptor = Cipher(algorithms.AES(session_key), modes.CBC(data[:16])).decryptor()
            padded = decryptor.update(data[16:]) + decryptor.finalize()
            unpadder = padding.PKCS7(128).unpadder()
            plaintext = (unpadder.update(padded) + unpadder.finalize()).decode("utf-8")
        except (OSError, ValueError, TypeError, ImportError):
            _fail(diag, f"decryption failed or crypto backend unavailable for {name!r}",
                  filename, start)
        if re.search(r"(?m)^\s*`(?:pragma\s+)?protect\b", plaintext, re.I):
            _fail(diag, "nested protected content is unsupported", filename, start)
        result.append(plaintext + ("\n" if not plaintext.endswith("\n") else ""))
    return "".join(result)
