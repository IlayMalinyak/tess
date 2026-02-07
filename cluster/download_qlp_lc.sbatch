#!/bin/bash
#SBATCH --job-name=tess_download_qlp
#SBATCH --nodes=1
#SBATCH --ntasks=1                   
#SBATCH --cpus-per-task=32
#SBATCH --mem=128G
#SBATCH --partition=l40s-public
#SBATCH --qos=4d_1g
#SBATCH -t 96:00:00

set -euo pipefail

export APPTAINER_BIND="$PRJ_WORKSPACE"

# export TMPDIR=work/tmp
# export TRANSFORMERS_CACHE=work/.cache/hf
# export PIP_CACHE_DIR=work/.cache/pip
# mkdir -p $TMPDIR $TRANSFORMERS_CACHE $PIP_CACHE_DIR

srun --ntasks=$SLURM_NNODES --ntasks-per-node=1 \
    --output=/home/ilay.kamai/athena/logs/%x_%j_%N_%t.out \
    --error=/home/ilay.kamai/athena/logs/%x_%j_%N_%t.err \
    --container=/apps/apptainer/images/pytorch/latest/torch2.7-tf2.20-cu128.sif \
    bash -lc "python /home/ilay.kamai/work/tess/scripts/download_custom_list.py \
    --n_processes 32 --input_csv /home/ilay.kamai/work/tess/catalogs/chronoflow2025.csv  \
    "
