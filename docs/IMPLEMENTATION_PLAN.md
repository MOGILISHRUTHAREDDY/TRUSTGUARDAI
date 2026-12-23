# Original implementation plan

The [project status](../PROJECT_STATUS.md) records the current three-cohort implementation and verification results.

1. Build a shared, network-free URL parser and SMS normalization. Test invalid inputs and group duplicates before fitting.
2. Acquire the two UCI datasets. Fit and calibrate CPU classifiers using isolated grouped folds and publish held-out metrics and versioned artifacts.
3. Connect FastAPI analysis, screenshot OCR and evidence retrieval. Keep risk estimates nullable, raw inputs transient and citations traceable.
4. Build the React workspace with dedicated analysis routes, comparison charts and local privacy controls.
5. Validate training, analyze smoke inputs through the API, run automated tests and builds, then document deployment, limitations and portfolio learning.
