# Design Logs

This folder contains the hardware iterations, failed attempts, LTspice simulation files, and notes on why things were built the way they are. Simulations were run in LTspice and later verified on the bench.

---

## 1. Rev 1: Discrete 4-BJT MOSFET Driver (Dropped)

![Discrete 4-BJT Gate Driver](./Schematics/4bjt.png)

- **Simulation file:** [4bjt.asc](./Simulations/4bjt.asc)

**Goal:** Build the MOSFET pulse driver entirely out of cheap, jellybean BJTs so anyone could build or modify it without needing a dedicated gate driver IC.

**Why it was dropped:**
- **Pulse stretching and delay:** BJT saturation storage time and slow turn-off transitions introduced large propagation delays and stretched short microsecond pulses, making fast switching unreliable.
- **Protection complexity:** Adding fast overcurrent shutdown and stuck-high protection onto a discrete BJT driver got messy quickly and still left the MOSFET exposed during short faults.

---

## 2. Rev 2: Dual LM311 Comparator Driver (Dropped)

![Dual LM311 Pulse Driver](./Schematics/2lm311.png)

- **Simulation file:** [2lm311.asc](./Simulations/2lm311.asc)

**Goal:** Speed up switching transitions and integrate fast threshold detection using `LM311` comparators.

**Why it was dropped:**
- **Not ground-sensing on a single supply:** The `LM311` input stage needs to stay roughly 0.5 V above ground. Reading a low-side current shunt sitting at 0 V while idle violates its input floor and invites false trips or oscillation.
- **Not a real gate driver:** Driving power MOSFET gate capacitance cleanly at high currents while handling a latched shutdown with discrete comparator logic was too finicky compared to using a dedicated driver IC.

---

## 3. Scope & Architecture Changes (Settling on v1)

Before starting Rev 3, I simplified the v1 architecture to focus on what is actually needed for power inductors:

- **Single-pulse L and I<sub>sat</sub> (no AC pre-test needed):** A single voltage pulse gives both initial inductance (L<sub>0</sub>) and saturation current (I<sub>sat</sub>) directly from V<sub>L</sub> = L * (di/dt). Subtracting the loop voltage drops (I * (R<sub>shunt</sub> + R<sub>DS(on)</sub> + DCR + ESR<sub>bank</sub>)) from V<sub>cap</sub> gives the inductance curve without needing a separate AC RLC measurement first.
- **Why sub-1 µs measurement pulses aren't needed:** Very small inductors do not require nanosecond pulses. Lowering V<sub>cap</sub> stretches the current ramp into a measurable microsecond window, keeping it out of the first few hundred nanoseconds of turn-on ringing and giving the ADC enough samples for a clean slope.
- **Why 200 kHz AC ESR was removed from v1:** At 100 to 200 kHz, a typical power inductor sits at a phase angle around 89.8 degrees, so even a tiny phase error in the analog front-end destroys ESR accuracy. Keeping v1 focused on pulse L / I<sub>sat</sub> and DCR avoids turning this into two completely different instruments.
- **4-wire Kelvin DCR without discrete op-amps:** Measuring DCR is needed so the pulse math can subtract winding resistance. Instead of dealing with resistor-matching errors, offset voltage, and oscillation in a discrete op-amp differential amplifier, v1 will use a switched 50 to 100 mA DC sink and read the Kelvin voltage drop .

---

## 4. Rev 3: IR2110S Driver + LM393N Hardware SD Latch (Current)

![IR2110S Pulse Driver with LM393N Overcurrent Cutoff](./Schematics/IR2110S-Based-Pulse.png)

- **Simulation file:** [IR2110S-Based-Pulse.asc](./Simulations/IR2110S-Based-Pulse.asc)

<h6>Note: I used an LTspice library made by Bordodynov (<a href="http://bordodynov.ltwiki.org/">Library link</a>) for the IR2110 MOSFET driver, IRFZ44N MOSFET, and other power electronics models.</h6>

**Component requirements & choices:**

The parts below are not the only options. I picked what I had available based on the circuit requirements, so plenty of alternatives will work fine as long as they meet the same design logic:

