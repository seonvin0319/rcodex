"""Embedded Linux PKCS#11 worker. No private key or PIN on argv/stdout."""
import hashlib
import os
import re
import stat
import sys
from pathlib import Path

import pkcs11 as p
from pkcs11 import Attribute as A
from pkcs11.util.ec import encode_ec_public_key, encode_ecdsa_signature, encode_named_curve_parameters


def pin():
    with os.fdopen(os.open(os.environ["RCODEX_PIN_FILE"], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise PermissionError("PIN file must be a private regular file")
        value = f.read(1025).rstrip(b"\r\n")
        if not 0 < len(value) <= 1024:
            raise ValueError("bad PIN length")
        return value.decode()


def check_key(key):
    if (key[A.EXTRACTABLE] or not key[A.NEVER_EXTRACTABLE] or not key[A.SENSITIVE]
            or not key[A.ALWAYS_SENSITIVE] or not key[A.LOCAL] or not key[A.SIGN]):
        raise PermissionError("key protection mismatch")


def operate(session, operation, name, message):
    if not re.fullmatch(r"rcodex_osn_[0-9a-f]{32}", name):
        raise ValueError("invalid key name")
    ident = bytes.fromhex(name[-32:])
    selector = {A.ID: ident, A.LABEL: name, A.KEY_TYPE: p.KeyType.EC}
    if operation == "create":
        if list(session.get_objects(selector)):
            raise ValueError("duplicate key")
        pub, priv = session.generate_keypair(
            p.KeyType.EC, id=ident, label=name, store=True,
            capabilities=p.MechanismFlag.SIGN | p.MechanismFlag.VERIFY,
            public_template={A.EC_PARAMS: encode_named_curve_parameters("secp256r1")},
            private_template={A.SENSITIVE: True, A.EXTRACTABLE: False, A.PRIVATE: True})
        try:
            check_key(priv)
            return encode_ec_public_key(pub)
        except Exception:
            priv.destroy()
            pub.destroy()
            raise
    keys = list(session.get_objects(selector))
    if operation == "delete":
        for key in keys:
            key.destroy()
        return b""
    if operation != "sign":
        raise ValueError("invalid operation")
    priv, = [k for k in keys if k[A.CLASS] == p.ObjectClass.PRIVATE_KEY]
    check_key(priv)
    raw = priv.sign(hashlib.sha256(message).digest(), mechanism=p.Mechanism.ECDSA)
    return encode_ecdsa_signature(raw)


def hardware_token():
    module = Path(os.environ["RCODEX_PKCS11_MODULE"])
    if not module.is_absolute():
        raise ValueError("use an absolute module path")
    token = p.lib(str(module)).get_token(token_label=os.environ["RCODEX_TOKEN_LABEL"])
    if not token.slot.flags & p.SlotFlag.HW_SLOT:
        raise PermissionError("hardware slot required")
    return token


if __name__ == "__main__":
    try:
        token = hardware_token()
        action, key_id = sys.argv[1:]
        with token.open(rw=action != "sign", user_pin=pin()) as session:
            sys.stdout.buffer.write(operate(session, action, key_id, sys.stdin.buffer.read()))
    except Exception as exc:
        sys.exit("PKCS#11 operation failed: " + type(exc).__name__)
