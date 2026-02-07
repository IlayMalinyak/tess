#!/bin/sh
#SBATCH --job-name=enrich_tess
#SBATCH --nodes=1
#SBATCH --ntasks=1                   
#SBATCH --gres=gpu:nvidia_a100:1
#SBATCH --cpus-per-task=32
#SBATCH --mem=64G
#SBATCH --partition=a100-public
#SBATCH --qos=12h_4g
#SBATCH -t 12:00:00

set -euo pipefail

export APPTAINER_BIND="$PRJ_WORKSPACE"

srun --ntasks=$SLURM_NNODES --ntasks-per-node=1 \
    --output=/home/ilay.kamai/athena/logs/%x_%j_%N_%t.out \
    --error=/home/ilay.kamai/athena/logs/%x_%j_%N_%t.err \
    --container=/rg/perets_prj/ilay.kamai/containers/torch2.7-tf2.20-cu128.sif \
    bash -lc "python /home/ilay.kamai/work/tess/enrich_tess_index.py \
    --processes 32 \
    --input /home/ilay.kamai/work/tess/catalogs/tess_hdf5_index.csv \
    --previous_enriched /home/ilay.kamai/work/tess/catalogs/tess_hdf5_index_enriched.csv \
    --output /home/ilay.kamai/work/tess/catalogs/tess_hdf5_index_enriched.csv \
     "
