# Blood-group classification

src/classifier.py contains the only ABO/Rh decision table. It maps the three valid binary reaction states to O-, A-, B-, AB-, O+, A+, B+, or AB+.

Any missing, invalid, or malformed reagent decision returns an invalid result. A quality warning or low engineering confidence returns a technically classifiable result flagged for review. Unit tests cover all eight mappings and invalid inputs.

