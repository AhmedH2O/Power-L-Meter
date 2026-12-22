# Bill of Materials — Egypt (`bom-egypt`)

This shopping list is built for complete beginners and engineering students in Egypt. Everything is sourced from two reliable local suppliers that ship nationwide (and have physical walk-in stores):

- **Makers Electronics** (`makerselectronics.com` — Alexandria + nationwide shipping)
- **Free-Electronic** (`free-electronic.com` — Bab El-Louq, Downtown Cairo + shipping)

Because the Power-L-Meter includes a built-in software calibration wizard (saved to STM32 Flash), you do **not** need expensive 0.1% precision resistors—regular cheap 5%–10% 1/4 W carbon-film resistors work great.

---

## Before You Order — Two Ways to Build the Board

1. **Order the custom KiCad PCB** (upload the Gerber files from `Manufacturing-Files/Kicad` to your PCB fabricator) → skip the perfboard row below (**~455 EGP** for all electronic parts).
2. **Hand-solder on a perfboard** (how the prototype in `Design-Logs` was built) → include the `9 × 15 cm` perfboard row (**~473 EGP** total).

---

## 1. Circuit Bill of Materials (All Parts Needed on the Board)

| RefDes | Part | Qty | Primary Link (Makers / Free) | Alternative Link | Est. Unit (EGP) | Subtotal (EGP) |
| :--- | :--- | :---: | :--- | :--- | :---: | :---: |
| `U2` | **STM32F401 Black Pill** (Development Board) | 1 | [Makers Electronics](https://makerselectronics.com/product/stm32f401ccu6-stm32-development-boar/) | Any `STM32F401RCT6` / `STM32F401CCU6` Black Pill | 225.00 | **225.00** |
| `U1` | **IR2110** Gate Driver IC (DIP-14 recommended for easy soldering) | 1 | [Makers Electronics (DIP-14)](https://makerselectronics.com/product/ir2110-high-side-and-low-side-gate/) | [Free-Electronic (`IR2110S`, 80 EGP)](https://free-electronic.com/product/ir2110s-smd/) | 115.00 | **115.00** |
| `Q1` | **IRFZ44N** Power MOSFET (TO-220) | 1 | [Makers Electronics](https://makerselectronics.com/product/irfz44n-n-channel-power-mosfet-transistor-49a-55v-17-5m%CF%89-to-220/) | [Free-Electronic (15 EGP)](https://free-electronic.com/product/irfz44n/) | 16.50 | **16.50** |
| `U4` | **LM358** Dual Op-Amp (DIP-8) | 1 | [Makers Electronics](https://makerselectronics.com/product/lm358-dual-operational-amplifier-dip/) | [Free-Electronic (Op-Amps)](https://free-electronic.com/product-category/components/components-integrated-circui/components-integrated-circui-4-3/page/4/) | 6.00 | **6.00** |
| `U5` | **LM393** Dual Comparator (DIP-8) | 1 | [Makers Electronics](https://makerselectronics.com/product/lm393/) | [Free-Electronic (`LM393P`)](https://free-electronic.com/product/lm393p/) | 5.00 | **5.00** |
| `Q2, Q4` | **2N2222 / 2N2222A** NPN Transistor (TO-92) | 2 | [Makers Electronics](https://makerselectronics.com/product/2n2222-npn-bipolar-transistor-30v-60/) | [Free-Electronic (1 EGP)](https://free-electronic.com/product/2n2222a/) | 0.75 | **1.50** |
| `Q3` | **2N2907 / 2N2907A** PNP Transistor (TO-92) | 1 | [Makers Electronics](https://makerselectronics.com/product/2n2907-to-92-bjt-transistor/) | [Free-Electronic (1.25 EGP)](https://free-electronic.com/product/2n2907/) | 0.75 | **0.75** |
| `D1` | **FR207** (or **UF4007**) Fast Recovery Diode | 1 | [Makers Electronics (`UF4007`)](https://makerselectronics.com/product/diodes-fast-recovery-rectifier-uf4007-1-7v1a-75ns-1a-1kv-do-41/) | [Free-Electronic (`FR207`)](https://free-electronic.com/product/fr207/) | 1.00 | **1.00** |
| `D2–D5` | **1N4148** Fast Switching Diode (DO-35) | 4 | [Makers Electronics](https://makerselectronics.com/product/1n4148-fast-switching-diode-100v-200ma-do-35/) | [Free-Electronic](https://free-electronic.com/product/1n4148/) | 0.50 | **2.00** |
| `C4–C7` | **1000 µF 25 V** Electrolytic Capacitor (`4 mF` bank) | 4 | [Makers Electronics (Rubycon)](https://makerselectronics.com/product/rubycon-capacitor-25v-1000uf/) | [Free-Electronic (2.50 EGP)](https://free-electronic.com/product/electrolytic-capacitor-1000uf-25v/) | 3.00 | **12.00** |
| `C1–C3, C9–C11, C14` | **100 nF (`104`)** 50 V Ceramic Capacitor | 7 | [Makers Electronics (Ceramic Caps)](https://makerselectronics.com/product-category/electronic-components-through-hole/components/capacitors/ceramic-capacitors/) | [Free-Electronic (Ceramic Caps)](https://free-electronic.com/product/ceramic-capacitor-1-8nf-100v-182/) | 0.50 | **3.50** |
| `C8, C13` | **180 pF** (or `220 pF`) 50 V Ceramic Capacitor | 2 | [Makers Electronics (Ceramic Caps)](https://makerselectronics.com/product-category/electronic-components-through-hole/components/capacitors/ceramic-capacitors/) | Ask for `180 pF` or `220 pF` disc ceramic | 0.50 | **1.00** |
| `C12` | **1 nF (`102`)** 50 V Ceramic Capacitor | 1 | [Makers Electronics (Ceramic Caps)](https://makerselectronics.com/product-category/electronic-components-through-hole/components/capacitors/ceramic-capacitors/) | Any `1 nF` (`102`) ceramic cap | 0.50 | **0.50** |
| `R1, R25–R32` | **1 Ω 1/4 W** Resistors (9 in parallel = `~0.111 Ω` shunt) | 9 | [Free-Electronic (1/4 W Resistors)](https://free-electronic.com/product-category/components/components-resistors-poten/components-resistors-poten-2-2/?per_page=24) | [Makers Electronics (Resistors)](https://makerselectronics.com/product-category/electronic-components-through-hole/components/resistors-potentiometers/resistors/page/7/) | 0.20 | **1.80** |
| `R38–R45, R48` | **330 Ω 1/4 W** Resistors (`6` charge + `3` discharge) | 9 | [Free-Electronic (1/4 W Resistors)](https://free-electronic.com/product-category/components/components-resistors-poten/components-resistors-poten-2-2/?per_page=24) | [Makers Electronics (Resistors)](https://makerselectronics.com/product-category/electronic-components-through-hole/components/resistors-potentiometers/resistors/page/7/) | 0.20 | **1.80** |
| *Misc R* | **Assorted 1/4 W Resistors** (see exact count below) | 27 | [Free-Electronic (1/4 W Resistors)](https://free-electronic.com/product-category/components/components-resistors-poten/components-resistors-poten-2-2/?per_page=24) | [Makers Electronics (Resistors)](https://makerselectronics.com/product-category/electronic-components-through-hole/components/resistors-potentiometers/resistors/page/7/) | 0.20 | **5.40** |
| `J1` | **5.08 mm 2-Pin Screw Terminal Block** (`3×` = 6 pins) | 3 | [Makers Electronics (2-Pin)](https://makerselectronics.com/product/pluggable-terminal-b-kf2edgr-5-08-2p/) | [Free-Electronic (3-Pin × 2)](https://free-electronic.com/product/terminal-block-3-pin-kf126-5-0-3p/) | 5.00 | **15.00** |
| *Sockets* | **DIP-8 IC Socket** (for `LM358` & `LM393`) | 2 | [Makers Electronics](https://makerselectronics.com/product/ic-socket-44-base-8-pin/) | [Free-Electronic (0.90 EGP)](https://free-electronic.com/product-category/components/components-ic-sockets/) | 0.75 | **1.50** |
| *Headers* | **40-Pin 2.54 mm Female Header Strip** (cut to fit Black Pill) | 1 | [Makers Electronics](https://makerselectronics.com/product/pin-headers-female-2-54mm-40-pin/) | Any 2.54 mm female header strip | 5.00 | **5.00** |
| *Clips* | **35 mm Alligator / Crocodile Clips** (`2 pairs` = 4 clips: `DUT±` & `Sense±`) | 2 pairs | [Makers Electronics](https://makerselectronics.com/product/metal-crocodile-alligator-clamp-35mm/) | [Free-Electronic (`35 mm`, 2.75 EGP/pc)](https://free-electronic.com/product-category/wires-crocodiles/) | 7.50 | **15.00** |
| *Wire* | **Hookup Wire** (thick ~18 AWG for `DUT±` + thin wire for `Sense±`) | 1 set | Local hardware/electronics shop | Cut from an old 12 V adapter cable + jumper wires | ~20.00 | **20.00** |
| *Board* | **FR-2 Perfboard `9 × 15 cm`** *(skip if ordering the KiCad PCB)* | 1 | [Free-Electronic (`9×15 cm`)](https://free-electronic.com/product/pcb-lineic-fr2-9x15-cm2/) | [Makers Electronics (FR-2 Vero Board)](https://makerselectronics.com/product/pcb-prototype-board-vero-board-fr-2/) | 18.00 | **18.00** |
| | | | | **CIRCUIT BOM TOTAL (with Perfboard)** | | **~473 EGP** |
| | | | | **CIRCUIT BOM TOTAL (if ordering KiCad PCB)** | | **~455 EGP** |

<h6>Tip: If IR2110 is in stock at Free-Electronic for 80 EGP instead of 115 EGP, the total drops to ~438 EGP.</h6>

### Exact Breakdown of the 27 Assorted 1/4 W Resistors
Give this exact list to the shop counter (every value is standard 1/4 W):
- `1×` **6 Ω** (or `4.7 Ω` / `10 Ω`) — `R3` (MOSFET gate resistor)
- `2×` **47 Ω** — `R15`, `R17` (shunt ADC clamp)
- `1×` **100 Ω** — `R46` (`LIN1` series resistor)
- `6×` **500 Ω** (or `470 Ω` / `510 Ω`) — `R4`, `R9`, `R11`, `R14`, `R18`, `R23`
- `2×` **1 kΩ** — `R33`, `R47`
- `1×` **2.2 kΩ** — `R5` (overcurrent reference divider)
- `10×` **5.1 kΩ** (or `4.7 kΩ`) — `R2`, `R8`, `R16`, `R20`, `R21`, `R22`, `R34`, `R35`, `R36`, `R37`
- `3×` **10 kΩ** — `R6`, `R19`, `R24`
- `2×` **47 kΩ** — `R10`, `R13`

<h6>Note: You can buy Free-Electronic's 100-piece or 600-piece 1/4 W kit if you want spares for other projects, or buy just these exact counts loose for ~9 EGP total.</h6>

---

## 2. Tools & Equipment You Will Need (Not Included in Circuit BOM Total)

If this is your first STM32 hardware build, make sure you have these items—**you cannot upload the firmware or power/calibrate the tester without them**:

| Item | Why You Need It | Where to Get It | Approx. Price (EGP) |
| :--- | :--- | :--- | :---: |
| **ST-Link V2 USB Programmer** | **Required to upload firmware to the Black Pill.** It plugs into your PC USB port and connects via 4 included jumper wires to the `3V3`, `GND`, `SWDIO`, and `SWCLK` pins on the Black Pill. | [Makers Electronics (140 EGP)](https://makerselectronics.com/product/st-link-debuggerprogrammer-stm8stm32/) \| [Free-Electronic (220 EGP)](https://free-electronic.com/product/st-link-v2-programmer-stm-emulator/) | ~140 – 220 |
| **12 V DC Power Adapter (1 A – 2 A)** | Powers the `4 mF` pulse capacitor bank, gate driver, and op-amps. Any working 12 V wall brick (such as an old Wi-Fi router adapter) works fine—cut the plug off or use a DC jack into `J1`. | [Makers Electronics (12 V 2 A)](https://makerselectronics.com/product/high-quality-adapter-12v-2a-with-si/) | ~100 – 150 |
| **USB-C Data Cable** | Connects the Black Pill to your PC so the Python desktop app can control the tester and read data. Must be a **data** cable (not a charge-only phone cable). | [Makers Electronics (USB Cables)](https://makerselectronics.com/product-category/wires-cables-heat-shrink/usb-cable/) | ~40 – 60 |
| **Digital Multimeter (Any Basic DMM)** | Required once during the guided **Calibration Wizard** (measures R<sub>chg</sub>, `3.3 V`, `12 V`, and millivolt shunt/sense voltages so the tester becomes accurate). | Any basic `200 Ω` / `200 mV` / `20 V` multimeter | *(Bench tool)* |
| **Soldering Iron, Solder & Flux** | To assemble the PCB or perfboard. Use thick solder/copper wire along the `C4–C7 → DUT+ / DUT- → Q1 → R_shunt → GND` high-current path. | Local hardware / electronics shop | *(Bench tool)* |

---

## 3. Recommended Component Alternatives (If Out of Stock)

If your supplier is out of a specific part, these drop-in or near-drop-in swaps work cleanly:

| Original Part | Good Alternatives | Supplier Link / What to Watch Out For |
| :--- | :--- | :--- |
| **`STM32F401RCT6` / `CCU6`** | **`STM32F411CEU6` Black Pill** | Same Black Pill pinout and USB setup; runs the same firmware cleanly (just select `STM32F411CE` in CubeIDE). |
| **`IR2110` / `IR2110S`** | **`IR2113`** (drop-in) or **`TC4427` / `ICL7667`** | **Prefer DIP-14 `IR2110` / `IR2113`**—it avoids SMD soldering and has the built-in latched `SD` hardware shutdown pin. Cheap `TC4427`/`ICL7667` drivers lack an `SD` latch pin and would require extra logic to keep hardware overcurrent protection. |
| **`IRFZ44N`** | **`IRF3205`** (20 EGP), **`IRL540N`**, **`IRF1404`**, **`STP55NF06`** | [IRF3205 at Makers (20 EGP)](https://makerselectronics.com/product/irf3205-n-channel-power-mosfet-trans/) is actually an upgrade (`8 mΩ` vs `17.5 mΩ` R<sub>DS(on)</sub>). Avoid high-voltage `400–600 V` MOSFETs (`IRF740`/`IRF840`)—their high on-resistance wastes too much voltage at 12 V. |
| **`FR207`** | **`UF4007`** (1 EGP), **`HER207`**, **`HER308`**, **`1N5822`** | [UF4007 at Makers (1 EGP)](https://makerselectronics.com/product/diodes-fast-recovery-rectifier-uf4007-1-7v1a-75ns-1a-1kv-do-41/) is ultrafast (`75 ns`). **Never** use a slow `1N4007` rectifier diode here. |
| **`2N2222A` & `2N2907A`** | **`BC337` (NPN) + `BC327` (PNP)** | [BC337 at Makers (0.75 EGP)](https://makerselectronics.com/product/bc337-npn-amplifier-transistor-800ma/) handles `800 mA` easily. **Watch the pinout:** `BC337`/`BC327` (`C-B-E`) are reversed compared to `2N2222A`/`2N2907A` (`E-B-C`). Avoid `100 mA` `BC547`/`BC557` since DCR draws `~210 mA`. |
| **`LM393`** | **`LM2903`** (drop-in) or **`LM339`** (14-pin quad) | Must be a ground-sensing single-supply open-collector comparator. **Do not** substitute `LM311` (cannot read down to `0 V`) or `LM358` (too slow for sub-µs fault cutoff). |
| **`LM358`** | **`LM2904`** (drop-in) or **`MCP6002`** (3.3 V rail-to-rail) | Any dual single-supply ground-sensing op-amp works; `MCP6002` powered from `3.3 V` gives lower offset. |
| **`500 Ω`, `5.1 kΩ`, `6 Ω` Resistors** | **`470 Ω`/`510 Ω`**, **`4.7 kΩ`**, **`4.7 Ω`/`10 Ω`** | Don't stress over exact resistor values—the Python Calibration Wizard measures your real divider ratios and amplifier gains automatically. |
| **`330 Ω` 1/4 W Charge Bank** | **`330 Ω` 1/2 W or 1 W Metal-Film** | Optional upgrade: stays cooler during manual `HOLD_DCR` calibration holds with less thermal drift. |
