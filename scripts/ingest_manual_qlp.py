import os
import glob
import h5py
import numpy as np
import pandas as pd
from astropy.io import fits
from tqdm import tqdm
from multiprocessing import Pool, cpu_count
import functools
import warnings

# Suppress some warnings
warnings.filterwarnings('ignore')

def process_file(fp, output_root):
    try:
        with fits.open(fp) as hdul:
            # Basic Header info
            header = hdul[0].header
            
            # Determine TIC ID
            tic_id = 0
            try: 
                tic_id = int(header.get('TARGETID', 0))
                if tic_id == 0:
                    # Fallback to filename
                    basename = os.path.basename(fp)
                    tic_id = int(basename.split('.')[0])
            except:
                pass
            
            if tic_id == 0:
                 return f"Skipping {fp}: Could not determine TIC ID", False
            
            # Helper to extract metadata
            ra_obj = float(header.get('RA_OBJ', np.nan))
            dec_obj = float(header.get('DEC_OBJ', np.nan))

            # Data
            if len(hdul) < 2:
                return f"Skipping {fp}: No Extension 1", False
            
            data = hdul[1].data
            cols = hdul[1].columns.names
            
            # Required columns
            if 'TIME' not in cols or 'FLUX' not in cols:
                return f"Skipping {fp}: Missing TIME or FLUX columns", False

            sector_col = None
            if 'SECTOR' in cols:
                sector_col = data['SECTOR']
            
            # Determine unique sectors in this file
            if sector_col is not None and not np.all(np.isnan(sector_col)):
                unique_sectors = np.unique(sector_col[~np.isnan(sector_col)]).astype(int)
            else:
                # Fallback to header
                try:
                    s = int(header.get('SECTOR', 0))
                    if s > 0:
                        unique_sectors = [s]
                    else:
                        unique_sectors = []
                except:
                    unique_sectors = []

            if len(unique_sectors) == 0:
                 return f"Skipping {fp}: Could not determine Sector", False
            
            # Prepare columns to extract
            # We map FITS columns to our HDF5 schema
            # Schema keys: ['DEC', 'RA', 'kspsap_flux', 'kspsap_flux_err', 'kspsap_flux_lag', 'kspsap_flux_sml', 'logg', 'mh', 'object_id', 'orbitid', 'quality', 'radius', 'sap_bkg', 'sap_bkg_err', 'sap_flux', 'sap_x', 'sap_y', 'teff', 'tess_mag', 'time']
            
            # Mapping:
            # TIME -> time
            # FLUX -> sap_flux
            # FLUX_ERR -> kspsap_flux_err (Mapping FLUX_ERR to *some* error column is better than none)
            # QUALITY -> quality
            # Everything else -> NaN
            
            for sec in unique_sectors:
                # Filter data for this sector
                if sector_col is not None:
                    mask = (sector_col == sec)
                else:
                    mask = np.ones(len(data), dtype=bool)
                
                # Slicing
                time_sec = data['TIME'][mask].astype(np.float64)
                flux_sec = data['FLUX'][mask].astype(np.float32)
                
                if 'FLUX_ERR' in cols:
                    flux_err_sec = data['FLUX_ERR'][mask].astype(np.float32)
                else:
                    flux_err_sec = np.full_like(flux_sec, np.nan)
                    
                if 'QUALITY' in cols:
                    qual_sec = data['QUALITY'][mask].astype(np.int32)
                else:
                    qual_sec = np.zeros_like(flux_sec, dtype=np.int32)
                    
                n_points = len(time_sec)
                if n_points == 0:
                    continue

                # Build dictionary
                out_data = {}
                
                # Reshape to (1, N)
                out_data['time'] = time_sec.reshape(1, -1)
                out_data['sap_flux'] = flux_sec.reshape(1, -1)
                out_data['kspsap_flux_err'] = flux_err_sec.reshape(1, -1)
                out_data['quality'] = qual_sec.reshape(1, -1)
                out_data['object_id'] = np.array([tic_id], dtype=np.int64) # Shape (1,)
                
                # Fill others with NaNs
                others = ['DEC', 'RA', 'kspsap_flux', 'kspsap_flux_lag', 'kspsap_flux_sml', 'logg', 'mh', 
                          'orbitid', 'radius', 'sap_bkg', 'sap_bkg_err', 'sap_x', 'sap_y', 'teff', 'tess_mag']
                
                for k in others:
                    out_data[k] = np.full((1, n_points), np.nan, dtype=np.float32)

                # Metadata fill
                if not np.isnan(ra_obj):
                    out_data['RA'][:] = ra_obj
                if not np.isnan(dec_obj):
                    out_data['DEC'][:] = dec_obj

                # Output Path
                # work/tess/QLP_MANUAL/s{sector:04d}/hdf5/QLP/healpix=manual/{tic}.hdf5
                sector_out_dir = f"s{sec:04d}"
                out_dir = os.path.join(output_root, sector_out_dir, "hdf5", "QLP", "healpix=manual")
                os.makedirs(out_dir, exist_ok=True)
                out_fp = os.path.join(out_dir, f"{tic_id}.hdf5")

                # Write HDF5
                with h5py.File(out_fp, 'w') as f_out:
                    for k, v in out_data.items():
                        if k == 'object_id':
                            f_out.create_dataset(k, data=v)
                        else:
                            # Apply compression
                            f_out.create_dataset(k, data=v, compression='lzf')

        # DELETE source file after successful processing of all sectors
        os.remove(fp)
        return None, True
            
    except Exception as e:
        return f"Error processing {fp}: {e}", False

def ingest_manual_qlp(input_dir, output_root):
    # Verify input dir
    if not os.path.exists(input_dir):
        print(f"Input directory {input_dir} not found.")
        return

    print(f"Scanning FITS files in {input_dir}...")
    fits_files = glob.glob(os.path.join(input_dir, "*.fits"))
    print(f"Found {len(fits_files)} files.")
    
    success_count = 0
    error_count = 0
    
    # Use 80% of CPUs
    n_procs = max(1, int(cpu_count() * 0.8))
    print(f"Using {n_procs} processes.")
    
    process_func = functools.partial(process_file, output_root=output_root)
    
    # Chunksize logic? Default is fine given file count.
    with Pool(n_procs) as pool:
        results = list(tqdm(pool.imap_unordered(process_func, fits_files), total=len(fits_files)))
        
    for msg, success in results:
        if success:
            success_count += 1
        else:
            error_count += 1
            if msg:
                # Print errors (maybe limit output if too many)
                if error_count <= 20: 
                    print(msg)
                elif error_count == 21:
                    print("... (suppressing further error messages)")

    print(f"Ingestion complete. Success: {success_count}, Errors: {error_count}")
    print(f"Output stored in {output_root}")

if __name__ == "__main__":
    ingest_manual_qlp(
        input_dir='/home/ilay.kamai/work/tess/QLP', 
        output_root='/home/ilay.kamai/work/tess/QLP_MANUAL'
    )
