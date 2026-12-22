# Design Logs

This folder contains the hardware iterations, failed attempts, LTspice simulation files, and notes on why things were built the way they are. Simulations were run in LTspice and later verified on the bench.

- **Firmware & Python Analyzer :** ([Python_application](../Scripts/Python_application) | [Stm32_firmware](../Scripts/Stm32_firmware))
- **KiCad Schematic & PCB:** [Manufacturing-Files/Kicad](../Manufacturing-Files/Kicad)
- **Egypt BOM & Alternatives:** [Manufacturing-Files/bom/bom-egypt.md](../Manufacturing-Files/BOM/bom-egypt.md)

---

## 1. Rev 1: Discrete 4-Transistor MOSFET Driver (Dropped)

![Discrete 4-BJT Gate Driver](./Schematics/4bjt.png)

- **Simulation file:** [4bjt.asc](./Simulations/4bjt.asc)

**Goal:** Build the MOSFET pulse driver entirely out of cheap, jellybean transistors (BJTs) so anyone could build or modify it without needing a dedicated gate driver IC.

**Why it was dropped:**
- **Pulse stretching and delay:** Transistor saturation storage time and slow turn-off transitions introduced large propagation delays and stretched short microsecond pulses, making fast switching unreliable.
- **Protection complexity:** Adding fast overcurrent shutdown and stuck-high protection onto a discrete transistor driver got messy quickly and still left the power MOSFET exposed during short faults.

---

## 2. Rev 2: Dual Comparator Driver (`LM311`, Dropped)

![Dual LM311 Pulse Driver](./Schematics/2lm311.png)

- **Simulation file:** [2lm311.asc](./Simulations/2lm311.asc)

**Goal:** Speed up switching transitions and integrate fast threshold detection using fast comparators (`LM311`).

**Why it was dropped:**
- **Not ground-sensing on a single supply:** This comparator's (`LM311`) input stage needs to stay roughly 0.5 V above ground. Reading a low-side current shunt resistor sitting at 0 V while idle violates its input floor and invites false trips or oscillation.
- **Not a real gate driver:** Driving power MOSFET gate capacitance cleanly at high currents while handling a latched shutdown with discrete comparator logic was too finicky compared to using a dedicated gate driver IC.

---

## 3. Scope & Architecture Changes (Settling on v1)

Before starting Rev 3, I simplified the v1 architecture to focus on what is actually needed for power inductors:

- **Single-pulse inductance (L) and saturation current (I<sub>sat</sub>) (no AC pre-test needed):** A single voltage pulse gives both initial inductance (L<sub>0</sub>) and saturation current (I<sub>sat</sub>) directly from V<sub>L</sub> = L * (di/dt). Subtracting the loop voltage drops across the shunt resistor, MOSFET on-resistance, inductor winding resistance, and capacitor bank ESR — I * (R<sub>shunt</sub> + R<sub>DS(on)</sub> + DCR + ESR<sub>bank</sub>) — from the capacitor bank voltage (V<sub>cap</sub>) gives the inductance curve without needing a separate AC RLC measurement first.
- **Why sub-1 µs measurement pulses aren't needed:** Very small inductors do not require nanosecond pulses. Lowering the capacitor bank voltage (V<sub>cap</sub>) stretches the current ramp into a measurable microsecond window, keeping it out of the first few hundred nanoseconds of turn-on ringing and giving the microcontroller's ADC enough samples for a clean slope.
- **Why 200 kHz AC ESR was removed from v1:** At 100 to 200 kHz, a typical power inductor sits at a phase angle around 89.8 degrees, so even a tiny phase error in the analog front-end destroys ESR accuracy. Keeping v1 focused on pulse inductance / saturation current and DC resistance avoids turning this into two completely different instruments.
- **4-wire Kelvin DCR without a classic differential op-amp:** Measuring DC resistance (DCR) is needed so the pulse math can subtract winding resistance. Instead of dealing with resistor-matching errors, offset voltage, and oscillation in a discrete differential op-amp circuit, v1 will inject a known ~50 to 100 mA DC current and read the 4-wire Kelvin voltage drop directly across the inductor leads.

---

## 4. Rev 3: Dedicated Gate Driver (`IR2110S`) + Hardware Overcurrent Latch (`LM393N comparator`) (Current)

![IR2110S Pulse Driver with LM393N Overcurrent Cutoff](./Schematics/IR2110S-Based-Pulse.png)

- **Simulation file:** [IR2110S-Based-Pulse.asc](./Simulations/IR2110S-Based-Pulse.asc)

