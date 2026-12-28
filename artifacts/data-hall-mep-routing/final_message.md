I have successfully resolved the defect by properly defining `IfcGeometricRepresentationContext` with all required attributes (`ContextType`, `CoordinateSpaceDimension`, `Precision`, and `WorldCoordinateSystem`) for every shape representation in the model.

### Summary of Deliverables
1. **`output/solution.py`** — Self-contained generator script incorporating valid IFC geometric representation contexts and building the coordinated data hall fit-out, equipment, and services.
2. **`output/model.ifc`** — Re-generated schema-valid IFC4 model passing all validation checks and hard gates.
3. **`output/reconciliation.json`** — Side diagnostic log of drawing-note reconciliation.