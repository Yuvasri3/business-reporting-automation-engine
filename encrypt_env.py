"""
Environment File Encryption & Decryption Utility
--------------------------------------------------
Uses Python cryptography (Fernet AES-128-CBC / HMAC-SHA256) to encrypt and decrypt individual .env values or whole files.

Usage:
    # Encrypt values in .env file directly (in-place)
    python encrypt_env.py --encrypt-in-place

    # Decrypt encrypted .env values back to plain text
    python encrypt_env.py --decrypt-in-place

    # Use in Python scripts:
    #   from encrypt_env import decrypt, getenv_decrypted
    #   db_pass = decrypt(os.getenv("DB_PASSWORD"))
    #   db_user = getenv_decrypted("DB_USER")
"""

import os
import sys
import argparse
from cryptography.fernet import Fernet
from dotenv import load_dotenv

KEY_FILE = ".env.key"
ENV_FILE = ".env"

def get_or_create_key(key_file=KEY_FILE) -> bytes:
    """Retrieve encryption key from ENV_KEY environment variable or key file."""
    env_key = os.getenv("ENV_KEY")
    if env_key:
        return env_key.encode('utf-8')
    
    if os.path.exists(key_file):
        with open(key_file, "rb") as f:
            return f.read().strip()
    
    # Generate new key
    key = Fernet.generate_key()
    with open(key_file, "wb") as f:
        f.write(key)
    print(f"[KEY] Generated new secret key saved to: {key_file}")
    return key

def encrypt_val(val: str, key=None) -> str:
    """Encrypt a single plaintext value string into ENC(ciphertext)."""
    if not val or val.startswith("ENC("):
        return val
    if key is None:
        key = get_or_create_key()
    fernet = Fernet(key)
    encrypted_bytes = fernet.encrypt(val.encode('utf-8'))
    return f"ENC({encrypted_bytes.decode('utf-8')})"

def decrypt(val: str, key=None) -> str:
    """Decrypt ENC(ciphertext) or raw ciphertext back to plaintext. Returns val if unencrypted."""
    if not val or not isinstance(val, str):
        return val
    token = val.strip()
    if token.startswith("ENC(") and token.endswith(")"):
        token = token[4:-1]
    elif not token.startswith("gAAAAA"):
        # Not a Fernet ciphertext
        return val
    
    try:
        if key is None:
            key = get_or_create_key()
        fernet = Fernet(key)
        return fernet.decrypt(token.encode('utf-8')).decode('utf-8')
    except Exception:
        # Fallback to original value if decryption fails
        return val

def getenv_decrypted(key_name: str, default: str = None) -> str:
    """Retrieve an environment variable and return its decrypted plaintext value."""
    raw_val = os.getenv(key_name, default)
    if raw_val is None:
        return None
    return decrypt(raw_val)

def encrypt_env_in_place(env_path=ENV_FILE, key=None) -> None:
    """Encrypt values inside .env file in-place."""
    if not os.path.exists(env_path):
        raise FileNotFoundError(f"Environment file '{env_path}' not found.")
    
    if key is None:
        key = get_or_create_key()
    
    with open(env_path, "r", encoding="utf-8") as f:
        lines = f.readlines()
    
    new_lines = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in line:
            key_part, val_part = line.split("=", 1)
            raw_val = val_part.strip()
            # Remove surrounding quotes if present
            if (raw_val.startswith('"') and raw_val.endswith('"')) or (raw_val.startswith("'") and raw_val.endswith("'")):
                raw_val = raw_val[1:-1]
            if raw_val:
                enc_val = encrypt_val(raw_val, key=key)
                new_lines.append(f"{key_part}={enc_val}\n")
            else:
                new_lines.append(line)
        else:
            new_lines.append(line)
            
    with open(env_path, "w", encoding="utf-8") as f:
        f.writelines(new_lines)
    print(f"[ENCRYPT] Encrypted values in '{env_path}' in-place successfully.")

def decrypt_env_in_place(env_path=ENV_FILE, key=None) -> None:
    """Decrypt values inside .env file in-place back to plaintext."""
    if not os.path.exists(env_path):
        raise FileNotFoundError(f"Environment file '{env_path}' not found.")
    
    if key is None:
        key = get_or_create_key()
        
    with open(env_path, "r", encoding="utf-8") as f:
        lines = f.readlines()
        
    new_lines = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in line:
            key_part, val_part = line.split("=", 1)
            raw_val = val_part.strip()
            dec_val = decrypt(raw_val, key=key)
            new_lines.append(f"{key_part}={dec_val}\n")
        else:
            new_lines.append(line)
            
    with open(env_path, "w", encoding="utf-8") as f:
        f.writelines(new_lines)
    print(f"[DECRYPT] Decrypted values in '{env_path}' in-place successfully.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Encrypt/Decrypt .env values directly")
    parser.add_argument("--encrypt-in-place", action="store_true", help="Encrypt values in .env file directly")
    parser.add_argument("--decrypt-in-place", action="store_true", help="Decrypt values in .env file directly")
    parser.add_argument("--gen-key", action="store_true", help="Generate secret key file")

    args = parser.parse_args()

    if args.gen_key:
        get_or_create_key()
    elif args.encrypt_in_place:
        encrypt_env_in_place()
    elif args.decrypt_in_place:
        decrypt_env_in_place()
    else:
        encrypt_env_in_place()
