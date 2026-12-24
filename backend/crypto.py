"""MySQL AES-256-CBC around the Argon2 hash. The key stays in .env, outside the database."""
import os
import re
import secrets

from fastapi import HTTPException

USE_CBC = "SET SESSION block_encryption_mode = 'aes-256-cbc'"
# Fills the columns (password_hash, password_iv) with the parameters from sealed().
SEALED = "AES_ENCRYPT(%s, UNHEX(%s), UNHEX(%s)), UNHEX(%s)"
# NULL for accounts without a usable password. AES_DECRYPT would raise on a NULL IV.
OPENED = "IF(password_iv IS NULL, NULL, AES_DECRYPT(password_hash, UNHEX(%s), password_iv))"


def encryption_key() -> str:
    key = os.environ.get("LF_ENC_KEY", "")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", key):
        raise HTTPException(503, "Configure LF_ENC_KEY as 64 hexadecimal characters")
    return key


def sealed(password_hash: str, key: str) -> tuple[str, str, str, str]:
    iv = secrets.token_hex(16)  # a fresh IV for every stored value
    return password_hash, key, iv, iv
