# SQLite data model

data/blood_group.db is the only application data interface. It contains schema versions, test sessions, image hashes and relative paths, processing runs with frozen configuration, reaction observations, classification results, appended reviews, offline reference sources, and reference records.

Foreign keys, parameterized statements, constraints, and transactional full-run saves protect integrity. Do not edit stored result rows to correct a label: append an audit review. Back up the database together with data/raw_images, data/processed_images, and data/exports while the app is stopped.

