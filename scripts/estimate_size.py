import subprocess
import shutil
import os
import numpy as np

def estimate_disk_space(samples_df, save_path, n_samples=10):
    """
    Estimate disk space required by analyzing existing FITS files.
    
    Parameters:
    -----------
    samples_df : pd.DataFrame
        DataFrame containing target information
    save_path : str
        Directory where files will be/are saved
    n_samples : int
        Number of existing sample files to analyze
    
    Returns:
    --------
    dict : Dictionary with space estimates and quota information
    """
    print(f"\n{'='*60}")
    print("DISK SPACE ESTIMATION")
    print(f"{'='*60}\n")
    
    # Check if save_path exists
    if not os.path.exists(save_path):
        print(f"Warning: Directory {save_path} does not exist yet.")
        print("Cannot estimate without existing sample files.")
        print("Please download a few sample files first, then run estimation.\n")
        return None
    
    # Get existing files
    existing_files = [f for f in os.listdir(save_path) if f.endswith('.fits')]
    
    if not existing_files:
        print(f"No FITS files found in {save_path}")
        print("Please download a few sample files first, then run estimation.\n")
        return None
    
    # Sample up to n_samples files
    sample_files = np.random.choice(existing_files, 
                                   size=min(n_samples, len(existing_files)), 
                                   replace=False)
    
    print(f"Analyzing {len(sample_files)} existing sample files...")
    
    # Get file sizes
    file_sizes = []
    for filename in sample_files:
        filepath = os.path.join(save_path, filename)
        try:
            size = os.path.getsize(filepath)
            file_sizes.append(size)
            print(f"  {filename}: {size / 1e6:.2f} MB")
        except OSError as e:
            print(f"  Could not read {filename}: {e}")
            continue
    
    if not file_sizes:
        print("\nWarning: Could not read any sample files!")
        return None
    
    # Calculate statistics
    avg_size = np.mean(file_sizes)
    median_size = np.median(file_sizes)
    max_size = np.max(file_sizes)
    min_size = np.min(file_sizes)
    
    # Calculate total space needed
    n_total = len(samples_df)
    n_existing = len(existing_files)
    n_remaining = n_total - n_existing
    
    estimated_total = avg_size * n_remaining
    estimated_total_max = max_size * n_remaining
    
    print(f"\n{'='*60}")
    print("SAMPLE FILE STATISTICS")
    print(f"{'='*60}")
    print(f"Samples analyzed: {len(file_sizes)}")
    print(f"Average file size: {avg_size / 1e6:.2f} MB")
    print(f"Median file size: {median_size / 1e6:.2f} MB")
    print(f"Min file size: {min_size / 1e6:.2f} MB")
    print(f"Max file size: {max_size / 1e6:.2f} MB")
    
    print(f"\n{'='*60}")
    print("SPACE REQUIREMENTS")
    print(f"{'='*60}")
    print(f"Total targets in dataset: {n_total}")
    print(f"Already downloaded: {n_existing}")
    print(f"Remaining to download: {n_remaining}")
    
    if n_remaining > 0:
        print(f"\nEstimated space needed (avg): {estimated_total / 1e9:.2f} GB")
        print(f"Estimated space needed (max): {estimated_total_max / 1e9:.2f} GB")
    else:
        print(f"\nAll files already downloaded!")
    
    # Get quota information
    print(f"\n{'='*60}")
    print("CURRENT DISK QUOTA")
    print(f"{'='*60}")
    try:
        quota_output = subprocess.check_output(['quota', '-g'], 
                                               stderr=subprocess.STDOUT, 
                                               text=True)
        print(quota_output)
        
    except subprocess.CalledProcessError as e:
        print(f"Could not retrieve quota information: {e.output}")
    except FileNotFoundError:
        print("'quota' command not found. Checking disk space with 'df' instead...")
        try:
            df_output = subprocess.check_output(['df', '-h', save_path], 
                                                text=True)
            print(df_output)
        except Exception as e:
            print(f"Could not retrieve disk space information: {e}")
    
    # Check if there's enough space
    if n_remaining > 0:
        print(f"\n{'='*60}")
        print("RECOMMENDATION")
        print(f"{'='*60}")
        
        try:
            stat = shutil.disk_usage(save_path)
            free_space = stat.free
            print(f"Free space on disk: {free_space / 1e9:.2f} GB")
            
            if estimated_total_max > free_space:
                print("⚠️  WARNING: Estimated space needed exceeds free space!")
                print("   Consider downloading in smaller chunks or freeing up space.")
            elif estimated_total_max > 0.8 * free_space:
                print("⚠️  CAUTION: Estimated space needed is close to free space limit.")
                print("   Monitor disk usage during download.")
            else:
                print("✓ Sufficient disk space available for download.")
        except Exception as e:
            print(f"Could not determine free disk space automatically: {e}")
    
    print(f"{'='*60}\n")
    
    return {
        'n_samples': len(file_sizes),
        'avg_size_mb': avg_size / 1e6,
        'median_size_mb': median_size / 1e6,
        'min_size_mb': min_size / 1e6,
        'max_size_mb': max_size / 1e6,
        'n_existing': n_existing,
        'n_remaining': n_remaining,
        'estimated_total_gb': estimated_total / 1e9 if n_remaining > 0 else 0,
        'estimated_max_gb': estimated_total_max / 1e9 if n_remaining > 0 else 0,
    }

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
    parser.add_argument('--estimate_only', action='store_true',
                       help='Only estimate disk space requirements, do not download')
    parser.add_argument('--n_estimate_samples', type=int, default=10,
                       help='Number of samples to download for estimation')
    
    args = parser.parse_args()
    
    # Load data
    print(f"Loading data from {args.csv_file}")
    samples_df = pd.read_csv(args.csv_file)
    print(f"Total targets in dataset: {len(samples_df)}")
    
    # Estimate disk space
    estimate_info = estimate_disk_space(
        samples_df,
        args.save_path,
        n_samples=args.n_estimate_samples,
        tess_id_col=args.tess_id_col,
        ra_col=args.ra_col,
        dec_col=args.dec_col,
        author=args.author
    )
    
    # If estimate_only flag is set, exit here
    if args.estimate_only:
        print("Estimation complete. Exiting without downloading.")
        return
    
    # Ask for confirmation before proceeding
    response = input("\nProceed with download? (yes/no): ").strip().lower()
    if response not in ['yes', 'y']:
        print("Download cancelled.")
        return
    
    # Calculate end_idx if chunk_size is provided
    if args.chunk_size is not None:
        args.end_idx = min(args.start_idx + args.chunk_size, len(samples_df))
    elif args.end_idx is None:
        args.end_idx = len(samples_df)
    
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