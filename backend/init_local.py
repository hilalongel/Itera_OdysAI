"""Create a first-run local configuration while preserving existing settings."""

from pathlib import Path
import secrets


def create_local_env(folder: Path) -> bool:
    template = (folder / ".env.example").read_text(encoding="utf-8")
    if template.splitlines().count("JWT_SECRET=") != 1:
        raise ValueError("Expected one empty JWT_SECRET in .env.example")
    configured = template.replace("JWT_SECRET=\n", f"JWT_SECRET={secrets.token_hex(32)}\n", 1)
    configured = configured.replace("ODYS_LOCAL_HTTP=0", "ODYS_LOCAL_HTTP=1")
    try:
        with (folder / ".env").open("x", encoding="utf-8") as output:
            output.write(configured)
    except FileExistsError:
        return False
    return True


if __name__ == "__main__":
    if create_local_env(Path(__file__).resolve().parent):
        print("Created backend/.env for local development. Add GROQ_API_KEY to enable chat.")
    else:
        print("Kept the existing backend/.env. Check .env.example for new settings.")
