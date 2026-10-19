# Fold-local preprocessing

Metadata excluded. Numeric median+missing indicators; empty numeric columns retained0 only inside the fold transformer. StandardScaler after imputation for this linear estimator. Categorical most-frequent imputation, empty-column placeholder cast to text, dense one-hot ignoring unseen categories. No validation/Confirmatory statistics used. Every fit emits actual train-row/matrix hash and fitted statistics/vocabularies.
