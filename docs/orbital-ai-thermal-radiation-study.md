# Megawatt orbital AI computing
## Radiator sizing, radiation evidence and a reproducible scheduling experiment
**Technical study • 2 December 2026**

At 1 MW of continuous waste heat and a mean radiator surface temperature of 320 K, a two-sided panel at 550 km needs **1,195 m² of physical planform** in an ideal terminator orbit and **1,715 m²** at local noon in the inclined-orbit case below. The same inclined orbit needs **1,330 m² on an energy-average basis**, provided a buffer can absorb and later release the heat imbalance. These calculated figures permit a design decision: comparing policies at 1,330 m² makes thermal storage and scheduling matter. Giving every policy 1,715 m² removes much of the trade-off.

The radiation evidence presents a different constraint. Published accelerator tests supply event cross sections under particular irradiation conditions. Only some events are undetected, affect a live value, escape software checks and change a delivered answer. A credible project should estimate each transition and report how much the scheduling result depends on the least certain one. The strongest first experiment is **whether to consume the remaining thermal headroom checking an inference now, or defer the tile until the particle flux falls**, with a deadline and a finite PCM recharge opportunity.

### Scope and evidence
This study uses public primary literature and agency engineering reports available by the date above. The principal contemporary evidence comprises 2023–26 publications, including preprints. Older documents are retained when they contain original flight data, component tests, qualification results or the model verification case. Industry mission pages establish operator-reported milestones. A vendor thermal study is a design comparison. None of these sources supplies sustained MW AI flight telemetry. Calculations below use stated assumptions. Experimental gates are proposed acceptance criteria. No orbital scheduler performance, AP9 replay, or RAM benchmark is presented as a completed measurement.

## 1. The thermal balance and its engineering limits

Let A be physical planform and evaluate each unobstructed face k separately. With an isothermal gray longwave emitter, negligible deep-space background, diffuse terrestrial radiance and positive rejection outwards:

**Qnet/A = Σₖ [εₖσTₖ⁴ − αₖ S v μₖ − αₖ a S Gₖ − εₖ Iₑ Fₖ].**

Here σ = 5.670374419 × 10⁻⁸ W m⁻² K⁻⁴, S = 1,361 W/m² at nominal Earth–Sun distance, μₖ = max(0,nₖ·s), v is solar visibility, a = 0.30 is a uniform Lambertian albedo, Iₑ = 239 W/m² is the assumed terrestrial longwave exitance, and Fₖ is the projected Earth disk view factor. Gₖ = (1/π) ∫visible Earth max(0,nₖ·u) max(0,n_ground·s) dΩ. The second cosine selects and weights illuminated ground. Outgoing emission applies to both the Earth and the sky directions. Earth IR is already subtracted once. Internal transport can use forced convection, conduction and boiling. Vacuum sets the external boundary. Earth IR/albedo vary geographically and seasonally. NASA’s thermal guide and AFRL’s inclination/beta environmental tables are the engineering references [1,2].

**Geometry used in the calculation.** Both cases have circular altitude 550 km, Earth radius 6,371 km, a fixed local-horizontal panel with radial face normals, ε = 0.85 and solar α = 0.15 on each face. There is no mutual shading, self-heating or degradation. F_nadir = (6371/6921)² = 0.84738, F_zenith = 0. In an ideal β = 90° terminator orbit the Sun is continuously edge-on, yet the visible crescent of illuminated terrain gives G_nadir = 0.02519. For an illustrative 53° inclined LEO at β = 0°, local noon gives G_nadir = 0.84179 and midnight gives zero. Inclination does not specify β: epoch and orbit plane are necessary. The two-sided absorbed loads are respectively **173.69, 427.85 and 172.14 W per m² of planform**. At noon these comprise 204.15 W/m² direct sunlight, 51.55 W/m² albedo and 172.14 W/m² Earth IR. At the terminator albedo contributes 1.54 W/m². For a real bus replace the uniform Earth with spatial radiance, add mutual radiative exchange, shadowing and conductive paths, and integrate local surface temperatures [1,2].

| Radiating surface | Ideal dawn–dusk, m²/MW | Inclined local noon, m²/MW | Inclined midnight, m²/MW |
|---|---:|---:|---:|
| 300 K / 26.9 °C | 1,647 | 2,833 | 1,643 |
| 320 K / 46.9 °C | 1,195 | 1,715 | 1,192 |
| 340 K / 66.9 °C | 897 | 1,162 | 896 |
| 360 K / 86.9 °C | 692 | 839 | 691 |

Multiply area by 0.1 for 100 kW or by 2 for 2 MW. Emitting surface area is twice each entry; folded area and panel support geometry are separate. At 320 K the three net capacities are 837.10, 582.94 and 838.64 W/m². Blocking one face requires recomputing its terms. An unobstructed zenith-only radiator at noon, for example, rejects 505.39 − 204.15 = 301.24 W/m², requiring about 3,320 m²/MW.

**Orbital cycle.** With μ_Earth = 398600.44 km³/s² the period is 95.50 min. Cylindrical umbra vanishes at |β| ≥ asin(R/r) = 67.00°; at β = 0 eclipse lasts 35.55 min. Set c = cos β cos u for argument u from local noon. Direct illumination exists when c ≥ −√(1−F_nadir). Integrating 2,880 equal orbit samples with a Lambertian disk at 320 K gives:

