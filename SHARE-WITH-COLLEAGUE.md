# Run this project on another Windows laptop

1. Extract the ZIP completely to a writable folder, such as Documents.
2. Install 64-bit Python 3.13. Do not use Python 3.15 for this project.
3. Open PowerShell in the extracted project folder.
4. Run:

~~~powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
~~~

The first launch creates a local virtual environment, installs dependencies, and
opens the local Streamlit dashboard. Subsequent launches use the same command.

If the folder contains a virtual environment created with the wrong Python version,
run:

~~~powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -RecreateEnvironment
~~~

The application runs locally after its one-time dependency installation. It is an
educational/research prototype only, not a medical device or clinical diagnostic tool.
