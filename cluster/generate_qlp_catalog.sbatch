#!/bin/sh
#SBATCH --job-name=qlp_catalog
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

# export TMPDIR=work/tmp
# export TRANSFORMERS_CACHE=work/.cache/hf
# export PIP_CACHE_DIR=work/.cache/pip
# mkdir -p $TMPDIR $TRANSFORMERS_CACHE $PIP_CACHE_DIR

srun --ntasks=$SLURM_NNODES --ntasks-per-node=1 \
    --output=/home/ilay.kamai/athena/logs/%x_%j_%N_%t.out \
    --error=/home/ilay.kamai/athena/logs/%x_%j_%N_%t.err \
    --container=/rg/perets_prj/ilay.kamai/containers/torch2.7-tf2.20-cu128.sif \
    bash -lc "python /home/ilay.kamai/work/tess/generate_qlp_catalog.py \
    --start_sector 1 \
    --end_sector 26 \
    --output /home/ilay.kamai/work/tess/catalogs/qlp_catalog_sectors_1_26.csv  \
     "
