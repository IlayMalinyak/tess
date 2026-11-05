
import pandas as pd
import numpy as np
import warnings
import os
import argparse
import time
from multiprocessing import Pool, cpu_count

# Install astroquery if needed (though usually handled by environment)
try:
    from astroquery.mast import Catalogs
    from astroquery.gaia import Gaia
except ImportError:
    os.system('pip install astroquery')
    from astroquery.mast import Catalogs
    from astroquery.gaia import Gaia

from astropy.table import Table

warnings.filterwarnings('ignore')

def query_mast_batch(tics):
    """
    Query MAST for a batch of TICs to find Gaia IDs.
    Returns a dict {tic_id: gaia_id}.
    """
    tic_to_gaia = {}
    try:
        # Catalogs.query_criteria handles lists for ID if passed correctly, 
        # or we might need to iterate.
        # Efficient query: query "Tic" catalog with ID list.
        # Note: Depending on astroquery version, passing a list to ID might vary.
        # Safest way for large list: query_criteria(catalog="Tic", ID=list(tics))
        
        # Convert all to strings just in case
        tics_str = [str(t) for t in tics]
        
        job = Catalogs.query_criteria(catalog="Tic", ID=tics_str)
        
        if job and len(job) > 0:
            for row in job:
                if 'GAIA' in row.colnames and row['GAIA']:
                    try:
                        tic_val = int(row['ID'])
                        gaia_val = row['GAIA']
                        tic_to_gaia[tic_val] = gaia_val
                    except:
                        pass
    except Exception as e:
        # In multiprocessing, print might be interleave, but useful for debug
        # print(f"MAST Query Error: {e}")
        pass
        
    return tic_to_gaia

def query_gaia_batch_robust(source_ids):
    """
    Query Gaia Archive for a batch of source_ids.
    Handles potential DR2 IDs by checking dr2_neighbourhood if direct DR3 match fails.
    Returns (results_df, id_update_dict).
    """
    results_df = pd.DataFrame()
    id_updates = {}
    
    # Unique IDs to check
    # Ensure all are int
    try:
        current_ids = [int(float(uid)) for uid in source_ids]
    except:
        # If conversion fails, return empty
        return results_df, id_updates

    # 1. Try Direct DR3 Match
    # -----------------------
    try:
        upload_table = Table({'source_id': current_ids}) 
        
        query_dr3 = """
        SELECT
            u.source_id,
            g.parallax, g.parallax_error, g.pmra, g.pmdec, g.ruwe,
            ap.teff_gspphot, ap.logg_gspphot, ap.mh_gspphot, ap.distance_gspphot, ap.ag_gspphot
        FROM TAP_UPLOAD.my_list AS u
        JOIN gaiadr3.gaia_source AS g
            ON u.source_id = g.source_id
        LEFT JOIN gaiadr3.astrophysical_parameters AS ap
            ON u.source_id = ap.source_id
        """
        
        job = Gaia.launch_job_async(
            query=query_dr3,
            upload_resource=upload_table,
            upload_table_name="my_list",
            verbose=False
        )
        res_dr3 = job.get_results().to_pandas()
        results_df = pd.concat([results_df, res_dr3], ignore_index=True)
        
    except Exception as e:
        print(f"Gaia Direct Query Error: {e}")

    # 2. Identify Missing IDs
    # -----------------------
    found_ids = set()
    if not results_df.empty:
        found_ids = set(results_df['source_id'].values)
        
    missing_ids = list(set(current_ids) - found_ids)
    
    if len(missing_ids) > 0:
        # print(f"  {len(missing_ids)} IDs not found in DR3. Checking DR2 neighbourhood...")
        try:
            upload_missing = Table({'source_id': missing_ids})
            
            # Map DR2 -> DR3
            # We pick the one with smallest angular distance if multiple exist? 
            # Or just join. The table has angular_distance.
            # Using TOP 1 logic in subquery is hard in TAP upload join.
            # We'll just get all matches and filter in python.
            query_map = """
            SELECT 
                u.source_id AS dr2_id,
                dn.dr3_source_id,
                dn.angular_distance
            FROM TAP_UPLOAD.my_list AS u
            JOIN gaiadr3.dr2_neighbourhood AS dn
                ON u.source_id = dn.dr2_source_id
            """
            
            job_map = Gaia.launch_job_async(
                query=query_map,
                upload_resource=upload_missing,
                upload_table_name="my_list",
                verbose=False
            )
            mapping_res = job_map.get_results().to_pandas()
            
            if not mapping_res.empty:
                # Pick best match (smallest angular_distance) for each dr2_id
                mapping_res = mapping_res.sort_values('angular_distance').drop_duplicates('dr2_id')
                
                # Update map
                new_map = dict(zip(mapping_res['dr2_id'], mapping_res['dr3_source_id']))
                id_updates.update(new_map)
                
                # IDs to query in DR3
                new_dr3_ids = mapping_res['dr3_source_id'].unique().tolist()
                
                # 3. Query params for New DR3 IDs
                # -------------------------------
                upload_new = Table({'source_id': new_dr3_ids})
                
                # Same query as matched
                job_new = Gaia.launch_job_async(
                    query=query_dr3,
                    upload_resource=upload_new,
                    upload_table_name="my_list",
                    verbose=False
                )
                res_new = job_new.get_results().to_pandas()
                
                # Important: The dataframe returned needs to link back to the 'gaia_dr3_id' 
                # that we will update to. 
                # results_df contains 'source_id' which matches the updated ID.
                results_df = pd.concat([results_df, res_new], ignore_index=True)
                
        except Exception as e:
            print(f"Gaia Fallback Query Error: {e}")

    return results_df, id_updates

