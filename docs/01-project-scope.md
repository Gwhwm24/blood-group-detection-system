# Project scope

This Windows-laptop system estimates an ABO/Rh outcome from prepared Anti-A, Anti-B, and Anti-D reaction images. It includes local camera/upload input, transparent OpenCV processing, SQLite-only storage, reviewable history, and local CSV/PDF records. It intentionally excludes clinical diagnosis, patient-facing operation, web APIs, cloud databases, and AI as a baseline dependency.

Each reaction can be positive, negative, or invalid. An unacceptable frame cannot create an accepted result; it is retained only as an invalid audit event.

