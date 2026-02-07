from astroquery.mast import Observations
import pandas as pd
import sys

CSV_PATH = "catalogs/tics_w_kic_filenames_missing.csv"

# --- Load and normalize TICs ---
df = pd.read_csv(CSV_PATH)

# find a TIC-like column (fallback to 'tic')
tic_col = None
for c in df.columns:
    if c.lower().strip().startswith("tic"):
        tic_col = c
        break
if tic_col is None:
    if "tic" in df.columns:
        tic_col = "tic"
    else:
        sys.exit(f"Could not find a TIC column in {CSV_PATH}. "
                 "Expected a column like 'tic', 'TIC', or 'TIC_ID'.")

tics = (df[tic_col].astype(str)
        .str.replace(r"^\s*TIC\s*", "", regex=True)
        .str.strip()
        .dropna()
        .unique()
        .tolist())

if not tics:
    sys.exit("No TICs found after cleaning—nothing to do.")

# --- Query QLP observations for these TICs ---
print("quering...")
obs = Observations.query_criteria(provenance_name="QLP", target_name=tics)

# --- List data products and keep only QLP light-curve FITS (LLC) ---
prods = Observations.get_product_list(obs)
prods = prods[prods["productFilename"].str.endswith("_llc.fits")]

if len(prods) == 0:
    sys.exit("No QLP _llc.fits products found for the provided TICs.")

# --- Ask MAST to generate a cURL bundle script (no download yet) ---
manifest = Observations.download_products(prods, curl_flag=True)

# This prints a table; usually the shell script path is in 'Local Path' or returned as a string
print(manifest)
# On recent astroquery, you can also do:
# print(getattr(manifest, 'errors', None))
# print(getattr(manifest, 'products', None))
