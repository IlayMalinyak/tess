
from astroquery.mast import Catalogs
import warnings

warnings.filterwarnings('ignore')

# TIC ID from the head of the file that had missing Gaia ID?
# From step 10:
# 5613096 -> 3.003750661964973e+17 (This one HAS Gaia ID)
# Let's try to query TIC 5613096 and see if we get the same Gaia ID.
# 300375066196497300 roughly matches 3.003...e17.

tic_id = 5613096
print(f"Querying TIC {tic_id}...")

try:
    catalog_data = Catalogs.query_object(f"TIC {tic_id}", catalog="Tic")
    print("Columns:", catalog_data.colnames)
    if 'GAIA' in catalog_data.colnames:
        print(f"Gaia ID: {catalog_data[0]['GAIA']}")
    else:
        print("GAIA column not found.")
        
    # Also check if we can get it via criteria
    print("\nQuerying via criteria...")
    cat_crit = Catalogs.query_criteria(catalog="Tic", ID=tic_id)
    if 'GAIA' in cat_crit.colnames:
        print(f"Gaia ID (criteria): {cat_crit[0]['GAIA']}")

except Exception as e:
    print(f"Error: {e}")
