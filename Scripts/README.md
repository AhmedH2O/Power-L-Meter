# Power-L-Meter — Firmware & Python Desktop Analyzer

This folder contains the two software components for the Power-L-Meter:

- **`Python_application/` (`power_l_analyzer.py`)** — Single-file Python (`PySide6`) desktop app for 2-way USB control, real-time plotting, guided calibration, nonlinear SMPS design calculations, HTML datasheet reports, and LTspice/Simulink exports.
- **`Stm32_firmware/` (`main.c`, `usbd_cdc_if.c`)** — `STM32F401RCT6` (Black Pill) firmware handling USB CDC communication, `42 MHz` (`2.80 MSPS`) DMA shunt capture, hardware one-pulse gate control (`TIM2_CH3`), 4-wire Kelvin DCR averaging, safety checks, and Flash calibration storage.

---

## Verified Capabilities & Range

| Parameter | Verified Capability | Notes |
| :--- | :--- | :--- |
| **Inductance Range (L<sub>0</sub>)** | **`~2 µH` – `30 mH`** *(saturation sweet spot: **`5 µH` – `6 mH`**)* | Drops automatically to `5.5 V` below `~20 µH` (≥20 ramp points down to `~2.1 µH`); `2.6 ms` max pulse reaches `19 A` up to `1.6 mH`, `5 A` up to `6 mH`, and `1 A` up to `30 mH`. |
| **Saturation Current (I<sub>sat</sub>)** | **`0.5 A` – `17.5 A`** *(hardware trip at **`~19.1 ± 0.03 A`**)* | Analog `LM393` + `IR2110S` sub-µs cutoff latches MOSFET OFF safely on every pulse; `7.1 mA/LSB` current step (`12-bit`). |
| **4-Wire Kelvin DCR Range** | **`~1 mΩ` – `640 mΩ`** *(precision Kelvin)* | `~0.19 mΩ/LSB` step, `±0.27 mΩ` measured repeatability (`5×` 20 ms mains-cycle average). Auto-corrects reversed Sense clips; detects `> 0.64 Ω` (with rough V<sub>cap</sub> estimate) and disconnected leads. |
| **ADC Sampling Speed** | **`2.80 MSPS`** (`42 MHz` OC) / **`1.40 MSPS`** (`21 MHz` stock) | `2048` samples/shot via DMA; auto-picks fastest fitting sample time (`3 / 15 / 28 / 56` cycles). Verified `< 0.2%` agreement between `42 MHz` and `21 MHz`. |
| **Outputs & Simulation Models** | **HTML datasheet**, **5× PNGs**, **25-pt CSV LUT**, **LTspice `flux=table()`** | Every test saves cleanly into its own timestamped folder inside `captures/`. |

---

## 1. Flashing the STM32 Firmware (`Stm32_firmware/`)

If you are building this from scratch, **you will need an ST-Link V2 USB programmer** (a small USB stick with 4 jumper wires that connects your PC to the 4 programming pins on the back edge of the Black Pill: `3V3`, `GND`, `SWDIO`, `SWCLK`).

1. Install **STM32CubeIDE** (free from STMicroelectronics) and create/open the `STM32F401RCT6` project (`HSE = 25 MHz` → `84 MHz` SYSCLK, `48 MHz` USB CDC, `ADC1` + `DMA2_Stream0`, `TIM2_CH3` on `PB10` in One-Pulse PWM Mode 2, `PA0` with internal Pull-up).
2. Drop `main.c` into `Core/Src/main.c` and add the 2-line `usb_rx_callback()` hook in `USB_DEVICE/App/usbd_cdc_if.c`.
3. Plug the **ST-Link V2** into the Black Pill's 4 SWD pins (`3V3`, `GND`, `SWDIO`, `SWCLK`) and into your PC, then click **Build (`Ctrl + B`)** and **Run / Flash**.
4. Once flashed, unplug the ST-Link V2 and plug a normal **USB-C data cable** straight into the Black Pill—Windows will detect it as a Virtual COM Port (e.g., `COM7`).

---

## 2. Installing & Running the Python App (`Python_application/`)

Requires **Python 3.9+**. Install dependencies once:

```bash
pip install PySide6 pyserial numpy scipy matplotlib
```

Run the app:

```bash
python Python_application/power_l_analyzer.py
```

1. Turn ON the **12 V** supply and connect the Black Pill over USB-C.
2. Select the COM port in the top bar and click **Connect** (your stored Flash calibration loads automatically).
3. Clip the heavy `DUT+`/`DUT-` power leads to the inductor and clip `Sense+`/`Sense-` onto the inductor's leads inside the power clips.
4. Type a **Part Label** and click **▶ Run Test** (or press the physical **`KEY`** button on the Black Pill).
5. Click **Load CSV** anytime to re-analyze saved `raw_capture.csv` files offline without hardware connected.

