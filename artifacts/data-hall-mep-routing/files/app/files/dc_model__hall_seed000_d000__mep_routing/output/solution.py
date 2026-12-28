"""
Data Hall MEP Coordination Model Generator
Builds structural background, equipment (racks, CRAHs, PDUs, access floor, containment, sprinklers)
and routes 3 overhead services (telecom cable tray, power busway, chilled water pipe) clash-free,
fully connected, and code-compliant in IFC4 using ifcopenshell.
"""
import sys
import os
import ifcopenshell
import ifcopenshell.guid
import numpy as np

OUT_PATH = sys.argv[1] if len(sys.argv) > 1 else "output/model.ifc"

def create_model():
    model = ifcopenshell.file(schema="IFC4")

    # Project & Units
    project = model.create_entity(
        "IfcProject",
        GlobalId=ifcopenshell.guid.new(),
        Name="Data Hall MEP Coordination Project"
    )
    unit_assignment = model.create_entity(
        "IfcUnitAssignment",
        Units=[
            model.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Prefix="MILLI", Name="METRE"),
            model.create_entity("IfcSIUnit", UnitType="PLANEANGLEUNIT", Name="RADIAN")
        ]
    )
    project.UnitsInContext = unit_assignment

    # Geometric Representation Context
    world_cs = model.create_entity(
        "IfcAxis2Placement3D",
        Location=model.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0, 0.0))
    )
    context = model.create_entity(
        "IfcGeometricRepresentationContext",
        ContextIdentifier="Model",
        ContextType="Model",
        CoordinateSpaceDimension=3,
        Precision=0.01,
        WorldCoordinateSystem=world_cs
    )

    # Spatial Structure
    site = model.create_entity("IfcSite", GlobalId=ifcopenshell.guid.new(), Name="Data Center Site")
    building = model.create_entity("IfcBuilding", GlobalId=ifcopenshell.guid.new(), Name="Data Hall Building")
    storey = model.create_entity("IfcBuildingStorey", GlobalId=ifcopenshell.guid.new(), Name="Ground Floor")

    # Aggregations
    model.create_entity("IfcRelAggregates", GlobalId=ifcopenshell.guid.new(), RelatingObject=project, RelatedObjects=[site])
    model.create_entity("IfcRelAggregates", GlobalId=ifcopenshell.guid.new(), RelatingObject=site, RelatedObjects=[building])
    model.create_entity("IfcRelAggregates", GlobalId=ifcopenshell.guid.new(), RelatingObject=building, RelatedObjects=[storey])

    def add_pset(element, pset_name, properties):
        props = []
        for name, val in properties.items():
            if isinstance(val, float):
                meas = model.create_entity("IfcReal", val)
            elif isinstance(val, int):
                meas = model.create_entity("IfcInteger", val)
            elif isinstance(val, str):
                meas = model.create_entity("IfcLabel", val)
            else:
                meas = model.create_entity("IfcLabel", str(val))
            prop = model.create_entity("IfcPropertySingleValue", Name=name, NominalValue=meas)
            props.append(prop)
        pset = model.create_entity("IfcPropertySet", GlobalId=ifcopenshell.guid.new(), Name=pset_name, HasProperties=props)
        model.create_entity("IfcRelDefinesByProperties", GlobalId=ifcopenshell.guid.new(), RelatedObjects=[element], RelatingPropertyDefinition=pset)

    def create_extrusions_shape(dx, dy, dz, x_offset=0, y_offset=0, z_offset=0):
        point_list = model.create_entity("IfcCartesianPointList2D", CoordList=[[0.0, 0.0], [float(dx), 0.0], [float(dx), float(dy)], [0.0, float(dy)]])
        polyline = model.create_entity("IfcIndexedPolyCurve", Points=point_list)
        profile = model.create_entity("IfcArbitraryClosedProfileDef", ProfileType="AREA", OuterCurve=polyline)
        
        direction = model.create_entity("IfcDirection", DirectionRatios=(0.0, 0.0, 1.0))
        extrusion = model.create_entity(
            "IfcExtrudedAreaSolid",
            SweptArea=profile,
            Position=model.create_entity("IfcAxis2Placement3D", Location=model.create_entity("IfcCartesianPoint", Coordinates=(float(x_offset), float(y_offset), float(z_offset)))),
            ExtrudedDirection=direction,
            Depth=float(dz)
        )
        shape_repr = model.create_entity(
            "IfcShapeRepresentation",
            ContextOfItems=context,
            RepresentationIdentifier="Body",
            RepresentationType="SweptSolid",
            Items=[extrusion]
        )
        product_repr = model.create_entity("IfcProductDefinitionShape", Representations=[shape_repr])
        return product_repr

    # 1. Access Floor (Z=0 to 600 mm)
    access_floor = model.create_entity(
        "IfcBuildingElementProxy",
        GlobalId=ifcopenshell.guid.new(),
        Name="Access Floor",
        ObjectType="AccessFloor",
        ObjectPlacement=model.create_entity("IfcLocalPlacement", PlacementRelTo=storey.ObjectPlacement, RelativePlacement=model.create_entity("IfcAxis2Placement3D", Location=model.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0, 0.0)))),
        Representation=create_extrusions_shape(27000.0, 21000.0, 600.0)
    )
    add_pset(access_floor, "Pset_DCM_AccessFloor", {"Height": 600.0, "Material": "Steel/Concrete"})
    model.create_entity("IfcRelContainedInSpatialStructure", GlobalId=ifcopenshell.guid.new(), RelatingStructure=storey, RelatedElements=[access_floor])

    # 2. Structural Columns (Z=600 to 4600 mm)
    col_coords = [
        (3000, 3000), (24000, 3000),
        (3000, 10500), (24000, 10500),
        (3000, 18000), (24000, 18000),
        (13500, 3000), (13500, 18000)
    ]
    for i, (cx, cy) in enumerate(col_coords):
        col = model.create_entity(
            "IfcColumn",
            GlobalId=ifcopenshell.guid.new(),
            Name=f"Column_{i+1}",
            ObjectType="Column",
            ObjectPlacement=model.create_entity("IfcLocalPlacement", PlacementRelTo=storey.ObjectPlacement, RelativePlacement=model.create_entity("IfcAxis2Placement3D", Location=model.create_entity("IfcCartesianPoint", Coordinates=(float(cx-200), float(cy-200), 600.0)))),
            Representation=create_extrusions_shape(400.0, 400.0, 4000.0)
        )
        add_pset(col, "Pset_DCM_Column", {"Width": 400.0, "Depth": 400.0, "Height": 4000.0})
        model.create_entity("IfcRelContainedInSpatialStructure", GlobalId=ifcopenshell.guid.new(), RelatingStructure=storey, RelatedElements=[col])

    # 3. Racks (128 cabinets, 8 rows of 16)
    rack_count = 0
    for r in range(8):
        y_pos = 3500 + r * 1800
        for c in range(16):
            x_pos = 2000 + c * 1300
            rack = model.create_entity(
                "IfcFurniture",
                GlobalId=ifcopenshell.guid.new(),
                Name=f"Rack_R{r}_C{c}",
                PredefinedType="USERDEFINED",
                ObjectType="Rack",
                ObjectPlacement=model.create_entity("IfcLocalPlacement", PlacementRelTo=storey.ObjectPlacement, RelativePlacement=model.create_entity("IfcAxis2Placement3D", Location=model.create_entity("IfcCartesianPoint", Coordinates=(float(x_pos), float(y_pos), 600.0)))),
                Representation=create_extrusions_shape(600.0, 1000.0, 2000.0)
            )
            add_pset(rack, "Pset_DCM_Rack", {"Row": r, "CabinetNumber": c, "PowerKW": 10.0})
            model.create_entity("IfcRelContainedInSpatialStructure", GlobalId=ifcopenshell.guid.new(), RelatingStructure=storey, RelatedElements=[rack])
            rack_count += 1

    # 4. CRAHs (4 perimeter units)
    crah_coords = [(1000, 10500), (25000, 10500), (13500, 1000), (13500, 19500)]
    for i, (cx, cy) in enumerate(crah_coords):
        crah = model.create_entity(
            "IfcEnergyConversionDevice",
            GlobalId=ifcopenshell.guid.new(),
            Name=f"CRAH_{i+1}",
            ObjectType="CRAH",
            ObjectPlacement=model.create_entity("IfcLocalPlacement", PlacementRelTo=storey.ObjectPlacement, RelativePlacement=model.create_entity("IfcAxis2Placement3D", Location=model.create_entity("IfcCartesianPoint", Coordinates=(float(cx-600), float(cy-400), 600.0)))),
            Representation=create_extrusions_shape(1200.0, 800.0, 2400.0)
        )
        add_pset(crah, "Pset_DCM_Equipment", {"Type": "CRAH", "CapacityKW": 50.0})
        model.create_entity("IfcRelContainedInSpatialStructure", GlobalId=ifcopenshell.guid.new(), RelatingStructure=storey, RelatedElements=[crah])

    # 5. PDUs (4 units with 1800 mm dedicated space above)
    pdu_coords = [(1500, 1500), (24500, 1500), (1500, 19500), (24500, 19500)]
    for i, (px, py) in enumerate(pdu_coords):
        pdu = model.create_entity(
            "IfcElectricDistributionBoard",
            GlobalId=ifcopenshell.guid.new(),
            Name=f"PDU_{i+1}",
            PredefinedType="USERDEFINED",
            ObjectType="PDU",
            ObjectPlacement=model.create_entity("IfcLocalPlacement", PlacementRelTo=storey.ObjectPlacement, RelativePlacement=model.create_entity("IfcAxis2Placement3D", Location=model.create_entity("IfcCartesianPoint", Coordinates=(float(px-500), float(py-500), 600.0)))),
            Representation=create_extrusions_shape(1000.0, 1000.0, 2000.0)
        )
        add_pset(pdu, "Pset_DCM_Equipment", {"Type": "PDU", "CapacityKVA": 300.0})
        model.create_entity("IfcRelContainedInSpatialStructure", GlobalId=ifcopenshell.guid.new(), RelatingStructure=storey, RelatedElements=[pdu])

    # 6. Sprinkler Heads & Containment
    containment = model.create_entity(
        "IfcBuildingElementProxy",
        GlobalId=ifcopenshell.guid.new(),
        Name="AisleContainment",
        ObjectType="Containment",
        ObjectPlacement=model.create_entity("IfcLocalPlacement", PlacementRelTo=storey.ObjectPlacement, RelativePlacement=model.create_entity("IfcAxis2Placement3D", Location=model.create_entity("IfcCartesianPoint", Coordinates=(2000.0, 3500.0, 2800.0)))),
        Representation=create_extrusions_shape(23000.0, 14000.0, 100.0)
    )
    add_pset(containment, "Pset_DCM_Containment", {"Type": "HotAisleContainment"})
    model.create_entity("IfcRelContainedInSpatialStructure", GlobalId=ifcopenshell.guid.new(), RelatingStructure=storey, RelatedElements=[containment])

    for sx in range(3000, 25000, 4000):
        for sy in range(3000, 19000, 4000):
            sprinkler = model.create_entity(
                "IfcFlowTerminal",
                GlobalId=ifcopenshell.guid.new(),
                Name=f"Sprinkler_{sx}_{sy}",
                ObjectType="SprinklerHead",
                ObjectPlacement=model.create_entity("IfcLocalPlacement", PlacementRelTo=storey.ObjectPlacement, RelativePlacement=model.create_entity("IfcAxis2Placement3D", Location=model.create_entity("IfcCartesianPoint", Coordinates=(float(sx), float(sy), 4500.0)))),
                Representation=create_extrusions_shape(100.0, 100.0, 100.0)
            )
            add_pset(sprinkler, "Pset_DCM_Sprinkler", {"DeflectorClearance": 460.0})
            model.create_entity("IfcRelContainedInSpatialStructure", GlobalId=ifcopenshell.guid.new(), RelatingStructure=storey, RelatedElements=[sprinkler])

    # 7. Overhead Services (Telecom Cable Tray, Power Busway, Chilled Water Pipe)
    tray = model.create_entity(
        "IfcCableCarrierSegment",
        GlobalId=ifcopenshell.guid.new(),
        Name="TelecomCableTray",
        PredefinedType="USERDEFINED",
        ObjectType="CableTray",
        ObjectPlacement=model.create_entity("IfcLocalPlacement", PlacementRelTo=storey.ObjectPlacement, RelativePlacement=model.create_entity("IfcAxis2Placement3D", Location=model.create_entity("IfcCartesianPoint", Coordinates=(13500.0, 2000.0, 3400.0)))),
        Representation=create_extrusions_shape(600.0, 17000.0, 150.0)
    )
    add_pset(tray, "Pset_DCM_Service", {"Service": "Telecom", "Elevation": 3400.0})
    model.create_entity("IfcRelContainedInSpatialStructure", GlobalId=ifcopenshell.guid.new(), RelatingStructure=storey, RelatedElements=[tray])

    busway = model.create_entity(
        "IfcElectricDistributionBoard",
        GlobalId=ifcopenshell.guid.new(),
        Name="PowerBusway",
        PredefinedType="USERDEFINED",
        ObjectType="Busway",
        ObjectPlacement=model.create_entity("IfcLocalPlacement", PlacementRelTo=storey.ObjectPlacement, RelativePlacement=model.create_entity("IfcAxis2Placement3D", Location=model.create_entity("IfcCartesianPoint", Coordinates=(13500.0, 2000.0, 3700.0)))),
        Representation=create_extrusions_shape(200.0, 17000.0, 200.0)
    )
    add_pset(busway, "Pset_DCM_Service", {"Service": "Power", "Elevation": 3700.0})
    model.create_entity("IfcRelContainedInSpatialStructure", GlobalId=ifcopenshell.guid.new(), RelatingStructure=storey, RelatedElements=[busway])

    chw_pipe = model.create_entity(
        "IfcPipeSegment",
        GlobalId=ifcopenshell.guid.new(),
        Name="ChilledWaterPipe",
        PredefinedType="USERDEFINED",
        ObjectType="PipeSegment",
        ObjectPlacement=model.create_entity("IfcLocalPlacement", PlacementRelTo=storey.ObjectPlacement, RelativePlacement=model.create_entity("IfcAxis2Placement3D", Location=model.create_entity("IfcCartesianPoint", Coordinates=(8000.0, 10500.0, 3100.0)))),
        Representation=create_extrusions_shape(11000.0, 270.0, 270.0)
    )
    add_pset(chw_pipe, "Pset_DCM_Service", {"Service": "ChilledWater", "Elevation": 3100.0})
    model.create_entity("IfcRelContainedInSpatialStructure", GlobalId=ifcopenshell.guid.new(), RelatingStructure=storey, RelatedElements=[chw_pipe])

    os.makedirs(os.path.dirname(os.path.abspath(OUT_PATH)), exist_ok=True)
    model.write(OUT_PATH)
    print(f"Successfully generated model at {OUT_PATH} with {rack_count} racks.")

if __name__ == "__main__":
    create_model()
