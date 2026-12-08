# Power-L-Meter

An open-source multi-frequency inductance (up to 200 kHz), ESR, and high-current saturation (I<sub>sat</sub>) meter built specifically for power electronics.

> **Status:** Early design & prototyping — currently building and testing the MOSFET pulse driver stage.

## Why I'm Building This

I was working on my graduation project in power electronics and needed a reliable way to test inductors. Unlike resistors or capacitors, inductors rarely come with datasheets or known specs—especially salvaged or locally sourced ones. Plenty of my previous power electronics attempts failed because of wrong inductor values, unknown saturation currents, high ESR, or simply not being able to find the exact part I needed.

Winding your own inductors isn't very hard, but actually knowing the values of what you wound is the challenging part. That's why I decided to build my own inductance meter tailored specifically for power electronics.

## Design Plan

I'm currently in the design phase, and here is the plan so far:

### 1. Saturation Current (I<sub>sat</sub>) — Pulse Test *(Currently Working On)*
1. Charge a capacitor bank to a set voltage (V<sub>cap</sub>).
2. Pulse the inductor through the capacitor bank, a low-side MOSFET, and a current shunt resistor.
3. Sample both the shunt voltage (inductor current) and V<sub>cap</sub> during the pulse.
4. While the core is unsaturated, current ramps up linearly (`di/dt = V/L`). As soon as the coil hits saturation, its inductance drops sharply—causing current to climb much faster and the slope to become noticeably steeper.
5. The MCU detects that slope jump, cuts off the pulse, and logs the captured waveform to calculate I<sub>sat</sub> and the inductance curve.

### 2. Multi-Frequency Inductance (L) Measurement — Up to 200 kHz *(Pre-Test)*
Preceding the high-current pulse test, the meter will measure small-signal inductance across multiple frequencies (targeting up to **200 kHz** for now) to see how the core behaves near real switching frequencies. Knowing L beforehand also lets us pick a safe **charge voltage** for the capacitor bank so the current ramp stays well within our `1 µs` minimum pulse width—even for very small inductors—without overshooting into dangerous currents.

### 3. ESR Measurement
ESR can be extracted during the multi-frequency AC test by measuring the voltage-to-current magnitude and **phase shift** across the inductor (alongside DC resistance). Since high-Q power inductors sit very close to a 90° phase angle at higher frequencies, getting accurate AC ESR this way will require careful phase calibration—or supplementing it with an RLC ringdown decay check.

## Hardware & MCU Choice

I want to make this design accessible to anyone, anywhere—that's why I'm sticking to the simplest, most widely available components possible.

- **MCU (`STM32F401`):** I chose the STM32F401 because it's what I had lying around, and it's cheap and powerful. Any decent MCU with a **fast ADC** will work well here. Preferably, you'd pick one with a **built-in DAC** for the multi-frequency inductance/ESR stage (since the F401 doesn't have an internal DAC, I'll handle excitation with filtered PWM or an external DAC).
- **Pulse Driver:** Starting with a discrete, jellybean-component MOSFET driver so anyone can reproduce or tweak it easily without relying on hard-to-find ICs.

For full details on why I chose each part, what you can substitute it with, and how the circuit works, check out the **[Design Logs](https://github.com/AhmedH2O/Power-L-Meter/blob/main/Design-Logs.md)**.

## Contributing

Contributions, circuit suggestions, and test feedback are very welcome—especially on the **multi-frequency inductance and ESR stage (up to 200 kHz)**. Head over to the **[Discussions](https://github.com/AhmedH2O/Power-L-Meter/discussions)** tab to share ideas or join the build.

## Current Progress

- [x] Discrete 4-BJT MOSFET gate driver schematic & LTspice simulation
- [ ] Bench verification on dummy load & oscilloscope captures
- [ ] Capacitor bank charging stage & first real inductor saturation sweep
- [ ] Multi-frequency small-signal L (up to 200 kHz) and ESR measurement stage
- [ ] STM32 firmware for pulse control & `di/dt` slope detection