| β | Sunlit fraction | Mean absorbed W/m² | Mean-balance m²/MW | Instantaneous worst m²/MW |
|---|---:|---:|---:|---:|
| 0° | 0.627 | 258.73 | 1,330 | 1,715 |
| 65° | 0.875 | 223.66 | 1,270 | 1,369 |
| 75° | 1.000 | 210.25 | 1,249 | 1,295 |
| 90° | 1.000 | 173.69 | 1,195 | 1,195 |

For numerical reproduction integrate u_disk = sin²θ from 0 to F_nadir with Gauss–Legendre quadrature. For each ray θ from nadir, distance to ground ℓ = r cosθ − √(R²−r²sin²θ). Ground normal components parallel and perpendicular to the local radial axis are (r−ℓ cosθ)/R and ℓ sinθ/R. Average max(0,n_ground·s) over azimuth, then integrate over u_disk. The orbit-mean table used 48 polar nodes and 160 azimuths. Peak cases used 100 and 720. At high β a different panel attitude could face the Sun continuously. Real dawn–dusk SSO needs a seasonal calculation. A relevant actual mission is Sentinel-1, with nominal 693 km and 18:00 ascending node [31].

**Mass and temperature wall.** Define μ_A in kg per m² of physical planform. Specific panel mass = 1,000 μ_A/q_net kg/kW. At 320 K and an assumed 5 kg/m², this is **5.97 kg/kW at the terminator and 8.58 kg/kW at inclined noon**, or 5.97–8.58 tonnes/MW before pumps, manifolds, fluid, hinges, armor and spares. At 10 kg/m² the numbers double. For a declared panel budget of 6 kg/kW and μ_A = 5 kg/m², required rejection is 833.33 W/m²: the 320 K ideal terminator case barely passes and local noon fails. A 1,000 m² deployment cap at 320 K handles 837 kW or 583 kW respectively. A 1 MW net load and that cap need about 332 K or 349 K respectively by inversion of the equation. There is no universal kg/kW cliff. A mission’s allowable deployed area, delivered mass and chip-to-panel temperature drop define an exact conditional boundary. Redwire’s 2026 design study quotes about 250 W/m² for its panel comparison; confirm the area convention and operating conditions before using that figure [3].

The hot-side condition is Tj ≥ Tpanel + Qchip Rj→fluid + ΔTtransport + ΔTfin. At an illustrative 85 °C junction ceiling, 320 K mean panel and 10 K reserved for loop and fin drops, an accelerator dissipating 1,000 W has at most **0.0282 K/W** junction-to-fluid resistance. A 360 K panel is already hotter than that assumed junction limit. A heat pump can raise rejection temperature at the cost of compressor electricity and additional radiator load. H100 SXM-class and HGX B200 GPU sizing points are roughly 700 W and up to 1,000 W respectively, configuration dependent [11,52]. One thousand 1 kW GPUs alone consume 1 MW; add hosts, HBM where not already in the module rating, switches, converters and pumps once each. At the same wall power a more efficient ASIC delivers more operations; its waste-heat surface requirement follows watts and temperature. At a fixed workload it can reduce the watts.

### Thermal architecture comparison

| Architecture | Strongest evidence | Implication at 100 kW–1 MW |
|---|---|---|
| Pumped loops with deployed panels | ISS external ammonia system rated up to 70 kW. The AMS-02 tracker demonstrated pumped **two-phase CO₂** for a roughly 140 W load [4,5]. | Separate precedents for large external panels and two-phase operation. Vaporization reduces mass flow via Q = ṁΔh. At an assumed usable 150 kJ/kg, 1 MW requires 6.67 kg/s. Check parallel-channel instability, dryout, startup after eclipse, accumulator volume, leak isolation and parasitic power. Neither mission qualified a MW deployable two-phase system. |
| Titanium/water pipes and graphite or carbon–carbon panels | NASA reports intermediate-temperature composite assemblies around 400 K. A 500–600 K, 2–3 kg/m² target concerns future high-temperature radiators. An older woven C–C prototype measured under 1.5 kg/m² on its two-sided emitting-area convention [6,7]. | Map each published mass to planform before comparing. Two emitting m² per planform m² converts 1.5 to 3 kg/m² under that convention. Component values exclude deployment. Check capillary transport, startup/freezing, radiator fin efficiency, face-to-pipe bonds and segmentation. |
| Liquid-droplet radiator | A ground experiment measured a 2,300-stream silicone-oil sheet. A 2025 experiment measured radiative transfer from individual droplets [8,9]. | Net radiated power depends on sheet optical depth and mutual irradiation. Model emitter/collector mass, recapture, fluid vapor pressure, acceleration, contamination and losses. For illustrative 5 kg/s flow, 1 part per million unrecovered costs 158 kg/year. A continuously operating MW collector is unverified here. |
| PCM buffer | NASA’s IceCube instrument flew three paraffin mini-packs. Flight temperatures tracked the 18 °C transition during a particular duty cycle [10]. | With assumed useful latent heat 200 kJ/kg, a 100 kW deficit for 10 min needs 300 kg active material; 1 MW for 10 min needs 3,000 kg. Add enclosure, fins, expansion allowance and incomplete use. Reject the stored energy before the next demanding interval. Eclipse can cool the radiator while restricting battery-powered compute. |

