
import os
import glob
import h5py
import pandas as pd
from tqdm import tqdm
import argparse

def index_hdf5_files(root_dir, output_csv, meta_csv=None):
    print(f"Scanning for HDF5 files in {root_dir}...")
    # Find all *processed* HDF5 files (usually deep in the structure)
    # Pattern: sector/hdf5/pipeline/healpix/file.hdf5
    files = glob.glob(os.path.join(root_dir, "**", "*.hdf5"), recursive=True)
    
    # Filter out partial or non-data files if any (e.g. catalogs stored as hdf5)
    # Our data files typically reside in .../healpix=X/
    data_files = [f for f in files if "healpix=" in f]
    
    print(f"Found {len(data_files)} data files. Indexing content...")
    
    records = []
    
    for fp in tqdm(data_files):
        # Extract sector from path (assuming .../s0058/...)
        sector = None
        for part in fp.split(os.sep):
            if part.startswith('s') and part[1:].isdigit() and len(part) == 5:
                sector = int(part[1:])
                break
        
        try:
            with h5py.File(fp, 'r') as f:
                if 'object_id' in f:
                    tic_ids = f['object_id'][:]
                    for idx, tic in enumerate(tic_ids):
                        records.append({
                            'TIC_ID': int(tic),
                            'sector': sector,
                            'file_path': fp,
                            'row_idx': idx
                        })
        except Exception as e:
            print(f"Failed to read {fp}: {e}")

    if not records:
        print("No records found!")
        return

    print(f"Total TICs found in HDF5: {len(records)}")
    df = pd.DataFrame(records)
    
    # Uniqueness Check: (TIC, Sector) should be unique.
    # Same TIC in different sectors is ALLOWED (and expected).
    duplicates = df[df.duplicated(subset=['TIC_ID', 'sector'], keep=False)]
    if not duplicates.empty:
        print(f"WARNING: Found {len(duplicates)} duplicate (TIC, Sector) pairs! This indicates a real download/indexing error.")
    else:
        print("Verification Successful: All (TIC, Sector) pairs are unique.")
        
    # Inform about multi-sector coverage
    unique_tics = df['TIC_ID'].nunique()
    print(f"Unique Targets (TICs): {unique_tics}")
    print(f"Average sectors per target: {len(df) / unique_tics:.2f}")

    # Merge with Metadata CSV if provided
    if meta_csv:
        # Handle list or string input for backward compatibility
        csv_paths = meta_csv if isinstance(meta_csv, list) else [meta_csv]
        # Filter existing paths
        valid_paths = [p for p in csv_paths if os.path.exists(p)]
        
        if valid_paths:
            print(f"Merging with metadata from {len(valid_paths)} files...")
            try:
                dfs = []
                for path in valid_paths:
                    print(f"Loading {path}...")
                    dfs.append(pd.read_csv(path, dtype={'ID': int}))
                
                # Concatenate all metadata frames
                meta_df = pd.concat(dfs, ignore_index=True) 

                print("meta_df shape:", meta_df.shape)
            
                # Map ID to GAIA. Drop duplicates in meta_df just in case
                meta_df = meta_df[['ID', 'GAIA']].drop_duplicates(subset=['ID'])
                
                # Merge: left join to keep all found HDF5 files
                df = df.merge(meta_df, left_on='TIC_ID', right_on='ID', how='left')
                
                # Rename for clarity
                df.rename(columns={'GAIA': 'gaia_dr3_id'}, inplace=True)
                df.drop(columns=['ID'], inplace=True, errors='ignore') # redundant
                
                print("Merge complete.")
            except Exception as e:
                print(f"Error merging metadata: {e}")
                print("Make sure the CSV has 'ID' and 'GAIA' columns.")

    # Save
    os.makedirs(os.path.dirname(output_csv), exist_ok=True)
    df.to_csv(output_csv, index=False)
    print(f"Index saved to {output_csv}")

def main():
    parser = argparse.ArgumentParser(description="Create an index of TIC IDs from existing HDF5 files.")
    parser.add_argument('--root_dir', type=str, default='/home/ilay.kamai/work/tess/QLP_HEALPIX', 
                        help='Root directory containing sector folders (e.g. work/tess/QLP_HEALPIX)')
    parser.add_argument('--output', type=str, default='/home/ilay.kamai/work/tess/catalogs/tess_hdf5_index.csv',
                        help='Output path for the CSV index.')
    parser.add_argument('--meta_csv', type=str, nargs='+', default=None,
                        help='Path(s) to original catalog CSV(s) containing Gaia IDs. Optional.')
    
    args = parser.parse_args()
    
    if not os.path.exists(args.root_dir):
        # Fallback check
        alt_dir = '/home/ilay.kamai/work/tess/QLP'
        if os.path.exists(alt_dir):
            print(f"Warning: {args.root_dir} not found. Switching to {alt_dir}")
            args.root_dir = alt_dir
        else:
            print(f"Error: Data directory {args.root_dir} not found.")
            return

    index_hdf5_files(args.root_dir, args.output, args.meta_csv)

if __name__ == "__main__":
    main()
