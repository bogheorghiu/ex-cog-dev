#!/usr/bin/env python3
"""Build the plugin copies this probe compares. Makes no model calls.

    python3 build_arms.py <repo_root> <empty_out_dir>

PREREG-*.md beside this file says what each arm is for.
"""

import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = "iterative-verification"
COMPETITOR = "iterative-loop-engine"
# The key plus its indented continuation lines (folded or plain scalar).
DESCRIPTION = re.compile(r"^description:.*\n(?:[ \t]+.*\n)*", re.M)


def set_description(path, text):
    head, front, body = path.read_text(encoding="utf-8").split("---\n", 2)
    if head or re.search(r"^when_to_use:", front, re.M):
        raise ValueError(f"{path}: frontmatter shape this script does not handle")
    # A JSON string is a valid YAML scalar. The lambda keeps backslashes literal.
    front, n = DESCRIPTION.subn(lambda _: f"description: {json.dumps(text)}\n", front)
    if n != 1:
        raise ValueError(f"{path}: expected one description, found {n}")
    path.write_text(f"---\n{front}---\n{body}", encoding="utf-8")


def hide_descriptions(plugin):
    """Claude Code falls back to body text when a description is missing, so 'hidden'
    is spelled as the bare name, which adds nothing to what the listing already shows."""
    for p in plugin.glob("skills/*/SKILL.md"):
        set_description(p, p.parent.name)
    for p in plugin.glob("commands/*.md"):
        set_description(p, p.stem)


def add_cue(plugin):
    shutil.copy(HERE / "candidates/cue.txt", plugin / "hooks/cue.txt")
    path = plugin / "hooks/hooks.json"
    config = json.loads(path.read_text(encoding="utf-8"))
    config["hooks"].setdefault("SessionStart", []).append(
        {"hooks": [{"type": "command", "command": 'cat "${CLAUDE_PLUGIN_ROOT}/hooks/cue.txt"'}]})
    path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")


def build(repo, out):
    repo, out = Path(repo).resolve(), Path(out).resolve()
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"{out} is not empty")
    arms = {}
    for label in "VHNRC":
        arms[label] = out / label / "research-toolkit"
        shutil.copytree(repo / "research-toolkit", arms[label],
                        ignore=shutil.ignore_patterns("__pycache__", "auth", "data"))
    hide_descriptions(arms["H"])
    set_description(arms["N"] / "skills" / TARGET / "SKILL.md",
                    (HERE / "candidates/description.txt").read_text(encoding="utf-8").strip())
    hide_descriptions(arms["R"])
    add_cue(arms["R"])
    shutil.copytree(repo / "vasana-system/skills" / COMPETITOR, arms["C"] / "skills" / COMPETITOR)
    return arms


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    for name, where in build(*sys.argv[1:]).items():
        print(name, where)
