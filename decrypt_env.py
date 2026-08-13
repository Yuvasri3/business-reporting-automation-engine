import os
import base64
import getpass
import hashlib
from cryptography.fernet import Fernet, InvalidToken


ENCRYPTED_FILE = ".env.encrypted"
ENV_FILE = ".env"


def derive_key(password: str) -> bytes:
    key = hashlib.sha256(password.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(key)


def decrypt_env():
    if not os.path.exists(ENCRYPTED_FILE):
        raise FileNotFoundError(
            f"{ENCRYPTED_FILE} not found."
        )

    password = getpass.getpass("Enter decryption password: ")

    if not password:
        raise ValueError("Password cannot be empty.")

    key = derive_key(password)
    cipher = Fernet(key)

    try:
        with open(ENCRYPTED_FILE, "rb") as f:
            encrypted_data = f.read()

        decrypted_data = cipher.decrypt(encrypted_data)

    except InvalidToken:
        raise ValueError(
            "Decryption failed. Incorrect password or corrupted file."
        )

    with open(ENV_FILE, "wb") as f:
        f.write(decrypted_data)

    print(f"\nDecrypted successfully: {ENV_FILE}")


if __name__ == "__main__":
    decrypt_env()