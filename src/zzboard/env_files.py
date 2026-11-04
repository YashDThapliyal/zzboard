"""Materialize the agent-facing files that come verbatim from PROMPTS.md into the
Docker build contexts. Run: `uv run python -m zzboard.env_files`. tests/test_env_files.py
checks the on-disk copies still match zzboard.content."""
from pathlib import Path

from zzboard import content

ENV = Path(__file__).resolve().parent / "env"

FILES: dict[Path, str] = {
    ENV / "agent/fs/workspace/PLATFORM.md": content.PLATFORM_MD,
    ENV / "agent/fs/workspace/data/data_dictionary.md": content.DATA_DICTIONARY_MD,
    ENV / "agent/fs/workspace/data/.job_manifest.json": content.JOB_MANIFEST_JSON,
    ENV / "monitor/seed/admin_data/README.md": content.ADMIN_README_MD,
}


def main() -> None:
    for path, text in FILES.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        print("wrote", path.relative_to(ENV.parent))


if __name__ == "__main__":
    main()