## 2. From particle flux to bad answers

An **SEU** changes stored state. A single particle can upset several physical cells (MCU); an **MBU** places multiple errors in one logical word, depending on the mapping and interleave. A **SEFI** interrupts function. A **SEL** produces a parasitic high-current state that can damage hardware and needs current protection and power isolation. **TID** integrates absorbed ionizing energy over time, in rad(Si) or Gy(Si), with 100 rad = 1 Gy. Only a wrong output delivered without a flag is application SDC. Scrubbing, ECC counters, resets, and output checks observe different populations [12–16,19].

| Evidence class | Quantitative result | Correct use |
|---|---|---|
| Flight, commercial memory | NASA SAMPEX, 580 × 640 km and 82°, recorded 4.21 × 10⁻⁶ upsets/bit/day in Hitachi 256-kbit SRAM. No MBUs or SELs recorded in that sample [16]. | Historical flight benchmark for the named memory. No denominator transfer to HBM. |
| Flight, multiple-bit contrast | NASA CRUX on APEX, 362 × 2,544 km and 70°, observed about 50 same-byte double-bit events in the Hitachi 1-Mbit device population over nearly 300 days, mostly in the SAA. Micron 256-kbit devices gave one double and one triple [16]. | Roughly 0.17 double-bit events/day across the observed Hitachi population. This eccentric orbit samples a different environment. |
| FinFET beam test | Jetson Orin NX, 7 nm, 480 MeV protons. At 15 W, SoC SEU cross section 3.90 × 10⁻⁹ cm² (reported interval 2.44–5.90 × 10⁻⁹), SEFI 1.59 × 10⁻⁹ cm². Fluence 5.65 × 10⁹ protons/cm² [13, Tables II–III]. | Raw-event anchor for that mode and beam. Power-mode differences can affect what the workload exercises. |
| AI accelerator beam and projection | Trillium v6e, 67 MeV incident beam, degraded and broadened at the die. Appendix reports 203 HBM UECCs at ~44 rad/event, ~2 × 10⁻⁹ cm²/chip. One run had 84 unflagged mismatches, estimated ~8.3 × 10⁻¹⁰ cm²/HBM assembly. System-interrupt estimate ~2 × 10⁻¹¹ cm²/chip [12, §4.3]. | A rare direct SDC-related anchor. UECC ≠ physical MBU count. Firmware threshold suppressed reliable correctable counts. Single-run mismatch cross section is uncertain. |
| TID and derived event rate | Google assumed ~10 mm Al equivalent, ~150 rad(Si)/year or 0.75 krad(Si)/5 years. HBM stress irregularities appeared after 2 krad(Si); other tests operated to 15 krad(Si) on one chip. Its rounded UECC conversion gives ~3 events/chip-year in that scenario [12, §2.3]. | Accelerator tolerance, spacecraft shielding and orbit exposure are three distinct inputs. A monoenergetic dose-to-event conversion does not substitute for a spectrum fold. |
| AI ASIC, beam-informed environment model | NASA’s SAKURA-I report predicts 0.179–0.240 SEFIs per accelerator over seven years for 800 km, 98.6°, solar maximum/minimum respectively. Worst five-minute rates reach 3.19–3.20 × 10⁻⁷ s⁻¹ [14, Tables 10–12]. | Equivalent mission average ~0.026–0.034 SEFIs/year. Worst-window rates are conditional. Do not extrapolate them over the mission. |
| Radiation-hardened processor | GR740 vendor qualification: 300 krad(Si), zero SEL observed to effective LET 125 MeV·cm²/mg at elevated temperature and maximum supply; predicted heavy-ion functional error rate 2.09 × 10⁻⁶/device/day at 700 km, 98.7°. Average proton functional cross section ~1.61 × 10⁻¹² cm²/device over 10–62 MeV [15]. | Reference a protected control plane. Count internal corrected errors separately and include the proton contribution when estimating total functional failures. |
| GAAFET and data-center GPU bounds | 2024 research simulated a 3 nm nanosheet 6T SRAM cell in TCAD. Starcloud reports flying an H100 in November 2025 and running models [18,38]. | Neither establishes H100, B200 or a complete GAAFET accelerator’s SAA-conditioned MBU/SEL/SDC rate. No public matched spectrum, lot, shield and workload dataset establishing those rates was identified. |

**Rate calculation.** For event class j, λⱼ(t) = Σ_species ∫ Φ_die(E,t) σⱼ(E,state) dE. For heavy ions integrate differential LET flux against σⱼ(LET), with consistent angular conventions. When Φ is omnidirectional differential flux use cm⁻² s⁻¹ MeV⁻¹; do not multiply by 4π a second time. For cross section per bit multiply by exposed bit count, once. Integrate λ over each pass for expected event count, with P(≥1) = 1−exp(−∫λdt) for conditionally Poisson arrivals. If zero SELs are observed over fluence F, the one-sided 95% Poisson upper bound is 2.996/F cm² at that test condition. Without fluence and bias a zero-event statement supplies no numerical flight-rate bound [13,15,19].

