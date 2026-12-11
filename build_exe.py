"""Build on the target OS: Windows .exe or Linux ELF binary (not cross-compilation)."""

import subprocess
import sys
from pathlib import Path


def build():
    root = Path(__file__).resolve().parent
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            str(root / "MibToZabbixTemplateGenerator.spec"),
        ],
        cwd=root,
        check=True,
    )
    suffix = ".exe" if sys.platform == "win32" else ""
    print(f"Build terminé : {root / 'dist' / ('MibToZabbixTemplateGenerator' + suffix)}")


if __name__ == "__main__":
    build()
