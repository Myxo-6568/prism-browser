"""Generate project-specific README sections from repository evidence."""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

START_MARKER = "<!-- readme-generator:start -->"
END_MARKER = "<!-- readme-generator:end -->"
SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    "dist",
    "build",
    "target",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
}
SOURCE_SUFFIXES = {".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".java", ".kt", ".swift", ".cs"}
PROBLEM_FILES = (
    "problem_statement.md",
    "problem-statement.md",
    "PROBLEM.md",
    "docs/problem-statement.md",
    "docs/problem_statement.md",
    "assignment.md",
)

CATEGORY_RULES = {
    "machine-learning": ("machine learning", "deep learning", "neural network", "model training", "dataset", "inference"),
    "game": ("gameplay", "video game", "game engine", "player", "levels", "game"),
    "mobile-app": ("mobile app", "android app", "ios app", "react native", "flutter"),
    "desktop-app": ("desktop app", "desktop application", "gui application", "tkinter", "pyqt", "electron"),
    "api-service": ("rest api", "web api", "http api", "endpoint", "fastapi", "flask", "django rest", "express"),
    "web-app": ("web app", "web application", "website", "frontend", "next.js", "react app", "vue app"),
    "library": ("library", "sdk", "package for developers", "reusable package"),
    "cli-tool": ("command line", "command-line", "terminal tool", "cli"),
    "developer-tool": ("developer tool", "code generator", "documentation generator", "automation tool"),
}

CATEGORY_TITLES = {
    "machine-learning": "Machine learning project",
    "game": "Game",
    "mobile-app": "Mobile application",
    "desktop-app": "Desktop application",
    "api-service": "API service",
    "web-app": "Web application",
    "library": "Library",
    "cli-tool": "Command-line tool",
    "developer-tool": "Developer tool",
    "general": "Software project",
}

CATEGORY_SECTIONS = {
    "machine-learning": ("Model and data workflow",),
    "game": ("Gameplay",),
    "mobile-app": ("App experience",),
    "desktop-app": ("App experience",),
    "api-service": ("API capabilities",),
    "web-app": ("Application capabilities",),
    "library": ("Library capabilities",),
    "cli-tool": ("Commands and usage",),
    "developer-tool": ("What it automates",),
    "general": ("Key capabilities",),
}

TECHNOLOGY_MARKERS = {
    "Python": (".py", "pyproject.toml", "requirements.txt", "setup.py"),
    "JavaScript": (".js", ".jsx", "package.json"),
    "TypeScript": (".ts", ".tsx", "tsconfig.json"),
    "Go": (".go", "go.mod"),
    "Rust": (".rs", "Cargo.toml"),
    "Java": (".java", "pom.xml", "build.gradle"),
    "C#": (".cs", ".csproj", ".sln"),
    "Swift": (".swift", "Package.swift"),
}

LIBRARY_MARKERS = {
    "FastAPI": ("fastapi",),
    "Flask": ("flask",),
    "Django": ("django",),
    "React": ("react",),
    "Next.js": ("next",),
    "Vue": ("vue",),
    "Express": ("express",),
    "PyTorch": ("torch", "pytorch"),
    "TensorFlow": ("tensorflow",),
    "scikit-learn": ("scikit-learn", "sklearn"),
    "pytest": ("pytest",),
}


@dataclass
class ProjectAnalysis:
    name: str
    category: str
    purpose: str
    technologies: list[str]
    capabilities: list[str]
    entry_points: list[str]
    structure: list[str]
    problem_statement: str


def _read_text(path: Path, limit: int = 120_000) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:limit]
    except OSError:
        return ""


def _project_files(root: Path) -> list[Path]:
    files = []
    for path in root.rglob("*"):
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        if path.is_file():
            files.append(path)
    return sorted(files, key=lambda p: str(p).lower())


def _find_problem_statement(root: Path, files: list[Path], explicit: Path | None) -> str:
    if explicit is not None:
        path = explicit if explicit.is_absolute() else root / explicit
        if not path.is_file():
            raise FileNotFoundError(f"Problem statement not found: {path}")
        return _read_text(path)
    by_relative = {path.relative_to(root).as_posix().lower(): path for path in files}
    for candidate in PROBLEM_FILES:
        path = by_relative.get(candidate.lower())
        if path:
            return _read_text(path)
    return ""


def _clean_markdown(text: str) -> str:
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-*+]\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*\d+[.)]\s+", "", text, flags=re.MULTILINE)
    return re.sub(r"[`*_>#]", "", text).strip()


