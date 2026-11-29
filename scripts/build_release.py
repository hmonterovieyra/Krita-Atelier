"""Build the release archives into a folder (default: dist/).

    python3 scripts/build_release.py [out_dir] [--tag vX.Y.Z]

- krita_atelier-<version>.zip: what Krita's Tools > Scripts > Import Python Plugin from File takes:
  krita_atelier.desktop and the krita_atelier/ package at the root, with LICENSE and CREDITS.md
  inside the package (the GPL travels with every copy).
- krita_atelier_comfyui_nodes-<version>.zip: the plugin's own ComfyUI nodes (one folder each, for
  ComfyUI/custom_nodes) and LICENSE.

Only files git tracks go in, sorted and with a fixed date, so the same commit always gives the
same bytes.
"""
import re
import subprocess
import sys
import zipfile
from pathlib import Path

FIXED_DATE = (1980, 1, 1, 0, 0, 0)  # the earliest date a zip can hold


def version(repo):
    text = (Path(repo) / "krita_atelier" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'__version__ = "([^"]+)"', text).group(1)


def tracked(repo, folder):
    """The files git tracks under `folder`, repository-relative, sorted; no bytecode."""
    out = subprocess.run(["git", "ls-files", "-z", "--", folder], cwd=repo, check=True,
                         capture_output=True).stdout.decode("utf-8")
    return sorted(p for p in out.split("\0")
                  if p and "__pycache__" not in p and not p.endswith(".pyc"))


def _write(archive, source, name):
    info = zipfile.ZipInfo(name, date_time=FIXED_DATE)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    archive.writestr(info, Path(source).read_bytes())


def changelog_section(repo, ver):
    """The body of CHANGELOG.md's `## [ver]` section (the release notes), without its heading."""
    lines = (Path(repo) / "CHANGELOG.md").read_text(encoding="utf-8").split("\n")
    heading = f"## [{ver}]"
    starts = [i for i, line in enumerate(lines) if line.startswith(heading)]
    if not starts:
        raise ValueError(f"CHANGELOG.md has no {heading} section")
    body = []
    for line in lines[starts[0] + 1:]:
        if line.startswith("## ["):
            break
        body.append(line)
    return "\n".join(body).strip() + "\n"


def check_tag(tag, ver):
    """A release tag must be exactly v<version>."""
    if tag != f"v{ver}":
        raise ValueError(f"tag {tag!r} does not match the version {ver!r}: expected 'v{ver}'")


def build(repo, out_dir):
    """Write both archives into `out_dir`; returns (plugin zip, nodes zip)."""
    repo, out_dir = Path(repo), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ver = version(repo)
    plugin = out_dir / f"krita_atelier-{ver}.zip"
    with zipfile.ZipFile(plugin, "w") as archive:
        _write(archive, repo / "krita_atelier.desktop", "krita_atelier.desktop")
        for path in tracked(repo, "krita_atelier"):
            _write(archive, repo / path, path)
        for extra in ("LICENSE", "CREDITS.md"):
            _write(archive, repo / extra, f"krita_atelier/{extra}")
    nodes = out_dir / f"krita_atelier_comfyui_nodes-{ver}.zip"
    with zipfile.ZipFile(nodes, "w") as archive:
        for path in tracked(repo, "comfyui_nodes"):
            _write(archive, repo / path, path[len("comfyui_nodes/"):])
        _write(archive, repo / "LICENSE", "LICENSE")
    return plugin, nodes


def main(argv):
    """build_release.py [out_dir] [--tag vX.Y.Z]: the archives and RELEASE_NOTES.md in out_dir
    (default dist/); with --tag, the tag is checked against the version first."""
    root = Path(__file__).resolve().parents[1]
    args = list(argv)
    tag = None
    if "--tag" in args:
        index = args.index("--tag")
        tag = args[index + 1]
        del args[index:index + 2]
    ver = version(root)
    if tag is not None:
        check_tag(tag, ver)
    out_dir = Path(args[0]) if args else root / "dist"
    for built in build(root, out_dir):
        print(built)
    notes = out_dir / "RELEASE_NOTES.md"
    notes.write_text(changelog_section(root, ver), encoding="utf-8")
    print(notes)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except ValueError as exc:
        sys.exit(f"build_release: {exc}")
