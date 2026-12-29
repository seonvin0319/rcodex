"""Exercise PKCS#11 primitives in isolation. Never enroll a simulated device."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import linux_key as k


class Token(unittest.TestCase):
    def test_lifecycle(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            conf = root / "softhsm.conf"
            conf.write_text(f"directories.tokendir = {root}\n")
            os.environ["SOFTHSM2_CONF"] = str(conf)
            os.environ["RCODEX_TOKEN_LABEL"] = "test"
            subprocess.run(["softhsm2-util","--module",os.environ["RCODEX_PKCS11_MODULE"],"--init-token","--free","--label","test",
                            "--so-pin","23456789","--pin","123456"],check=True)
            module = os.environ["RCODEX_PKCS11_MODULE"]
            token = k.p.lib(module).get_token(token_label="test")
            with self.assertRaises(PermissionError):
                k.hardware_token()
            pin = root / "pin"
            os.environ["RCODEX_PIN_FILE"] = str(pin)
            pin.write_text("123456\n")
            pin.chmod(0o644)
            with self.assertRaises(PermissionError):
                k.pin()
            pin.chmod(0o600)
            name = "rcodex_osn_" + "a"*32
            with token.open(rw=True,user_pin=k.pin()) as session:
                pub = k.operate(session,"create",name,b"")
                self.assertEqual(len(pub),91)
            with token.open(rw=True,user_pin=k.pin()) as session:
                msg = b"local isolated test"
                sig = k.operate(session,"sign",name,msg)
                (root/"pub").write_bytes(pub)
                (root/"sig").write_bytes(sig)
                subprocess.run(["openssl","dgst","-sha256","-keyform","DER","-verify",
                                str(root/"pub"),"-signature",str(root/"sig")],input=msg,check=True)
                k.operate(session,"delete",name,b"")
                with self.assertRaises(ValueError):
                    k.operate(session,"sign",name,msg)


if __name__ == "__main__":
    unittest.main()
