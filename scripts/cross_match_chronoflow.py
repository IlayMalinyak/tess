
import os
import pandas as pd
from astropy.table import Table
import numpy as np

def main():
    # Paths
    CHRONOFLOW_PATH = '/home/ilay.kamai/work/lightPred/tables/chronoflow2025.txt'
    # List of TESS QLP catalogs to search
    TESS_CATALOGS = [
        '/home/ilay.kamai/work/tess/catalogs/qlp_catalog_sectors_1_26.csv',
        '/home/ilay.kamai/work/tess/catalogs/qlp_catalog_sectors_27_55.csv',
        '/home/ilay.kamai/work/tess/catalogs/qlp_catalog_sectors_56_98.csv'
    ]
    OUTPUT_PATH = '/home/ilay.kamai/work/tess/catalogs/chronoflow_tess_targets.csv'
    MISSING_PATH = '/home/ilay.kamai/work/tess/catalogs/chronoflow_missing_gaia.csv'

    print(f"Reading ChronoFlow catalog: {CHRONOFLOW_PATH}")
    # MRT format can be tricky, using astropy.table.Table.read
    chrono_table = Table.read(CHRONOFLOW_PATH, format='ascii.cds')
    chrono_df = chrono_table.to_pandas()
    
    # We need the GaiaDR3 column
    if 'GaiaDR3' not in chrono_df.columns:
        print("Error: 'GaiaDR3' column not found in ChronoFlow table.")
        return

    chrono_df['gaia_id'] = chrono_df['GaiaDR3'].astype('Int64')
    print(f"Unique ChronoFlow Gaia IDs: {chrono_df['gaia_id'].nunique()}")

    all_matched = []
    
    # Track which IDs have been found
    found_gaia_ids = set()

    for cat_path in TESS_CATALOGS:
        if not os.path.exists(cat_path):
            print(f"Warning: TESS catalog not found at {cat_path}")
            continue
            
        print(f"Processing TESS catalog: {cat_path}")
        # Only loading necessary columns to save memory
        tess_iter = pd.read_csv(cat_path, usecols=['ID', 'sector', 'GAIA'], dtype={'ID': str, 'sector': str, 'GAIA': str}, chunksize=1000000)
        
        for chunk in tess_iter:
            # Clean Gaia column
            chunk['gaia_id'] = pd.to_numeric(chunk['GAIA'], errors='coerce')
            chunk = chunk.dropna(subset=['gaia_id'])
            chunk['gaia_id'] = chunk['gaia_id'].astype('Int64')
            
            # Merge
            matched_chunk = pd.merge(chunk, chrono_df[['gaia_id']], on='gaia_id', how='inner')
            if len(matched_chunk) > 0:
                all_matched.append(matched_chunk[['ID', 'sector', 'gaia_id', 'GAIA']])
                found_gaia_ids.update(matched_chunk['gaia_id'].unique())

    # Identify missing
    all_gaia_ids = set(chrono_df['gaia_id'].unique())
    missing_gaia_ids = all_gaia_ids - found_gaia_ids
    
    print(f"Total ChronoFlow IDs: {len(all_gaia_ids)}")
    print(f"Found IDs: {len(found_gaia_ids)}")
    print(f"Missing IDs: {len(missing_gaia_ids)}")

    if all_matched:
        final_matched = pd.concat(all_matched).drop_duplicates(subset=['ID', 'sector'])
        # Sort by sector for efficiency
        final_matched['sector_int'] = final_matched['sector'].apply(lambda x: int(x.split(',')[0]) if ',' in str(x) else int(x))
        final_matched = final_matched.sort_values('sector_int').drop(columns=['sector_int'])

        print(f"Saving matched targets to {OUTPUT_PATH}")
        final_matched.to_csv(OUTPUT_PATH, index=False)
    else:
        print("No matched targets found.")

    # Save missing
    if missing_gaia_ids:
        print(f"Saving {len(missing_gaia_ids)} missing Gaia IDs to {MISSING_PATH}")
        missing_df = pd.DataFrame({'gaia_id': list(missing_gaia_ids)})
        missing_df.to_csv(MISSING_PATH, index=False)
    else:
        print("All targets found!")

    print("Done.")

if __name__ == "__main__":
    main()
