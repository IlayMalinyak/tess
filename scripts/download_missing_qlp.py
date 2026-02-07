#!/usr/bin/env python3
"""
Download missing TESS QLP light curves directly from the MAST HLSP endpoint.

The script downloads the official sector curl scripts from MAST when needed,
filters the entries whose TICs appear in the master cross-match catalog but
were not downloaded via Lightkurve, and issues the corresponding curl commands.
"""

from __future__ import annotations

import argparse
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional, Sequence, Set, List

import pandas as pd
import re
import shutil
import urllib.error
import urllib.request
from urllib.parse import urljoin

TIC_PATTERN = re.compile(r"-s(?P<sector>\d{4})-(?P<tic>\d{16})-")
SECTOR_FILE_PATTERN = re.compile(r"sector_(\d+)_lc\.sh$")
SECTOR_FILENAME_PATTERN = re.compile(r"tesscurl_sector_(\d+)_lc\.sh", re.IGNORECASE)


@dataclass
class CurlEntry:
    tic: int
    sector: int
    url: str
    filename: str
    script_path: Path


def _load_tic_set(csv_path: Path, tic_column: str = "tic", exists_column: Optional[str] = None) -> Set[int]:
    """Return a set of TIC integers from a CSV file."""
    df = pd.read_csv(csv_path)
    if tic_column not in df:
        raise ValueError(f"Column '{tic_column}' not found in {csv_path}")

    series = df[tic_column]
    if exists_column is not None:
        if exists_column not in df:
            raise ValueError(f"Column '{exists_column}' not found in {csv_path}")
        mask = df[exists_column].astype(str).str.lower().isin({"true", "1"})
        series = df.loc[mask, tic_column]

    return set(series.dropna().astype(int).tolist())


def _parse_curl_line(line: str, script_path: Path) -> Optional[CurlEntry]:
    """Extract the curl URL, filename, TIC, and sector from a single line."""
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return None
    if not stripped.startswith("curl"):
        return None

    parts = shlex.split(stripped)
    try:
        output_idx = parts.index("-o")
    except ValueError as exc:
        raise ValueError(f"No '-o' flag found in curl line within {script_path}") from exc

    try:
        output_name = Path(parts[output_idx + 1]).name
    except IndexError as exc:
        raise ValueError(f"Missing output filename in curl line within {script_path}") from exc

    url = parts[-1]
    match = TIC_PATTERN.search(output_name) or TIC_PATTERN.search(url)
    if not match:
        raise ValueError(f"Unable to parse TIC from curl line in {script_path}: {line}")

    sector = int(match.group("sector"))
    tic = int(match.group("tic"))
    return CurlEntry(tic=tic, sector=sector, url=url, filename=output_name, script_path=script_path)


def _match_sector_from_name(name: str) -> Optional[int]:
    match = SECTOR_FILENAME_PATTERN.search(name)
    if match:
        return int(match.group(1))
    return None


def _list_local_sectors(scripts_dir: Path) -> List[int]:
    if not scripts_dir.exists():
        return []
    sectors = {
        sector
        for sector in (
            _match_sector_from_name(path.name) for path in scripts_dir.glob("tesscurl_sector_*_lc.sh")
        )
        if sector is not None
    }
    return sorted(sectors)


def _load_sector_ids_from_file(list_path: Optional[Path]) -> List[int]:
    if not list_path or not list_path.exists():
        return []
    sectors = set()
    with list_path.open() as handle:
        for line in handle:
            match = _match_sector_from_name(line.strip())
            if match is not None:
                sectors.add(match)
    return sorted(sectors)


def _fetch_text(url: str) -> str:
    with urllib.request.urlopen(url) as response:
        return response.read().decode("utf-8", errors="ignore")


def _discover_remote_sectors(base_url: str) -> List[int]:
    """Return sector ids by scraping the remote directory listing."""
    base = base_url.rstrip("/") + "/"
    try:
        html = _fetch_text(base)
    except urllib.error.URLError:
        return []

    sectors = {int(m.group(1)) for m in SECTOR_FILENAME_PATTERN.finditer(html)}
    subdirs = re.findall(r'href="([^"]+/)"', html)
    for sub in subdirs:
        if sub.startswith("?") or sub.startswith(".") or sub.startswith("/"):
            continue
        sub_url = urljoin(base, sub)
        try:
            sub_html = _fetch_text(sub_url)
        except urllib.error.URLError:
            continue
        sectors.update(int(m.group(1)) for m in SECTOR_FILENAME_PATTERN.finditer(sub_html))

    return sorted(sectors)


def _resolve_sector_ids(
    sectors_arg: Optional[Sequence[int]],
    scripts_dir: Path,
    list_path: Optional[Path],
    base_url: str,
) -> List[int]:
    if sectors_arg:
        return sorted({int(value) for value in sectors_arg})

    local = _list_local_sectors(scripts_dir)
    if local:
        return local

    from_file = _load_sector_ids_from_file(list_path)
    if from_file:
        return from_file

    remote = _discover_remote_sectors(base_url)
    return remote


def _ensure_sector_script(sector: int, scripts_dir: Path, base_url: str, refresh: bool) -> Optional[Path]:
    scripts_dir.mkdir(parents=True, exist_ok=True)
    filename = f"tesscurl_sector_{sector}_lc.sh"
    script_path = scripts_dir / filename
    if script_path.exists() and not refresh:
        return script_path

    url = f"{base_url.rstrip('/')}/{filename}"
    print(f"Downloading curl script for sector {sector} from {url}")
    try:
        with urllib.request.urlopen(url) as response, script_path.open("wb") as handle:
            shutil.copyfileobj(response, handle)
    except urllib.error.URLError as exc:
        print(f"Failed to download {url}: {exc}", file=sys.stderr)
        return None

    return script_path


