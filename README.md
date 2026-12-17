# Automated Blood Group Detection System

An offline Windows-laptop prototype that analyzes prepared blood-grouping card images in the Anti-A, Anti-B, and Anti-D reaction zones. It applies transparent OpenCV features, maps valid reaction states through a deterministic ABO/Rh table, retains a complete SQLite audit trail, and produces local CSV/PDF project records.

> Educational/research prototype only. This result is not a medical diagnosis and must not be used for patient-care decisions. Confirm results using an approved laboratory method.

## What is included

- Start/stop live USB-camera feed, manual/countdown capture, and local image upload.
- Immutable original upload retention and versioned fixed ROI template.
- Brightness, resolution, and focus quality gates.
- Illumination correction, denoising, ROI annotation, and saved intermediate images.
- Connected-component, edge, texture, variance, and dark-pixel features for every reagent.
- Explicit positive, negative, and invalid reaction decisions.
- Tested deterministic mapping to all eight ABO/Rh outcomes.
- SQLite sessions, image hashes, runs, features, results, reviews, and reviewed offline reference data.
- Local-only Streamlit history, CSV export, and PDF project report.
- Pytest coverage for classification, preprocessing, transactions, exports, and reference imports.

The application performs no web/API calls at runtime. Its database and images live under data/, so a stopped installation can be backed up by copying that folder with the source.

## Quick start

Use Python 3.11 or a compatible installed Python version from this folder:

~~~powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m pytest
streamlit run src\app.py
~~~

Open the local URL printed by Streamlit. A network connection is neither needed nor used.

### Windows: easiest launch

From PowerShell in the project folder, run:

~~~powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
~~~

The launcher selects supported Python 3.11-3.13, creates the virtual environment,
installs missing packages, and starts the dashboard. If a prior Python 3.15 virtual
environment exists, run the command once with -RecreateEnvironment.

### Bash launcher

From Git Bash on Windows, WSL, Linux, or macOS, make the provided launcher executable once and run it:

~~~bash
chmod +x start.sh
./start.sh
~~~

The launcher requires Python 3.11, 3.12, or 3.13, creates the local virtual
environment when needed, and starts Streamlit at http://127.0.0.1:8501.

## Operator workflow

1. Use a fixed holder, perpendicular camera, diffuse lighting, and the documented three-zone card orientation.
2. In New test, upload a local prepared/simulated-sample image or refresh/capture from the USB camera.
3. Review the original image, annotated ROIs, quality state, three feature cards, and the final result on Analysis.
4. Save the resulting audit record. A failed image is stored only as an invalid audit record; it cannot receive a blood-group result.
5. Reopen records in History and append review actions without overwriting the original run.
6. Create a CSV export or per-test PDF project record from Reports.

The default ROI layout is fixed to:

~~~text
+-------------------------------+
|  Anti-A  |  Anti-B  | Anti-D  |
+-------------------------------+
~~~

For a new holder/camera geometry, change the ROI template and version in src/config.py, validate it with prepared calibration samples, and retain the prior version for existing records.

## Deterministic decision table

| Anti-A | Anti-B | Anti-D | Result |
|---|---|---|---|
| Negative | Negative | Negative | O- |
| Positive | Negative | Negative | A- |
| Negative | Positive | Negative | B- |
| Positive | Positive | Negative | AB- |
| Negative | Negative | Positive | O+ |
| Positive | Negative | Positive | A+ |
| Negative | Positive | Positive | B+ |
| Positive | Positive | Positive | AB+ |

Any invalid reagent state, failed image-quality gate, or malformed observation produces no blood-group result. “Prototype confidence” is an engineering score and is not clinical certainty.

## Data and reports

data/blood_group.db is the sole runtime database. For every saved run the system records the input event, SHA-256 image hashes, image paths, quality diagnostics, frozen configuration, ROI feature values, reaction decisions, classification, and any appended review actions. Original uploads are copied byte-for-byte; camera frames are saved under a generated test ID.

The offline reference importer accepts a reviewed CSV with these columns:

~~~text
source_title,publisher,source_url,accessed_at,license_notes,local_snapshot_path,
reviewer,review_status,topic,key,value,unit,notes
~~~

Only rows marked approved are imported. A manifest with the local CSV hash, source URL, access date, and record count is written under data/reference_imports/.

## Validation and release

Run python -m pytest after dependency installation. Before a demonstration, test all eight prepared decision combinations, repeated captures, poor lighting, blur, cropped frames, shifted cards, bubbles/reflections, database backup/restore, and the full workflow with network disabled. See docs/17-acceptance-checklist.md for the release checklist.

## Safety boundary

Use prepared or simulated samples for development. This project does not define blood collection, clinical workflow, or patient care. Any work involving human blood requires appropriate institutional approval, qualified supervision, PPE, and disposal procedures.