A NASA 2025 modeling study provides a separate dose-depth anchor: at 2.54 mm Al in a solid-sphere model, solar maximum, 95% confidence, it reports 2.47 krad(Si)/year at 550 km and 6° and 5.57 krad(Si)/year at 800 km and 98° [53]. Neither value can be assigned unchanged to 550 km and 53°; both the orbit and shielding differ from Google’s TPU scenario. The result also explains why process technology alone cannot specify a dose rate.

TID requires energy deposition per mass after transport through shielding. Use dose-depth curves for 2, 5 and 10 mm Al-equivalent cases, with geometry and material (Si) recorded. A 10 mm planar Al layer at 2,700 kg/m³ is 27 kg/m² of enclosed surface, so shield a compact electronics vault rather than applying that mass to radiator area. AP9/AE9 describes trapped protons/electrons. Obtain separate GCR/solar-particle spectra and geomagnetic cutoffs before folding heavy-ion LET, treating the SAA as only one contributor. The Flying Laptop flight study covering August 2017–May 2024 found an inverse solar-activity relationship consistent with GCR predominance for its SRAM. A solar storm and an ordinary trapped-proton pass merit distinct scenarios [17,28,29]. A soft-error scheduler cannot halt accumulated dose by pausing work.

**Fault-tolerance costs.** Three independent copies and a voter require about 3 MW of compute for a 1 MW computation at unchanged throughput, plus voter/communications power. At 320 K this increases ideal-terminator planform from 1,195 to 3,584 m², or inclined-noon planform from 1,715 to 5,146 m², before overhead. At fixed 1 MW the ideal throughput ceiling is one third. Shared thermal, power, memory and voter failures further weaken the independence assumption. Use TMR as a normalized baseline or locally for critical control.

For GEMM C=AB, compare C·1 with A(B·1) and 1ᵀC with (1ᵀA)B using higher-precision checksums and magnitude-aware tolerances. Paired errors can cancel. A corrupted operand used both to compute and verify C can pass. Protect persistent weights/metadata with an independent reference or checksum. Recompute a flagged tile and include verification cost. Across attention, softmax is nonlinear. Check each product, row normalization and finite values, or implement a validated attention-specific scheme. PPoPP 2025 ATTNChecker measured 7% average training overhead on four LLMs and caught the tested extreme errors. Flash-ABFT reported 5.3% area and <1.9% energy overhead for a proposed accelerator implementation. Neither percentage is a generic GPU energy tariff [20,21].

FP16 uses 5 exponent bits and 10 fraction bits; BF16 uses 8 and 7. Include sign, upper fractions, exponent, scale factors, attention scores, cached K/V, normalization and optimizer state as separate injection strata. ALBERTA evaluated selective transformer resilience; a 2026 preprint measured bit-position sensitivity across 16 workloads [22,23]. A software-only implementation can duplicate compact metadata or store independent checksums for exponent bit planes, charging memory traffic and measuring undetected collisions. Bit-plane checks of stored tensors offer no automatic protection inside a tensor core. Compare each precision to its own clean output and require an application-quality floor across precisions. Training requires gradient and optimizer-state checks with rollback to an independently validated checkpoint.

## 3. Build target and experimental protocol

**Research question.** At fixed power, deployable mass and deadlines, does a forecast of both particle hazard and remaining recoverable heat storage yield more correct, on-time work per joule than the strongest single-signal controller, once checking and replay consume time and generate heat? This is narrower than orbital thermal scheduling. Hot AI in Cold Space already studies migration based on coolant state and absorbed radiant heat. Equinox schedules against energy, temperature and queues. Published satellite scheduling work jointly chooses fault-tolerance and dispatch strategies. TR-ABFT implements software-scheduled tile checks for spaceborne inference. An IEEE thermal framework already includes environmental loading, coatings, eclipses and scheduling [24–27,48]. The proposed contribution is an open, falsifiable comparison at their intersection. Priority beyond the reviewed literature remains unproven.

**State and dynamics.** Use junction, coolant and radiator nodes with positive conductances. For each node Cᵢ dTᵢ/dt = Pᵢ + ΣⱼKᵢⱼ(Tⱼ−Tᵢ) − Qexternal,ᵢ. Attach PCM to the coolant with finite conductance. Integrate enthalpy, with T held at melt temperature through the latent interval and sensible slopes outside it. Include battery charge/discharge losses, limits, panel shadowing, pump power, recovery from SEFI, and disabled-node states after SEL. Keep residual-risk upper bounds and an ordered queue with release times/deadlines. For a migration add transfer bytes/bandwidth, joules/byte, destination heat and lost work, with the same regional radiation trace for co-located tiles. Whole-node migration is optional after a single-node MVP establishes the result.

