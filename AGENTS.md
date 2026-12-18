# Shared OpenWAM data storage

Before creating, moving, restoring, archiving or deleting experiment data, read
`C:/Users/kazuh/OpenWAM-data/STORAGE_POLICY.md` and `catalog.json`.
All agents and worktrees use that single physical project root; do not put data
in another project's folder or create another full archive/restore copy.
Keep code in this Git checkout. Preserve existing dirty changes and the two
validation branches. Historical paths are compatibility junctions, not copies.
Use `C:/Users/kazuh/OpenWAM/CSL_Simulator/backend/app/project_storage.py` for new
application output paths. Validation branches retain their historical solver;
do not launch their old data-producing scripts with checkout-local destinations.
Set their explicit output directory beneath the shared root before any authorized run.
Observe the user's current calculation limits and scientific acceptance criteria.
The light VE map kernel is in `Source/LightVE`; before working on it or comparing it with the other models, read the handover section at the top of `Source/LightVE/README.md`.
The Motion app (checking the calculated VANOS map and `kf_rf_soll` on the car, with the owner talking to an assistant) is designed but not built; before working on it, read `CSL_Simulator/docs/MOTION_HANDOVER.md`, then `CSL_Simulator/docs/MOTION_DESIGN.md`.
