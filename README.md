# Power-L-Meter

An open-source inductance (L), 4-wire Kelvin DC resistance (DCR), and high-current saturation (I<sub>sat</sub> up to ~20 A) analyzer built specifically for power electronics—for **\~473 EGP (around $9 USD)** in off-the-shelf components, calibrated with a single basic multimeter.


> **Status:** v1 Complete & Bench Verified. The `STM32F401` hardware, `2.80 MSPS` (`42 MHz` overclocked) DMA capture pipeline, `LM393` + `IR2110S` sub-µs hardware overcurrent cutoff, 4-wire Kelvin DCR stage, and Python desktop analyzer are built, oscilloscope-verified against a Siglent `SDS1104X-E`, and ready to use.

![Soldered Power-L-Meter Prototype](./Design-Logs/Schematics/Soldered_circuit.jpeg)
![Measured Inductance vs DC Bias Curve](./Design-Logs/Results/01_L_vs_I.png)

- **Design Logs, Schematics & Scope Captures:** [Design-Logs](https://github.com/AhmedH2O/Power-L-Meter/tree/main/Design-Logs)
- **Firmware & Python Desktop App (Setup + Usage Guide):**([Python_application](https://github.com/AhmedH2O/Power-L-Meter/tree/main/Scripts/Python_application) | [Stm32_firmware](https://github.com/AhmedH2O/Power-L-Meter/tree/main/Scripts/Stm32_firmware))
- **KiCad Schematic & 2-Layer PCB:** [Manufacturing-Files/Kicad](https://github.com/AhmedH2O/Power-L-Meter/tree/main/Manufacturing-Files/Kicad)
- **Beginner BOM & Local Alternatives (Egypt, ~455–473 EGP):** [bom-egypt.md](https://github.com/AhmedH2O/Power-L-Meter/blob/main/Manufacturing-Files/BOM/bom-egypt.md)

---

## Why I'm Building This

I was working on my graduation project in power electronics and needed a reliable way to test inductors. Unlike resistors or capacitors, inductors rarely come with datasheets or known specs, especially salvaged or locally sourced ones. Plenty of my previous power electronics attempts failed because of wrong inductor values, unknown saturation currents, or simply not being able to find the exact part I needed.

Winding your own inductors isn't very hard, but actually knowing the values of what you wound is the challenging part. That's why I decided to build my own inductance meter tailored specifically for power electronics.

---

## What It Can Do

### Hardware Capabilities
- **Inductance range (L<sub>0</sub>):** **~2 µH to 30 mH** (full saturation sweet spot: **5 µH – 6 mH**). Auto-drops test voltage to `5.5 V` below `~20 µH` for high ramp density, and stretches up to `2.6 ms` pulses at `~11.5 V` for multi-millihenry chokes.
- **High-current saturation (I<sub>sat</sub>):** Measures full saturation curves from **0.5 A to 17.5 A**, guarded on every pulse by an analog `LM393` + `IR2110S` cycle-by-cycle hardware latch that cuts off the MOSFET in under `~400 ns` at **`~19.1 A`**.
- **4-wire Kelvin DCR:** **~1 mΩ to 640 mΩ** precision range (`±0.27 mΩ` measured repeatability across five `20 ms` mains-cycle averages). Automatically handles reversed Sense leads, estimates `> 0.64 Ω` coils via V<sub>cap</sub>, and detects unplugged cables or missing 12 V power.
- **Fast capture & 1-meter calibration:** `STM32F401` `ADC1` overclocked to `42 MHz` (**`2.80 MSPS`**, `357 ns`/sample, `2048` samples/shot, toggleable to stock `21 MHz`). All 5%–10% resistor tolerances and op-amp offsets are calibrated out using one basic multimeter and stored permanently in STM32 Flash.
- **Low cost:** **\~473 EGP (around $9 USD)** on perfboard or **\~455 EGP (around $8.50 USD)** if ordering the KiCad PCB—see the full supplier-linked [Egypt BOM](https://github.com/AhmedH2O/Power-L-Meter/blob/main/Manufacturing-Files/bom/bom-egypt.md).

### Software & Simulation Workflow (`Scripts/Python_application`)
The single-file Python (`PySide6`) desktop app talks over 2-way USB CDC (`115200` baud) and turns a ~7-second capture into usable design data:

- **Clean DSP & Diagnostics:** Runs configurable discarded warm-up pulses (cleaning oxidized leads and stabilizing core remanence at +B<sub>r</sub>), ensemble-averages 5 shots, and applies median spike rejection + 2nd-order Savitzky-Golay analytical dI/dt with live capacitor-droop and loop-ESR compensation to plot **L<sub>diff</sub>(I)**, **L<sub>sec</sub>(I)**, **flux linkage Ψ(I)**, **stored energy E(I)**, **copper loss P<sub>cu</sub>(I)**, and **shot-to-shot residuals**.
- **LTspice Nonlinear Models:** Every capture exports `ltspice_model.txt` (plus a 1-click **Copy LTspice Model** button) containing a ready-to-paste `flux=table(x, ...)` expression and measured `Rser` so your LTspice converter simulations capture real core saturation instead of ideal constant L.
- **MATLAB / Simulink Lookup Tables:** Exports a 25-point `lut_25pt.csv` (`I_A`, `L_diff_uH`, `L_sec_uH`, `Psi_uWb`, `Energy_uJ`, `P_cu` at 25 °C & 100 °C) that drops straight into **Simscape Electrical Nonlinear Inductor** (*Tabulated magnetic flux vs. current*) or standard **1-D Lookup Table** blocks.
- **Built-in Nonlinear SMPS Calculator:** Evaluates **Buck**, **Boost**, and **Buck-Boost** operating points directly on the inductor's measured L<sub>diff</sub>(I) curve and hot DCR—iterating true bias-dependent ripple ΔI<sub>L</sub>, checking CCM/DCM mode, shading the operating ripple band onto L(I), and reporting **PASS / MARGINAL / FAIL**.
- **Organized Per-Test Output:** Every run creates its own timestamped folder containing `raw_capture.csv` (reloadable offline anytime), a printable **`report.html`** datasheet, 5 high-res PNG plots, `lut_25pt.csv`, and `ltspice_model.txt`.
### Measured Precision, Accuracy & Honest Trade-Offs
- **Repeatability (bench-measured):** **`0.16% – 0.34%`** back-to-back on L<sub>0</sub> (`0.16%` difference between `42 MHz` overclock and stock `21 MHz`), **`±0.03 A`** on hardware trip current, and **`±0.3 mΩ`** on 4-wire DCR (`0.19 mΩ/LSB`).
- **Absolute accuracy (1-DMM calibrated):** **±3% to ±5%** on L<sub>0</sub> and I<sub>sat</sub> and **±2% + 1–2 mΩ** on DCR—more than enough for power electronics (where commercial inductors carry ±10%–20% tolerances), verified directly against a Siglent `SDS1104X-E` oscilloscope.
- **Honest trade-offs vs. $5,500+ commercial DC-bias LCR rigs:** No AC frequency/Q/SRF or core-loss sweep, capped at `12 V` / `~19 A` unipolar pulses, precision 4-wire DCR tops out at `~0.64 Ω` (with a rough 2-wire fallback above that), and calibration accuracy depends on your multimeter. *(Full breakdown in the [Design Logs](https://github.com/AhmedH2O/Power-L-Meter/tree/main/Design-Logs#measured-precision-accuracy--honest-shortcomings).)*

---

## How It Works (v1)

For the full schematic breakdown, failed driver iterations, LTspice simulations, and oscilloscope verification, check the **[Design Logs](https://github.com/AhmedH2O/Power-L-Meter/tree/main/Design-Logs)**.

### 1. Inductance (L) and Saturation Current (I<sub>sat</sub>) (Pulse Test)
1. Charge the `4 mF` capacitor bank to a known voltage (V<sub>cap</sub>).
2. Apply a short, controlled pulse across the inductor from the capacitor bank and measure the current through a `0.111 Ω` shunt (`9 × 1 Ω` in parallel).
3. Sample the current ramp across the shunt via DMA during the pulse, and record V<sub>cap</sub> right before and right after the pulse.
4. While the core is unsaturated, current ramps up linearly according to V<sub>L</sub> = L * (di/dt). Subtracting the live capacitor droop and resistive voltage drops in the loop (shunt, MOSFET, cap bank ESR, clips, and inductor DCR) from V<sub>cap</sub> gives the real differential inductance curve L<sub>diff</sub>(I).
5. As current keeps rising and the core hits saturation, inductance drops and the current slope becomes steeper. Tracking where L<sub>diff</sub>(I) drops by 10%, 20%, 30%, and 50% from L<sub>0</sub> gives I<sub>sat</sub>, volt-second budget Ψ(I), and stored energy E(I).

### 2. DC Resistance (DCR) (Pre-Test)
Before the recorded saturation pulses, the meter holds the main MOSFET ON and injects a known ~210 mA DC current through the charging resistor bank, measuring the voltage directly across the inductor leads using separate 4-wire (Kelvin) sense clips so power-clip and wire resistance do not throw off milliohm readings. Each sense lead is amplified independently by a single `LM358` dual op-amp and subtracted in software across five `20 ms` (`50 Hz`) mains cycles—no specialty current-sense ICs or matched precision resistors needed. *(Full details in the [Design Logs](https://github.com/AhmedH2O/Power-L-Meter/tree/main/Design-Logs#6-4-wire-kelvin-dcr-stage-finalized-in-schematic).)*

---

## Hardware & Learning Material

I want to make this design accessible to anyone, anywhere, so it sticks to simple, widely available through-hole components. Any MCU with a fast ADC works fine here (this build uses an `STM32F401RCT6` Black Pill because it is cheap, fast, and has native USB).

- Full circuit walkthrough, component substitution notes, and LTspice simulations: **[Design Logs](https://github.com/AhmedH2O/Power-L-Meter/tree/main/Design-Logs)**
- Flashing, 1-multimeter calibration steps, and Python app documentation: **[Scripts/README.md](https://github.com/AhmedH2O/Power-L-Meter/tree/main/Scripts/Python_application)**
- Local sourcing & alternatives: **[Manufacturing-Files/bom/bom-egypt.md](https://github.com/AhmedH2O/Power-L-Meter/blob/main/Manufacturing-Files/BOM/bom-egypt.md)**

---

## Contributing & v2 Ideas

Contributions, PCB redesigns, and design critiques are always welcome—head over to **[Discussions](https://github.com/AhmedH2O/Power-L-Meter/discussions)** to share ideas, ask questions, or join the build. Some next-step v2 ideas listed in the [Design Logs](https://github.com/AhmedH2O/Power-L-Meter/tree/main/Design-Logs#9-invitation-to-improve--v2-ideas) include NTC thermal compensation on the charging bank, higher-voltage caps (`25–50 V`), a Li-ion + boost-converter portable build with a TFT screen or Wi-Fi web UI (`ESP32`), and a dual-channel mode for DC-DC transformers.

---

## Current Progress

- [x] MOSFET pulse driver and sub-µs hardware overcurrent latch (`IR2110S` + `LM393N`)
- [x] Capacitor bank charge/discharge controller (`4 mF` bank)
- [x] 4-wire Kelvin DCR measurement stage (`LM358`, 50 Hz mains-averaged, auto-polarity)
- [x] Soldered prototype, `STM32F401` `42 MHz` DMA firmware, Flash calibration, and scope verification
- [x] Python desktop analyzer (`PySide6`), HTML datasheet reports, LTspice/Simulink LUT exports, and nonlinear SMPS calculator