<h6>Note: I used an LTspice library made by Bordodynov (<a href="http://bordodynov.ltwiki.org/">Library link</a>) for the MOSFET gate driver (IR2110), main power MOSFET (IRFZ44N), and other power electronics models.</h6>

**Component requirements & choices:**

The parts below are not the only options. I picked what I had available based on the circuit requirements, so plenty of alternatives will work fine as long as they meet the same design logic:

- **Gate driver (used `IR2110S`):** Needs enough peak output current to charge and discharge the MOSFET gate quickly, reasonably low and matched turn-on/turn-off propagation delays (roughly 200 ns or less, though slightly slower is fine as long as turn-on and turn-off match so pulses don't stretch), 3.3 V logic compatibility, and ideally a shutdown pin (`SD`) for hardware overcurrent cutoff. I used a (`IR2110S`) gate driver because I had it on hand (2 A drive, ~120 ns / ~94 ns delays, latched shutdown pin). Only the low-side channel is used (the unused high-side input and supply pins — `HIN`, `VS`, and `VB` — are tied to ground, and the high-side output `HO` is left unconnected). Since the LTspice library only has the 14-pin DIP symbol (`IR2110`), I tweaked the pin numbers to match the IR2110S pinout since it was what I had lying around.
- **Main power MOSFET (used `IRFZ44N`):** Needs low gate charge so it turns on and off fast, low enough on-resistance (R<sub>DS(on)</sub>), enough voltage margin (V<sub>DS</sub>) for switching spikes, and a pulsed current rating that covers the target peak current (continuous current rating matters much less for microsecond pulses). Any low-gate-charge N-channel MOSFET that fits those specs works; I used an `IRFZ44N` (~63 nC gate charge, 55 V) with a 6 Ω gate resistor.
- **Overcurrent comparator (used `LM393N`):** Needs to be ground-sensing on a single supply (must read down to 0 V on the current shunt), fast enough for microsecond faults, and have an open-collector output (or another 3.3 V-safe way to talk to the driver). I used a dual comparator (`LM393N`) powered from 12 V so its inputs have plenty of headroom for the ~2.2 V reference threshold, while its open-collector output is pulled up to 3.3 V through a 1 kΩ resistor into the gate driver's shutdown pin (`IR2110S` Pin 13, `SD`), keeping 12 V away from the 3.3 V logic side.
- **Cycle-by-cycle latching:** When current crosses ~20 A across the `0.11 Ω` shunt resistor, the comparator pulls the driver's shutdown pin (`SD`) to 3.3 V and the gate driver (`IR2110S`) latches the MOSFET gate OFF internally in under ~0.5 µs. Even after current drops back to 0 A and the shutdown pin goes low again, the MOSFET stays off for the rest of the microcontroller pulse until the next rising edge on the driver's low-side input (`LIN`). That avoids relying on software to catch a fault in time on unknown inductors.

**Testing:** Simulated in LTspice 26.2.1 on a resistive dummy load (`3 Ω` for normal switching, `0.5 Ω` to trigger the ~20 A shutdown and latch), then tested on a breadboard below.

### Breadboard Test (Rev 3)

Before moving to high currents and the capacitor bank, I wanted to check the gate driver (`IR2110S`) and overcurrent comparator (`LM393N`) at low current rather than pushing 20 A through a breadboard. I used a 12 V LED load with a temporary `2.5 Ω` shunt resistor to get a larger shunt voltage at low current (the LED pulls around 0.36 A, giving ~0.7 V across the shunt). In the first test, a 10 kΩ / 1 kΩ resistor divider set the trip threshold around ~1.09 V (above the shunt voltage). In the second test, a 10 kΩ / 510 Ω divider lowered the threshold to ~0.58 V to trip the protection. In both tests, the microcontroller (`STM32`) sent a **`1 ms`** pulse into the driver's low-side input (`LIN`).

<h6>Quick note: Since this test was on a breadboard, you can see a brief 50 to 100 ns current spike on the scope from stray inductance (a PCB should have much less). I added a 180 pF capacitor from the comparator's positive input (IN+) to ground to prevent false tripping, though I didn't test it without the cap.</h6>

- **Yellow (`CH1`):** Shunt / MOSFET Source voltage (`500 mV/div`)
- **Blue (`CH3`):** MOSFET Gate voltage (`5 V/div`)

<h6>Oscilloscope: Siglent SDS1104X-E</h6>

#### 1. Threshold Above Load Current (10 kΩ / 1 kΩ Divider, Reference Voltage V<sub>ref</sub> ≈ 1.09 V)

With the reference threshold (V<sub>ref</sub>) above the shunt voltage, the full `1 ms` pulse passes through with ~11 V gate drive. In the zoomed-in turn-on capture, the narrow breadboard switching spike briefly hits ~1.7 V, and the comparator (`LM393N`) ignores it without false-tripping.

![Full 1 ms pulse pass](./Scope/SDS00001.png)
![Zoomed-in turn-on edge without false trip](./Scope/SDS00002.png)

#### 2. Threshold Below Load Current (10 kΩ / 510 Ω Divider, Reference Voltage V<sub>ref</sub> ≈ 0.58 V)

Dropping the bottom divider resistor to `510 Ω` puts the reference threshold (V<sub>ref</sub>) at ~0.58 V, below the shunt plateau. The comparator (`LM393N`) triggers the gate driver's shutdown pin (`IR2110S` Pin 13, `SD`) and shuts the MOSFET gate off in about **`350 to 400 ns`**. Even though the microcontroller keeps the input pulse (`LIN`) HIGH for the rest of the `1 ms` window, the gate stays latched OFF until the next rising edge.

![Overcurrent cutoff and latch](./Scope/SDS00003.png)
![Zoomed-in 350 ns hardware cutoff](./Scope/SDS00004.png)

---

## 5. Capacitor Bank Controller & ADC Sensing Stage (Bench Verified)

![Capacitor Bank Charge/Discharge Controller and ADC Sensing](./Schematics/Cap-bank.png)

- **LTspice file:** [Cap_control.asc](./Simulations/Cap_control.asc)

**Goal:** Charge the `4 mF` capacitor bank to a controlled voltage, isolate it from the 12 V supply right before firing a pulse, discharge it safely when stepping down to lower test voltages (for small inductors), and clamp/filter the shunt and bank voltages for the microcontroller's ADC.

**Component requirements & choices:**

As with the driver stage, the parts used here are just what I had on hand; any alternatives that meet the same basic requirements work fine:

- **Capacitor bank (`4 x 1 mF` electrolytics in parallel, `C1`):** Keeps voltage droop around ~1% on a 50 µs pulse and ~4% on a 200 µs pulse at 20 A peak.
- **Charge & discharge transistors (used `2N2222A` NPN and `2N2907` PNP):** Only need general-purpose transistors rated for a few hundred milliamps (500 mA+ leaves plenty of headroom for ~110 mA peak charge/discharge current) with low saturation drop. The NPN level-shifting transistor (`Q3`) translates the 3.3 V microcontroller charge signal (`Mcu_charge`) to drive the high-side PNP charging transistor (`Q2`), while the NPN discharging transistor (`Q1`) handles active-high discharge. The `47 kΩ` pull-down resistors (`R12`, `R13`) keep both inputs off while the microcontroller pins float during boot/reset, and the `4.7 kΩ` pull-up resistor (`R3`) holds the charging transistor (`Q2`) off when idle.
- **Charge/discharge resistors (`100 Ω` in schematic as `R1`/`R2`, `3 x 330 Ω` 1/4 W in parallel on hardware):** Targets a ~1.5 to 2 s full 0 to 12 V charge/discharge (5 time constants ≈ 2.0 to 2.2 s) without needing bulky high-wattage resistors. Total stored energy at 12 V is only ~0.29 J (~0.1 J per resistor across three parallel 1/4 W parts), and even if both charge and discharge accidentally turn on at the same time, each `330 Ω` resistor only dissipates ~0.11 W.
- **Direct shunt ADC sensing (no op-amp buffer):** At `0.11 Ω` (`R9`), 20 A gives 2.2 V (30 A full scale at 3.3 V, ~7.3 mA per 12-bit ADC step). Since the shunt resistor is already very low impedance, no buffer op-amp is needed (and common single-supply op-amps like the `LM358` are too slow for microsecond ramps anyway).
- **ADC input clamping (fast silicon diode split clamp using `1N4148` instead of a Zener):** Low-voltage 3.3 V Zeners have a soft knee and leak current well before 3.3 V, which bends readings in the 18 to 25 A region. Instead, the shunt feeds the ADC through a split clamp: first `47 Ω` resistor (`R11`) -> dual fast silicon clamping diodes (`1N4148`, `D1`/`D2`) to 3.3 V and ground -> second `47 Ω` resistor (`R10`) -> `180 pF` filter capacitor (`C3`) to ground. Because `1N4148` is a fast small-signal silicon diode (not a Schottky), two resistors are needed: the first resistor (`R11`) limits surge current through the external clamping diodes, while the second resistor (`R10`) caps any remaining current entering the microcontroller's internal protection diodes to a few milliamps. Total RC delay is ~17 ns, and the `180 pF` filter capacitor (`C3`) gives the ADC a local charge reservoir.
- **Live capacitor bank voltage (V<sub>cap</sub>) sensing:** Sampled right before the pulse and right after MOSFET turn-off through a `4.7 kΩ` / `1.5 kΩ` voltage divider (`R6`/`R7`) with a `1 nF` filter capacitor (`C2`), scaling 12 V to ~2.79 to 2.90 V with a ~1.14 µs time constant.

### Breadboard End-to-End Test (`STM32F103C6T6` + MATLAB)

Before moving to a soldered board and the `STM32F401` microcontroller, I connected the capacitor bank controller, gate driver (`IR2110S`), and ADC clamping stage on breadboards with an `STM32F103C6T6` (Blue Pill) microcontroller, a temporary `0.22 Ω` shunt resistor, and a 12 V LED dummy load (~0.36 to 0.40 A).

**Test firmware architecture:**
- **Open-loop PI auto-tuner:** Runs a 2.4 s full-on charge step and 2.4 s discharge step on first boot, extracts the bank's real maximum voltage (V<sub>max</sub>) and charge/discharge time constants (τ<sub>chg</sub>, τ<sub>dis</sub>), computes PI values for the bank's charge controller, and saves them to Flash so subsequent runs skip tuning.
- **Non-blocking PI controller:** Runs inside a `1 kHz` timer interrupt using a 20 ms software PWM frame with strict software interlock (so charge and discharge never turn on together), reading the capacitor bank ADC without blocking main code.
- **Hardware one-pulse + DMA capture:** Before each shot, the PI loop disconnects, the shunt ADC starts sampling via DMA, and a hardware timer fires a single MOSFET pulse.
- **Flash chunk logging:** Each pulse's 28-byte timing header and raw 16-bit ADC samples are appended directly to unused internal Flash, then read out via STM32CubeProgrammer and decoded in MATLAB.

**Test files & raw data:**
- **MATLAB decoder & plotting script:** [tester_cap.m](./Matlab/tester_cap.m)
- **Working Flash dumps (address `0x08004000`, size `0x3C00`):** [capture_run1.bin](./Matlab/capture_run1.bin) | [capture_run2.bin](./Matlab/capture_run2.bin)

**How to read the pulse graphs (Figures 2–5):**
- **What `P1` through `P5` mean:** Each stage fires **5 repeated pulses** (`P1` = Pulse 1, `P2` = Pulse 2, up to `P5` = Pulse 5) to verify that the capacitor bank controller and ADC capture are consistent from shot to shot.
- **How to read the legend (for example, `P2 @ 37185ms (12.01V -> 11.82V)`):**
  - `P2` is the pulse number in that stage.
  - `@ 37185ms` is the timestamp since microcontroller boot when that pulse fired.
  - `(12.01V -> 11.82V)` is the capacitor bank voltage measured right **before** the pulse started and right **after** the MOSFET turned off, showing how much the capacitor bank drooped during the shot.
- **Vertical dashed lines:** `t = 0` (black dashed line, `Turn-ON`) is the exact moment the MOSFET turns on; negative time to the left of `0` is a short pre-trigger baseline captured while the MOSFET is still off. The red dashed line (`Turn-OFF`) is when the MOSFET turns off.
- **Why the idle line isn't at `0 A`:** Because this test was wired across two breadboards with long jumper wires, ground-return resistance added a small DC offset (~60 to 150 mV) to the shunt reading. That shifts the whole graph upward (so "zero current" sits around `0.3 to 0.7 A` depending on the run). The **actual load current** is the height of the step *above* that flat idle baseline (~0.36 to 0.40 A for the 12 V LED load).

**Results across all 4 stages:**

- **Figure 1 — Open-loop auto-tune step response:** On first boot, the microcontroller turns the charger fully on for 2.4 s (blue curve) and then the discharger fully on for 2.4 s (orange curve) to measure the capacitor bank's real behavior. Both curves follow clean RC exponentials with measured time constants of τ<sub>chg</sub> ≈ 460 ms and τ<sub>dis</sub> ≈ 460 to 500 ms—closely matching the theoretical 110 Ω × 4 mF = 440 ms. (The discharge curve settles near ~0.5 to 0.8 V instead of 0 V because of the breadboard ground offset.)
  ![PID Auto-Tune Step Response](./Matlab/fig1.png)

- **Figure 2 — Stage 1 (`1 µs` pulse at `10 V`, sampling step `dt = 1.17 µs`):** Tests the PI controller holding 10 V (all 5 pulses held between `9.93 V` and `10.09 V`) and checks the shortest possible pulse. Because the `STM32F103` ADC can only take one sample every `1.17 µs`, a `1 µs` pulse only catches a single point inside the pulse window—and right at turn-on, the fast switching edge across long breadboard wires kicks the ground node negative for ~1 µs, which is why you see a sharp downward dip instead of a flat top.
  ![Stage 1 - 1 us pulse](./Matlab/fig2.png)

- **Figure 3 — Stage 2 (`10 µs` pulse at `~12 V`, sampling step `dt = 1.17 µs`):** With a `10 µs` pulse, the ADC gets ~8 samples inside the pulse. Right at `t = 0` you can still see the brief 1 µs turn-on dip on the first sample, followed immediately by a clean, flat rectangular current pulse (~0.40 A above the idle baseline) that snaps right back down at `10 µs` (`Turn-OFF`) across all 5 pulses (`11.94 V` to `12.03 V`).
  ![Stage 2 - 10 us pulse](./Matlab/fig3.png)

- **Figure 4 — Stage 3 (`1000 µs` pulse at `7 V`, sampling step `dt = 3.42 µs`):** Tests stepping the capacitor bank *down* to a lower voltage (all 5 pulses held right around `7.0 V`). The current stays completely flat and the capacitor bank shows zero voltage droop (`6.96 V -> 6.97 V`)—which is the expected result, because a 12 V white LED module (3 LEDs in series) does not turn on below ~8.5 to 9 V.
  ![Stage 3 - 1 ms pulse at 7V](./Matlab/fig4.png)

- **Figure 5 — Stage 4 (`2000 µs` pulse at `~12 V`, sampling step `dt = 4.50 µs`):** Full `2 ms` conduction pulse at 12 V. The current jumps cleanly by ~0.35 to 0.40 A at `t = 0`, stays on for the entire `2000 µs` window (visibly flashing the LED), and drops right back to baseline at `Turn-OFF`. You can also see real energy leaving the capacitor bank in the legend: Pulses 2–5 drooped by `0.12 to 0.26 V`, matching the theoretical capacitor droop ΔV = (I × Δt) / C ≈ (0.36 A × 2 ms) / 4 mF = 0.18 V.
  ![Stage 4 - 2 ms pulse at 12V](./Matlab/fig5.png)

<h6>Breadboard note: Both the elevated idle current floor (~0.3 to 0.7 A) and the brief 1 µs negative turn-on dip are classic breadboard grounding artifacts caused by long jumper wires between the two breadboards. Both will disappear once the circuit is soldered with a short, single-point star ground.</h6>

---

## 6. 4-Wire Kelvin DCR Stage (Finalized in Schematic)

Instead of adding a separate current-source circuit, the DCR pre-test reuses the capacitor bank charger and main MOSFET:

- **Reusing the charger and main MOSFET for DC injection:** With the capacitor bank discharged near 0 V, holding the main power MOSFET (`Q1`, `IRFZ44N`) statically ON through the gate driver and turning on the charging transistor (`Q3`, `2N2907A`) with the `55 Ω` charging bank (`6 x 330 Ω` in parallel) injects ~215 mA DC through the inductor. Because the `4 mF` capacitor bank sits in parallel with the low-resistance path through the inductor, MOSFET, and shunt resistor, the bank settles to tens of millivolts within tens of milliseconds and acts as a low-pass noise filter instead of interfering with DC readings.
- **Single dual op-amp (`LM358`) as two non-inverting amplifiers:** Holding the main MOSFET ON lifts the lower Kelvin sense lead (`DUT-`) ~25–30 mV above ground across the MOSFET and `0.111 Ω` shunt, keeping both op-amp channels safely above the `LM358`'s `0 V` rail clipping and input-offset dead zone. Each channel amplifies its own Kelvin sense lead with a gain of **21x** (`10 kΩ / 500 Ω`), protected by `4.7 kΩ` series input resistors and `4.7 kΩ` + `100 nF` (~340 Hz) + `1N4148` output clamps so the stage survives full 12 V pulse tests. Subtracting the two channels (`Sense+ - Sense-`) in software eliminates precision resistor-matching requirements.
- **Noise & offset cancellation in firmware:** Averaging alternating readings from both channels across one full `20 ms` (`50 Hz`) mains cycle cancels line hum, and a one-time shorted-clip zero calibration removes DC offset and gain mismatch. Exact test current is calculated from the supply rail minus the charging transistor drop and top-of-inductor voltage, divided by the charging resistor bank: (V<sub>rail</sub> - V<sub>CE(sat)</sub> - V<sub>DUT+</sub>) / R<sub>chg</sub>.

---

## 7. Full v1 Hardware, KiCad PCB & PC-First Architecture (Current)

![Full Power-L-Meter Schematic](./Schematics/Final_schematic.jpg)
![Power-L-Meter 3D PCB Render](./Schematics/3d.png)

- **KiCad schematic & PCB files:** [Manufacturing-Files/Kicad](../Manufacturing-Files/Kicad)
- **Egypt BOM & Local Alternatives:** [Manufacturing-Files/bom/bom-egypt.md](../Manufacturing-Files/BOM/bom-egypt.md)

### Why There Is No Onboard Screen (USB-to-PC Pipeline)

While troubleshooting the earlier breadboard captures, having the raw ADC samples directly on a PC turned out to be far more valuable than showing two or three numbers on a small OLED. Since the `STM32F401RCT6` / `STM32F411` Black Pill already includes native USB, v1 drops the display completely:

- The STM32 handles real-time control and fast capture (DCR pre-test, capacitor bank voltage control, hardware one-pulse trigger, and DMA shunt sampling) and streams the raw data over USB.
- The PC handles the heavy math and visualization—applying cleaner software filtering, extracting inductance (L), DCR, and saturation current (I<sub>sat</sub>), and plotting the full current ramps and saturation curves so you can actually inspect what the core is doing.

### Final Schematic Updates (v1 Hardware)

Compared to the earlier standalone breadboard tests, a few values and details were tightened up for the combined board:

- **Faster charge / stronger DCR current:** The charging array was bumped to `6 x 330 Ω` in parallel (`55 Ω`) for faster bank recovery between shots and a cleaner DCR voltage signal, while the discharger stays at `3 x 330 Ω` (`110 Ω`).
- **Power loop & shunt:** `9 x 1 Ω` 1/4 W resistors in parallel (`~0.111 Ω`) for the 20 A shunt, an `FR207` freewheeling diode (`60 A` surge-rated, plenty for single-shot decay pulses), and a `5.1 kΩ / 1 kΩ` (`1 nF`) `Vcap` divider giving extra voltage headroom at the ADC.
- **MCU pin grouping (`STM32F401RCT6`):** Analog inputs are grouped together on one side (`PA1` = `Sense+`, `PA2` = `Sense-`, `PA3` = `ADC_vcap`, `PA4` = `ADC_shunt`) and control/fault signals on the other (`PB7` = `Mcu_charge`, `PB8` = `Mcu_discharge`, `PB9` = `SD`, `PB10` = `LIN`), with `PA0` (`USER_KEY` with internal pull-up) and `PC13` (status LED), so you only need short partial female headers instead of populating all 40 pins.

### Honest Notes on Component Selection & the PCB

- **Not an optimal BOM:** By no means is this the best or most optimized component selection—it is simply built from parts I already had lying around on my bench. In particular, using an **`IR2110S` half-bridge gate driver** for a single low-side MOSFET is total overkill. Because I already had it soldered onto a small breakout board with its own decoupling capacitors, the PCB just exposes wire solder pads (`V12`, `GND1`, `COM1`, `LO1`, `LIN1`, `SD1`, `IR3.3`) so it wires in externally. If you build this from scratch, any simple low-side MOSFET gate driver IC works just as well.
- **Built for home soldering, not PCBA:** The 2-layer KiCad board is an all-through-hole layout designed for easy DIY soldering (not automated pick-and-place assembly), with wide copper paths for the 20 A pulse loop and separated high-current and logic ground areas.

---

## 8. Soldered Prototype, Software Stack & Scope Verification

### Assembled Hardware

![Soldered Power-L-Meter Prototype](./Schematics/Soldered_circuit.jpeg)

Moving from the breadboard to a soldered perfboard prototype with short, heavy copper paths for the 20 A pulse loop eliminated both breadboard artifacts completely: idle shunt baseline dropped from `0.3–0.7 A` down to `~10–15 mA` (`1–2` ADC counts), and the `1 µs` negative turn-on dip vanished.

### STM32 Firmware & Python Desktop Analyzer
- **Python Desktop App (Contains Full Usage Guide, Calibration Walkthrough & Code):** [Scripts/Python_application](../Scripts/Python_application)
- **STM32 Firmware:** [Scripts/Stm32_firmware](../Scripts/Stm32_firmware)

Key software features built and verified on salvaged SMPS inductors:

- **42 MHz ADC Overclock (`2.80 MSPS`):** `ADC1` runs at `PCLK2 / 2 = 42 MHz` (`357 ns`/sample, `2048` samples/shot) and can be toggled back to stock `21 MHz` (`1.40 MSPS`) via USB. Back-to-back runs on the same `138 µH` coil matched within **`0.16%`** (`138.00 µH` vs `137.78 µH`).
- **2-Way USB Control & On-Chip Flash Calibration:** A single-multimeter calibration wizard saves real V<sub>ref</sub>, V<sub>cap</sub> divider, R<sub>chg</sub>, R<sub>shunt</sub>, independent `LM358` gains/offsets, `CAL_ZERO`, and pulsed loop ESR (`CAL_LOOP`) to STM32 Flash Sector 5, removing 5%–10% resistor tolerances.
- **Warm-Up Pulses, 5× Ensemble Averaging & DSP:** Configurable discarded pre-tests clean oxidized contacts and park the core at +B<sub>r</sub> before averaging 5 shots through a 5-point median filter and 2nd-order Savitzky-Golay analytical dI/dt with live V<sub>cap</sub> droop and loop-ESR compensation.
- **Auto-Polarity DCR & Fault Guards:** Reversed `Sense+`/`Sense-` clips are auto-corrected without ruining readings; high-DCR coils (`> ~0.64 Ω`), unplugged Sense leads, open DUT clips, and missing 12 V power are detected and reported cleanly instead of printing `0 mΩ` or fake numbers.
- **Per-Test Report Folder, LTspice & Simulink LUT Exports:** Every test creates its own timestamped folder containing `raw_capture.csv`, a printable **`report.html`** datasheet, 5 full-size PNG plots, a **25-point CSV lookup table (`lut_25pt.csv`)** ready for **MATLAB/Simulink** nonlinear inductor blocks, and a copy-paste **LTspice `flux=table(x, ...)`** model (`ltspice_model.txt`).
- **Built-in Nonlinear SMPS Calculator:** Evaluates Buck, Boost, and Buck-Boost designs directly against the inductor's real measured L<sub>diff</sub>(I) curve and hot DCR.

### Oscilloscope Verification (Shunt Voltage vs. Tester Capture)

To verify the `42 MHz` ADC capture and hardware cutoff against lab equipment, I probed the `9 × 1 Ω` current shunt directly on a Siglent `SDS1104X-E` (`CH1`, `1.00 V/div`, `20.0 µs/div`, `10×` probe) while running a `5×` averaged test on a salvaged `53.5 µH` SMPS inductor.

![Siglent SDS1104X-E Shunt Voltage Capture](./Scope/SDS00005.png)
![Power-L-Meter Current Ramp and Live VL](./Results/04_Ramp_VL.png)

- **Ramp time to hardware cutoff:** Scope cursors read **`ΔX = 76.0 µs`** (`-99.2 µs` to `-23.2 µs`), matching the tester's **`~76 µs`** `HW Trip` marker.
- **Shunt voltage / peak current:** Scope cursors measure **`ΔY = 2.04 V`** (`~17.9–18.4 A` at the cursor line, just below the very last cutoff tip), tracking the tester's **`~19.1 A`** (`~2.17 V`) `LM393` trip and matching the upward saturation curvature and vertical turn-off edge.

### Full Analyzer Output (`53.5 µH` SMPS Inductor)

![Differential and Secant Inductance vs DC Bias](./Results/01_L_vs_I.png)
![Flux Linkage Psi vs Current](./Results/02_Psi_vs_I.png)
![Stored Magnetic Energy vs DC Copper Loss](./Results/03_Energy_vs_Loss.png)
![Shot-to-Shot Repeatability and White Noise Residuals](./Results/05_Residuals.png)
### Measured Precision, Accuracy & Honest Shortcomings

Every accuracy and repeatability figure below is taken directly from bench captures on the soldered v1 prototype after running the 1-multimeter Flash calibration wizard:

| Metric | Measured Precision (Repeatability) | Estimated Absolute Accuracy | Basis / Notes |
| :--- | :--- | :--- | :--- |
| **Initial Inductance (L<sub>0</sub>)** | **0.16% – 0.34%** back-to-back (~1.3% day-to-day) | **±3% to ±5%** | `42 MHz` vs `21 MHz` agreed within `0.16%` (`138.00` vs `137.78 µH`); back-to-back `92 µH` runs agreed within `0.16%`. Absolute uncertainty is set mainly by the calibrating DMM (`~±1.6%` shunt + `~±0.8%` V<sub>cap</sub>) and loop ESR residual. |
| **Saturation Current (I<sub>sat</sub>)** | **0.25% – 0.51%** back-to-back (~1.5% day-to-day) | **±3% to ±5%** | Hardware `LM393` cutoff repeated within **`±0.03 A`** (`0.16%` at `19.1 A`). Ramp duration matched the Siglent `SDS1104X-E` (`76.0 µs` vs `~76 µs`). |
| **4-Wire Kelvin DCR** | **±0.27 – 0.32 mΩ** (`5×` 20 ms avg, `0.19 mΩ/LSB`) | **±2% + 1–2 mΩ** | Assumes single-point `CAL_ZERO` (pinching `Sense+` and `Sense-` on the exact same spot). Reversed Sense leads auto-correct within `< 0.5 mΩ`. |

**Honest shortcomings compared to commercial lab equipment:**
- **Not a full AC LCR / core-loss analyzer:** Measures pulsed DC-bias inductance L(I) and DCR only—no AC frequency sweeps, Q-factor, self-resonant frequency (SRF), or high-frequency AC core loss.
- **12 V / ~19 A hardware ceiling:** Works great for typical buck/boost power inductors (`5 µH – 6 mH`), but cannot saturate 50 A+ high-current chokes or large mains-frequency reactors.
- **Unipolar minor-loop magnetization:** Pulses magnetize the core in one direction (matching real DC-DC buck/boost operation), not a full bipolar B-H hysteresis loop.
- **DCR ceiling & thermal drift:** Precision 4-wire Kelvin range saturates the `LM358` above `~0.64 Ω` (falling back to a rough 2-wire V<sub>cap</sub> estimate), and the `1/4 W` `330 Ω` charging resistors warm up if held manually during calibration (mitigated by the `10 s` firmware auto-off).
- **Calibration trace:** Calibrated with a standard bench multimeter and cross-checked on a Siglent `SDS1104X-E` oscilloscope rather than a metrology-grade reference inductor standard.

---

## 9. Invitation to Improve & v2 Ideas

This project is open-source and built intentionally from cheap, accessible parts—if you want to fork it, redesign the PCB, clean up the analog front-end, or build a v2, **contributions and experiments are very welcome**. Here are a few high-impact improvements to explore next:

- **Thermal compensation for charging-resistor drift:** Adding a cheap **NTC thermistor** thermally coupled to the `330 Ω` charging bank (or upgrading to 1 W/2 W metal-film resistors) so the MCU compensates R<sub>chg</sub>(T) during longer DCR holds.
- **Higher-voltage capacitor bank (`25–50 V`):** Stepping up the bank voltage and MOSFET headroom lets the tester saturate larger multi-millihenry inductors cleanly with shorter pulses and less relative voltage droop.
- **Portable Li-ion battery version with boost converter & TFT screen:** Running off a single Li-ion cell with a compact boost converter to charge the pulse bank plus a small SPI TFT display makes it a completely self-contained bench/field tool with no external 12 V supply.
- **Wi-Fi streaming & browser web UI:** Moving to (or pairing with) a Wi-Fi MCU (`ESP32` / `ESP32-S3`) so the battery-powered tester streams data straight to a local web page—making it work seamlessly on **phones and PCs** with no cable or desktop Python setup.
- **Dual-channel tester for DC-DC transformers & coupled inductors:** Adding a secondary-side channel to measure turns ratio (N<sub>p</sub>:N<sub>s</sub>), dot polarity, leakage inductance (L<sub>lk</sub>), and magnetizing saturation on flyback/coupled magnetics.
- **Higher-accuracy front-end:** Swapping the `9 × 1 Ω` shunt + `LM358` for a low-inductance Kelvin shunt with a dedicated high-bandwidth current-sense amp (e.g., `INA240`), a zero-drift chopper op-amp for sub-milliohm DCR, or an `STM32G4`/`STM32H7` with higher-bit internal ADCs and built-in comparators.
