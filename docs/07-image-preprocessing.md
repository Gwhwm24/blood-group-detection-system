# Image preprocessing and ROI management

The processing module copies the input without modifying it, validates it, converts it to grayscale, corrects broad illumination, applies light denoising, extracts the three fixed-template ROIs, and saves normalized/annotated derivatives.

ROI bounds and a template version are retained with the run. The prototype does not silently localize an unknown card layout: adjust the template under a new version and validate it before use.

