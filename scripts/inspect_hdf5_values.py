import h5py
import numpy as np
import os
import sys

path = "/home/ilay.kamai/work/tess/QLP_HEALPIX/s0058/hdf5/QLP/healpix=133/001-of-001.hdf5"
idx = 0

print(f"Inspecting file: {path}")
print(f"Row Index: {idx}")

if not os.path.exists(path):
    print("Error: File not found.")
    sys.exit(1)

with h5py.File(path, 'r') as f:
    print("Keys:", list(f.keys()))
    
    if 'time' in f:
        t = f['time'][idx]
        print(f"\nTime shape: {t.shape}")
        print(f"Time (first 10): {t[:10]}")
        print(f"Time non-zero count: {np.count_nonzero(t)}")
        print(f"Time min: {np.min(t)}, max: {np.max(t)}")
        
    for key in ['kspsap_flux', 'sap_flux']:
        if key in f:
            flux = f[key][idx]
            print(f"\n[{key}] shape: {flux.shape}")
            print(f"[{key}] (first 10): {flux[:10]}")
            
            # Check for NaNs
            nan_count = np.sum(np.isnan(flux))
            print(f"[{key}] NaN count: {nan_count} / {flux.size}")
            
            # Check for finite values
            finite_flux = flux[np.isfinite(flux)]
            if finite_flux.size > 0:
                print(f"[{key}] min: {np.min(finite_flux)}, max: {np.max(finite_flux)}, mean: {np.mean(finite_flux)}")
            else:
                print(f"[{key}] ALL values are non-finite (NaN or Inf)!")
        else:
            print(f"\n[{key}] NOT FOUND in file.")

    if 'quality' in f:
        q = f['quality'][idx]
        print(f"\nQuality shape: {q.shape}")
        print(f"Quality (first 10): {q[:10]}")
