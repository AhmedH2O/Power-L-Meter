# Design Logs

This folder documents the hardware iterations, failed attempts, LTspice simulation files, and key engineering decisions behind the Power-L-Meter. All simulations were built and verified in LTspice 26.2.1.

---

## 1. Rev 1: Discrete 4-BJT MOSFET Driver (Dropped)

![Discrete 4-BJT Gate Driver](./Schematics/4bjt.png)

* **Simulation file:** [4bjt.asc](./Simulations/4bjt.asc)

**Goal:** Build the MOSFET pulse driver entirely out of cheap, jellybean BJTs so anyone could build or modify it without needing a dedicated gate driver IC.

**Why it was dropped:**
* **Pulse stretching and delay:** BJT saturation storage time and slow turn-off transitions introduced large propagation delays and stretched short microsecond pulses, making clean sub-100 ns switching unreliable.
* **Protection complexity:** Adding fast, reliable overcurrent shutdown and stuck-high protection onto a discrete BJT driver got messy fast and still left the MOSFET exposed during short faults.

---

## 2. Rev 2: Dual LM311 Comparator Driver (Dropped)

![Dual LM311 Pulse Driver](./Schematics/2lm311.png)

* **Simulation file:** [2lm311.asc](./Simulations/2lm311.asc)

**Goal:** Speed up switching transitions and integrate fast threshold detection using `LM311` comparators.

**Why it was dropped:**
* **Not ground-sensing on a single supply:** The `LM311` input stage needs to stay roughly 0.5 V above ground. Reading a low-side current shunt sitting at 0 V while idle violates its input floor and invites false trips or oscillation.
* **Not a real gate driver:** Driving power MOSFET gate capacitance cleanly at high currents while managing a latched shutdown with discrete comparator logic proved too finicky compared to a dedicated driver IC.

---

## 3. Scope & Architecture Changes (Settling on v1)

Before starting Rev 3, I simplified the v1 architecture to focus on what actually matters for power inductors:

* **Single-pulse L and I<sub>sat</sub> (no AC pre-test needed):** A single voltage pulse gives both initial inductance (L<sub>0</sub>) and saturation current (I<sub>sat</sub>) directly from `V<sub>L</sub> = L * (di/dt)`. Subtracting the loop voltage drops (`I * (R<sub>shunt</sub> + R<sub>DS(on)</sub> + DCR + ESR<sub>bank</sub>)`) from `V<sub>cap</sub>` gives an accurate inductance curve without needing a separate AC RLC measurement first.
* **Why sub-1 µs measurement pulses aren't needed:** Very small inductors do not require nanosecond pulses. Lowering `V<sub>cap</sub>` stretches the current ramp cleanly into a measurable microsecond window, keeping it out of the first few hundred nanoseconds of turn-on ringing and giving the ADC enough samples to calculate a clean slope.
* **Why 200 kHz AC ESR was removed from v1:** At 100 to 200 kHz, a typical power inductor sits at a phase angle around 89.8 degrees, so even a tiny phase error in the analog front-end destroys ESR accuracy. Keeping v1 focused on pulse L / I<sub>sat</sub> and DCR avoids turning this into two completely different instruments.
* **4-wire Kelvin DCR without discrete op-amps:** Measuring DCR is mandatory so the pulse math can subtract winding resistance accurately. Instead of fighting resistor-matching errors, offset voltage, and oscillation in a discrete op-amp differential amplifier, v1 will use a switched 50 to 100 mA DC sink and read the Kelvin voltage drop directly with an `INA226` over I2C (handles up to 36 V common-mode natively with sub-milliohm resolution).

---

## 4. Rev 3: IR2110S Driver + LM393N Hardware SD Latch (Current)

![IR2110S Pulse Driver with LM393N Overcurrent Cutoff](./Schematics/IR2110S-Based-Pulse.png)

