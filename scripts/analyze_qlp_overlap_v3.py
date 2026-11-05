import pandas as pd
import numpy as np

TARS_PATH = '/home/ilay.kamai/work/tess/catalogs/TARS.feather'
TESS_CACHED_PATH = '/home/ilay.kamai/work/tess/catalogs/tess_df_cached.pkl'

def main():
    print("Loading catalogs...")
    tars_df = pd.read_feather(TARS_PATH)
    tess_df = pd.read_pickle(TESS_CACHED_PATH)
    
    print(f"Total TARS samples: {len(tars_df)}")
    print(f"Total TESS cached samples (QLP): {len(tess_df)}")
    
    # The IDs are TICID in TARS and TIC in TESS
    tars_tics = set(tars_df['TICID'].unique())
    tess_tics = set(tess_df['TIC'].unique())
    
    overlap = tars_tics.intersection(tess_tics)
    missing = tars_tics - tess_tics
    
    print(f"\nTotal unique TICs in TARS: {len(tars_tics)}")
    print(f"Total unique TICs in TESS cached: {len(tess_tics)}")
    print(f"Overlap (already in QLP): {len(overlap)}")
    print(f"Missing (need to download): {len(missing)}")
    
    # 2. estimate the amount of space needed
    # We saw earlier that 5,640,818 samples take 1382.51 GB
    # So 1 sample is ~ 257.00 KB
    avg_size_kb = 257.00
    estimated_size_gb = (len(missing) * avg_size_kb) / (1024**2)
    
    print(f"\nEstimated space to download missing {len(missing)} samples:")
    print(f"~ {estimated_size_gb:.2f} GB (assuming ~257 KB per sample)")

if __name__ == '__main__':
    main()