def _purpose_from(text: str) -> str:
    for paragraph in re.split(r"\n\s*\n", _clean_markdown(text)):
        paragraph = " ".join(line.strip() for line in paragraph.splitlines())
        if len(paragraph) >= 30 and not paragraph.lower().startswith(("installation", "usage", "features")):
            sentences = re.split(r"(?<=[.!?])\s+", paragraph)
            return " ".join(sentences[:2])[:500].strip()
    return ""


def _meaningful_lines(text: str) -> list[str]:
    lines = []
    for raw in text.splitlines():
        match = re.match(r"^\s*(?:[-*+]|\d+[.)])\s+(.+)$", raw)
        if not match:
            continue
        line = match.group(1).strip()
        line = re.sub(r"[*_`]", "", line).strip()
        if len(line) >= 12 and not line.startswith(("<!--", "http://", "https://")):
            lines.append(line)
    return lines


def _manifest_descriptions(files: list[Path]) -> list[str]:
    descriptions = []
    for path in files:
        if path.name.lower() == "package.json":
            try:
                description = json.loads(_read_text(path)).get("description", "")
            except (json.JSONDecodeError, AttributeError):
                description = ""
            if isinstance(description, str) and description.strip():
                descriptions.append(description.strip())
        elif path.name.lower() in {"pyproject.toml", "cargo.toml"}:
            match = re.search(r'(?m)^description\s*=\s*["\'](.*?)["\']\s*$', _read_text(path))
            if match:
                descriptions.append(match.group(1).strip())
    return descriptions


def _category(text: str, files: list[Path]) -> str:
    evidence = text.lower() + " " + " ".join(path.name.lower() for path in files)
    scores = {
        category: sum(2 if len(term.split()) > 1 else 1 for term in terms if term in evidence)
        for category, terms in CATEGORY_RULES.items()
    }
    if "package.json" in evidence and "scripts" in text.lower():
        scores["web-app"] += 1
    if "argparse" in text.lower() or "console_scripts" in text.lower():
        scores["cli-tool"] += 2
    best = max(scores, key=scores.get)
    return best if scores[best] else "general"


def _technologies(files: list[Path], contents: str) -> list[str]:
    found = []
    suffixes = {path.suffix.lower() for path in files}
    names = {path.name.lower() for path in files}
    for technology, markers in TECHNOLOGY_MARKERS.items():
        if any(marker.startswith(".") and marker in suffixes for marker in markers):
            found.append(technology)
        elif any(not marker.startswith(".") and marker.lower() in names for marker in markers):
            found.append(technology)
    lower_contents = contents.lower()
    for library, markers in LIBRARY_MARKERS.items():
        if any(marker in lower_contents for marker in markers):
            found.append(library)
    return found


def _python_capabilities(files: list[Path]) -> list[str]:
    capabilities = []
    for path in files:
        if path.suffix != ".py" or path.name.startswith("test_"):
            continue
        try:
            tree = ast.parse(_read_text(path))
        except SyntaxError:
            continue
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not node.name.startswith("_"):
                doc = ast.get_docstring(node)
                if doc:
                    summary = re.split(r"(?<=[.!?])\s+", doc.strip())[0]
                    capabilities.append(summary[:140])
    return capabilities


def _entry_points(files: list[Path]) -> list[str]:
    points = []
    names = {path.name.lower(): path for path in files}
    if "pyproject.toml" in names:
        text = _read_text(names["pyproject.toml"])
        if "[project.scripts]" in text:
            points.append("Install the package to use the command configured in `[project.scripts]`.")
    if "package.json" in names:
        try:
            scripts = json.loads(_read_text(names["package.json"])).get("scripts", {})
        except (json.JSONDecodeError, AttributeError):
            scripts = {}
        for script in ("start", "dev", "build"):
            if script in scripts:
                points.append(f"`npm run {script}` — `{scripts[script]}`")
    if any(path.name in {"main.py", "__main__.py"} for path in files):
        points.append("Run `python main.py` from the project root." if "main.py" in names else "Run with `python -m <package>`.")
    if "readme_generator.py" in names:
        points.append(
            "Run `python readme_generator.py --root <repository> --problem-statement <path>`; "
            "use `--output <path>` to select the README and `--check` to verify it without writing."
        )
    return points


