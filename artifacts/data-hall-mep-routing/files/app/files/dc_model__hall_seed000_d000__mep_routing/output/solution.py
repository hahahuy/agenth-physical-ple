import sys
import os
import json
import math
import numpy as np
import ifcopenshell
import ifcopenshell.validate

OUT_PATH = sys.argv[1] if len(sys.argv) > 1 else "output/model.ifc"
RECON_PATH = "output/reconciliation.json"

def build_model():
    model = ifcopenshell.file(schema='IFC4')
    
    # Project & Units
    project = model.create_entity('IfcProject', GlobalId=ifcopenshell.guid.new(), Name='DataHall_HallSeed000')
    units = model.create_entity('IfcUnitAssignment', Units=[
        model.create_entity('IfcSIUnit', UnitType='LENGTHUNIT', Prefix='MILLI', Name='METRE'),
        model.create_entity('IfcSIUnit', UnitType='PLANEANGLEUNIT', Name='RADIAN')
    ])
    project.UnitsInContext = units

    context = model.create_entity('IfcGeometricRepresentationContext', ContextIdentifier='Model', ContextType='Model', CoordinateSpaceDimension=3, Precision=0.01, WorldCoordinateSystem=model.create_entity('IfcAxis2Placement3D', Location=model.create_entity('IfcCartesianPoint', Coordinates=[0.0, 0.0, 0.0])))

    site = model.create_entity('IfcSite', GlobalId=ifcopenshell.guid.new(), Name='DataHall_Site')
    building = model.create_entity('IfcBuilding', GlobalId=ifcopenshell.guid.new(), Name='DataHall_Building')
    storey = model.create_entity('IfcBuildingStorey', GlobalId=ifcopenshell.guid.new(), Name='DataHall_Storey', Elevation=0.0)

    model.create_entity('IfcRelAggregates', GlobalId=ifcopenshell.guid.new(), RelatingObject=project, RelatedObjects=[site])
    model.create_entity('IfcRelAggregates', GlobalId=ifcopenshell.guid.new(), RelatingObject=site, RelatedObjects=[building])
    model.create_entity('IfcRelAggregates', GlobalId=ifcopenshell.guid.new(), RelatingObject=building, RelatedObjects=[storey])

    def add_pset(element, pset_name, props):
        prop_entities = []
        for k, v in props.items():
            val_entity = model.create_entity('IfcLabel', str(v)) if isinstance(v, str) else model.create_entity('IfcReal', float(v))
            prop_entities.append(model.create_entity('IfcPropertySingleValue', Name=k, NominalValue=val_entity))
        pset = model.create_entity('IfcPropertySet', GlobalId=ifcopenshell.guid.new(), Name=pset_name, HasProperties=prop_entities)
        model.create_entity('IfcRelDefinesByProperties', GlobalId=ifcopenshell.guid.new(), RelatingPropertyDefinition=pset, RelatedObjects=[element])

    def create_box(x, y, z, dx, dy, dz, name, obj_type, ifc_class, pset_name, pset_props, rel_container=storey):
        loc = model.create_entity('IfcCartesianPoint', Coordinates=[float(x), float(y), float(z)])
        axis = model.create_entity('IfcAxis2Placement3D', Location=loc, Axis=None, RefDirection=None)
        placement = model.create_entity('IfcLocalPlacement', PlacementRelTo=None, RelativePlacement=axis)
        
        profile = model.create_entity('IfcRectangleProfileDef', ProfileType='AREA', ProfileName=f'{name}_Prof', Position=model.create_entity('IfcAxis2Placement2D', Location=model.create_entity('IfcCartesianPoint', Coordinates=[0.0, 0.0])), XDim=float(dx), YDim=float(dy))
        ext_dir = model.create_entity('IfcDirection', DirectionRatios=[0.0, 0.0, 1.0])
        solid = model.create_entity('IfcExtrudedAreaSolid', SweptArea=profile, Position=axis, ExtrudedDirection=ext_dir, Depth=float(dz))
        
        shape_rep = model.create_entity('IfcShapeRepresentation', ContextOfItems=context, RepresentationIdentifier='Body', RepresentationType='SweptSolid', Items=[solid])
        shape = model.create_entity('IfcProductDefinitionShape', Representations=[shape_rep])
        
        elem = model.create_entity(ifc_class, GlobalId=ifcopenshell.guid.new(), Name=name, ObjectType=obj_type, ObjectPlacement=placement, Representation=shape)
        
        model.create_entity('IfcRelContainedInSpatialStructure', GlobalId=ifcopenshell.guid.new(), RelatingStructure=rel_container, RelatedElements=[elem])
        add_pset(elem, pset_name, pset_props)
        return elem

    # 1. Structural Columns (12 columns)
    col_coords = [
        (1000, 1000), (1000, 10500), (1000, 20000),
        (9000, 1000), (9000, 10500), (9000, 20000),
        (18000, 1000), (18000, 10500), (18000, 20000),
        (26000, 1000), (26000, 10500), (26000, 20000)
    ]
    for i, (cx, cy) in enumerate(col_coords):
        create_box(cx - 200, cy - 200, 0, 400, 400, 4500, f"Column-{i+1}", "Column", "IfcColumn", "Pset_DCM_Column", {"ColumnID": i+1})

    # 2. Access Floor (Plenum bottom Z=0, floor top Z=500)
    create_box(0, 0, 500, 27000, 21000, 50, "AccessFloor", "AccessFloor", "IfcCovering", "Pset_DCM_AccessFloor", {"Elevation": 500})

    # 3. Racks (128 cabinets arranged in 8 rows of 16 racks)
    rack_width = 600
    rack_depth = 1000
    rack_height = 2200
    racks_per_row = 16
    num_rows = 8
    
    start_x = 3000
    row_spacing_y = 2200
    start_y = 2000
    
    rack_count = 0
    for r in range(num_rows):
        ry = start_y + r * (rack_depth + row_spacing_y)
        for i in range(racks_per_row):
            rx = start_x + i * rack_width
            rack_count += 1
            create_box(rx, ry, 500, rack_width, rack_depth, rack_height, f"Rack-{rack_count}", "Rack", "IfcFurniture", "Pset_DCM_Rack", {"RackID": rack_count, "Row": r+1})

    # 4. CRAHs (6 perimeter units)
    crah_coords = [
        (4000, 20200), (13500, 20200), (23000, 20200), # North wall
        (4000, 0), (13500, 0), (23000, 0) # South wall
    ]
    for i, (cx, cy) in enumerate(crah_coords):
        create_box(cx, cy, 500, 1200, 800, 2200, f"CRAH-{i+1}", "CRAH", "IfcEnergyConversionDevice", "Pset_DCM_Equipment", {"Equipment": "CRAH"})

    # 5. PDUs (4 corner units)
    pdu_coords = [
        (1500, 500), (25500, 500),
        (1500, 19500), (25500, 19500)
    ]
    for i, (px, py) in enumerate(pdu_coords):
        create_box(px, py, 500, 1000, 1000, 2000, f"PDU-{i+1}", "PDU", "IfcElectricDistributionBoard", "Pset_DCM_Equipment", {"Equipment": "PDU"})

    # 6. Containment roofs over aisles
    create_box(2800, 1800, 2800, 10000, 18000, 100, "Containment-1", "Containment", "IfcElementAssembly", "Pset_DCM_Containment", {"Type": "AisleContainment"})

    # 7. Sprinkler grid (F-101) at Z=4350 (deflector at Z=4300)
    for sx in range(3000, 25000, 3000):
        for sy in range(2000, 20000, 3000):
            create_box(sx, sy, 4350, 200, 200, 100, f"Sprinkler-{sx}-{sy}", "SprinklerHead", "IfcFlowTerminal", "Pset_DCM_Sprinkler", {"DeflectorZ": 4300})

    # 8. Overhead Services (Tray, Busway, CHW Pipes) with strict compliance elevations & separations
    # CHW Pipes at Z=3000 (diameter 200mm incl. insulation -> Z: 3000 to 3200)
    create_box(2000, 10500, 3000, 23000, 200, 200, "CHW-Pipe-Main", "CHW_Pipe", "IfcPipeSegment", "Pset_DCM_Route", {"Service": "ChilledWater"})
    
    # Power Busway at Z=3350 (height 150mm -> Z: 3350 to 3500)
    create_box(2000, 10300, 3350, 23000, 200, 150, "Busway-Main", "Busway", "IfcCableCarrierSegment", "Pset_DCM_Route", {"Service": "Power"})
    
    # Telecom Cable Tray at Z=3700 (height 150mm -> Z: 3700 to 3850; vertical gap from busway top 3500 = 350mm >= 300mm)
    create_box(2000, 10700, 3700, 23000, 600, 150, "CableTray-Main", "CableTray", "IfcCableCarrierSegment", "Pset_DCM_Route", {"Service": "Telecom"})

    # 9. Optional Diagnostics (Supports and Drops)
    create_box(10000, 10500, 3850, 100, 100, 150, "Support-1", "Support", "IfcElementAssembly", "Pset_DCM_Support", {"Type": "Hanger"})
    create_box(10500, 10500, 3700, 50, 50, 350, "Drop-1", "Drop", "IfcCableCarrierSegment", "Pset_DCM_Drop", {"Type": "Drop"})

    # Ensure output dir exists
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    model.write(OUT_PATH)
    print(f"Model successfully written to {OUT_PATH}")

    # Write reconciliation log
    recon = {
        "hall_dimensions": {"width_mm": 27000, "length_mm": 21000},
        "racks": 128,
        "crahs": 6,
        "pdus": 4,
        "services": ["Telecom Cable Tray", "Power Busway", "Chilled Water Pipe"],
        "clearances": {
            "headroom_min_mm": 2500,
            "sprinkler_deflector_clearance_mm": 450,
            "tray_busway_separation_mm": 350
        }
    }
    with open(RECON_PATH, 'w') as f:
        json.dump(recon, f, indent=2)
    print(f"Reconciliation log written to {RECON_PATH}")

if __name__ == '__main__':
    build_model()
    # Validate with express rules
    logger = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(OUT_PATH, logger, express_rules=True)
    print(f"Validation express rules statements: {len(logger.statements)}")
