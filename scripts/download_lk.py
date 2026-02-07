import os
import re
import sys
import numpy as np
import pandas as pd
from tqdm import tqdm

import lightkurve as lk
import warnings
from astropy.coordinates import SkyCoord
import astropy.units as u
from astropy.io import fits
import argparse
import time
from multiprocessing import Pool, Lock
import functools
from pathlib import Path
from estimate_size import estimate_disk_space
import shutil

warnings.filterwarnings('ignore')

# Global lock for file operations
file_lock = Lock()

def clear_lightkurve_cache():
    """Delete all cached files in lightkurve cache directory"""
    try:
        cache_dir = Path.home() / '.lightkurve'
        if cache_dir.exists():
            print(f"Clearing lightkurve cache at {cache_dir}")
            shutil.rmtree(cache_dir)
            print("Cache cleared successfully")
        else:
            print("No lightkurve cache directory found")
    except Exception as e:
        print(f"Error clearing cache: {e}")

# Clear cache at startup
clear_lightkurve_cache()

# Do not cache
lk.conf.cache_dir = None
lk.conf.cache_filename = None
lk.MAST_CACHE = None


def save_lightcurve_with_sectors(lc, output_path, sector_arrays=None, stitched_sectors_value=None, overwrite=True):
    """
    Save a Lightkurve LightCurve to FITS with additional SECTOR column.
    
    Uses Lightkurve's native to_fits() for default columns, then adds SECTOR column.
    
    Parameters:
    -----------
    lc : lightkurve.LightCurve
        The light curve to save
    output_path : str or Path
        Output file path
    sector_arrays : list of np.ndarray, optional
        List of sector arrays to concatenate and add as SECTOR column
    stitched_sectors_value : str, optional
        Comma-separated string of sectors to add to primary header
    overwrite : bool
        Whether to overwrite existing file
    
    Returns:
    --------
    list : Column names that were saved
    """
    # First, save using Lightkurve's native method (gets default columns)
    lc.to_fits(output_path, overwrite=overwrite)
    
    # Now add the SECTOR column and header info
    with fits.open(output_path, mode='update', memmap=False) as hdul:
        # Add SECTORS to primary header
        if stitched_sectors_value is not None:
            hdul[0].header['SECTORS'] = (
                stitched_sectors_value,
                'Comma-separated TESS sectors included in stitch',
            )
        
        # Add SECTOR column to the data table (HDU 1)
        if sector_arrays and len(hdul) > 1:
            sector_data = np.asarray(np.concatenate(sector_arrays), dtype=float)
            
            # Get existing data and columns
            orig_data = hdul[1].data
            orig_cols = hdul[1].columns
            orig_header = hdul[1].header.copy()  # Copy the header explicitly
            
            # Create new SECTOR column
            new_col = fits.Column(name='SECTOR', format='D', array=sector_data)
            
            # Merge columns
            new_cols = orig_cols + fits.ColDefs([new_col])
            
            # Create new binary table HDU from columns
            new_hdu = fits.BinTableHDU.from_columns(new_cols)
            
            # Manually copy important header cards (avoid copying structural keywords)
            for key in orig_header:
                if key not in ['XTENSION', 'BITPIX', 'NAXIS', 'NAXIS1', 'NAXIS2', 
                               'PCOUNT', 'GCOUNT', 'TFIELDS'] and not key.startswith('TTYPE') \
                               and not key.startswith('TFORM') and not key.startswith('TUNIT'):
                    try:
                        new_hdu.header[key] = (orig_header[key], orig_header.comments[key])
                    except (KeyError, ValueError):
                        pass
            
            # Replace the HDU
            hdul[1] = new_hdu
    
    # Return column names for verification
    with fits.open(output_path, memmap=False) as hdul:
        if len(hdul) > 1 and hasattr(hdul[1], 'columns'):
            return hdul[1].columns.names
        return []

