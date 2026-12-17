# Agglutination detection

Each ROI produces mean and standard-deviation intensity, local variance, edge density, meaningful connected-component count/area, entropy, and dark-pixel ratio. A documented weighted score combines normalized component, edge, texture, variance, and dark-pixel signals.

Scores at or above the positive threshold are positive; scores at or below the negative threshold are negative; scores between are invalid. Thresholds must be calibrated with labeled prepared samples, frozen for validation, and never represented as clinical truth.

