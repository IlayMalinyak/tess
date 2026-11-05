import pandas as pd
import os
import glob
import h5py

TARS_PATH = '/home/ilay.kamai/work/tess/catalogs/TARS.feather'
QLP_DIR = '/home/ilay.kamai/work/tess/QLP_HEALPIX'

def main():
    print("Loading TARS catalog...")
    df = pd.read_feather(TARS_PATH)
    print(f"Total TARS samples: {len(df)}")
    print(f"TARS columns: {df.columns.tolist()}")
    
    # We might need ID and sector
    if 'ID' in df.columns:
        print(f"Number of unique IDs: {df['ID'].nunique()}")
    
    print("\nScanning QLP_HEALPIX for existing HDF5 catalogs...")
    hdf5_files = glob.glob(os.path.join(QLP_DIR, "**/*.hdf5"), recursive=True)
    print(f"Found {len(hdf5_files)} HDF5 files in QLP_HEALPIX recursively.")
    
    total_samples_found = 0
    total_size_bytes = 0
    
    for f in hdf5_files:
        try:
            total_size_bytes += os.path.getsize(f)
            with h5py.File(f, 'r') as h5:
                # 'object_id' or 'TIC_ID' are usually the keys
                keys = list(h5.keys())
                id_key = 'object_id' if 'object_id' in keys else 'TIC_ID'
                if id_key in keys:
                    total_samples_found += len(h5[id_key])
        except Exception as e:
            print(f"Could not read {f}: {e}")
            
    print(f"\nTotal existing samples in QLP_HEALPIX: {total_samples_found}")
    print(f"Total space taken by existing HDF5 files: {total_size_bytes / (1024**3):.2f} GB")
    
    if total_samples_found > 0:
        avg_size_per_sample = total_size_bytes / total_samples_found
        print(f"Average size per sample: {avg_size_per_sample / 1024:.2f} KB")
        estimated_rest_size = max(0, len(df) - total_samples_found) * avg_size_per_sample
        print(f"Estimated space needed for the rest: {estimated_rest_size / (1024**3):.2f} GB")

if __name__ == '__main__':
    main()
