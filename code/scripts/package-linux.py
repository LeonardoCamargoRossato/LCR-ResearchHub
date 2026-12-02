"""Build the public Linux source archive from an explicit allowlist."""
import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[2]
NAME = "LCR-ResearchHub-v1.3.0-linux"
FILES = (
    "README.md", "AGENTS.md", "code/index.html", "code/package.json", "code/package-lock.json",
    "code/tsconfig.json", "code/vite.config.ts", "code/backend/requirements.txt",
    "documentation/installation/LOCAL-RUNTIME.md", "documentation/installation/LOCAL-RUNTIME-V1-3.md", "documentation/integrations/README.md",
    "documentation/integrations/MULTIBASE.md", "documentation/integrations/RAW-ACQUISITION.md",
    "documentation/integrations/PROVIDER-PRIORITIES.md", "documentation/integrations/INVENTORY-V1-3.md",
    "documentation/decision-archive/ADR-005-file-backed-acquisition.md", "documentation/decision-archive/ADR-003-scientific-local-runtime.md",
    "documentation/decision-archive/ADR-004-local-multibase.md", "documentation/agents-archive/BUILDER_V1_2.md",
    "documentation/agents-archive/BUILDER-local-multibase.md",
)
DIRECTORIES = ("code/src", "code/backend/app", "code/scripts")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--build", default="local")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with ZipFile(args.output / (NAME + ".zip"), "w", ZIP_DEFLATED) as archive:
        for filename in FILES:
            archive.write(ROOT / filename, NAME + "/" + filename)
        for directory in DIRECTORIES:
            for file in sorted((ROOT / directory).rglob("*")):
                if file.is_file() and file.suffix in {".py", ".sh", ".ts", ".tsx", ".css"}:
                    if not file.name.endswith((".test.ts", ".test.tsx")):
                        archive.write(file, NAME + "/" + file.relative_to(ROOT).as_posix())
        archive.writestr(NAME + "/code/BUILD_ID", args.build + "\n")


if __name__ == "__main__":
    main()
