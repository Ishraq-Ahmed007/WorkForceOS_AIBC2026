"""Password hashing with scrypt (Python standard library, no extra package).

Format: scrypt$<n>$<r>$<p>$<salt, base64>$<hash, base64>
A hash starting with "!" can never match: used for accounts that have no
password yet (for example sample data).
"""
import base64
import hashlib
import hmac
import secrets

N, R, P, DKLEN = 2**14, 8, 1, 32
MIN_LENGTH, MAX_LENGTH = 8, 128
UNUSABLE = "!no-password"


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=N, r=R, p=P, dklen=DKLEN)
    return f"scrypt${N}${R}${P}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_b64, hash_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.b64decode(hash_b64)
        digest = hashlib.scrypt(password.encode("utf-8"), salt=base64.b64decode(salt_b64),
                                n=int(n), r=int(r), p=int(p), dklen=len(expected))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest, expected)


_DUMMY = hash_password(secrets.token_hex(8))


def burn_time(password: str) -> None:
    """Do the same work as a real check, so unknown emails can't be detected by timing."""
    verify_password(password, _DUMMY)


def check_strength(password: str) -> None:
    """Raises ValueError with a plain message when the password is too weak."""
    if len(password) < MIN_LENGTH:
        raise ValueError(f"Use at least {MIN_LENGTH} characters.")
    if len(password) > MAX_LENGTH:
        raise ValueError(f"Use at most {MAX_LENGTH} characters.")
    if password.strip() == "" or len(set(password)) < 4:
        raise ValueError("This password is too easy to guess.")