def enrich_tess_index(input_csv, output_csv, tiny_test=False, processes=4, previous_enriched=None):
    print(f"Loading {input_csv}...")
    # Force string dtype for IDs to prevent auto-float conversion and precision loss
    # gaia_dr3_id may not exist if create_hdf5_index.py was run without --meta_csv
    dtype_spec = {'TIC_ID': int}
    # Peek at columns to check if gaia_dr3_id exists
    peek_cols = pd.read_csv(input_csv, nrows=0).columns
    if 'gaia_dr3_id' in peek_cols:
        dtype_spec['gaia_dr3_id'] = str
    df = pd.read_csv(input_csv, dtype=dtype_spec)
    if 'gaia_dr3_id' not in df.columns:
        print("WARNING: 'gaia_dr3_id' column not found in index. Creating empty column (will be filled via MAST).")
        df['gaia_dr3_id'] = np.nan
    
    if tiny_test:
        print("TINY_TEST MODE: Selecting first 1000 rows with missing/corrupt Gaia IDs.")
        # Identify missing or corrupt IDs for prioritizing test
        # Corrupt = contains 'e' or 'E' (scientific notation) or is 'nan'
        missing_mask_initial = (
            df['gaia_dr3_id'].isna() | 
            (df['gaia_dr3_id'] == '') | 
            (df['gaia_dr3_id'].str.lower() == 'nan') |
            df['gaia_dr3_id'].str.contains('e', case=False)
        )
        df_missing = df[missing_mask_initial].head(1000)
        
        if len(df_missing) < 1000:
            print(f"Only found {len(df_missing)} missing/corrupt rows. Filling rest with valid rows.")
            df_valid = df[~missing_mask_initial].head(1000 - len(df_missing))
            df = pd.concat([df_missing, df_valid])
        else:
            df = df_missing.copy()
            
    original_len = len(df)

    # ---------------------------------------------------------
    # 0. Incremental Logic: Filter out already processed samples
    # ---------------------------------------------------------
    previous_df = None
    if previous_enriched and os.path.exists(previous_enriched):
        print(f"Loading previous enriched data from {previous_enriched}...")
        try:
            if previous_enriched.endswith('.pkl'):
                previous_df = pd.read_pickle(previous_enriched)
            else:
                previous_df = pd.read_csv(previous_enriched, dtype={'gaia_dr3_id': str, 'TIC_ID': int})
            
            print(f"Loaded {len(previous_df)} existing records.")
            
            # Anti-join to find new (TIC_ID, sector) pairs
            # We assume unique key is (TIC_ID, sector)
            # Create a set of keys for fast lookup
            previous_df.rename(columns={'ID': 'TIC_ID'}, inplace=True)
            existing_keys = set(zip(previous_df['TIC_ID'], previous_df['sector']))
            
            # Filter current df
            # This is much faster than merge/join for filtering
            current_keys = zip(df['TIC_ID'], df['sector'])
            is_new = [k not in existing_keys for k in current_keys]
            
            df_new = df[is_new].copy()
            print(f"Identified {len(df_new)} new samples to enrich out of {len(df)} total input.")
            
            if df_new.empty:
                print("No new samples to process.")
                # Save just the old one if needed, or exit
                # If output is diff than previous, we should copy previous to output
                if output_csv != previous_enriched:
                     if tiny_test: output_csv = output_csv.replace('.csv', '_tiny.csv')
                     print(f"Saving previous data to {output_csv}...")
                     previous_df.to_csv(output_csv, index=False)
                return
            
            # Proceed with df_new
            df = df_new
            
        except Exception as e:
            print(f"Error loading previous enriched file: {e}. Proceeding with full enrichment.")
            previous_df = None

    # ---------------------------------------------------------
    # 1. Fill missing/corrupt Gaia IDs via MAST (TIC -> Gaia)
    # ---------------------------------------------------------
    # Identify corrupt IDs again on the working df
    df['gaia_dr3_id'] = df['gaia_dr3_id'].astype(str)
    
    missing_mask = (
        df['gaia_dr3_id'].isna() | 
        (df['gaia_dr3_id'] == '') | 
        (df['gaia_dr3_id'].str.lower() == 'nan') |
        df['gaia_dr3_id'].str.contains('e', case=False) |
        (~df['gaia_dr3_id'].str.isnumeric())
    )
    
    missing_tics = df.loc[missing_mask, 'TIC_ID'].unique()
    
    print(f"Found {missing_mask.sum()} rows with missing/corrupt Gaia IDs, corresponding to {len(missing_tics)} unique TICs.")
    
    if len(missing_tics) > 0:
        print(f"Querying MAST to find missing Gaia IDs using {processes} processes...")
        
        batch_size = 500 # Moderate batch size
        batches = [missing_tics[i:i+batch_size] for i in range(0, len(missing_tics), batch_size)]
        
        tic_to_gaia_combined = {}
        
        start_time = time.time()
        with Pool(processes=processes) as pool:
            for i, res in enumerate(pool.imap_unordered(query_mast_batch, batches)):
                tic_to_gaia_combined.update(res)
                if i % 10 == 0:
                     print(f"  MAST batch {i}/{len(batches)} done. ({len(tic_to_gaia_combined)} found so far)")
            
        print(f"Retrieved {len(tic_to_gaia_combined)} Gaia IDs from MAST.")
        
        # Update DataFrame
        # Map returns values (IDs). We ensure they are strings.
        # Note: map with a dict returns NaN if not found.
        # We only want to update matches.
        
        # Efficient update:
        # 1. Convert dict values to string
        tic_to_gaia_str = {k: str(v) for k, v in tic_to_gaia_combined.items()}
        
        # 2. Map
        new_ids = df.loc[missing_mask, 'TIC_ID'].map(tic_to_gaia_str)
        
        # 3. Fill only found values
        df.loc[missing_mask & new_ids.notna(), 'gaia_dr3_id'] = new_ids[new_ids.notna()]
        
        # Re-calc missing
        missing_after = (
            df['gaia_dr3_id'].isna() | 
            (df['gaia_dr3_id'] == '') | 
            (df['gaia_dr3_id'].str.lower() == 'nan') |
            df['gaia_dr3_id'].str.contains('e', case=False)
        )
        print(f"Filled IDs. Remaining missing/bad: {missing_after.sum()}")

    # ---------------------------------------------------------
    # 2. Add Gaia Parameters via Gaia Archive
    # ---------------------------------------------------------
    
    # Identify all valid gaia IDs (strings)
    df['gaia_dr3_id'] = df['gaia_dr3_id'].astype(str)
    
    valid_cond = (
        df['gaia_dr3_id'].notna() & 
        (df['gaia_dr3_id'] != '') & 
        (df['gaia_dr3_id'].str.lower() != 'nan') &
        (~df['gaia_dr3_id'].str.contains('e', case=False)) &
        df['gaia_dr3_id'].str.isnumeric()
    )
    
    unique_gaia_ids = df.loc[valid_cond, 'gaia_dr3_id'].unique()
    
    print(f"Querying Gaia Archive for parameters for {len(unique_gaia_ids)} source IDs using {processes} processes...")
    
    if len(unique_gaia_ids) > 0:
        chunk_size = 2000 
        batches = [unique_gaia_ids[i:i+chunk_size] for i in range(0, len(unique_gaia_ids), chunk_size)]
        
        all_gaia_dfs = []
        all_id_updates = {}
        
        with Pool(processes=processes) as pool:
            # Returns list of (df, dict)
            for i, (r_df, r_dict) in enumerate(pool.imap_unordered(query_gaia_batch_robust, batches)):
                all_gaia_dfs.append(r_df)
                all_id_updates.update(r_dict)
                if i % 5 == 0:
                    print(f"  Gaia batch {i}/{len(batches)} done.")
            
        # Apply ID updates to main DataFrame
        if all_id_updates:
            print(f"Applying {len(all_id_updates)} DR2->DR3 ID updates...")
            
            # Ensure keys and values are strings
            str_updates = {str(k): str(v) for k, v in all_id_updates.items()}
            
            # Identify rows needing update
            mask_to_update = df['gaia_dr3_id'].isin(str_updates.keys())
            if mask_to_update.any():
                df.loc[mask_to_update, 'gaia_dr3_id'] = df.loc[mask_to_update, 'gaia_dr3_id'].map(str_updates)

            print("ID updates applied.")

        if all_gaia_dfs:
            gaia_params_df = pd.concat(all_gaia_dfs, ignore_index=True)
            print(f"Retrieved parameters for {len(gaia_params_df)} objects.")
            
            # Rename source_id to merge
            gaia_params_df.rename(columns={'source_id': 'gaia_dr3_id'}, inplace=True)
            
            # Ensure Gaia IDs in params are strings
            gaia_params_df['gaia_dr3_id'] = gaia_params_df['gaia_dr3_id'].astype(str)
            
            # Deduplicate gaia_params_df
            gaia_params_df.drop_duplicates(subset=['gaia_dr3_id'], inplace=True)
            
            # Merge - on string column
            cols_to_add = [c for c in gaia_params_df.columns if c != 'gaia_dr3_id']
            # Remove old cols if exist
            df.drop(columns=[c for c in cols_to_add if c in df.columns], inplace=True)
            
            df = df.merge(gaia_params_df, on='gaia_dr3_id', how='left')
            
    # ---------------------------------------------------------
    # 2.5 Merge with Previous Data
    # ---------------------------------------------------------
    if previous_df is not None:
        print(f"Merging {len(df)} new enriched records with {len(previous_df)} previous records...")
        # Concatenate
        df = pd.concat([previous_df, df], ignore_index=True)
        print(f"Final dataset size: {len(df)}")
            
    # ---------------------------------------------------------
    # 3. Save
    # ---------------------------------------------------------
    if tiny_test:
        output_csv = output_csv.replace('.csv', '_tiny.csv')
        
    print(f"Saving enriched index to {output_csv}...")
    if output_csv.endswith('.pkl'):
        df.to_pickle(output_csv)
    else:
        df.to_csv(output_csv, index=False)
    print("Done.")

