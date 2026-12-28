import docx
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
import os

def create_callaway_memo():
    doc = Document()
    
    # Page setup - 1 inch margins
    sections = doc.sections
    for section in sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)
        
    # Styling helpers
    def add_title(text):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(text)
        run.font.name = 'Arial'
        run.font.size = Pt(16)
        run.font.bold = True
        run.font.color.rgb = RGBColor(0, 51, 102) # Navy
        p.paragraph_format.space_after = Pt(4)
        return p

    def add_subtitle(text):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(text)
        run.font.name = 'Arial'
        run.font.size = Pt(11)
        run.font.italic = True
        run.font.color.rgb = RGBColor(102, 102, 102)
        p.paragraph_format.space_after = Pt(18)
        return p

    def add_heading1(text):
        p = doc.add_paragraph()
        run = p.add_run(text)
        run.font.name = 'Arial'
        run.font.size = Pt(13)
        run.font.bold = True
        run.font.color.rgb = RGBColor(0, 51, 102)
        p.paragraph_format.space_before = Pt(14)
        p.paragraph_format.space_after = Pt(6)
        return p

    def add_heading2(text):
        p = doc.add_paragraph()
        run = p.add_run(text)
        run.font.name = 'Arial'
        run.font.size = Pt(11)
        run.font.bold = True
        run.font.color.rgb = RGBColor(51, 51, 51)
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(4)
        return p

    def add_body(text, bold_prefix=None):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(6)
        p.paragraph_format.line_spacing = 1.15
        if bold_prefix:
            r_bold = p.add_run(bold_prefix)
            r_bold.font.name = 'Arial'
            r_bold.font.size = Pt(10.5)
            r_bold.font.bold = True
            r_bold.font.color.rgb = RGBColor(0, 0, 0)
        r_text = p.add_run(text)
        r_text.font.name = 'Arial'
        r_text.font.size = Pt(10.5)
        r_text.font.color.rgb = RGBColor(51, 51, 51)
        return p

    def add_bullet(text, bold_prefix=None):
        p = doc.add_paragraph(style='List Bullet')
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.15
        if bold_prefix:
            r_bold = p.add_run(bold_prefix)
            r_bold.font.name = 'Arial'
            r_bold.font.size = Pt(10.5)
            r_bold.font.bold = True
            r_bold.font.color.rgb = RGBColor(0, 0, 0)
        r_text = p.add_run(text)
        r_text.font.name = 'Arial'
        r_text.font.size = Pt(10.5)
        r_text.font.color.rgb = RGBColor(51, 51, 51)
        return p

    # Header
    add_title("SUNDIAL ENGINEERING & SURVEY")
    add_subtitle("4720 South Rainbow Boulevard, Suite 210, Las Vegas, NV 89103 | NV COA #C-3874")

    # Memo Meta Table
    meta_table = doc.add_table(rows=6, cols=2)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_data = [
        ("TO:", "Garrett Nokes, Vice President, Land Development, Callaway Land Partners"),
        ("FROM:", "Max Braddock, Project Manager, Sundial Engineering & Survey"),
        ("DATE:", "October 31, 2026"),
        ("PROJECT:", "Desert Sage Ranch — Phase 3 (Job No. 2201-03)"),
        ("APPLICATIONS:", "Improvement Plans: IP-26-100288 | Final Map: FM-26-100290 | Tentative Map: TM-22-500041"),
        ("SUBJECT:", "Evaluation of 11/30/2026 Resubmittal Commitment for L-4 Street Tree Revision and Required Prerequisites")
    ]
    
    for i, (label, val) in enumerate(meta_data):
        row = meta_table.rows[i]
        cell_lbl = row.cells[0]
        cell_val = row.cells[1]
        
        cell_lbl.width = Inches(1.3)
        cell_val.width = Inches(5.2)
        
        p_lbl = cell_lbl.paragraphs[0]
        r_lbl = p_lbl.add_run(label)
        r_lbl.font.name = 'Arial'
        r_lbl.font.size = Pt(10)
        r_lbl.font.bold = True
        r_lbl.font.color.rgb = RGBColor(0, 51, 102)
        p_lbl.paragraph_format.space_after = Pt(2)
        
        p_val = cell_val.paragraphs[0]
        r_val = p_val.add_run(val)
        r_val.font.name = 'Arial'
        r_val.font.size = Pt(10)
        r_val.font.color.rgb = RGBColor(51, 51, 51)
        p_val.paragraph_format.space_after = Pt(2)

    doc.add_paragraph().paragraph_format.space_after = Pt(12)

    # Divider line
    p_div = doc.add_paragraph()
    p_div.paragraph_format.space_after = Pt(12)
    r_div = p_div.add_run("_________________________________________________________________________________")
    r_div.font.color.rgb = RGBColor(150, 150, 150)

    # Section 1
    add_heading1("1. Executive Summary and Commitment Status")
    add_body("This memorandum evaluates Garrett Nokes' October 22 directive requesting that the L-4 street tree revision be incorporated into the Phase 3 landscape sheets and the complete resubmittal package returned to Dale Yeoman at Clark County Public Works (CCPW) by the November 30, 2026 resubmittal target. Our analysis checks the proposed revision against the current landscape sheets (Sheets L-1 through L-4 by Ocotillo Landscape Studio), the supporting water budget and irrigation calculations, the first-round plan check review letter dated October 9, 2026, and the project resubmittal tracker.")
    add_body("We can commit to the November 30, 2026 resubmittal date on this revision, but **conditionally**. Specifically, while treating the L-4 street tree count adjustment as a clerical redline is desirable from a scheduling standpoint, tripling the street tree count from 58 to 208 trees across 4,160 linear feet of frontage represents a major physical and numerical modification. Under Tentative Map Condition 14 and CCPW Advisory Comment A-3, significant changes to approved plans require evaluation to ensure they do not trigger a formal public hearing before the Enterprise Town Advisory Board (TAB) and Planning Commission prior to staff-level approval. To safely commit to 11/30 without risking plan rejection or unexpected hearing delays, specific administrative and technical prerequisites must be executed immediately.")

    # Section 2
    add_heading1("2. Technical Check: Current Landscape Sheets vs. Comment L-4")
    add_body("A rigorous check of the current landscape sheets (Sheets L-1 through L-4, issued for plan check on 08/21/2026) against CCPW first-round comment L-4 confirms a substantial quantitative discrepancy in street frontage tree counts:")
    add_bullet("Windmill Ln. north frontage (Phase 3 extension, 2,560 lf): Currently shows 34 street trees.", "Windmill Ln. Frontage: ")
    add_bullet("Phase 3 interior collector (both sides, 1,180 lf): Currently shows 16 street trees.", "Interior Collector: ")
    add_bullet("Rainbow Blvd. entry frontage (east side, 420 lf): Currently shows 8 street trees.", "Rainbow Blvd. Frontage: ")
    add_bullet("Total dedicated street frontage across Phase 3 is 4,160 linear feet. At the Title 30 Chapter 30.64 standard of one (1) tree per twenty (20) linear feet, 208 trees are required. The current plans show 58 street trees, resulting in a deficit of 150 trees.", "Summary & Deficit: ")
    
    add_body("Incorporating 150 additional street trees directly impacts the landscape plant schedule and the annual water budget report (DSR_Irrigation_Demand_Worksheet.xlsx and DSR_Ph3_Water_Budget.xlsx):")
    add_bullet("Current total tree count across all areas (58 street trees + 6 entry monument Pistache + 10 park interior Evergreen Elms) is 74 trees, requiring an annual per-tree allowance of 0.45 acre-feet per year (148,000 gallons/year at 2,000 gallons per tree).", "Current Baseline: ")
    add_bullet("Revised total tree count (208 street trees + 6 entry monument + 10 park interior) will be 224 trees. At 2,000 gallons per tree, annual water demand from trees increases to 1.37 acre-feet per year (448,000 gallons/year).", "Revised Tree Count: ")
    add_bullet("Total annual irrigation demand for Phase 3 landscape improvements will increase from 3.28 acre-feet per year to 4.20 acre-feet per year (comprising 2.32 ac-ft for the 18,400 sf park turf, 0.51 ac-ft for 22,200 sf of drip-irrigated shrub/accent beds, and 1.37 ac-ft for 224 trees). Ocotillo Landscape Studio (Bea Cortland, PLA) must update the Irrigation Demand Worksheet and water budget to reflect this increase.", "Total Water Budget Impact: ")

    # Section 3
    add_heading1("3. Entitlement & Regulatory Risk Analysis: The Condition 14 Trap")
    add_body("Garrett's instructions emphasize treating L-2 and L-4 as clerical redlines to avoid administrative friction or spending TAB agenda time. While L-2 (the turf exemption issue) is fully resolved by Adrienne Vogel's formal legal memo dated October 20, 2026 (confirming R-2 single-family residential exemption from the AB 356 nonfunctional turf prohibition), L-4 presents a distinct procedural exposure under the project entitlements:")
    add_bullet("Tentative Map Condition 14 (TM-22-500041, approved 03/14/2022) explicitly mandates: 'Any significant change to approved plans, including but not limited to landscape and streetscape treatments in common areas, shall be subject to design review as a public hearing before the applicable Town Advisory Board [Enterprise TAB] and Planning Commission prior to staff-level action.'", "Condition 14 Mandate: ")
    add_bullet("Advisory Comment A-3 in Dale Yeoman's review letter and Tracker Item 9 similarly warn that landscape revisions materially changing approved plan character may require additional process steps ahead of resubmittal.", "CCPW Advisory A-3: ")
    add_bullet("Tripling street tree density from 58 to 208 trees (adding 150 canopy trees across 4,160 lf) is a major visual and physical modification to the streetscape planting plan. If County staff or Comprehensive Planning determines this change alters the approved plan character, attempting to force it through as a strict 'clerical redline' without prior coordination risks rejection at resubmittal or a mandatory TAB hearing delay.", "Evaluation of Significance: ")

    # Section 4
    add_heading1("4. Action Plan: What Must Happen First")
    add_body("To safely commit to the November 30, 2026 resubmittal target without risking project delay, the following prerequisites must be executed in strict sequence:")
    add_bullet("Sundial and Callaway land development management must immediately conduct a pre-consultation with Odette Marchetti (Principal Planner, Comprehensive Planning) to verify whether complying with Title 30 street tree standards (adding 150 trees) can be cleared administratively at staff level as a code-compliance correction, or whether it formally triggers review ahead of the Enterprise TAB meeting scheduled for November 18, 2026.", "1. Comprehensive Planning Pre-Consultation (By Nov 6): ")
    add_bullet("Bea Cortland, PLA (Ocotillo Landscape Studio) must finalize the revised landscape sheets (L-1 plant schedule, L-2 street frontage table and plan graphics reflecting 208 street trees) and revise the Irrigation Demand Worksheet and water budget (reconciling to 4.20 ac-ft/yr). Deliverable due to Sundial by November 4, 2026.", "2. Landscape Sheet & Water Budget Finalization (By Nov 4): ")
    add_bullet("Sundial PM (Max Braddock) must draft the formal response for comment L-4 on the comment response log, confirming incorporation of the 208-tree count and updated water calculations, and coordinate review across engineering disciplines.", "3. Comment Response Log & Internal Coordination (By Nov 13): ")
    add_bullet("Complete comprehensive internal QA/QC (per DSR_Ph3_QAQC_Checklist.xlsx) by November 22, 2026, allowing one full week for principal review, transmittal assembly, and final check before the November 30, 2026 counter submission to Dale Yeoman.", "4. QA/QC and Transmittal Assembly (By Nov 22): ")
    add_bullet("Resolve remaining tracker items: plotting Schedule B exceptions from preliminary title report SBT-2026-04188 (effective 07/01/2026, current through 01/01/2027), re-verifying utility capacity confirmations, confirming Callaway's authorized signatory for the Owner's Certificate (M-5), and confirming RFCD detention allocation on Sheet C-9.", "5. Supporting Tracker Clearance (By Nov 13): ")

    # Sign-off
    doc.add_paragraph().paragraph_format.space_after = Pt(12)
    p_sign = doc.add_paragraph()
    p_sign.paragraph_format.space_before = Pt(12)
    p_sign.paragraph_format.keep_with_next = True
    r_sign = p_sign.add_run("Submitted by:\n\n\n_____________________________________\nMax Braddock, Project Manager\nSundial Engineering & Survey")
    r_sign.font.name = 'Arial'
    r_sign.font.size = Pt(10.5)
    r_sign.font.color.rgb = RGBColor(51, 51, 51)

    os.makedirs('output', exist_ok=True)
    doc_path = 'output/Callaway_memo_10312026.docx'
    doc.save(doc_path)
    print(f"Saved docx to {doc_path}")

create_callaway_memo()