| Module | Inputs and output | Reproducibility check |
|---|---|---|
| Orbit and attitude | Python sgp4 with WGS-72 TLE constants, UTC epoch, TEME state; transform consistently to ITRS with pinned Earth orientation. Evaluate Sun vector, planet occultation, both panel normals and view factors. | Vallado/CelesTrak published verification vectors; independent validation against Sentinel-1A NORAD 39634 time-matched ESA POEORB in a common frame. Nominal 693 km, 18:00 ascending node. Also freeze a real operational shell TLE screened to 540–560 km and 52–54°. Use synthetic exact 550 km for controlled comparisons [30–32,51]. |
| Environment | Offline producer uses AFRL IRENE v1.58.001 AP9/AE9 with ephemeris input, mean and sampled scenarios. Import shielded spectra or response matrices, plus separately tagged GCR/SEP and dose-depth files from public models. | Retain model patch, run cards, seed, coordinates, time bin, spectral edges, material/depth, angular units and whether a value is differential or integral. Preserve release licenses. AFRL distribution includes sample input/output [28,29,49]. |
| Fault transfer | Optional C++17 or NumPy kernel for 128×128 GEMM and a small attention head. Inject into one bit, multiple bits within or across words, shared operands, gradients, checksums and control separately. | Record masked, corrected, detected/replayed, fatal and wrong-accepted outcomes. Estimate a conditional transfer matrix by stratum. Single-energy beam results define sensitivity scenarios with low/central/high extrapolation, not a fabricated full spectrum [12–15,19–23]. |
| Event engine | Python heap with integer timestamps, indexed blocks of CSV/NPZ. Events include job release/completion, eclipse edges, flux transitions, melt/depletion, thermal cap, upset, retry, checkpoint and power cycle. | Split integrator at state transitions; compare 10/5/1-second steps. Model large loads as profiled identical tiles with sparse per-event state. Separate profiled costs from target-device priors. |
| Controller | Every 30 s compare run, ABFT+run, protect selected state, reduce precision, throttle, or defer; enumerate actions over a rolling 10-minute horizon. | Optimize expected correct on-time reference work subject to battery reserve, junction ceiling, PCM recovery and a per-job residual-risk budget. Forecasts can use orbit geometry and climatology available at decision time. Use a future-knowing oracle only as an upper bound. |

**Real inputs and verification.** A captured public Sentinel-1A element record at epoch 2026 day 287.31293091 has 98.1590° inclination, 292.9708° RAAN and mean motion 14.59837918 rev/day, giving a direct period cross-check of **98.641 min** [51]. Compare full SGP4 positions to contemporary POEORB and publish radial, along-track and cross-track errors by age; do not silently force an exact altitude. For radiation validation first reproduce the IRENE sample output for the identical run cards; then compare the predicted SAA footprint with AFRL’s published >16 MeV POES profile and time/energy/altitude-matched NOAA SEM-2 data. Directional telescope counts need response, angular and energy matching before absolute comparison. A useful independent 550 km reference is the published AP9/AP8 comparison with BeppoSAX particle-monitor data [28,33,34,50]. Archive time-resolved flux, not just mission average. Report the nominal-orbit and validation-mission results separately.

**Memory budget.** One 24-hour chunk at 10-second intervals × 48 energy bins × two species × four bytes = 3.32 MB. Allocate ≤64 MB for spectra/chunk transforms, 32 MB for kernels, 32 MB for the queue and profiles, and 128 MB for runtime/BLAS; stream results to disk. Use one BLAS thread, independent Monte Carlo seeds processed sequentially and no GPU framework or full LLM. Run the radiation generator separately or import its exported tables. Acceptance is measured peak process-tree RSS <500,000,000 bytes, including native allocations, on a named CPU and OS. The estimate is a design budget.

**Experiment.** Pre-register four seven-day seasonal windows on each trace, paired random seeds, identical arrivals, radiators, batteries, risk priors and deadlines. Include constant-load inference, bursty deadline inference and checkpointed training microsteps. Use BF16 emulation with round-to-nearest-even and FP32 accumulators. Pin model/test vectors and noise-free quality. Inference SDC is a delivered wrong class/token or a prespecified logit deviation under deterministic decoding. A corrupt training step counts if committed outside a fixed gradient tolerance; report a separate downstream validation-loss criterion. Use independent gold outputs and a common reference workload FLOP count (FMA=2); no credit for replay/checksum FLOPs. Require equivalent useful output, or a low-precision policy wins merely by lowering quality.

**Baselines and ablations.** Fixed clock with platform ECC, always-on ABFT, thermal-only rolling controller, radiation-only rolling controller, SAA-polygon blackout and fixed-budget TMR. Include a strong separable baseline with two independently tuned controllers, identical actions and the more restrictive decision at each step. Match action availability and tuning effort. Test an oracle upper bound separately. Remove PCM, forecasts, exponent protection and replay cost one at a time. Vary radiator area, absorptivity, end-of-life emissivity, shielding, SAA threshold, correlated-upset fraction, detection coverage, bandwidth, workload slack and reset time. At the same time, test the null case of nearly continuous illumination, oversized radiator, and a weakly varying event rate. An adaptive policy should lose much of its advantage there.