---

## 3. Application Tabs & Controls

- **Tab 1 — Analyzer:** 4 top KPI cards (L<sub>0</sub>, I<sub>sat</sub> (-20% / -30%), DCR, Core Class & Bottleneck), two full-size plots (L<sub>diff</sub>(I) & L<sub>sec</sub>(I) on the left; toggleable **Ψ(I)** / **Energy E(I) vs. Copper Loss** on the right), **Pre-tests (`0–5`)** and **Averaged Shots (`1–10`)** spinboxes, a **live Savitzky-Golay smoothing slider**, Dark/Light theme toggle, **Copy LTspice Model**, and **Open HTML Report**.
- **Tab 2 — Diagnostics & Console:** Full-size **I(t) Ramp + Live V<sub>L</sub>(t)** and **Shot-to-Shot Residuals** plots plus a raw two-way serial console.
- **Tab 3 — Calibration Wizard:** Guided step-by-step cards using **one multimeter** (`CAL_RCHG` → `CAL_VREF` → `CAL_VCAP` → `CAL_SHUNT` → 2-point `CAL_S1`/`CAL_S2` → `CAL_ZERO` / `CAL_LOOP` → `SAVE TO FLASH`) with live telemetry and a **`10 s` thermal guard countdown** during `HOLD_DCR`.
- **Tab 4 — Nonlinear SMPS Calculator:** Choose **Buck**, **Boost**, or **Buck-Boost** and enter V<sub>in</sub>, V<sub>out</sub>, I<sub>out</sub>, f<sub>sw</sub>, and coil temperature. Solves true ripple ΔI<sub>L</sub> on the measured nonlinear L<sub>diff</sub>(I) curve, plots the [I<sub>min</sub> .. I<sub>avg</sub> .. I<sub>peak</sub>] ripple band directly onto L(I), estimates hot copper loss, and reports **PASS / MARGINAL / FAIL**.

---

## 4. Exported Folder, LTspice & Simulink Lookup Tables

Each test creates one folder under `captures/YYYYMMDD_HHMMSS_<PartLabel>_<L0>uH/`:

```text
├── raw_capture.csv       # Raw MCU capture (reloadable via Load CSV)
├── report.html           # Printable datasheet with all tables & embedded plots
├── lut_25pt.csv          # 25-point LUT (I, L_diff, L_sec, Psi, Energy, P_cu)
├── ltspice_model.txt     # Copy-paste LTspice flux=table(x, ...) + Rser
└── plots/                # 5 full-size high-res PNG charts
```

- **LTspice:** Place an inductor (`L`), right-click it, paste the `flux=table(x, ...)` line from `ltspice_model.txt` (or click **Copy LTspice Model**) into the **Value** field, and enter the measured DCR into **Series Resistance (`Rser`)**.
- **MATLAB / Simulink:** Load `lut_25pt.csv` into a **Simscape Electrical Nonlinear Inductor** block (*Tabulated magnetic flux vs. current*: `I_A` vs. `Psi_uWb * 1e-6`) or use `I_A` and `L_diff_uH * 1e-6` in a standard **1-D Lookup Table** block.

---

## 5. USB Serial Commands (`115200` baud, CR/LF)

| Command | Description |
| :--- | :--- |
| `TEST [warmup] [shots]` | Run full auto-ranging test (default `2` warm-ups, `5` shots; aborts cleanly on missing 12 V or open circuit) |
| `INFO` / `HELP` / `STOP` | Print stored calibration + live voltages / command list / turn all outputs OFF |
| `ADC_CLK 42` / `ADC_CLK 21` | Switch ADC between `42 MHz` (`2.80 MSPS`) overclock and `21 MHz` (`1.40 MSPS`) stock |
| `HOLD_RAIL` / `HOLD_DCR` | Hold rail charged (`30 s` timeout) or DCR active (`10 s` thermal timeout) for DMM measurement |
| `CAL_RCHG <ohm>` / `CAL_VREF <mV>` / `CAL_VCAP <V>` | Calibrate charging bank, MCU 3.3 V reference, and V<sub>cap</sub> divider |
| `CAL_SHUNT <v_sh_mV> <v_330_V>` | Single-multimeter shunt calibration using voltage across `9×1 Ω` shunt and `6×330 Ω` bank |
| `CAL_S1 <mV>` / `CAL_S2 <mV>` | Cold `120 ms` pulse 2-point gain & offset calibration for `LM358` `Sense+`/`Sense-` |
| `CAL_ZERO` / `CAL_LOOP <known_R_ohm>` | Null shorted-clip milliohm offset / measure pulsed MOSFET + cap ESR + clip resistance |
| `SAVE` / `DEFAULTS` | Store calibration permanently to Flash Sector 5 (`0x08020000`) or restore defaults |
