
import pandas as pd
from astropy.table import Table
import numpy as np

def main():
    CHRONO_PATH = '/home/ilay.kamai/work/lightPred/tables/chronoflow2025.txt'
    TESS_CAT = '/home/ilay.kamai/work/tess/catalogs/qlp_catalog_sectors_1_26.csv'
    
    print("--- Loading ChronoFlow Sample ---")
    chrono = Table.read(CHRONO_PATH, format='ascii.cds').to_pandas()
    chrono_ids = chrono['GaiaDR3'].dropna().astype('Int64').unique()
    print(f"Total ChronoFlow Gaia IDs: {len(chrono_ids)}")
    print(f"Sample ChronoFlow IDs: {chrono_ids[:5]}")
    
    print("\n--- Loading TESS Catalog Sample ---")
    # Read first 100k rows
    tess = pd.read_csv(TESS_CAT, nrows=100000, dtype={'ID': str, 'sector': str, 'GAIA': str})
    
    print("\n--- TESS GAIA Column Analysis ---")
    print(f"Total rows in chunk: {len(tess)}")
    # Check non-null GAIA
    tess_valid = tess.dropna(subset=['GAIA'])
    print(f"Rows with non-null GAIA: {len(tess_valid)}")
    
    if len(tess_valid) > 0:
        # Check first few raw GAIA strings
        print(f"Sample raw GAIA values: {tess_valid['GAIA'].head().tolist()}")
        
        # Convert to numeric
        tess_valid['gaia_id_clean'] = pd.to_numeric(tess_valid['GAIA'], errors='coerce').astype('Int64')
        tess_ids = tess_valid['gaia_id_clean'].dropna().unique()
        print(f"Sample clean TESS IDs: {tess_ids[:5]}")
        
        # Check Intersection
        common = np.intersect1d(chrono_ids, tess_ids)
        print(f"\nIntersection size in this chunk: {len(common)}")
        
        if len(common) == 0:
            print("No intersection found in this chunk.")
            print("Comparing ID lengths/formats:")
            if len(chrono_ids) > 0 and len(tess_ids) > 0:
                print(f"Chrono ID example: {chrono_ids[0]} (Type: {type(chrono_ids[0])})")
                print(f"TESS ID example:   {tess_ids[0]} (Type: {type(tess_ids[0])})")
    
if __name__ == "__main__":
    main()
