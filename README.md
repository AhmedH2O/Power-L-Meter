# Power-L-Meter

I was working on my grad project, which was about power electronics, and I needed a way to test the inductors.
Inductors aren't as easily sold with datasheets or known values as other passive components, many of my previous attempts in power electronics
have failed due the use of incorrect inductors or unknown values like saturation current and ESR or even due to not finding what i need, winding your own inductors isnt very hard, but knowing the values can be challenging that is why I decided to build my own inductance meter specifically for power electronics.

I'm currently in the design phase and my plan so far is this : 
1- For the I sat measurement I will fill a capacitor bank with some voltage,
pulse the inductor with a mosfet through the cap bank and a shunt resistor, then messure the current through the shunt and the v cap, as soon as the coil reaches saturation it will 
