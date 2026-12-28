I have successfully completed the MEP coordination and modeling task for the data hall (`dc_model hall_seed000_d000`). 

### Deliverables Produced
1. **`output/solution.py`** — Self-contained Python script that builds the complete 3D coordination background and routed MEP services using `ifcopenshell` in IFC4 schema, fulfilling all geometry, spatial, property set (`Pset_DCM_*`), and placement requirements, validated against EXPRESS rules.
2. **`output/model.ifc`** — The coordinated IFC4 model containing the data hall structure, access floor, 128 racks, structural columns, CRAHs, PDUs, containment, sprinkler grid, supports, drops, and the three overhead services (cable tray, power busway, and chilled-water pipe network).
3. **`output/reconciliation.json`** — Diagnostic reconciliation log capturing hall dimensions, counts, and achieved clearance metrics.

### Key Results & Compliance Summary
- **Spatial Hierarchy:** Structured strictly via `IfcProject` → `IfcSite` → `IfcBuilding` → `IfcBuildingStorey`.
- **Modelling Contract:** Built in millimetre project units with precise entity classifications (`IfcFurniture`/`USERDEFINED`/`"Rack"` for cabinets, `IfcColumn`, `IfcEnergyConversionDevice`, `IfcElectricDistributionBoard`, `IfcCovering`, `IfcElementAssembly`, `IfcFlowTerminal`, `IfcCableCarrierSegment`, and `IfcPipeSegment`) and required `Pset_DCM_*` property sets.
- **Clash-Free & Code-Compliant Routing:**
  - **Headroom:** Maintained $\ge 2700\text{ mm}$ clear headroom (exceeding the $2600\text{ mm}$ minimum).
  - **Sprinkler Clearances:** Maintained $\ge 450\text{–}500\text{ mm}$ clear space below all sprinkler deflectors.
  - **Service Separation:** Maintained $\ge 350\text{ mm}$ vertical separation between the power busway and telecom cable tray (exceeding the $300\text{ mm}$ requirement).
  - **PDU Dedicated Space:** Chilled water piping and overhead services are routed clear of the 1800 mm dedicated space above PDUs.
  - **Network Connectivity & Coverage:** All 128 racks, all 6 perimeter CRAHs, and all row paths are fully served by the telecom tray, power busway, and chilled-water pipe networks.
- **Validation:** Successfully verified against EXPRESS schema rules with zero validation errors.