#!/usr/bin/env python3
"""
Simple script to delete all cached FITS files in the lightkurve cache directory.
This clears the ~/.lightkurve directory completely.
"""

import shutil
from pathlib import Path

def clear_lightkurve_cache():
    """Delete all cached files in lightkurve cache directory"""
    try:
        cache_dir = Path('/home/ilay.kamai/.lightkurve')
        if cache_dir.exists():
            print(f"Found lightkurve cache at: {cache_dir}")
            print(f"Cache size: {sum(f.stat().st_size for f in cache_dir.rglob('*') if f.is_file()) / 1024**2:.2f} MB")
            
            # Remove the entire cache directory
            shutil.rmtree(cache_dir)
            print("✓ Cache cleared successfully")
        else:
            print("No lightkurve cache directory found at ~/.lightkurve")
    except Exception as e:
        print(f"Error clearing cache: {e}")

if __name__ == "__main__":
    clear_lightkurve_cache()
