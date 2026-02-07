#!/bin/bash
#SBATCH --job-name=tess_dl
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=64
#SBATCH --mem=64G
#SBATCH --array=0-4                # 5 jobs: 0, 1, 2, 3, 4
#SBATCH --mail-type=end
#SBATCH --mail-user=ilay.kamai@campus.technion.ac.il
#SBATCH --qos=basic

# Create logs directory if it doesn't exist
mkdir -p /home/ilay.kamai/athena/logs

# Set parameters
CHUNK_SIZE=40000                   # 200,000 / 5 = 40,000 per job
N_PROCESSES=64
AUTHOR=QLP

# Calculate star`t index based on array task ID
START_IDX=$((SLURM_ARRAY_TASK_ID * CHUNK_SIZE))

echo "Starting job ${SLURM_ARRAY_TASK_ID} at $(date)"
echo "Processing lightcurves ${START_IDX} to $((START_IDX + CHUNK_SIZE - 1))"

# Run the download script in container
srun --container-image="/rg/perets_prj/ilay.kamai/containers/nvidia+pytorch+25.02-py3.sqsh" \
     --output=/home/ilay.kamai/athena/logs/tess_download_${SLURM_ARRAY_TASK_ID}_%J.out \
     --error=/home/ilay.kamai/athena/logs/tess_download_${SLURM_ARRAY_TASK_ID}_%J.err \
     --no-container-entrypoint \
     --container-mounts=/home/ilay.kamai/work:/data \
     python /data/tess/download_lk.py \
     --csv_file /data/tess/catalogs/tics_w_kic_cm_filenames.csv \
     --save_path /data/tess/$AUTHOR/ \
     --start_idx $START_IDX \
     --chunk_size $CHUNK_SIZE \
     --n_processes $N_PROCESSES \
     --tess_id_col 'tic' \
     --author $AUTHOR

echo "Job ${SLURM_ARRAY_TASK_ID} completed at $(date)"