- **Gate driver (used `IR2110S`):** Needs enough peak output current to charge and discharge the MOSFET gate quickly, reasonably low and matched turn-on/turn-off propagation delays (roughly 200 ns or less, though slightly slower is fine as long as turn-on and turn-off match so pulses don't stretch), 3.3 V logic compatibility, and ideally a shutdown (`SD`) pin for hardware overcurrent cutoff. I used an `IR2110S` because I had it on hand (2 A drive, ~120 ns / ~94 ns delays, latched `SD` pin). Only the low-side channel is used (`HIN`, `VS`, and `VB` tied to GND, `HO` left unconnected). Since the LTspice library only has the 14-pin DIP `IR2110` symbol, the physical 16-pin SOIC `IR2110S` pin numbers are noted on the schematic.
- **MOSFET (used `IRFZ44N`):** Needs low gate charge so it turns on and off fast, low enough R<sub>DS(on)</sub>, enough V<sub>DS</sub> margin for switching spikes, and a pulsed current rating that covers the target peak current (continuous current rating matters much less for microsecond pulses). Any low-gate-charge N-channel MOSFET that fits those specs works; I used an `IRFZ44N` (~63 nC gate charge, 55 V) with a 6 Ω gate resistor.
- **Overcurrent comparator (used `LM393N`):** Needs to be ground-sensing on a single supply (must read down to 0 V on the shunt), fast enough for microsecond faults, and have an open-collector output (or another 3.3 V-safe way to interface with the driver). I used an `LM393N` powered from 12 V so the inputs have plenty of headroom for the ~2.2 V reference, while the open-collector output is pulled up to 3.3 V through a 1 kΩ resistor into `IR2110S` Pin 13 (`SD`), keeping 12 V away from the 3.3 V logic side.
- **Cycle-by-cycle latching:** When current crosses ~20 A across the `0.11 Ω` shunt, `SD` goes to 3.3 V and the `IR2110S` latches the gate OFF internally in under ~0.5 µs. Even after current drops back to 0 A and `SD` goes low again, the MOSFET stays off for the rest of the MCU pulse until the next rising edge on `LIN`. That avoids relying on software to catch a fault in time on unknown inductors.

**Testing:** Simulated in LTspice 26.2.1 on a resistive dummy load (`3 Ω` for normal switching, `0.5 Ω` to trigger the ~20 A shutdown and latch), then tested on a breadboard below.

### Breadboard Test (Rev 3)

Before moving to high currents and the capacitor bank, I wanted to check the `IR2110S` gate driver and `LM393N` overcurrent cutoff at low current rather than pushing 20 A through a breadboard. I used a 12 V LED load with a temporary `2.5 Ω` shunt to get a larger shunt voltage at low current (the LED pulls around 0.36 A, giving ~0.7 V across the shunt). In the first test, a 10 kΩ / 1 kΩ divider set the threshold around ~1.09 V (above the shunt voltage). In the second test, a 10 kΩ / 510 Ω divider lowered the threshold to ~0.58 V to trip the protection. In both tests, the STM32 sent a **`1 ms`** pulse into `LIN`.

<h6>Quick note: Since this test was on a breadboard, you can see a brief 50 to 100 ns current spike on the scope from stray inductance (a PCB should have much less). I added a 180 pF cap from the comparator's IN+ pin to GND to prevent false tripping, though I didn't test it without the cap.</h6>

- **Yellow (`CH1`):** Shunt / MOSFET Source voltage (`500 mV/div`)
- **Blue (`CH3`):** MOSFET Gate voltage (`5 V/div`)

<h6>Oscilloscope: Siglent SDS1104X-E</h6>

#### 1. Threshold Above Load Current (10 kΩ / 1 kΩ Divider, V<sub>ref</sub> ≈ 1.09 V)

With V<sub>ref</sub> above the shunt voltage, the full `1 ms` pulse passes through with ~11 V gate drive. In the zoomed-in turn-on capture, the narrow breadboard switching spike briefly hits ~1.7 V, and the `LM393N` ignores it without false-tripping.

![Full 1 ms pulse pass](./Scope/SDS00001.png)
![Zoomed-in turn-on edge without false trip](./Scope/SDS00002.png)

#### 2. Threshold Below Load Current (10 kΩ / 510 Ω Divider, V<sub>ref</sub> ≈ 0.58 V)

Dropping the bottom divider resistor to `510 Ω` puts V<sub>ref</sub> at ~0.58 V, below the shunt plateau. The `LM393N` triggers `IR2110S` Pin 13 (`SD`) and shuts the gate off in about **`350 to 400 ns`**. Even though the MCU keeps `LIN` HIGH for the rest of the `1 ms` pulse, the gate stays latched OFF until the next rising edge.

![Overcurrent cutoff and latch](./Scope/SDS00003.png)
![Zoomed-in 350 ns hardware cutoff](./Scope/SDS00004.png)

---

## 5. Capacitor Bank Controller & ADC Sensing Stage (Current)

![Capacitor Bank Charge/Discharge Controller and ADC Sensing](./Schematics/Cap-bank.png)

- **LTspice file:** [Cap_control.asc](./Simulations/Cap_control.asc)

**Goal:** Charge the `4 mF` capacitor bank to a controlled voltage, isolate it from the 12 V supply right before firing a pulse, discharge it safely when stepping down to lower test voltages (for small inductors), and clamp/filter the shunt and bank voltages for the STM32 ADC.

**Component requirements & choices:**

As with the driver stage, the parts used here are just what I had on hand; any alternatives that meet the same basic requirements work fine:

- **Capacitor bank (`4 x 1 mF` electrolytics in parallel):** Keeps voltage droop around ~1% on a 50 µs pulse and ~4% on a 200 µs pulse at 20 A peak.
- **Charge & discharge transistors (used `2N2222A` and `2N2907`):** Only need general-purpose NPN/PNP BJTs rated for a few hundred milliamps (500 mA+ leaves plenty of headroom for ~110 mA peak charge/discharge current) with low saturation drop. `Q3` level-shifts the 3.3 V `Mcu_charge` signal to drive the high-side PNP `Q2`, while `Q1` handles active-high discharge. `47 kΩ` pull-downs (`R12`, `R13`) keep both inputs off while STM32 pins float during boot/reset, and `R3` (`4.7 kΩ`) holds `Q2` off when idle.
- **Charge/discharge resistors (`100 Ω` in schematic, `3 x 330 Ω` 1/4 W in parallel on hardware):** Targets a ~1.5 to 2 s full 0 to 12 V charge/discharge (`5*tau ≈ 2.0 to 2.2 s`) without needing bulky high-wattage resistors. Total stored energy at 12 V is only ~0.29 J (~0.1 J per resistor across three parallel 1/4 W parts), and even if both charge and discharge accidentally turn on at the same time, each `330 Ω` resistor only dissipates ~0.11 W.
- **Direct shunt ADC sensing (no op-amp buffer):** At `0.11 Ω`, 20 A gives 2.2 V (30 A full scale at 3.3 V, ~7.3 mA per 12-bit ADC step). Since the shunt is already very low impedance, no buffer op-amp is needed (and common single-supply op-amps like the `LM358` are too slow for microsecond ramps anyway).
- **ADC input clamping (`1N4148` split clamp instead of a Zener):** Low-voltage 3.3 V Zeners have a soft knee and leak current well before 3.3 V, which bends readings in the 18 to 25 A region. Instead, the shunt feeds the ADC through a split clamp (`47 Ω` -> dual `1N4148` diodes to 3.3 V and GND -> `47 Ω` -> `180 pF` ceramic cap to GND). Because `1N4148` is a fast small-signal silicon diode (not a Schottky), two resistors are needed: `R11` limits surge current through the external diodes, while `R10` caps any remaining current entering the STM32's internal ESD diodes to a few milliamps. (A low-capacitance signal Schottky like a `BAT54S` can work with a single resistor, though large power Schottkys like `1N5819` add too much junction capacitance here.) Total RC delay is ~17 ns, and `C3` gives the ADC a local charge reservoir.
- **Live V<sub>cap</sub> sensing:** Because the `STM32F401` only has one ADC, it stays dedicated to the shunt at full sampling speed during the ramp. V<sub>cap</sub> is sampled right before the pulse and right before MOSFET turn-off (while still under load, capturing both capacitive droop and bank ESR sag) through a `4.7 kΩ` / `1.5 kΩ` divider with a `1 nF` cap (~2.90 V at 12 V, 3.3 V full scale at ~13.6 V, ~1.14 µs time constant).

**Status:** Currently being tested on the bench. Next step after this is the 4-wire DCR stage before connecting all blocks together and writing the firmware.
