import pandas as pd
import os

TARS_PATH = '/home/ilay.kamai/work/tess/catalogs/TARS.feather'
TESS_CACHED_PATH = '/home/ilay.kamai/work/tess/catalogs/tess_df_cached.pkl'

def main():
    print("Loading TARS catalog...")
    tars_df = pd.read_feather(TARS_PATH)
    print(f"Total TARS samples: {len(tars_df)}")
    print(f"TARS columns: {tars_df.columns.tolist()}")
    
    # In TARS, usually the star ID is "ID" or "target_id". Same for GaiaDR3.
    # Let's see what the dataframe looks like.
    print(tars_df.head(2))
    
    print("\nLoading TESS Cached Catalog (tess_df_cached.pkl)...")
    try:
        tess_df = pd.read_pickle(TESS_CACHED_PATH)
        print(f"Total TESS cached samples: {len(tess_df)}")
        print(f"TESS cached columns: {tess_df.columns.tolist()}")
        print(tess_df.head(2))
    except Exception as e:
        print(f"Could not load tess_df_cached.pkl: {e}")
        return

    # Once we see the outputs, we can perform the actual intersection!
    # For now, let's assume the ID column is 'ID' for TARS and 'TIC_ID' for TESS, but the columns will tell us.

if __name__ == '__main__':
    main()
