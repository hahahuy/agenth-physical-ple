I have completed the technical note for Marguerite Falk, PE, settling Peer-Review Checklist Item 4 on the Ocotillo WUI project. The deliverable has been produced as a professional Word document at `/filesystem/CFDME-2025-041_resolution_note_revA.docx`.

### Summary of Deliverable & Key Findings

1. **Plume Resolution Index, Cell Size, and Length Scale:**
   - **Plume Resolution Index ($D^* / dx$):** Lands at **7.5** (exact: 7.52).
   - **Plume Length Scale ($D^*$):** Characteristic plume diameter is **3.76 m**, computed from the design fire heat release rate ($\dot{Q} = 30.1\text{ MW}$) using standard reference properties ($\rho_\infty = 1.204\text{ kg/m}^3$, $c_p = 1005\text{ J/(kg K)}$, $T_\infty = 293.15\text{ K}$, $g = 9.81\text{ m/s}^2$).
   - **Cell Size ($dx$):** **0.5 m** (fine-grid background cell size in the wildfire sub-domain and refinement zone).
   - **Band Compliance:** **Yes, met.** The firm's QA Verification Standard rev 3 §5.1 mandates a required band of **5 to 10**; 7.5 falls comfortably within this range.

2. **Resolution Acceptance Basis & Reviewer Decisions:**
   - **Acceptance Basis:** Rests on dual criteria (both of which are fully met):
     1. Plume resolution index $D^* / dx = 7.5$ (within the 5–10 band).
     2. Pope resolved-TKE fraction $k_{res} / (k_{res} + k_{sgs}) = \mathbf{84\%}$ on the plume axis (exceeding the $\ge 80\%$ minimum threshold per QA Verification Standard rev 3 §5.2).
   - **Reviewer Decisions Needed:** **None.** All numerical evidence is fully established, verified, and archived on the file server (`three_grid_study_outputs.txt`). The acceptance criteria are deterministic and compliant; no engineering judgment waivers or policy decisions are required from Marguerite.

3. **Resolved-Energy Figure Location & Site Ambient Conditions:**
   - **Probe Location:** **Yes**, the resolved-energy figure (84% resolved TKE) was taken strictly inside the region the index describes. The point probe was located on the plume axis at $z = 0.75 D^*$ above the source top surface within the buoyancy-dominated flow (sampled over 20 puffing cycles at $t \ge 8.0\text{ s}$ per Verification Standard §5.2).
   - **Ambient Values vs. Site Conditions:** The baseline $D^*$ formula uses standard reference ambient conditions ($T_\infty = 293.15\text{ K} [20^\circ\text{C}]$, $\rho_\infty = 1.204\text{ kg/m}^3$), whereas the Avra Valley WUI site design envelope specifies daytime summer temperatures of $35\text{--}42^\circ\text{C}$ ($308.15\text{--}315.15\text{ K}$).
   - **Impact of Site Conditions:** **Zero adverse impact.** Mathematically, at constant atmospheric pressure $P$, the product of density and absolute temperature ($\rho_\infty T_\infty = P/R$) is invariant to temperature. Evaluating $D^*$ at hot desert ambient temperatures yields the identical characteristic length scale ($D^* = 3.76\text{ m}$) and plume resolution index ($7.5$).

4. **Item Closure & Action Required:**
   - **Can the item close?** **Yes, immediately.**
   - **What settles it:** To resolve Checklist Item 4 and enable Marguerite to sign Phase 1 rev B, originating engineer Gordon Selby must migrate the verification summary data ($\dot{Q} = 30.1\text{ MW}$, $D^* = 3.76\text{ m}$, $dx = 0.5\text{ m}$, $D^*/dx = 7.5$, and Pope resolved-TKE fraction = $84\%$ with probe location and averaging window) from Appendix C directly into the body of Section 6 (Verification) of the Phase 1 Report rev B, ensuring compliance with QA Verification Standard rev 3 §3(c) and §6. No new runs or executive decisions are required.

### File Delivered
- `/filesystem/CFDME-2025-041_resolution_note_revA.docx`