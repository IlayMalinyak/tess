#!/bin/bash

# Exit immediately if a command exits with a non-zero status.
set -e

# Define directories
WORK_DIR="/home/ilay.kamai/work/tess"
CATALOG_DIR="$WORK_DIR/catalogs"
SCRIPTS_DIR="$WORK_DIR/scripts"

echo "========================================="
echo "1/4. Preparing missing targets CSV..."
echo "========================================="
python $SCRIPTS_DIR/prepare_download_csv.py

echo "========================================="
echo "2/4. Downloading missing QLP lightcurves..."
echo "========================================="
# Using 16 processes as requested. This will take some time to download ~195GB.
python $SCRIPTS_DIR/download_custom_list.py \
    --input_csv $CATALOG_DIR/missing_qlp_targets.csv \
    --n_processes 16

echo "========================================="
echo "3/4. Creating updated HDF5 Index..."
echo "========================================="
# Scans QLP_HEALPIX directory to map all downloaded files
python $SCRIPTS_DIR/create_hdf5_index.py \
    --root_dir $WORK_DIR/QLP_HEALPIX \
    --output $CATALOG_DIR/tess_hdf5_index.csv

echo "========================================="
echo "4/4. Enriching the TESS Index with Gaia IDs..."
echo "========================================="
# Fetches missing Gaia IDs and parameters via MAST and Gaia Archives
python $SCRIPTS_DIR/enrich_tess_index.py \
    --input $CATALOG_DIR/tess_hdf5_index.csv \
    --output $CATALOG_DIR/tess_hdf5_index_enriched.csv \
    --processes 16

echo "========================================="
echo "Pipeline execution completed successfully!"
echo "========================================="
