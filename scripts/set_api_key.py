"""Set the local Job API key without echoing it or putting it in shell history."""
import getpass
import os
import sys
from pathlib import Path

from dotenv import set_key


def main():
    if not sys.stdin.isatty():
        raise SystemExit('Run this helper directly in your terminal for hidden input.')
    root = Path(__file__).resolve().parents[1]
    env = root / '.env'
    key = getpass.getpass('Job API key (hidden): ').strip()
    if not key:
        raise SystemExit('No key entered. Nothing changed.')
    if any(char.isspace() or ord(char) < 32 for char in key):
        raise SystemExit('Key contains whitespace or control characters. Nothing changed.')
    if not env.exists():
        env.write_text((root / '.env.example').read_text())
    os.chmod(env, 0o600)
    set_key(str(env), 'JOB_API_KEY', key, quote_mode='always')
    os.chmod(env, 0o600)
    print('API key saved to .env. Its value has not been displayed.')
    print('Restart the Flask backend to load it.')


if __name__ == '__main__':
    main()