* **Simulation file:** [IR2110S-Based-Pulse.asc](./Simulations/IR2110S-Based-Pulse.asc)
<h6>Note : I used an LTspice Library made by Bordodynov on <a href = "http://bordodynov.ltwiki.org/">Library link</a>
to add the design model of the IR2110 Mosfet driver and the IRFZ44N Mosfet and many other power electronics models</h6>

**Design choices:**
* **Gate driver (`IR2110S`):** Dedicated 2 A peak driver with matched ~120 ns turn-on and ~94 ns turn-off propagation delays, keeping microsecond pulses accurate without stretching. Used low-side only (`HIN`, `VS`, and `VB` tied to GND, `HO` left unconnected). Since the LTspice library only provides the 14-pin DIP `IR2110` symbol, the physical 16-pin SOIC `IR2110S` pin numbers are noted directly on the schematic.
* **MOSFET choice (`IRFZ44N` over `IRF1404`):** Even though the `IRF1404` has lower R<sub>DS(on)</sub> (~4 mΩ vs 17.5 mΩ), its total gate charge is about 3x higher (~196 nC vs ~63 nC). With a 6 Ω gate resistor, the `IRFZ44N` easily hits sub-100 ns rise/fall times and gives 55 V V<sub>DS</sub> headroom instead of 40 V.
* **Hardware overcurrent cutoff (`LM393N` into `SD`):** Switched to the `LM393N` because it is true ground-sensing down to 0 V. It is powered from 12 V so the input stage has plenty of headroom for the ~2.2 V reference, while its open-collector output is pulled up to 3.3 V with a 1 kΩ resistor directly into `IR2110S` Pin 13 (`SD`), so 12 V can never reach the 3.3 V logic side.
* **Cycle-by-cycle latching:** When current crosses ~20 A across the `0.11 Ω` shunt, `SD` snaps to 3.3 V and the `IR2110S` latches the gate OFF internally in under ~0.5 µs. Even after current drops back to 0 A and `SD` returns low, the MOSFET stays locked off for the rest of the MCU pulse until the next rising edge on `LIN`. This makes it safe to clip on unknown inductors without relying on software reaction time.

**Verification:** Simulated in LTspice 26.2.1 on a resistive dummy load (`3 Ω` for normal switching pass, `0.5 Ω` to trigger and verify the ~20 A shutdown and latch). Ready to solder and validate on the oscilloscope before adding the cap bank and ADC stage.

---

## 5. Planned Next-Stage Hardware Decisions

These design choices are already mapped out for the next phase once the driver board is verified on the bench:

* **Capacitor bank:** `4 x 1 mF` (4 mF total) electrolytics in parallel. Keeps voltage droop around ~1% on a 50 µs pulse and ~4% on a 200 µs pulse at 20 A peak.
* **Direct shunt ADC sensing (no op-amp buffer):** At `0.11 Ω`, 20 A gives 2.2 V (30 A full scale at 3.3 V, ~7.3 mA per 12-bit ADC step). Since the shunt is already very low impedance, no buffer op-amp is needed (and common single-supply op-amps like the `LM358` are far too slow for microsecond ramps).
* **ADC input clamping (`1N4148` split clamp instead of a Zener):** Low-voltage 3.3 V Zeners have a soft knee and leak current well before 3.3 V, which would bend readings right around the 18 to 25 A region. Instead, the shunt feeds the ADC through a split clamp (`47 Ω` -> dual `1N4148` diodes to 3.3 V and GND -> `47 Ω` -> `220 pF` ceramic cap to GND). This keeps fault current into the MCU pin safely under 5 mA while adding only ~21 ns of RC delay and giving the ADC a stiff local charge reservoir.
* **Live `V<sub>cap</sub>` sensing:** Because the `STM32F401` only has one ADC, it stays dedicated to the shunt at full sampling speed during the ramp. `V<sub>cap</sub>` will be sampled right before the pulse and right before MOSFET turn-off (while still under load, capturing both capacitive droop and bank ESR sag) through a `3.9 kΩ` / `1 kΩ` divider with a `1 nF` cap (~800 ns time constant).
