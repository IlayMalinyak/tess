import pandas as pd
import numpy as np

def process_sectors(x):
    try:
        if isinstance(x, (list, np.ndarray)):
            return ",".join(map(str, x))
        # if it's a string representation of list "[1, 2]"
        if isinstance(x, str) and x.startswith('['):
            clean = x.strip('[]')
            return clean.replace(' ', '')
        return str(x)
    except Exception:
        return str(x)

def main():
    print("Loading catalogs...")
    tars_df = pd.read_feather('/home/ilay.kamai/work/tess/catalogs/TARS.feather')
    tess_df = pd.read_pickle('/home/ilay.kamai/work/tess/catalogs/tess_df_cached.pkl')
    
    tars_tics = set(tars_df['TICID'].unique())
    tess_tics = set(tess_df['TIC'].unique())
    
    missing = tars_tics - tess_tics
    
    print(f"Filtering {len(missing)} missing TICs...")
    missing_df = tars_df[tars_df['TICID'].isin(missing)].copy()
    
    missing_df['sector'] = missing_df['sectors'].apply(process_sectors)
    missing_df.rename(columns={'TICID': 'ID'}, inplace=True)
    
    out_df = missing_df[['ID', 'sector']]
    out_path = '/home/ilay.kamai/work/tess/catalogs/missing_qlp_targets.csv'
    out_df.to_csv(out_path, index=False)
    print(f"Saved {len(out_df)} missing targets to {out_path}")

if __name__ == '__main__':
    main()
