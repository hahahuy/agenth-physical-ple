I have completed the technical disposition and authorization for the Ocotillo desert-fire case (CFDME-2025-041) prior to Mulshi initiating a fourth solve attempt. The signed Word technical note has been successfully generated and saved to the required deliverable path:

`/filesystem/CFDME-2025-041_transient_solve_disposition_revA.docx`

### Summary of Deliverable & Key Results

1. **Third Steady-Solve Attempt Evaluation & Plume Physics**:
   - **Residual Plateau**: During iterations 400 to 800, velocity residuals ($U_x$ initial residual) plateaued in the band $3.00 \times 10^{-4}$ to $8.00 \times 10^{-4}$, and pressure ($p$ initial residual) plateaued in the band $2.00 \times 10^{-5}$ to $3.00 \times 10^{-5}$.
   - **Plume Frequency & Period**: Per the empirical Cetegen–Ahmed relationship ($f = 1.5 \cdot D^{-1/2}$ for $D = 3.00\text{ m}$), the theoretical puffing frequency is $0.87\text{ Hz}$ and the period is $1.15\text{ s}$ (exact: $0.87\text{ Hz}$ / $1.15\text{ s}$).
   - **Run Observations**: Centreline temperature and vertical velocity probes at probe 0 ($x = 1.50\text{ m}, z = 8.00\text{ m}$) oscillated at a matching period of $\sim 1.15\text{ s}$ ($40.00\text{ K}$ peak-to-peak on $T$, $2.40\text{ m/s}$ on $U_z$).
   - **Agreement**: **100.00% agreement** ($0.00\%$ deviation) between observed and theoretical periods.
   - **Existence of Steady Solution**: **None.** Unsteady buoyant fire plumes are oscillatory flows exhibiting periodic necking and shedding; no time-invariant steady fixed point exists. Attempt 3's residual plateau represents a numerical limit cycle in the buoyancy-density feedback loop.
   - **Setup Conformance**: Non-conforming. Mulshi incorrectly applied a steady RANS/SIMPLE solver (`fireFoam` in steady mode with $k\text{-}\epsilon$) and inherited its time-control block from a Dry Wash Aerospace (CFDME-2024-018) aerodynamics template, violating CFDME Modeling Standards Fire rev 4 (§3.6).

2. **Authorized Transient Run Specifications & Time-Control Block**:
   - **Time-Control Block**: Governed by firm reference transient controlDict (`fireFoam_transient_controlDict.txt`) and Modeling Standards rev 4 (§4):
     - `application fireFoam;` | `startFrom latestTime;` | `startTime 0.00 s;` | `stopAt endTime;` | `endTime 60.00 s;`
     - `deltaT 0.0010 s;` | `adjustTimeStep yes;` | `maxCo 0.90;` | `maxDeltaT 0.0100 s;`
     - `writeControl adjustableRunTime;` | `writeInterval 0.0462 s;` (largest interval capturing $\ge 25$ samples per puffing period)
     - `purgeWrite 0;` | `writeFormat ascii;` | `writePrecision 8;` | `writeCompression off;` | `timeFormat general;` | `runTimeModifiable true;`
   - **Comparative Summary (Authorized vs. Mulshi Delivered)**: Delivered setup used `adjustTimeStep no`, `writeControl timeStep`, iteration-based `endTime 2000.00`, fixed $\Delta t = 0.0100\text{ s}$, and write interval `100.00` iterations.
   - **Mesh & Verification**: Ran on the **Fine grid** (~11.2M cells, specifically 11,196,000 cells / 11,214,862 points). Verification covers mesh quality metrics, Plume resolution index $D^*/dx = 7.50$ (within required band 5.00–10.00), and Pope resolved-TKE fraction $84.00\%$ (exceeding $80.00\%$ minimum). Verification does *not* cover steady residual convergence (invalid for LES) or production transient statistical convergence.
   - **Carried-Forward Elements**: Geometry (`OAS-WUI-01_revC`), thermophysical properties, reacting mixture with $\text{C}_7\text{H}_{16}$ n-heptane surrogate ($\Delta H_c = 4.463 \times 10^7\text{ J/kg}$), LES turbulence model, EDC combustion, and fvDOM radiation (32 rays). Inlet settings: ABL velocity inlet for matrix wind speeds ($5.00, 8.00, 12.00\text{ m/s}$ at 20.00 ft ref height), directions ($240.00^\circ, 270.00^\circ$), ambient temperatures ($35.00\text{--}42.00\,^\circ\text{C}$ / $308.15\text{--}315.15\text{ K}$), relative humidity ($10.00\text{--}25.00\%$), and fire HRR ($30.10\text{ MW}$).

3. **Cost & Wall-Clock Projections (Firm Basis)**:
   - **Projection Basis**: Linear scaling in simulated physical time established from the Fine grid study run of record ($t = 40.00\text{ s}$ reached in $5\text{h } 45\text{m}$ wall clock across 64 cores).
   - **One Authorized Case ($60.00\text{ s}$ simulated)**: **8h 37m** (517.50 minutes).
   - **Full Matrix (6 cases in SOW §3.1)**: **51h 42m** (3,105.00 minutes).
   - **Courant Implications**: Mean Courant $0.47$, max Courant $0.90$ (limit $0.90$), average $\Delta t = 0.0022\text{ s}$ imply stable adaptive execution. If violated by severe thermal buoyancy spikes, wall clock per simulated second increases, making the projection a lower bound.
   - **Attempt 3 Comparison & Usability**: Attempt 3 consumed **6h 41m 00s** (424.30 CPU-hours, 800 steady iterations). **0.00%** of attempt 3 is usable downstream; RANS limit-cycle fields cannot initialize LES.

4. **Document Formatting & Stamp Block**:
   - Formatted as a professional Word technical note with firm letterhead, dated **10/10/2025**, complete with SI units, simulated times to two decimals, wall clock in hours and minutes, frequencies/periods to two decimals, and write interval to four decimal places.
   - Includes full engineering review/stamp block (Renata Ellsworth, CFD Engineer; Marguerite Falk, PE, Technical Director & Reviewing Engineer, AZ PE #42798; Gordon Selby, PE, Principal Engineer, AZ PE #48213) and firm stamp boundary language explicitly separating thermal CFD analysis from fire-resistance rating certification.