def _sanitize_sample_id(value):
    """Return a string identifier suitable for filenames."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        raise ValueError("Missing TESS identifier for row")
    return str(value).strip()


def _build_search_target(row, tess_id_col, ra_col, dec_col):
    # Prioritize TESS/TIC identifier directly as it is faster and more precise
    if tess_id_col in row:
        try:
            sample_id = _sanitize_sample_id(row[tess_id_col])
            if sample_id.lower().startswith('tic'):
                return sample_id
            return f'TIC {sample_id}'
        except (ValueError, KeyError):
            # Fall back to RA/Dec if TIC ID is problematic
            pass

    if ra_col in row and dec_col in row:
        ra_val = row[ra_col]
        dec_val = row[dec_col]
        if not (pd.isna(ra_val) or pd.isna(dec_val)):
            return SkyCoord(ra=ra_val * u.deg, dec=dec_val * u.deg)
            
    return None


def download_single_target(args):
    """Download light curve for a single target"""
    (
        row,
        save_path,
        existing_files,
        author,
        tess_id_col,
        ra_col,
        dec_col,
    ) = args

    sample_id = _sanitize_sample_id(row[tess_id_col])

    # Check if file already exists
    filename = f'{sample_id}.fits'
    if filename in existing_files:
        return sample_id, 'exists'

    try:
        # Search for light curve
        target = _build_search_target(row, tess_id_col, ra_col, dec_col)
        lc = lk.search_lightcurve(mission='TESS', author=author, target=target)
        
        if len(lc):
            # Download and stitch light curves
            lc_collection = lc.download_all()
            if lc_collection:
                sectors = []
                sector_arrays = []
                for segment in lc_collection:
                    sector_value = getattr(segment, 'sector', None)
                    if sector_value is None:
                        sector_value = segment.meta.get('SECTOR') if hasattr(segment, 'meta') else None

                    if sector_value is not None and not pd.isna(sector_value):
                        try:
                            resolved_sector = int(sector_value)
                        except (TypeError, ValueError):
                            resolved_sector = sector_value
                        sectors.append(resolved_sector)
                    else:
                        resolved_sector = -1

                    sector_arr = np.full(segment.time.size, float(resolved_sector))
                    sector_arrays.append(sector_arr)
                    segment['SECTOR'] = sector_arr

                    # Some QLP products lack centroid columns required by stitch();
                    # provide placeholder columns filled with NaNs so Lightkurve proceeds.
                    if 'centroid_col' not in segment.columns:
                        segment['centroid_col'] = np.full(segment.time.size, np.nan)
                    if 'centroid_row' not in segment.columns:
                        segment['centroid_row'] = np.full(segment.time.size, np.nan)

                lc_stitched = lc_collection.stitch()
                stitched_sectors_value = None
                valid_sectors = [sec for sec in sectors if sec != -1]
                if valid_sectors:
                    unique_sectors = sorted(dict.fromkeys(valid_sectors))
                    stitched_sectors_value = ",".join(str(sec) for sec in unique_sectors)
                    lc_stitched.meta['SECTORS'] = stitched_sectors_value

                if sector_arrays:
                    concatenated = np.asarray(np.concatenate(sector_arrays), dtype=float)
                    lc_stitched['SECTOR'] = concatenated
                
                # Use lock to ensure thread-safe file writing
                with file_lock:
                    # Double-check file doesn't exist (race condition protection)
                    if not os.path.exists(f'{save_path}/{filename}'):
                        output_path = Path(save_path) / filename
                        saved_columns = save_lightcurve_with_sectors(
                                                        lc_stitched,
                                                        output_path,
                                                        sector_arrays=sector_arrays if sector_arrays else None,
                                                        stitched_sectors_value=stitched_sectors_value,
                                                        overwrite=True
                                                    )
                        
                        print(f"FITS saved with columns: {saved_columns}")
                        if stitched_sectors_value is not None:
                            with fits.open(output_path, mode='update') as hdul:
                                hdul[0].header['SECTORS'] = (
                                    stitched_sectors_value,
                                    'Comma-separated TESS sectors included in stitch',
                                )
                        return sample_id, 'downloaded'
                    else:
                        return sample_id, 'exists'
            else:
                return sample_id, 'download_failed'
        else:
            return sample_id, 'not_found'
            
    except Exception as e:
        return sample_id, f'error: {str(e)}'

def download_data_parallel(
    samples_df,
    save_path,
    start_idx=0,
    end_idx=None,
    n_processes=4,
    author='SPOC',
    tess_id_col='ID',
    ra_col='RA_orig',
    dec_col='Dec_orig',
):
    """
    Parallel download function
    
    Parameters:
    -----------
    samples_df : pandas.DataFrame
        DataFrame containing target information
    save_path : str
        Directory to save FITS files
    start_idx : int
        Starting index for this chunk
    end_idx : int
        Ending index for this chunk (exclusive)
    n_processes : int
        Number of parallel processes
    """
    
    # Create save directory if it doesn't exist
    os.makedirs(save_path, exist_ok=True)
    
    # Get existing files once at the start
    existing_files = set(os.listdir(save_path))
    
    # Select subset of data
    if end_idx is None:
        end_idx = len(samples_df)
    
    chunk_df = samples_df.iloc[start_idx:end_idx]
    
    print(f"Processing {len(chunk_df)} targets (indices {start_idx} to {end_idx-1})")
    print(f"Using {n_processes} parallel processes")
    
    # Prepare arguments for parallel processing
    args_list = [
        (
            row,
            save_path,
            existing_files,
            author,
            tess_id_col,
            ra_col,
            dec_col,
        )
        for _, row in chunk_df.iterrows()
    ]
    
    # Initialize counters
    results = {
        'downloaded': [],
        'exists': [],
        'not_found': [],
        'download_failed': [],
        'error': []
    }
    
    # Process in parallel
    with Pool(processes=n_processes) as pool:
        # Use tqdm for progress bar
        for result in tqdm(pool.imap(download_single_target, args_list), 
                          total=len(args_list), 
                          desc="Downloading"):
            sample_id, status = result
            
            if status == 'downloaded':
                results['downloaded'].append(sample_id)
            elif status == 'exists':
                results['exists'].append(sample_id)
            elif status == 'not_found':
                results['not_found'].append(sample_id)
            elif status == 'download_failed':
                results['download_failed'].append(sample_id)
            else:  # error
                results['error'].append((sample_id, status))
    
    # Print summary
    print(f"\nSummary for indices {start_idx}-{end_idx-1}:")
    print(f"Downloaded: {len(results['downloaded'])}")
    print(f"Already existed: {len(results['exists'])}")
    print(f"Not found: {len(results['not_found'])}")
    print(f"Download failed: {len(results['download_failed'])}")
    print(f"Errors: {len(results['error'])}")
    
    if results['error']:
        print("\nErrors encountered:")
        for sample_id, error in results['error']:
            print(f"  {sample_id}: {error}")
    
    return results

def main():
    parser = argparse.ArgumentParser(description='Download TESS light curves in parallel')
    parser.add_argument('--csv_file', default='tess_apogee_crossmatch.csv',
                       help='Input CSV file with target data')
    parser.add_argument('--save_path', default='tess_data',
                       help='Directory to save FITS files')
    parser.add_argument('--start_idx', type=int, default=0,
                       help='Starting index for this job')
    parser.add_argument('--end_idx', type=int, default=None,
                       help='Ending index for this job (exclusive)')
    parser.add_argument('--n_processes', type=int, default=4,
                       help='Number of parallel processes')
    parser.add_argument('--chunk_size', type=int, default=None,
                       help='Size of chunk to process (alternative to end_idx)')
    parser.add_argument('--author', type=str, default='SPOC',
                       help='Lightkurve author/pipeline to query (e.g., SPOC, QLP)')
    parser.add_argument('--tess_id_col', type=str, default='ID',
                       help='Column containing the TESS/TIC identifier')
    parser.add_argument('--ra_col', type=str, default='RA_orig',
                       help='Column containing the Right Ascension in degrees (optional)')
    parser.add_argument('--dec_col', type=str, default='Dec_orig',
                       help='Column containing the Declination in degrees (optional)')
    
    args = parser.parse_args()
    
    # Load data
    print(f"Loading data from {args.csv_file}")
    samples_df = pd.read_csv(args.csv_file)
    print(f"Total targets in dataset: {len(samples_df)}")
    
    # Calculate end_idx if chunk_size is provided
    if args.chunk_size is not None:
        args.end_idx = min(args.start_idx + args.chunk_size, len(samples_df))
    elif args.end_idx is None:
        args.end_idx = len(samples_df)
    
    estimate_disk_space(samples_df, args.save_path)

    # Download data
    start_time = time.time()
    results = download_data_parallel(
        samples_df,
        args.save_path,
        args.start_idx,
        args.end_idx,
        args.n_processes,
        author=args.author,
        tess_id_col=args.tess_id_col,
        ra_col=args.ra_col,
        dec_col=args.dec_col,
    )
    end_time = time.time()
    
    print(f"\nTotal processing time: {end_time - start_time:.2f} seconds")

if __name__ == '__main__':
    main()
