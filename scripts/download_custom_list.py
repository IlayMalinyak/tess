import os
os.system('pip install astroquery')

import argparse
import pandas as pd
from astropy.table import Table
from downloaders import QLP_Downloader
from tqdm import tqdm

# Define paths
WORK_DIR = "/home/ilay.kamai/work/tess"
INPUT_CSV = os.path.join(WORK_DIR, "catalogs/qlp_catalog_sectors_1_26.csv")
OUTPUT_BASE = os.path.join(WORK_DIR, "QLP_HEALPIX")


def main():
    parser = argparse.ArgumentParser(description='Download TESS QLP light curves from a custom CSV list.')
    parser.add_argument('--tiny', action='store_true', help='Run a tiny test with only a few TICs.')
    parser.add_argument('--input_csv', type=str, default=INPUT_CSV, help='Path to input CSV file.')
    parser.add_argument('--n_processes', type=int, default=16, help='Number of processes to use for downloading.')
    args = parser.parse_args()

    input_csv_path = args.input_csv
    print(f"Reading input catalog: {input_csv_path}")
    df = pd.read_csv(input_csv_path)
    print("Input catalog size:", len(df))
    
    # Analyze sectors
    # The 'sector' column might contain comma-separated values like "76,77", so we need to handle that.
    # We want to iterate over each unique sector needed.
    
    unique_sectors = set()
    

    # Store needed TICs per sector to filter later
    sector_tics = {} 
    
    # Store missing TICs globally
    missing_tics_records = []

    # Ensure sector column exists
    if 'sector' not in df.columns:
        df['sector'] = None

    print("Parsing sectors...")
    for index, row in df.iterrows():
        try:
            val = str(row['sector'])
            if val.lower() in ['nan', 'none', '', 'null']:
                continue
            # Split by comma if present
            sectors = [int(s.strip()) for s in val.split(',')]
            
            for s in sectors:
                unique_sectors.add(s)
                if s not in sector_tics:
                    sector_tics[s] = set()
                sector_tics[s].add(row['ID']) # Assuming ID is TIC ID
                
        except (ValueError, KeyError) as e:
            # print(f"Skipping row {index} due to sector parse error: {row.get('sector', 'MISSING')} - {e}")
            pass

    sorted_sectors = sorted(list(unique_sectors))
    print(f"Found {len(sorted_sectors)} unique sectors: {sorted_sectors}")

    # --- NEW: Check for missing sectors and resolve them ---
    # Targets with NaN or empty sector
    # We want to check if 'sector' column has valid values
    
    # Identify rows where sector is null or empty
    # Convert sector column to numeric, coerce errors to NaN
    # But wait, original code treated it as string "76,77"
    
    # Let's find IDs where we couldn't parse a sector or it was missing
    # In the original loop, we just skipped them.
    # Now we want to resolve them.
    
    # Optimization: Let's find all IDs that didn't get added to 'sector_tics'
    # Or cleaner: Find IDs in input DF that don't have a valid sector entry.
    
    # Re-scan to find missing
    missing_sector_indices = []
    for index, row in df.iterrows():
        try:
            val = str(row['sector'])
            if val.lower() in ['nan', 'none', '', 'null']:
                missing_sector_indices.append(index)
                continue
                
            # Try splitting
            d = [int(s.strip()) for s in val.split(',') if s.strip()]
            if not d:
                 missing_sector_indices.append(index)
        except:
            missing_sector_indices.append(index)
            
    if missing_sector_indices:
        print(f"\nFound {len(missing_sector_indices)} targets with missing sector info. Resolving via MAST...")
        from astroquery.mast import Observations, Catalogs
        
        # We need TIC IDs. 
        # If 'ID' column is TIC, great. If it is Gaia, we need to resolve to TIC first?
        # The prompt implies we might have Gaia IDs.
        # Let's assume 'ID' is valid TIC or we try to resolve it.
        # The user said "chronoflow2025.csv" only has Gaia IDs.
        # If input is "chronoflow_tess_targets.csv", it has ID (TIC) and sector.
        # But user wants to run on original file too?
        # Re-reading prompt: "The download_custom_list.py script requires a sector column which is missing from chronoflow2025.csv"
        # So we must handle the case where 'ID' might be GaiaDR3 or we need to find TIC.
        
        # Let's verify what columns we have
        cols = df.columns
        id_col = 'ID' if 'ID' in cols else ('TIC' if 'TIC' in cols else None)
        gaia_col = 'GaiaDR3' if 'GaiaDR3' in cols else ('gaia_id' if 'gaia_id' in cols else None)
        
        resolved_count = 0
        
        # Resolve in chunks to be nice to API
        batch_size = 100
        
        # Filter df to missing
        missing_df = df.loc[missing_sector_indices]
        
        # Iterate
        # simple sequential for now, or batch if possible
        # Observations.query_criteria can take a list of objectname? No, usually one target or criteria.
        # Actually, query_criteria is for finding observations. 
        # We can map Gaia -> TIC -> Sector.
        
        # If we only have Gaia, we first get TIC.
        if id_col is None and gaia_col is not None:
             print("Input has Gaia ID but no TIC ID column. Will query TIC IDs first.")
             # This is getting complicated for a simple script fix.
             # Ideally we just assume 'ID' exists or we use the gaia column.
             pass

        for idx in tqdm(missing_sector_indices, desc="Resolving missing sectors"):
            row = df.loc[idx]
            target_name = None
            
            # 1. Determine Target Name (TIC ID preferably)
            if id_col and pd.notna(row[id_col]):
                val = str(row[id_col])
                if val.isdigit():
                    target_name = f"TIC {val}"
                else:
                    target_name = val
            elif gaia_col and pd.notna(row[gaia_col]):
                # Resolve Gaia to TIC
                try:
                    # Search TIC catalog by Gaia ID
                    # Catalogs.query_criteria(catalog="Tic", GaiaID=...) ? 
                    # Column is GAIA in TIC catalog
                    res = Catalogs.query_criteria(catalog="Tic", GAIA=str(row[gaia_col]))
                    if len(res) > 0:
                        target_name = f"TIC {res[0]['ID']}"
                        # Update ID in DF if missing
                        if id_col:
                            df.at[idx, id_col] = res[0]['ID']
                except Exception as e:
                    pass
            
            if not target_name:
                continue

            # 2. Query QLP Sectors
            try:
                # Query MAST for TESS Time Series by QLP
                obs = Observations.query_criteria(
                    objectname=target_name,
                    project='TESS',
                    provenance_name='QLP',
                    dataproduct_type='timeseries'
                )
                
                if len(obs) > 0:
                    # Get unique sectors
                    found_sectors = sorted(list(set(obs['sequence_number'])))
                    # Update global unique_sectors
                    for s in found_sectors:
                        unique_sectors.add(s)
                        if s not in sector_tics:
                            sector_tics[s] = set()
                        # Extract TIC ID digits
                        tic_id = target_name.replace("TIC ", "")
                        sector_tics[s].add(tic_id)
                    
                    # Update row in DataFrame
                    df.at[idx, 'sector'] = ",".join(map(str, found_sectors))
                    
                    resolved_count += 1
            except Exception as e:
                # print(f"Failed to resolve {target_name}: {e}")
                pass
                
        print(f"Resolved sectors for {resolved_count}/{len(missing_sector_indices)} missing targets.")

    sorted_sectors = sorted(list(unique_sectors))
    print(f"Found {len(sorted_sectors)} unique sectors: {sorted_sectors}")

    for sector in sorted_sectors:
        print(f"Processing Sector {sector}")
        print(f"{'='*40}")
        
        # Define output dirs for this sector
        data_path = os.path.join(OUTPUT_BASE, f"s{sector:04d}", "metadata")
        hdf5_output_dir = os.path.join(OUTPUT_BASE, f"s{sector:04d}", "hdf5")
        fits_dir = os.path.join(OUTPUT_BASE, f"s{sector:04d}", "fits")
        
        try:
            downloader = QLP_Downloader(
                sector=sector,
                data_path=data_path,
                hdf5_output_dir=hdf5_output_dir,
                fits_dir=fits_dir,
                n_processes=args.n_processes  # Adjust based on system resources
            )
            
            # 1. Download metadata
            print("Downloading metadata...")
            downloader.download_sh_script(show_progress=False)
            downloader.download_target_csv_file(show_progress=False)
            
            # 2. Create FULL sector catalog (needed to map TICs to filepaths/URLs)
            print("Creating full sector catalog structure...")
            full_catalog = downloader.create_sector_catalog(save_catalog=False, tiny=False)
            
            print(f"Full catalog size: {len(full_catalog)}")
            
            # 3. Filter catalog for only our requested TICs
            requested_tics = sector_tics[sector]
            print(f"Requested TICs for this sector: {len(requested_tics)}")
            
            # Filter
            # full_catalog['TIC_ID'] should be matched against requested_tics
            # Note: TICs in catalog might be int or str, ensure compatibility
            
            # Convert both to sets of strings for safe intersection
            catalog_tics_str = [str(x) for x in full_catalog['TIC_ID']]
            requested_tics_str = set(str(x) for x in requested_tics)
            
            mask = [tic in requested_tics_str for tic in catalog_tics_str]
            filtered_catalog = full_catalog[mask]
            
            print(f"Filtered catalog size: {len(filtered_catalog)}")
            
            # Identify missing TICs for this sector
            found_tics = set(str(x) for x in filtered_catalog['TIC_ID'])
            missing_in_sector = requested_tics_str - found_tics
            
            if missing_in_sector:
                print(f"WARNING: {len(missing_in_sector)} TICs requested but not found in Sector {sector} catalog.")
                for missing_tic in missing_in_sector:
                    missing_tics_records.append({'TIC_ID': missing_tic, 'sector': sector})
            else:
                print(f"All requested TICs found in Sector {sector}.")
            
            if len(filtered_catalog) == 0:
                print(f"No matching TICs found in Sector {sector} catalog via download script. Skipping download.")
                continue

            if args.tiny:
                print(f"TINY MODE: Limiting to first 5 TICs.")
                filtered_catalog = filtered_catalog[:5]
                
            # 4. Download and Process
            print("Starting download of filtered light curves...")
            # We use batched_download but pass our filtered catalog
            # tiny=False so it processes the whole batch passed
            downloader.batched_download(filtered_catalog, tiny=False)
            
            print("Converting to standard format...")
            downloader.convert_fits_to_standard_format(filtered_catalog)
            
            # Clean up FITS
            print("Cleaning up FITS files...")
            downloader.clean_up()
            
        except Exception as e:
            print(f"Error processing sector {sector}: {e}")
            import traceback
            traceback.print_exc()

    # --- Save resolved dataframe for future use ---
    resolved_csv_path = os.path.join(WORK_DIR, "catalogs/chronoflow_resolved_tess_catalog.csv")
    print(f"\nSaving resolved catalog to {resolved_csv_path}")
    df.to_csv(resolved_csv_path, index=False)

    if missing_tics_records:
        print(f"\n{'='*40}")
        print(f"Saving {len(missing_tics_records)} missing targets to missing_targets.csv")
        print(f"{'='*40}")
        missing_df = pd.DataFrame(missing_tics_records)
        missing_csv_path = os.path.join(WORK_DIR, "missing_targets.csv")
        missing_df.to_csv(missing_csv_path, index=False)
        print(f"Missing targets saved to: {missing_csv_path}")
    else:
        print("\nNo missing targets found across all processed sectors.")

if __name__ == "__main__":
    main()