def main():
    parser = argparse.ArgumentParser(description="Enrich TESS HDF5 index with Gaia data.")
    parser.add_argument('--input', type=str, default='/home/ilay.kamai/work/tess/catalogs/tess_hdf5_index.csv',
                        help='Input CSV file path')
    parser.add_argument('--output', type=str, default='/home/ilay.kamai/work/tess/catalogs/tess_hdf5_index_enriched.csv',
                        help='Output CSV file path')
    parser.add_argument('--previous_enriched', type=str, default=None,
                        help='Path to existing enriched PKL or CSV file to update incrementally.')
    parser.add_argument('--tiny_test', action='store_true', help='Run on a small subset (1000 rows) for testing')
    parser.add_argument('--processes', type=int, default=4, help='Number of parallel processes')
    
    args = parser.parse_args()
    
    if not os.path.exists(args.input):
        print(f"Error: {args.input} not found.")
        return

    # Auto-detect previous enriched file if not provided
    # if args.previous_enriched is None:
    #     base_dir = os.path.dirname(args.output)
    #     candidates = [
    #         os.path.join(base_dir, 'tess_df_cached.pkl'),
    #         args.output,
    #         os.path.join(base_dir, 'tess_hdf5_index_enriched.csv')
    #     ]
    #     for c in candidates:
    #         if os.path.exists(c):
    #             args.previous_enriched = c
    #             print(f"Auto-detected previous enriched file: {c}")
    #             break

    enrich_tess_index(args.input, args.output, tiny_test=args.tiny_test, processes=args.processes, previous_enriched=args.previous_enriched)

if __name__ == "__main__":
    main()
