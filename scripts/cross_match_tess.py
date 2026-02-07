
import os
import sys

# Try to import pandas, install if missing (though standard env usually has it)
try:
    import pandas as pd
except ImportError:
    print("Pandas not found, attempting to install...")
    os.system(f"{sys.executable} -m pip install pandas")
    import pandas as pd

import numpy as np

def main():
    # Paths
    TESS_PATH = '/home/ilay.kamai/work/tess/catalogs/qlp_catalog_sectors_1_26.csv'
    LAMOST_PATH = '/home/ilay.kamai/work/lamost/lamost_dr8_afgkm_teff_3000_7500_gaia_dr3.csv'
    APOGEE_PATH = '/home/ilay.kamai/work/apogee/allStar-dr17-synspec_rev1.csv'
    KEPLER_PATH = '/home/ilay.kamai/work/lightPred/tables/GodoyRivera25_TableA1.csv'
    OUTPUT_PATH = '/home/ilay.kamai/work/tess/catalogs/qlp_tess_lamost_kepler_apogee_sectors_1_26.csv'

    print("Loading TESS catalog...")
    # TESS catalog might be large, reading carefully
    # Using 'on_bad_lines' skip just in case, though standard csv should be fine
    tess_df = pd.read_csv(TESS_PATH, dtype={'ID': str, 'sector': str, 'GAIA': str})
    
    # Clean TESS Gaia IDs
    tess_initial_len = len(tess_df)
    # Convert to numeric, errors='coerce' turns non-numeric to NaN
    tess_df['gaia_id_numeric'] = pd.to_numeric(tess_df['GAIA'], errors='coerce')
    
    # Filter out entries with no valid Gaia ID
    tess_df_clean = tess_df.dropna(subset=['gaia_id_numeric']).copy()
    tess_df_clean['gaia_id_numeric'] = tess_df_clean['gaia_id_numeric'].astype('Int64')
    
    print(f"TESS catalog size: {tess_initial_len}")
    print(f"Entries with valid Gaia ID: {len(tess_df_clean)}")

    # Load LAMOST
    print("Loading LAMOST Gaia IDs...")
    lamost_df = pd.read_csv(LAMOST_PATH, low_memory=False)
    # Ensure correct column name
    if 'gaia_source_id' in lamost_df.columns:
        lamost_ids = set(lamost_df['gaia_source_id'].dropna().astype('Int64').values)
    else:
        print("Error: content of LAMOST file unexpected.")
        lamost_ids = set()
    print(f"LAMOST unique Gaia IDs: {len(lamost_ids)}")

    # Load APOGEE
    print("Loading APOGEE Gaia IDs...")
    apogee_df = pd.read_csv(APOGEE_PATH, low_memory=False)
    apogee_df.columns = apogee_df.columns.str.lower()
    # Check for gaia id
    if 'gaiaedr3_source_id' in apogee_df.columns:
        apogee_ids = set(apogee_df['gaiaedr3_source_id'].dropna().astype('Int64').values)
    elif 'gaia_source_id' in apogee_df.columns:
        apogee_ids = set(apogee_df['gaia_source_id'].dropna().astype('Int64').values)
    else:
        print("Warning: APOGEE Gaia ID column (gaiaedr3_source_id) not found.")
        print("Available columns:", apogee_df.columns.tolist())
        apogee_ids = set()
    print(f"APOGEE unique Gaia IDs: {len(apogee_ids)}")

    # Load Kepler
    print("Loading Kepler Gaia IDs...")
    kepler_df = pd.read_csv(KEPLER_PATH, low_memory=False)
    if 'GaiaDR3' in kepler_df.columns:
        kepler_ids = set(kepler_df['GaiaDR3'].dropna().astype('Int64').values)
    else:
        print("Warning: Kepler Gaia ID column (GaiaDR3) not found.")
        print("Available columns:", kepler_df.columns.tolist())
        kepler_ids = set()
    print(f"Kepler unique Gaia IDs: {len(kepler_ids)}")

    # Compute Union
    print("Combining target Gaia IDs...")
    valid_gaia_ids = lamost_ids.union(apogee_ids).union(kepler_ids)
    print(f"Total unique target Gaia IDs from LAMOST/APOGEE/Kepler: {len(valid_gaia_ids)}")

    # Cross-match
    print("Cross-matching TESS...")
    matched_tess = tess_df_clean[tess_df_clean['gaia_id_numeric'].isin(valid_gaia_ids)].copy()
    
    # Cleanup auxiliary column
    matched_tess = matched_tess.drop(columns=['gaia_id_numeric'])
    
    print(f"Matched TESS samples: {len(matched_tess)}")

    # Save
    print(f"Saving to {OUTPUT_PATH}")
    matched_tess.to_csv(OUTPUT_PATH, index=False)
    print("Done.")

if __name__ == "__main__":
    main()
