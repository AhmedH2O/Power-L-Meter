# Power-L-Meter

An open-source inductance (L), DC resistance (DCR), and high-current saturation (I<sub>sat</sub> = 20A Max) meter built specifically for power electronics.

> **Status:** Prototyping. The pulse driver, overcurrent protection, capacitor bank controller, and STM32 auto-tune + ADC capture pipeline are verified on the bench. Next up: 4-wire DCR stage, then soldering everything together with the STM32F401.

## Why I'm Building This

I was working on my graduation project in power electronics and needed a reliable way to test inductors. Unlike resistors or capacitors, inductors rarely come with datasheets or known specs, especially salvaged or locally sourced ones. Plenty of my previous power electronics attempts failed because of wrong inductor values, unknown saturation currents, or simply not being able to find the exact part I needed.

Winding your own inductors isn't very hard, but actually knowing the values of what you wound is the challenging part. That's why I decided to build my own inductance meter tailored specifically for power electronics.

## Design Plan (v1)

For v1, the goal is a simple and reliable pulse tester that measures inductance (L), saturation current (I<sub>sat</sub>) up to 20A, and DC resistance (DCR). For the longer explanation, schematics, and test results, jump to the **[Design Logs](https://github.com/AhmedH2O/Power-L-Meter/tree/main/Design-Logs)**.

### 1. Inductance (L) and Saturation Current (I<sub>sat</sub>) (Pulse Test)
1. Charge a capacitor bank to a known voltage (V<sub>cap</sub>).
2. Apply a short, controlled pulse across the inductor from the capacitor bank and measure the current through a shunt.
3. Sample the current ramp across the shunt during the pulse, and record V<sub>cap</sub> before and at the end of the pulse.
4. While the core is unsaturated, current ramps up linearly according to V<sub>L</sub> = L * (di/dt). Subtracting the resistive voltage drops in the loop (shunt, switch, and inductor DCR) from V<sub>cap</sub> and measuring that initial linear slope gives the inductance (L).
5. As current keeps rising and the core hits saturation, inductance drops sharply and the current slope becomes noticeably steeper. Tracking where the calculated inductance drops by 20% to 30% from its initial value gives I<sub>sat</sub>.

### 2. DC Resistance (DCR) (Pre-Test)
Before firing the high-current pulse, the meter injects a small known DC current (~100 mA) through the inductor, and measures the voltage drop directly across the inductor leads using separate 4-wire (Kelvin) sense connections so clip and wire resistance do not throw off milliohm readings. Taking readings from both leads using an op-amp amplifier and later subtracting them in code, no specialty sensing ICs needed. This gives the inductor's DCR and lets the pulse calculation account for the winding's voltage drop accurately. *(More details in the [Design Logs](https://github.com/AhmedH2O/Power-L-Meter/tree/main/Design-Logs#6-planned-4-wire-kelvin-dcr-stage--perfboard-migration).)*

## Hardware & Learning Material

I want to make this design accessible to anyone, anywhere, so I'm sticking to simple, widely available components. Any MCU with a fast ADC works fine here 
(I'm using STM32F401 because it's what I had lying around, and it's cheap and powerful).

For full details on component choices, what you can substitute, LTspice simulations, MATLAB captures, and explanations of how the circuit works, check out the **[Design Logs](https://github.com/AhmedH2O/Power-L-Meter/tree/main/Design-Logs)**.

## Contributing

Contributions, circuit suggestions, and design critiques are always welcome. Head over to the **[Discussions](https://github.com/AhmedH2O/Power-L-Meter/discussions)** tab to share ideas, ask questions, or join the build.

## Current Progress

- [x] MOSFET pulse driver and hardware overcurrent protection
- [x] Capacitor bank charge/discharge controller
- [ ] DCR measurement stage
- [ ] Soldered circuit and firmware
- [ ] Final design and front end
