import os
import argparse
import pandas as pd
import numpy as np
os.system('pip install astroquery')
from astroquery.mast import Observations, Catalogs
import time
import warnings
from tqdm import tqdm
import gc

warnings.filterwarnings('ignore')

def get_gaia_ids_chunk(tic_ids):
    """
    Query matches for a chunk of TIC IDs to get Gaia IDs.
    Returns a DataFrame with columns ['ID', 'GAIA'].
    """
    try:
        # Catalogs.query_criteria expects simple list of values
        catalog_data = Catalogs.query_criteria(
            catalog="Tic",
            ID=tic_ids,
            objType="STAR"
        )
        
        # Convert to pandas
        if len(catalog_data) > 0:
            res_df = catalog_data.to_pandas()
            # Rename columns to standard
            if 'GAIA' in res_df.columns:
                return res_df[['ID', 'GAIA']]
            elif 'GAIA_ID' in res_df.columns:
                 return res_df[['ID', 'GAIA_ID']].rename(columns={'GAIA_ID': 'GAIA'})
    except Exception as e:
        print(f"    Error querying TIC Catalog: {e}")
    
    return pd.DataFrame(columns=['ID', 'GAIA'])

def generate_catalog(start_sector, end_sector, output_file):
    """
    Two-pass generation:
    1. Collect all (TIC, Sector) pairs from MAST.
    2. Aggregate sectors per TIC.
    3. Query Gaia for unique TICs.
    4. Save final catalog.
    """
    
    # Check if we should resume from intermediate file
    temp_file = output_file.replace('.csv', '_sectors_temp.parquet')
    
    # --- PHASE 1: Collect (TIC, Sector) ---
    print("\n--- PHASE 1: Collecting Sector Map ---")
    
    existing_sectors = set()
    if os.path.exists(temp_file):
        print(f"Found existing intermediate file: {temp_file}")
        try:
            # We don't load the whole thing yet, just check what we have if possible
            # Or just append. Since we iterate, duplicate sectors for valid runs shouldn't happen 
            # if we manage start/end carefully. 
            # For simplicity, we just append content. Duplicates can be dropped later.
            pass
        except Exception:
            pass
    print("start sector: ", start_sector)
    print("end sector: ", end_sector)
    for sector in range(start_sector, end_sector + 1):
        print(f"Querying Sector {sector}...")
        start_time = time.time()
        
        try:
            # query_criteria gets all observations matching the criteria
            obs = Observations.query_criteria(
                project='TESS',
                provenance_name='QLP',
                obs_collection='HLSP',
                sequence_number=sector,
                dataproduct_type='timeseries'
            )
            
            n_results = len(obs)
            print(f"  Found {n_results} records in {time.time() - start_time:.2f}s")
            
            if n_results > 0:
                # Extract simplified dataframe
                df = pd.DataFrame()
                df['ID'] = obs['target_name']
                df['sector'] = sector
                
                # Clean up ID column
                df['ID'] = df['ID'].astype(str).str.replace('TIC ', '', regex=False)
                
                # Append to Parquet (efficient append requires fastparquet or pyarrow logic, 
                # but simple append mode isn't standard in to_parquet without engine support.
                # simpler: append to CSV for intermediate, then convert? 
                # Or just load/concat if memory allows. 
                # Given memory (64GB) and 100M rows, keeping all in list data structure is risky.
                # CSV append is safest intermediate.
                
                df.to_csv(temp_file + '.csv', mode='a', header=not os.path.exists(temp_file + '.csv'), index=False)
                
        except Exception as e:
            print(f"  Error querying Sector {sector}: {e}")
            continue
            
    print("\n--- PHASE 2: Aggregating Sectors ---")
    if not os.path.exists(temp_file + '.csv'):
        print("No data found.")
        return

    # Load all data (might take memory, but explicit types help)
    print("Loading raw data...")
    df_all = pd.read_csv(temp_file + '.csv', dtype={'ID': str, 'sector': int})
    
    print(f"Total rows: {len(df_all)}")
    
    # Aggregate
    print("Grouping by TIC ID...")
    # Group by ID and collect unique sectors as sorted comma-separated string
    df_agg = df_all.groupby('ID')['sector'].apply(lambda x: ','.join(map(str, sorted(set(x))))).reset_index()
    
    print(f"Unique Targets: {len(df_agg)}")
    
    # Cleanup raw data to free memory
    del df_all
    gc.collect()
    
    # --- PHASE 3: Gaia Cross-match ---
    print("\n--- PHASE 3: Querying Gaia IDs ---")
    
    # We need to query Gaia for these unique IDs (df_agg['ID'])
    # Check if we already have some results (partial run support)
    # For now, assume fresh run or overwrite
    
    unique_ids = df_agg['ID'].tolist()
    batch_size = 2000
    gaia_map = {} # ID -> GaiaID
    
    # Process in chunks
    for i in tqdm(range(0, len(unique_ids), batch_size), desc="Fetching Gaia"):
        chunk = unique_ids[i:i + batch_size]
        chunk_df = get_gaia_ids_chunk(chunk)
        
        if not chunk_df.empty:
            # Convert to dict for fast mapping
            # Assume ID is unique in chunk outcome
            mapping = dict(zip(chunk_df['ID'].astype(str), chunk_df['GAIA'].astype(str)))
            gaia_map.update(mapping)
        
        time.sleep(0.1)
        
    # Map back to aggregated dataframe
    print("Merging Gaia IDs...")
    df_agg['GAIA'] = df_agg['ID'].map(gaia_map)
    
    # Fill missing with empty or NaN? User wants easier life, maybe keep NaNs or filter?
    # Keeping all QLP targets even if no Gaia found (rare but possible).
    
    # Save final
    print(f"Saving final catalog to {output_file}...")
    df_agg.to_csv(output_file, index=False)
    print("Done.")
    
    # Cleanup temp
    if os.path.exists(temp_file + '.csv'):
        os.remove(temp_file + '.csv')

def main():
    parser = argparse.ArgumentParser(description='Generate Optimized QLP Target Catalog')
    parser.add_argument('--start_sector', type=int, default=1)
    parser.add_argument('--end_sector', type=int, default=70)
    parser.add_argument('--output', type=str, default='work/tess/catalogs/all_qlp_targets.csv')
    
    args = parser.parse_args()
    
    # Ensure directory exists
    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    
    generate_catalog(args.start_sector, args.end_sector, args.output)

if __name__ == '__main__':
    main()