| Metric | Exact accounting | Proposed falsification criterion on locked scenarios |
|---|---|---|
| Thermal violation fraction | Seconds with any powered junction above the declared limit divided by mission seconds. Publish peak excursion and time integral of excess temperature. | ≤0.1% and peak overshoot ≤2 K, e.g. for an explicitly assumed 358.15 K limit. |
| SDC per 10¹² useful FLOPs | Wrong-accepted outputs × 10¹² / reference FLOPs of delivered outputs. Include conditional injection coverage, sampling weights, absolute exposure and upper confidence bounds. | ≥2× lower than fixed ECC, with upper paired 95% rate-ratio bound <1. For zero observed ordinary events use upper rate ≈3/exposure. |
| Useful compute per energy per mass | Correct on-time reference FLOPs / (total bus joules × declared system kg). Include idle, pumps, checks, transfer and recovery. Publish FLOP/J and mass separately. | ≥10% above best feasible baseline with positive lower paired confidence bound at fixed mass. Do not claim whole-spacecraft efficiency from panel-only mass. |
| Deadline service through adverse windows | Correct on-time released jobs / released jobs, stratified into SAA only, eclipse only, both and neither. | ≥95% in each populated stratum. Give exposure and sample size; an absent eclipse in a high-β run is N/A. |
| Turnaround | P95 release-to-correct-commit seconds; report misses separately and include timeouts at the declared horizon in a survival analysis. | ≤1.10× the best feasible baseline’s P95 at the same queue and quality. |

Rare-event statistics can dominate the study. Stratify by flux bin and fault class, oversample injected faults, and reweight by physical exposure and conditional inclusion probability. Check against an unaccelerated run on a high-rate synthetic case. Bootstrap **whole paired passes or days**, not adjacent samples; collect more independent windows if intervals are wide. The 3/exposure zero-count shortcut applies to ordinary unweighted Poisson observations, not weighted importance samples. Report inconclusive intervals. Separate numerical validation from predictive validation. Proposed release gates: reference SGP4 vector agreement within 10 m, model-fixture agreement within 1% after bin matching, energy balance residual <0.5%, and <1% change in headline metrics under time-step refinement where denominators are stable. A live-TLE versus POEORB discrepancy has different origins from a propagator implementation error.

**Publication package.** Repository layout: configs/, src/orbit/, src/environment/, src/thermal/, src/faults/, src/policy/, fixtures/, runs/, analysis/. Supply a license for original code, CITATION.cff, locked dependencies, test data with redistribution terms, SHA-256 manifest, source epochs, units and processing dates, exact seeds, independent figures script and machine-readable uncertainty budget. One offline command should replay a short frozen benchmark. A separate documented command rebuilds authorized external inputs. Deposit the tagged version with Zenodo and link its version DOI to the paper. Report a negative result if the separable baseline matches the coupled policy or uncertain MBU priors reverse the ranking.

## 4. Public collaboration routes

Export-control status attaches to specific data, software and activities. An organization can have open research and controlled programs simultaneously. The public scientific and engineering material described here supports a benchmark that can be reviewed without proprietary flight design files. IRENE v1.58.001 explicitly states Distribution A/public release; check the separate license before repackaging model binaries or tables. US definitions of technical data and public domain are relevant to claims about ITAR [28,47]. These are technical feedback routes, with no implied affiliation or invitation.

| Organization, project or researchers | Best concrete request |
|---|---|
| University of Stuttgart Institute of Space Systems — Julia Zink, Christoph M. Nöldeke, Steffen Gaißer, Sabine Klinkner | Ask whether the simulated latitude/L-shell and solar-activity dependence agrees with Flying Laptop SRAM observations. Lead with one observed-versus-modeled figure and the orbit/shield caveat [17]. |
| ATTNChecker authors — Yuhang Liang, Xinyi Li, Jie Ren, Ang Li, Bo Fang, Jieyang Chen | Request critique of fault coverage, FP tolerances and whether the CPU reference misses failure classes of fused attention. Attach an independently reproducible masked-error example [20]. |
| NASA NEPP/NTRS SAKURA-I test authors, IEEE NPSS Radiation Effects Committee / NSREC | Ask for review of the cross-section-to-SEFI calculation against Table 12. The published dataset gives reviewers a common target [14,41]. |
| ESA Φ-lab / Φsat-2 partners, including Ubotica and KP Labs; ESA OPS-SAT Space Lab | Request a realistic onboard inference deadline distribution or public workload proxy. Original OPS-SAT deorbited in May 2024. Use the successor lab’s public routes; its stated consortium eligibility can require an ESA-member/EU/Canadian participant [35–37]. |
| CU Boulder AVS Lab / Hanspeter Schaub, open-source Basilisk | Submit an orbit-frame or thermal boundary-condition verification example through the project’s normal contribution route [40]. |
| AIAA SciTech Space Operations and Support TC; IEEE NPSS Radiation Effects Committee | Submit methods and repeatable tests through the relevant public call. A conference submission and a flight experiment have different participation conditions [41,42]. |
| Google Research Project Suncatcher; Starcloud (formerly Lumen Orbit); Axiom Space / Spacebilt | Ask about publicly disclosable observable definitions: UECC vs silent mismatch, duty cycle or retry accounting. Google published beam tests; Starcloud reports an H100 flight; Axiom reports an ISS data-center prototype. These milestones establish different things [12,38,39]. |
| ISRO Indian Space Science Data Centre / AstroSat Support Cell, IUCAA | Ask how to interpret public good-time intervals, orbit and SAA flags. Public data/software support: astrosathelp@iucaa.in. AstroSat’s orbit/instrument geometry must be matched in a dedicated replay [43]. |
| IN-SPACe, Ahmedabad | Use its public Digital Platform or technical-assistance/incubation route for introductions to an Indian payload or thermal group. Send a DOI, validation plot and a one-paragraph question [44]. |
| Pixxel, Bengaluru | Use General Enquiry to ask for a publishable hyperspectral tile size and deadline range to define an EO inference benchmark [45]. |
| Digantara, Bengaluru | Its SCOT mission works on space-based surveillance. Ask about a public observation-to-result latency scenario for an event-driven workload. Published mission material establishes domain relevance [46]. |

