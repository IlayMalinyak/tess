import os
import glob
import pandas as pd
import numpy as np
from astropy.io import fits
from tqdm import tqdm
from multiprocessing import Pool, cpu_count

def parse_fits(fp):
    try:
        with fits.open(fp) as hdul:
            header = hdul[0].header
            
            # TIC ID
            tic = header.get('TARGETID')
            if not tic:
                # Fallback to filename 12345.fits
                base = os.path.basename(fp)
                tic = base.split('.')[0].split('_')[0] # simplistic
                
            # Sectors
            # Try header 'SECTORS' first (string like '12, 13')
            sectors = header.get('SECTORS')
            
            if not sectors:
                # Try header 'SECTOR' (int)
                val = header.get('SECTOR')
                if val:
                    sectors = str(val)
            
            if not sectors:
                # Try data column
                if len(hdul) > 1 and 'SECTOR' in hdul[1].columns.names:
                    secs = np.unique(hdul[1].data['SECTOR'])
                    secs = secs[~np.isnan(secs)].astype(int)
                    sectors = ",".join(map(str, secs))
            
            # Formatting
            if sectors:
                sectors = str(sectors).replace(' ', '')
                
            return {'ID': int(tic), 'sector': sectors, 'GAIA': ''}
            
    except Exception as e:
        # print(f"Error {fp}: {e}")
        return None

def main():
    files = glob.glob('work/tess/QLP/*.fits')
    print(f"Scanning {len(files)} fits files...")
    
    n_proc = max(1, int(cpu_count() * 0.8))
    with Pool(n_proc) as p:
        results = list(tqdm(p.imap(parse_fits, files), total=len(files)))
    
    # Filter Nones
    data = [r for r in results if r is not None]
    
    df = pd.DataFrame(data)
    
    # Check for duplicates
    if df['ID'].duplicated().any():
        print("Merging duplicate TICs...")
        # Group by ID and merge sectors
        # Helper to merge sector strings "1,2" and "2,3" -> "1,2,3"
        def merge_sectors(series):
            all_secs = set()
            for s in series:
                if pd.isna(s) or s == '': continue
                for sec in str(s).split(','):
                    all_secs.add(int(sec))
            return ','.join(map(str, sorted(all_secs)))

        df = df.groupby('ID').agg({
            'sector': merge_sectors,
            'GAIA': 'first'
        }).reset_index()
        
    output_path = 'work/tess/catalogs/manual_downloads_list.csv'
    # Ensure dir exists
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    df.to_csv(output_path, index=False)
    print(f"Saved {len(df)} targets to {output_path}")

if __name__ == "__main__":
    main()