def _collect_download_entries(
    sector_ids: Sequence[int],
    scripts_dir: Path,
    needed_tics: Set[int],
    limit: Optional[int],
    base_url: str,
    refresh_scripts: bool,
) -> Sequence[CurlEntry]:
    """Gather curl entries that match the missing TICs."""
    entries: List[CurlEntry] = []
    for sector in sector_ids:
        script_path = _ensure_sector_script(sector, scripts_dir, base_url, refresh_scripts)
        if script_path is None:
            continue
        with script_path.open() as handle:
            for raw_line in handle:
                if limit is not None and len(entries) >= limit:
                    return entries
                try:
                    entry = _parse_curl_line(raw_line, script_path)
                except ValueError:
                    continue
                if entry and entry.tic in needed_tics:
                    entries.append(entry)
    return entries


def _download_entry(entry: CurlEntry, destination: Path, dry_run: bool, force: bool) -> str:
    """Run curl for a single entry and return status."""
    if destination.exists() and not force:
        return "skipped"

    if dry_run:
        print(f"[dry-run] curl -C - -L -o {destination} {entry.url}")
        return "dry"

    destination.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["curl", "-C", "-", "-L", "-o", str(destination), entry.url]
    try:
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError as exc:
        print(f"curl failed for TIC {entry.tic} (sector {entry.sector}): {exc}", file=sys.stderr)
        return "failed"
    return "downloaded"


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download missing TESS QLP light curves directly from MAST"
    )
    parser.add_argument(
        "--catalog-path",
        default="catalogs/tics_w_kic_cm_filenames.csv",
        help="CSV defining the full list of TIC targets",
    )
    parser.add_argument(
        "--downloaded-csv",
        default="catalogs/tics_w_kic_cm_filenames_valid.csv",
        help="CSV listing TICs already downloaded via Lightkurve",
    )
    parser.add_argument(
        "--scripts-dir",
        default="download_scripts",
        help="Directory containing tesscurl_sector_*_lc.sh files from MAST",
    )
    parser.add_argument(
        "--scripts-base-url",
        default="https://archive.stsci.edu/missions/tess/download_scripts/sector",
        help="Base URL used to download the sector curl scripts",
    )
    parser.add_argument(
        "--script-list-file",
        default="download_scripts/lc_sh_urls.txt",
        help="Optional file listing curl script URLs (used to infer sectors when none are cached)",
    )
    parser.add_argument(
        "--output-dir",
        default="QLP_raw",
        help="Directory where the raw sector FITS files will be stored",
    )
    parser.add_argument(
        "--sectors",
        nargs="+",
        type=int,
        default=None,
        help="Optional list of sector numbers to process",
    )
    parser.add_argument(
        "--max-downloads",
        type=int,
        default=None,
        help="Limit the number of files downloaded (useful for testing)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the curl commands without downloading",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download files even if they already exist locally",
    )
    parser.add_argument(
        "--refresh-scripts",
        action="store_true",
        help="Re-download sector curl scripts even if cached locally",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)

    catalog_path = Path(args.catalog_path)
    downloaded_csv = Path(args.downloaded_csv)
    scripts_dir = Path(args.scripts_dir)
    output_dir = Path(args.output_dir)

    if not catalog_path.exists():
        raise SystemExit(f"Catalog CSV not found: {catalog_path}")
    if not downloaded_csv.exists():
        raise SystemExit(f"Downloaded CSV not found: {downloaded_csv}")
    scripts_dir.mkdir(parents=True, exist_ok=True)

    try:
        full_tics = _load_tic_set(catalog_path, tic_column="tic")
        downloaded_tics = _load_tic_set(downloaded_csv, tic_column="tic", exists_column="exists")
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    needed_tics = full_tics - downloaded_tics
    if not needed_tics:
        print("No missing TICs detected. All catalog targets appear to be downloaded.")
        return 0

    script_list_path = Path(args.script_list_file) if args.script_list_file else None
    sector_ids = _resolve_sector_ids(
        args.sectors,
        scripts_dir,
        script_list_path,
        args.scripts_base_url,
    )

    if not sector_ids:
        print("Unable to determine any sector curl scripts. "
              "Please provide --sectors explicitly.", file=sys.stderr)
        return 1

    entries = _collect_download_entries(
        sector_ids=sector_ids,
        scripts_dir=scripts_dir,
        needed_tics=needed_tics,
        limit=args.max_downloads,
        base_url=args.scripts_base_url,
        refresh_scripts=args.refresh_scripts,
    )

    if not entries:
        print("No curl commands matched the missing TIC list. "
              "Check that the scripts directory and sector filters are correct.")
        return 0

    print(f"Preparing to process {len(entries)} curl commands "
          f"for {len({entry.tic for entry in entries})} unique TICs.")

    statuses = {"downloaded": 0, "skipped": 0, "dry": 0, "failed": 0}
    for entry in entries:
        destination = output_dir / entry.filename
        status = _download_entry(entry, destination, args.dry_run, args.force)
        statuses[status] = statuses.get(status, 0) + 1

    print(
        "Done. Downloaded: {downloaded}, skipped: {skipped}, "
        "dry-run commands: {dry}, failed: {failed}".format(**statuses)
    )
    return 0 if statuses["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