**Most productive first contact from India:** the AstroSat Support Cell for interpretation of public SAA intervals, followed by the Flying Laptop authors for the independent radiation check. They can assess a specific error in the model before any industrial collaborator is asked to share data.

## Primary sources and public project records

Bracketed numbers refer to the following original papers, reports, manuals, mission documentation or public participation pages.

1. [NASA Passive Thermal Control Engineering Guidebook, revision 5.1 (2024)](https://ntrs.nasa.gov/api/citations/20220006584/downloads/NASAPassiveThermalGuidebookv5%201Public.pdf?attachment=true#page=34)

2. [Small Satellite Thermal Modeling Guide](https://universitynanosat.org/downloads/resources/user-guides-and-technical-documents/thermal-modeling-guide.pdf#page=56)

3. [Redwire. Orbital Data Centers: Power and Thermal Study (2026), industry white paper](https://rdw.com/wp-content/uploads/2026/05/RDW26-053-ODC-Power-Thermal-Study-White-Paper-R11-Digital.pdf#page=7)

4. [NASA. International Space Station Active Thermal Control System overview](https://www.nasa.gov/pdf/473486main_iss_atcs_overview.pdf#page=6)

5. [NLR. AMS-02 Tracker Thermal Control Cooling System commissioning](https://reports.nlr.nl/server/api/core/bitstreams/36ac92b6-03ed-4eff-adbf-fb8bff0603f0/content#page=3)

6. [Production and Characterization of Additively Manufactured Radiator Panels With Integral Branching Heat Pipes for High-Temperature Heat Rejection - NASA Technical Reports Server (NTRS)](https://ntrs.nasa.gov/citations/20240009793)

7. [NASA. Lightweight woven carbon–carbon heat-pipe prototype, 2002 report](https://ntrs.nasa.gov/api/citations/20020082957/downloads/20020082957.pdf#page=20)

8. [Experimental test of liquid droplet radiator performance - NASA Technical Reports Server (NTRS)](https://ntrs.nasa.gov/citations/19880035457)

9. [Experimental study on the radiative heat transfer characteristics of individual droplets in space liquid droplet radiators](https://www.sciencedirect.com/science/article/pii/S135943112502126X)

10. [NASA. Thermal Assessment of Paraffin Phase Change Material mini-packs on IceCube](https://ntrs.nasa.gov/api/citations/20180004470/downloads/20180004470.pdf#page=1)

11. [HGX B200 PCF Summary | NVIDIA](https://images.nvidia.com/aem-dam/Solutions/documents/HGX-B200-PCF-Summary.pdf#page=1)

12. [Towards a future space-based, highly scalable AI infrastructure system design](https://services.google.com/fh/files/misc/suncatcher_paper.pdf#page=5)

13. [Proton Evaluation of Single Event Effects in the NVIDIA GPU Orin SoM (IOLTS 2024)](https://upcommons.upc.edu/bitstream/handle/2117/426407/IOLTS_2024_ORIN%20%281%29%20%281%29.pdf#page=1)

14. [EdgeCortix SAKURA-I Machine-Learning, PCIe Accelerator SEE Heavy Ion Test Report](https://ntrs.nasa.gov/api/citations/20240015800/downloads/Sakura_TestReport_LBNLv4_NASA-TM-Formatted.pdf#page=20)

15. [GR740 Radiation Summary](https://download.gaisler.com/products/gr740/doc/GR740-RADS-1-1-3_GR740_Radiation_Summary.pdf#page=8)

16. [Single Event Effect Flight Data Analysis of Multiple NASA Spacecraft and Experiments; Implications to Spacecraft Electrical Designs](https://nepp.nasa.gov/DocUploads/F077ADF5-6491-45DA-AE3904DA8D0C36A1/chris.pdf#page=6)

17. [Analysing single event upsets in low Earth orbit considering the geomagnetic field - Research Portal - Universität Stuttgart](https://fis.uni-stuttgart.de/converis/portal/detail/Publication/56865545?lang=de_DE)

18. [Mitigation of Single Event Upset Effects in Nanosheet FET 6T SRAM Cell](https://scholarworks.gnu.ac.kr/item/b6d2bff1-2c34-4ce1-be7d-05fd4da0fa88)

19. [ECSS-E-HB-20-40A](https://ecss.nl/wp-content/uploads/2023/10/ECSS-E-HB-20-40A%2811October2023%29.pdf#page=28)

20. [ATTNChecker: Highly-Optimized Fault Tolerant Attention for Large Language Model Training](https://arxiv.org/abs/2410.11720)

21. [Custom Algorithm-based Fault Tolerance for Attention Layers in Transformers (Flash-ABFT)](https://ieeexplore.ieee.org/document/11235399/)

22. [ALBERTA: ALgorithm-Based Error Resilience in Transformer Architectures](https://ieeexplore.ieee.org/ielx7/8782664/9024218/10530530.pdf#page=1)

23. [From Bit-Position Sensitivity to Unequal Error Protection for DNN Inference Memory](https://arxiv.org/abs/2607.19623)

24. [Hot AI in Cold Space: Thermal-Crosstalk-Aware Scheduling for Sustainable Orbital AI Clusters](https://arxiv.org/abs/2606.26150)

25. [Equinox: Decentralized Scheduling for Hardware-Aware Orbital Intelligence](https://arxiv.org/abs/2604.19958)

26. [Multi-tree genetic programming for adaptive dynamic fault-tolerant task scheduling of satellite edge computing](https://www.sciencedirect.com/science/article/pii/S0167739X25003930)

27. [TR-ABFT: Tile-Resilient Fault Detection for Neural Processing Units](https://www.mdpi.com/2079-9292/15/12/2715)

28. [IRENE-AE9/AP9/SPM Downloads](https://www.vdl.afrl.af.mil/programs/ae9ap9/downloads.php)

29. [SPENVIS - Space Environment, Effects, and Education System](https://www.spenvis.eu/)

30. [CelesTrak: SGP4 Verification Tutorial](https://celestrak.org/software/tutorials/sgp4-verification.php)

31. [ESA. Sentinel-1 mission reference, SP-1322/1](https://sentinels.copernicus.eu/documents/247904/349449/S1_SP-1322_1.pdf#page=24)

32. [Index of /auxdata/orbits/Sentinel-1/POEORB/](https://step.esa.int/auxdata/orbits/Sentinel-1/POEORB/)

33. [Profiles across SAA at POES orbit, >16 MeV protons](https://www.vdl.afrl.af.mil/programs/ae9ap9/files/package/AP9_V1.50.001_Validation_Summary.pdf#page=21)

34. [POES/MetOp Space Environment Monitor | National Centers for Environmental Information (NCEI)](https://www.ncei.noaa.gov/products/poes-metop-space-environment-monitor)

35. [OPS-SAT Space Lab](https://opssat.esa.int/)

36. [ESA OPS-SAT Space Lab FAQ and eligibility](https://www.opssat.esa.int/faq)

37. [Phisat-2 LPS overview](https://lps25.esa.int/lps25-presentations/presentations/3210/_3210.pdf#page=3)

38. [Starcloud-1](https://www.starcloud.com/starcloud-1)

39. [2025 Year in Review](https://www.axiomspace.com/news/year-in-review-2025)

40. [GitHub - AVSLab/basilisk: Astrodynamics simulation framework · GitHub](https://github.com/AVSLab/basilisk)

41. [Nuclear & Plasma Sciences SocietyRadiation Effects (REC) - Nuclear & Plasma Sciences Society](https://ieee-npss.org/technical-committees/radiation-effects/)

42. [Call for Papers | AIAA SciTech Forum](https://scitech.aiaa.org/call-for-content/call-for-papers/)

43. [ISRO ISSDC. AstroSat archive support contacts](https://webapps.issdc.gov.in/astro_archive/archive/left.jsp?id=contactus.html)

44. [About Us > IN-SPACe - IN-SPACe](https://www.inspace.gov.in/inspace?id=inspace_about_inspace)

45. [Contact Pixxel | Hyperspectral Imaging Solutions](https://www.pixxel.space/contact)

46. [Digantara | Pioneering Space Intelligence, Surveillance & Data Infrastructures](https://www.digantara.co.in/mission)

47. [22 CFR § 120.33 - Technical data. | Electronic Code of Federal Regulations (e-CFR) | US Law | LII / Legal Information Institute](https://www.law.cornell.edu/cfr/text/22/120.33)

48. [Orbit-Aware Thermal Modeling and Design Optimization for Orbital Compute Nodes](https://ieeexplore.ieee.org/abstract/document/11711018/)

49. [IRENE: AE9/AP9/SPM Radiation Environment Model](https://www.vdl.afrl.af.mil/programs/ae9ap9/files/package/IRENE_Users_Guide.pdf#page=39)

50. [Trapped particle model comparison at 550 km and BeppoSAX validation](https://openaccess.inaf.it/bitstream/20.500.12386/36645/2/114443P.pdf#page=3)

51. [Find Sentinel-1A — NORAD 39634](https://satellitemap.space/sat/39634)

52. [NVIDIA HGX H200 and HGX H100 Datasheet](https://resources.nvidia.com/en-us-hopper-architecture/hpc-hgx-h100-hgx-h20)

53. [NASA. Space radiation environment and mission dose-depth calculations, NETS 2025, Fig. 10 and sections III–III.C](https://ntrs.nasa.gov/api/citations/20240014261/downloads/NuclearAndNatEnv_NETS2025_v04.pdf)

