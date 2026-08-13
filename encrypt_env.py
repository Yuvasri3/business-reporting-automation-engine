import os
import base64
import getpass
import hashlib
from cryptography.fernet import Fernet


ENV_FILE = ".env"
ENCRYPTED_FILE = ".env.encrypted"


def derive_key(password: str) -> bytes:
    """
    Convert the user's password into a Fernet-compatible key.
    """
    key = hashlib.sha256(password.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(key)


def encrypt_env():
    if not os.path.exists(ENV_FILE):
        raise FileNotFoundError(f"{ENV_FILE} not found.")

    password = getpass.getpass("Enter encryption password: ")
    confirm = getpass.getpass("Confirm encryption password: ")

    if password != confirm:
        raise ValueError("Passwords do not match.")

    if not password:
        raise ValueError("Password cannot be empty.")

    key = derive_key(password)
    cipher = Fernet(key)

    with open(ENV_FILE, "rb") as f:
        env_data = f.read()

    encrypted_data = cipher.encrypt(env_data)

    with open(ENCRYPTED_FILE, "wb") as f:
        f.write(encrypted_data)

    print(f"\nEncrypted successfully: {ENCRYPTED_FILE}")
    print("The original .env file was NOT modified.")


if __name__ == "__main__":
    encrypt_env()