def analyze_project(root: Path, problem_statement: Path | None = None) -> ProjectAnalysis:
    root = root.resolve()
    files = _project_files(root)
    statement = _find_problem_statement(root, files, problem_statement)
    readme = root / "README.md"
    existing_readme = _read_text(readme) if readme.exists() else ""
    existing_readme = re.sub(
        re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER),
        "",
        existing_readme,
        flags=re.DOTALL,
    )
    manifest_text = "\n".join(
        _read_text(path)
        for path in files
        if path.name.lower() in {"pyproject.toml", "package.json", "go.mod", "cargo.toml", "requirements.txt"}
    )
    manifest_descriptions = _manifest_descriptions(files)
    python_docs = []
    for path in files:
        if path.suffix == ".py" and not path.name.startswith("test_"):
            try:
                doc = ast.get_docstring(ast.parse(_read_text(path)))
            except SyntaxError:
                doc = None
            if doc:
                python_docs.append(doc)
    evidence = "\n".join((statement, existing_readme, manifest_text, *manifest_descriptions, *python_docs))
    purpose = (
        _purpose_from(statement)
        or _purpose_from(existing_readme)
        or _purpose_from("\n\n".join(manifest_descriptions))
        or _purpose_from("\n\n".join(python_docs))
    )
    capabilities = []
    if statement:
        capabilities.extend(_meaningful_lines(statement))
    capabilities.extend(_python_capabilities(files))
    capabilities = list(dict.fromkeys(capabilities))[:8]
    useful_files = [
        path.relative_to(root).as_posix()
        for path in files
        if path.parent == root or path.parent.name in {"src", "app", "docs", "tests"}
    ]
    return ProjectAnalysis(
        name=root.name.replace("-", " ").replace("_", " ").title(),
        category=_category(evidence + "\n" + "\n".join(str(path) for path in files), files),
        purpose=purpose,
        technologies=_technologies(files, evidence + "\n" + manifest_text),
        capabilities=capabilities,
        entry_points=_entry_points(files),
        structure=useful_files[:10],
        problem_statement=statement,
    )


def render_readme(analysis: ProjectAnalysis) -> str:
    lines = [START_MARKER, f"## {analysis.name}", ""]
    if analysis.purpose:
        lines.extend((analysis.purpose, ""))
    lines.extend((f"**Project type:** {CATEGORY_TITLES[analysis.category]}", ""))
    section = CATEGORY_SECTIONS[analysis.category]
    if analysis.capabilities:
        lines.extend((f"### {section[0]}", ""))
        lines.extend(f"- {item}" for item in analysis.capabilities)
        lines.append("")
    if analysis.technologies:
        lines.extend(("### Technologies", "", ", ".join(analysis.technologies), ""))
    if analysis.entry_points:
        lines.extend(("### Getting started", ""))
        lines.extend(f"- {item}" for item in analysis.entry_points)
        lines.append("")
    if analysis.structure:
        lines.extend(("### Project structure", ""))
        lines.extend(f"- `{path}`" for path in analysis.structure)
        lines.append("")
    lines.append(END_MARKER)
    return "\n".join(lines)


def _updated_content(original: str, generated: str, destination: Path) -> str:
    has_start, has_end = START_MARKER in original, END_MARKER in original
    if has_start != has_end or (has_start and original.index(START_MARKER) > original.index(END_MARKER)):
        raise ValueError(f"README has an incomplete or reversed generated section: {destination}")
    if has_start:
        return re.sub(
            re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER),
            generated,
            original,
            count=1,
            flags=re.DOTALL,
        )
    updated = original.rstrip()
    if updated:
        updated += "\n\n"
    return updated + generated + "\n"


def update_readme(root: Path, generated: str, output: Path | None = None) -> bool:
    destination = output if output is not None else root / "README.md"
    if not destination.is_absolute():
        destination = root / destination
    original = _read_text(destination) if destination.exists() else ""
    updated = _updated_content(original, generated, destination)
    if updated == original:
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(updated, encoding="utf-8")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate project-specific README documentation.")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Repository root (default: current directory)")
    parser.add_argument("--problem-statement", type=Path, help="Problem statement file to use as project-purpose evidence")
    parser.add_argument("--output", type=Path, help="README path (default: <root>/README.md)")
    parser.add_argument("--check", action="store_true", help="Report whether README would change without writing")
    args = parser.parse_args(argv)
    try:
        analysis = analyze_project(args.root, args.problem_statement)
        if args.check:
            destination = args.output or args.root / "README.md"
            destination = destination if destination.is_absolute() else args.root / destination
            original = _read_text(destination) if destination.exists() else ""
            changed = _updated_content(original, render_readme(analysis), destination) != original
            print("README is out of date." if changed else "README is up to date.")
            return 1 if changed else 0
        changed = update_readme(args.root, render_readme(analysis), args.output)
        print("README updated." if changed else "README already up to date.")
        return 0
    except (OSError, ValueError) as error:
        print(f"readme-generator: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
