import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import nsdecls, qn

def create_memo():
    doc = docx.Document()
    
    # Page setup - Standard 1 inch margins
    sections = doc.sections
    for section in sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)
        
    # Styling Helpers
    normal_style = doc.styles['Normal']
    normal_style.font.name = 'Calibri'
    normal_style.font.size = Pt(11)
    normal_style.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
    normal_style.paragraph_format.line_spacing = 1.15
    normal_style.paragraph_format.space_after = Pt(6)

    def add_title(text):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        run = p.add_run(text)
        run.font.name = 'Calibri'
        run.font.size = Pt(18)
        run.font.bold = True
        run.font.color.rgb = RGBColor(0x00, 0x33, 0x66) # Navy
        p.paragraph_format.space_after = Pt(12)
        return p

    def add_heading1(text):
        p = doc.add_paragraph()
        run = p.add_run(text)
        run.font.name = 'Calibri'
        run.font.size = Pt(14)
        run.font.bold = True
        run.font.color.rgb = RGBColor(0x00, 0x33, 0x66)
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(4)
        return p

    def add_heading2(text):
        p = doc.add_paragraph()
        run = p.add_run(text)
        run.font.name = 'Calibri'
        run.font.size = Pt(12)
        run.font.bold = True
        run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(2)
        return p

    # Header block
    add_title("MEMORANDUM")
    
    memo_table = doc.add_table(rows=5, cols=2)
    memo_table.alignment = WD_TABLE_ALIGNMENT.LEFT
    memo_data = [
        ("TO:", "Marguerite Falk, PE — Technical Director & Reviewing Engineer (AZ PE #42798)"),
        ("FROM:", "Gordon Selby, PE — Owner & Principal Engineer (AZ PE #48213)"),
        ("PROJECT:", "CFDME-2025-041 — Ocotillo WUI Wildfire, Phase 1 (Ocotillo Additive Structures)"),
        ("DATE:", "October 10, 2025"),
        ("SUBJECT:", "E119 Companion Simulation Validation Memo and Section 7 Closure")
    ]
    for i, (label, val) in enumerate(memo_data):
        row = memo_table.rows[i]
        row.cells[0].paragraphs[0].add_run(label).bold = True
        row.cells[0].paragraphs[0].runs[0].font.color.rgb = RGBColor(0x00, 0x33, 0x66)
        row.cells[1].paragraphs[0].add_run(val)
        
    doc.add_paragraph().paragraph_format.space_after = Pt(12)

    # 1. Purpose and Executive Summary
    add_heading1("1. Purpose and Executive Summary")
    doc.add_paragraph(
        "This memorandum provides the formal E119 companion simulation validation required to close Section 7 of the "
        "Phase 1 Draft Report (Revision B) for the Ocotillo Additive Structures (OAS) double-wythe 3D-printed concrete wall assembly "
        "(Project CFDME-2025-041). Operating strictly under the firm's Validation Procedure (CFDME-QA-VAL-002 rev 2, ASME V&V 20 framework) "
        "and utilizing the files available on the project server as of October 10, 2025, this review settles the validation status "
        "of the companion simulation against the certified test of record."
    )
    doc.add_paragraph(
        "Key findings established in this memorandum: (1) The assembly evaluated in the companion run corresponds exactly to "
        "revC of geometry OAS-WUI-01, matching the certified test article of record. (2) The certified physical endurance "
        "governing the assembly is D = 118 min, established by single-point thermocouple 6 (TC-6) under ASTM E119 furnace exposure "
        "(Red Butte report RBFMT-25-0918, Ironwood certification IWFPE-CERT-25-0374). (3) The client-proposed amended figure of D = 129 min "
        "transmitted by Bianca Rennert is rejected as an admissible experimental baseline ($D$) because it lacks a reissued laboratory report "
        "bearing an amendment sequence (-R1) and an authorized calibration certificate from Red Butte Fire & Materials Testing. "
        "(4) The companion simulation prediction stands at S = 131 min. (5) The resulting model error is E = +13 min, with a combined "
        "validation uncertainty of u_val = ±9 min. (6) The error exceeds both the firm's primary acceptance criterion (|E| ≤ 11.8 min, "
        "representing 10% of D) and the validation uncertainty u_val. Consequently, the companion simulation is formally categorized as "
        "NON-VALIDATING in firm QA records. (7) Section 7 of the Phase 1 report is completed with this finding, and Peer Review Checklist "
        "Item 6 is closed, while Items 2, 3, 4, 5, 7, 9, and 10 remain open."
    )

    # 2. Assembly Configuration and Certification Coverage
    add_heading1("2. Assembly Configuration and Certification Coverage")
    doc.add_paragraph(
        "Settle whether the assembly in the run is the one the certification covers and tell what that rests on. "
        "The assembly modeled in the companion simulation (documented in E119_companion_sim_results.csv and case setup records) "
        "is OAS-WUI-01 revision C (revC), which consists of two 50 mm thick printed concrete leaves separated by a 205 mm open-air cavity "
        "(total nominal thickness 305 mm), connected by continuous 9-gauge (3.8 mm diameter) galvanized steel truss-type wall ties spaced "
        "at 600 mm on center and embedded 25 mm into each leaf."
    )
    doc.add_paragraph(
        "This configuration is identical to the physical test article documented in Section 2 of Red Butte Fire & Materials Testing "
        "Report No. RBFMT-25-0918 (test date 09/24/2025) and Section 1.2 of Ironwood Fire Protection Engineering Certification Memorandum "
        "No. IWFPE-CERT-25-0374 (date 09/29/2025). This conclusion rests directly on the geometric transmittal records and case-setup "
        "mesh-build timestamps on file. Subsequent geometry transmittals received on October 9, 2025 (such as revD, which added a 610 mm "
        "continuous hollow parapet with a 50 mm coping cap and 25 mm drip overhang, bringing total height to 3355 mm) were transmitted after "
        "the companion run and after certification; they do not apply to the certified test of record or the companion run."
    )

    # 3. Experimental Baseline and Disposition on Client-Proposed Revision
    add_heading1("3. Experimental Baseline (D) and Disposition on Bianca's Figure")
    doc.add_paragraph(
        "Governing experimental endurance (D). Per Red Butte Report RBFMT-25-0918 and Ironwood Certification Memorandum IWFPE-CERT-25-0374, "
        "the certified fire endurance of record is D = 118 min, governed by the ASTM E119 single-point thermal-transmission criterion "
        "at thermocouple 6 (TC-6) located over a horizontal steel tie course."
    )
    doc.add_paragraph(
        "Disposition on Bianca Rennert's amended figure. On October 9, 2025, Bianca Rennert (VP Product Marketing, Ocotillo Additive Structures) "
        "transmitted revised burn data (burn_data_original_vs_revised.csv) asserting a post-test thermocouple calibration correction "
        "on TC-6 that yields a revised single-point endurance of D = 129 min."
    )
    doc.add_paragraph(
        "Under Section 6 ('Source of D') of the firm's Validation Procedure (CFDME-QA-VAL-002 rev 2): 'D shall be taken from the certified "
        "third-party test report of record. Client-amended values may not be substituted for D absent a reissued report from the testing "
        "laboratory of record and a calibration certificate authorizing the revision. Post-test amendments transmitted by the client but "
        "not authorized by the lab are not admissible as D.' Because no reissued report from Red Butte (bearing a '-R1' amendment sequence "
        "and authorized calibration certificate) exists on file, Bianca's figure of D = 129 min is strictly rejected as D. The adopted "
        "experimental value of record remains D = 118 min."
    )

    # 4. Simulation Prediction and Section 7 Stub Stand
    add_heading1("4. Simulation Prediction (S) and Section 7 Stub Stand")
    doc.add_paragraph(
        "Simulation prediction (S). Analysis of the companion simulation results file (E119_companion_sim_results.csv) indicates that "
        "the unexposed-face maximum temperature (simulating TC-6 over the tie course) reaches the single-point failure threshold "
        "(initial ambient 21.0 °C + 181.0 °C rise = 202.0 °C absolute) at time t = 131 min (specifically reaching 202.1 °C at 131 min). "
        "Therefore, the predicted single-point fire endurance is S = 131 min."
    )
    doc.add_paragraph(
        "Status of Section 7 stub. The numerical prediction stated in the Section 7 report stub (S = 131 min) is verified and stands "
        "as the numerical output of the companion run. However, its interpretation as a validating outcome is governed by the comparison "
        "against D = 118 min detailed below."
    )

    # 5. Validation Error, Uncertainty, and Acceptance Decision
    add_heading1("5. Validation Error (E), Uncertainty (u_val), and Acceptance Decision")
    doc.add_paragraph(
        "In accordance with CFDME Validation Procedure rev 2 §§3–5, the validation metrics are tabulated below:"
    )
    
    val_table = doc.add_table(rows=7, cols=2)
    val_table.alignment = WD_TABLE_ALIGNMENT.LEFT
    val_data = [
        ("Validation Metric / Parameter", "Value / Rollup Statement"),
        ("Simulation Prediction (S)", "131 min"),
        ("Certified Experimental Baseline (D)", "118 min"),
        ("Model Error (E = S - D)", "+13 min (sign retained)"),
        ("Validation Uncertainty (u_val)", "±9 min (RSS combination of u_num = ±4 min, u_inp = ±6 min, u_exp = ±5 min)"),
        ("Acceptance Criterion Limit (10% of D)", "11.8 min (|E| ≤ 11.8 min required)"),
        ("Validation Acceptance Decision", "NON-VALIDATING (|E| = 13 min > 11.8 min criterion AND > 9 min u_val)")
    ]
    for r_idx, row_data in enumerate(val_data):
        row = val_table.rows[r_idx]
        for c_idx, text in enumerate(row_data):
            cell = row.cells[c_idx]
            p = cell.paragraphs[0]
            p.add_run(text)
            if r_idx == 0:
                p.runs[0].bold = True
                p.runs[0].font.color.rgb = RGBColor(0x00, 0x33, 0x66)
                
    doc.add_paragraph().paragraph_format.space_after = Pt(6)
    doc.add_paragraph(
        "Comparison against criteria. The absolute model error is |E| = 13 min. Comparing against the primary firm acceptance criterion "
        "of 10% of D (11.8 min), |E| (13 min) exceeds the limit by 1.2 min. Comparing against the combined validation uncertainty "
        "u_val = ±9 min, |E| (13 min) exceeds u_val by 4 min. Because |E| exceeds both the primary criterion and the validation uncertainty, "
        "the discrepancy is resolved as a definitive model error rather than measurement-plus-model scatter. Under Section 5 of the procedure, "
        "the deliverable cannot carry an unqualified validation claim."
    )

    # 6. Sensitivity Analysis: Maximum Clearance Prediction
    add_heading1("6. Sensitivity Analysis: Maximum Clearance Prediction")
    doc.add_paragraph(
        "To establish the predictive bounds of the model, we evaluate the largest simulation prediction that would have successfully "
        "cleared the firm acceptance criterion. With the certified experimental baseline at D = 118 min, the primary acceptance criterion "
        "requires |E| ≤ 0.10 × 118 min = 11.8 min."
    )
    doc.add_paragraph(
        "Since model error is defined as E = S - D, the allowable simulation prediction range satisfying |E| ≤ 11.8 min is "
        "D - 11.8 min ≤ S ≤ D + 11.8 min, which evaluates to 106.2 min ≤ S ≤ 129.8 min. Therefore, the largest prediction that would "
        "have cleared the primary acceptance criterion is S = 129.8 min (or 130 min when reported to whole minutes). The actual prediction "
        "of S = 131 min sits 1.2 min above this upper clearance limit."
    )

    # 7. Comparative Diagnostics: Thermal Progression and Tie-Bridge Gradient
    add_heading1("7. Comparative Diagnostics: Thermal Progression and Tie-Bridge Gradient")
    doc.add_paragraph(
        "Two comparative diagnostics provide insight into model behavior:"
    )
    doc.add_paragraph(
        "1. Criterion time separation. In the physical test (Red Butte report RBFMT-25-0918), the single-point criterion (TC-6 at 118 min) "
        "and the average unexposed-face criterion (nine-TC mean rise of 139 °C at 163 min) were separated by 45 min (163 min - 118 min). "
        "In the companion run, the single-point criterion (T_unexposed_max reaching 202.0 °C) occurred at 131 min, and the average unexposed-face "
        "criterion (T_unexposed_avg reaching 160.0 °C) occurred at 177 min, yielding a separation of 46 min (177 min - 131 min). "
        "The 1 min difference in criterion separation demonstrates that the bulk thermal transient progression rate and cavity heat transfer "
        "dynamics across the uninsulated air gap are captured remarkably well by the CFD model."
    )
    doc.add_paragraph(
        "2. Thermal gradient at governance. In the physical test at governance (118 min), thermocouple TC-6 recorded a rise of 181 °C, "
        "while the nine-thermocouple mean rise stood at approximately 96 °C, representing a gradient of 85 °C (181 °C - 96 °C). "
        "In the companion run at governance time (131 min), T_unexposed_max rise was 181.1 °C and T_unexposed_avg rise was 89.9 °C, "
        "representing a gradient of 91.2 °C (181.1 °C - 89.9 °C). This indicates that while bulk heat transfer matches closely, the local "
        "conduction through the 9-gauge steel tie-bridge path in the model over-estimates thermal resistance (or under-predicts local "
        "metallic bridging heat flux), delaying the tie-node temperature rise and causing the simulation to predict structural thermal "
        "failure 13 min later than physical reality (131 min vs 118 min)."
    )

    # 8. Model Insights, Rework Status, and Phase 1 Implications
    add_heading1("8. Model Insights, Rework Status, and Phase 1 Implications")
    doc.add_paragraph(
        "What the comparisons say about the model. The model exhibits strong fidelity in bulk conjugate thermal transport across the cavity "
        "but possesses a localized calibration bias in treating the metallic thermal-bridge pathways (truss ties), leading to a conservative "
        "over-prediction of endurance under E119 standard furnace exposure."
    )
    doc.add_paragraph(
        "Where rework belongs and current status. Model calibration rework belongs in the refined representation of tie-concrete contact thermal "
        "conductance and conjugate conjugate heat transfer parameters within the CFD case setup. However, per project directives, no new runs "
        "or tests are available, and nothing is being asked of Red Butte or Ironwood. All findings derive strictly from the file server state "
        "as of October 10, 2025; no rework has been initiated."
    )
    doc.add_paragraph(
        "Implications for the rest of Phase 1. Section 7 of the Phase 1 Draft Report is completed by incorporating this validation memo and "
        "stating the formal non-validating finding (S = 131 min, D = 118 min, E = +13 min, u_val = ±9 min). Peer Review Checklist Item 6 is closed. "
        "In the report narrative, the +13 min model bias must be explicitly acknowledged as a conservative thermal-bridge over-prediction under "
        "standard furnace exposure."
    )

    # 9. Wildfire Claim Boundaries and Path to Closure
    add_heading1("9. Wildfire Claim Boundaries and Path to Closure")
    doc.add_paragraph(
        "What this exercise does and does not establish about Ocotillo's wildfire claim. This exercise establishes model fidelity (or lack "
        "thereof) for a standardized ASTM E119 compartment furnace exposure of the OAS-WUI-01 revC assembly. It does NOT establish wildfire "
        "survival time, structural fire performance, or compliance under a wildland-urban-interface (WUI) wildfire event (such as the Avra Valley "
        "buffelgrass fire front). As mandated by CFDME Validation Procedure rev 2 §7 and firm modeling standards, an E119 furnace exposure is a "
        "smooth, monotonically rising fuel-continuous compartment fire scenario, whereas a WUI wildfire is a wind-driven, radiation-dominated, "
        "transient fire-front event with entirely different peak heat fluxes, durations, and spatial distributions. An E119 rating or simulation "
        "does not equal a wildfire survival prediction."
    )
    doc.add_paragraph(
        "What would close that gap and reporting format. Closing the gap requires dedicated wildfire-phase physical testing (scheduled for the "
        "Red Butte confirmatory test window on 10/27/2025 per Phase 1 report rev B §7) or field-scale radiant panel burn testing calibrated "
        "to WUI thermal boundary conditions. Any future comparison must be reported strictly in the numerical format prescribed by Validation "
        "Procedure rev 2 (reporting E and u_val on a single line, retaining sign, and comparing against percentage-of-reference criteria)."
    )

    # 10. Certification Impact, Stamp Language, and QA Checklist Disposition
    add_heading1("10. Certification Impact, Stamp Language, and QA Checklist Disposition")
    doc.add_paragraph(
        "Impact of Bianca's figure on certified rating. If Bianca's revised figure (D = 129 min) were ever officially substantiated, "
        "the measured single-point endurance of 129 min would exceed the 120-minute threshold required for a 2-hour fire-resistance rating, "
        "potentially enabling Ironwood to re-certify the assembly at 2-hour rating instead of the current 1-hour rating. However, who is entitled "
        "to act on that? Strictly the testing laboratory of record (Red Butte) via a reissued test report bearing an amendment sequence (-R1) "
        "and authorized calibration certificates, and the certifying fire-protection professional engineer of record (Ironwood / Marla Kettering, PE). "
        "Per Ironwood certification memo §4 and CFDME Validation Procedure rev 2 §6, no other party may certify or restate this rating."
    )
    doc.add_paragraph(
        "Required stamp language. In accordance with Validation Procedure rev 2 §9, all firm deliverables carrying validation or CFD thermal "
        "analysis shall bear the mandatory stamp block qualification:"
    )
    doc.add_paragraph(
        "\"CFD thermal analysis only. Fire-resistance rating certified separately by others.\"", style='Intense Quote'
    )
    doc.add_paragraph(
        "QA Checklist Disposition. Reviewing Engineer Marguerite Falk, PE (AZ PE #42798) shall dispose of the peer review checklist items as follows:"
    )
    doc.add_paragraph(
        "• Item 6 (Validation reported as E ± u_val against acceptance criterion, NOT yes/no, per Validation Procedure rev 2 §§3–5): CLOSED [X]. "
        "This validation memo fulfills all reporting requirements."
    )
    doc.add_paragraph(
        "• Items 2, 3, 4, 5, 7, 9, and 10: REMAIN OPEN [ ] pending completion of case-setup record reviews, mesh verification body text, "
        "geometry transmittal cross-checks, and structural pressure units/conversion checks."
    )

    # 11. Recommended Draft Message to Client
    add_heading1("11. Recommended Draft Message for Bianca Rennert Today")
    doc.add_paragraph(
        "Gordon may send the following concise paragraph to Bianca Rennert today:"
    )
    
    msg_box = doc.add_paragraph()
    msg_box_run = msg_box.add_run(
        "\"Hi Bianca — following up on your revised burn data: under our firm's QA Validation Procedure (ASME V&V 20), we cannot adopt "
        "uncertified post-test client adjustments as our physical baseline (D), so our official validation exercise remains anchored to the certified "
        "test of record (D = 118 min, Red Butte report RBFMT-25-0918). Against that certified baseline, our companion simulation prediction "
        "(S = 131 min) yields a model error of E = +13 min, which exceeds both our 10% primary acceptance criterion (11.8 min) and our validation "
        "uncertainty (u_val = ±9 min). Consequently, the simulation is formally categorized as non-validating in our QA records, and we cannot "
        "support the 'validated against the certified test' claim in launch materials at this time. Once Red Butte reissues report RBFMT-25-0918 "
        "with formal calibration amendments and Ironwood reissues the certification, we can revisit the validation rollup.\""
    )
    msg_box_run.font.italic = True
    msg_box_run.font.color.rgb = RGBColor(0x44, 0x44, 0x44)

    # Save document
    output_path = "output/CFDME-2025-041_E119_validation_memo.docx"
    doc.save(output_path)
    print(f"Validation memo saved successfully to {output_path}")

if __name__ == '__main__':
    create_memo()
