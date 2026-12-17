# Offline reference-data ingestion

Runtime processing and the dashboard never fetch web content. Reference information is collected and reviewed separately, then imported from a local approved CSV through the Reference data tab.

Required source provenance includes title, publisher, source URL, access date, and license/usage notes; reviewer and snapshot path are supported. Duplicate records are ignored by database constraints, and a SHA-256 manifest is written for every import. Reference data is informational and never replaces laboratory validation.

