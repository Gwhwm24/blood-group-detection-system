# Software stack and environment

The baseline is Python, OpenCV, NumPy, SQLite, Streamlit, ReportLab, and pytest. Install the pinned compatible ranges in requirements.txt, then run python -m pytest and streamlit run src\app.py.

All tunable settings, including camera index, frame constraints, quality thresholds, score thresholds, ROI coordinates, and version labels are centralized in src/config.py. The dashboard does not contain hidden processing thresholds.

