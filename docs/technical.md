# Technical notes for rtl_433_cc1101

An independent, receive-only command-line bridge for the M5Stack Cardputer Zero's
CC1101 cap on Raspberry Pi OS / Debian 13. Experimental version 0.4.0.

This is **not** a native CC1101 driver in rtl_433 or an official M5Stack app.
It reuses the installed rtl_433 decoders; no replacement or patch to rtl_433
is required. There is no GUI, background service, or network configuration.

[Return to the quick start](../README.md).

## Installation

On your Cardputer Zero, use the provided Debian package:

    sudo apt install ./rtl433-cc1101_0.4.0-2_all.deb

Or run the source directly after installing dependencies:

    sudo apt install rtl-433 python3-spidev python3-libgpiod coreutils psmisc
    sudo ./rtl_433_cc1101 --help

Designed for Debian's libgpiod Python API v2 and rtl_433 25.02.
The package is architecture-independent Python, but the board connections
are specific to Cardputer Zero.

## Before receiving

Stop any other software using the CC1101 cap, including old test scripts,
gpiomon, Bruce's radio features, or the CC1101 chat app. A lock prevents
two copies of this bridge starting together; it cannot detect all other
radio applications.

The tested Cardputer Zero maps the radio to /dev/spidev0.1; the RF switch
is GPIO14, and the demodulated data output is GPIO15 on gpiochip0. The
cap must be powered and have the appropriate antenna fitted.

**On the tested board only**, the bridge now automatically prepares GPIO14
as the RF switch output and GPIO15 as the receiver input when the pins are
in the familiar Cardputer Zero GPIO or alternate-5 UART modes. It checks
GPIO ownership and whether the UART appears to be in use before changing
anything, refuses unexpected modes, and exclusively reserves both GPIO lines
through libgpiod while receiving. It restores their previous pin functions
on a normal exit or Ctrl+C. These are checks, not a guarantee against every possible
external hardware conflict. Do not run it while another radio or UART
app is using the cap or pins.

If automatic preparation is not appropriate, manually configure the pins
only on the tested board and only if unused:

    sudo pinctrl set 15 ip
    sudo pinctrl set 14 op dh
    sudo rtl_433_cc1101 --no-auto-pins

No boot configuration is modified. The bridge restores the radio registers
it touches and leaves the chip idle on exit, restores the previous GPIO14
output level, and restores pin functions it changed automatically. If you
manually change the GPIO pinmux, that manual change is not undone. A reboot
restores boot-time pin configuration. Ctrl+C, SIGTERM and a normal
timeout run the same cleanup: close decoder processes, restore radio
registers, release both GPIO lines, restore previous pin functions. A
forced kill (SIGKILL) releases kernel GPIO ownership but can prevent
restoration of pin functions and radio registers; power loss also prevents
software cleanup. GPIO ownership is not a general SPI bus lock against
other apps.

While receiving, both lines should show consumer rtl433-cc1101 in gpioinfo.
After stopping, neither should remain owned by this companion. Check with:

    gpioinfo -c gpiochip0 14 15

Stop reception and power the unit off before changing antennas or removing
the cap. Do not run this board-specific software on another Pi.

## Examples

Live OOK reception with the usual rtl_433 key/value output:

    sudo rtl_433_cc1101

JSON lines (suitable for piping to other programs):

    sudo rtl_433_cc1101 -F json -M protocol

Only the two tested OOK weather sensor protocols:

    sudo rtl_433_cc1101 -R 12 -R 230

Pulse analyzer without enabled device decoders:

    sudo rtl_433_cc1101 -A -R 0

Listen specifically for the FineOffset-WH31L lightning sensor:

    sudo rtl_433_cc1101 --fsk
    sudo rtl_433_cc1101 --fsk -F json -M protocol

Listen for both OOK and FSK sensors in a single session (experimental):

    sudo rtl_433_cc1101 --mixed -F json --fsk-threshold -75

Run for one hour:

    sudo rtl_433_cc1101 -T 3600 -F json

See all supported options with --help. The underlying rtl_433 decoder list
is available with rtl_433 -R help. Ctrl+C stops reception.

## Additional bands and RF activity (new in 0.2.0)

    sudo rtl_433_cc1101 -f 868.3M
    sudo rtl_433_cc1101 -f 868.3M -A -R 0
    sudo rtl_433_cc1101 --rssi -f 868.3M -T 600

Frequency inputs are in Hz or with k/M suffixes. Supported tuning ranges
are 300–348, 387–464, and 779–928 MHz, subject to the cap's matching
circuits and appropriate antenna; the actual supported matching bands
are nominally 315, 433, and 868/915 MHz. Only one frequency can be used
at once; hopping is not implemented. Use the 868/915 MHz antenna for that
band, and the 315 MHz antenna for 315 MHz. Raspberry Pi's pinctrl utility
must be installed, and GPIO14/15 must be available for automatic or manual GPIO configuration.

RSSI mode samples approximate in-channel power every few milliseconds
and prints the median and peak over each one-second window. The channel
is nominally 270.8 kHz wide. This mode can indicate signals that the OOK
decoder cannot recognize, including FSK, but it neither identifies nor
decodes them and can miss short bursts. It is not a spectrum analyzer.
Use -F json for machine-readable output and -T to limit the duration.

The WH31L FIFO packet profile can be tuned to another frequency, but is still
only a WH31L decoder. The new --fsk-pulse mode is a separate experiment. Most 868 MHz devices
will need other modulation profiles. The 433.92 MHz tuning/register
profile is unchanged. Other bands and RSSI mode are experimental until
tested on real hardware; modem and synthesizer calibration profiles
have not been optimized per band.

## Experimental general-purpose 2-FSK (updated in 0.3.1)

The existing --fsk mode is unchanged and remains the proven, WH31L-specific
FIFO receiver. The new --fsk-pulse mode uses the asynchronous CC1101 data
output instead of requiring a particular sync word or message length,
gates capture using approximate hardware RSSI, and reconstructs synthetic
CU8 I/Q from the captured mark/space timings. It streams that data into
the installed rtl_433 I/Q file-input decoder. This works around a bug in
rtl_433 25.02, which reads the two tone frequencies from a pulse file but
does not set the FSK flag used to select its FSK decoders.

The I/Q representation is software-generated using two tones at ±40 kHz
and synthetic silence. Individual captured durations are mapped to 1 MHz
samples with continuous phase. Each burst is padded to the decoder's
262144-byte input block size to support live processing. This is not
measured I/Q: amplitude, exact RF frequency offsets, SNR, noise, and time
between bursts cannot be inferred from it. Do not use reconstructed I/Q
for signal-strength or RF spectrum analysis. The --fsk-debug peak RSSI
comes directly from the CC1101 and is approximate. Use decode wall time
rather than relative file-input sample positions.

Start with the known lightning sensor as a test case (433 MHz antenna):

    sudo rtl_433_cc1101 --fsk-pulse -R 190 -F json --fsk-debug -T 180

Try the opposite symbol polarity if bursts are seen but not decoded:

    sudo rtl_433_cc1101 --fsk-pulse -R 190 -F json --fsk-debug --invert-fsk -T 180

To enable the rtl_433 default set of decoders, omit -R:

    sudo rtl_433_cc1101 --fsk-pulse --fsk-debug

To save a replayable synthetic I/Q file for troubleshooting (new file only):

    sudo rtl_433_cc1101 --fsk-pulse --fsk-debug --iq-file /tmp/fsk-capture.cu8 -T 180
    rtl_433 -r /tmp/fsk-capture.cu8 -s 1000000 -f 433.92M -R 190 -F json

Optionally add --pulse-file /tmp/fsk-pulses.ook to save text mark/space
timings for inspection. Direct FSK playback from this text format does
not work with the stock rtl_433 25.02 pulse reader.

The default modem settings are approximately 17.26 kbps, 270.8 kHz RX
filter width and 41.3 kHz frequency deviation, adapted from the validated
WH31L profile. Other sensors may need different parameters. Example:

    sudo rtl_433_cc1101 --fsk-pulse --fsk-rate 10000 --fsk-bandwidth 203125 --fsk-deviation 25000

The hardware selects the nearest available register settings. The startup
message prints actual configured rates. The Raspberry Pi GPIO event
interface and Python may lose edges with some higher-rate signals; the
initial bounds are conservative and sequence gaps are reported with
--fsk-debug. The gate defaults to -85 dBm and can be adjusted, for example
--fsk-threshold -92. A signal below the threshold will not be passed to
the decoder; continuous interference can also prevent successful capture.

Diagnostic FSK pulse blocks contain nominal (not measured) tone frequency estimates.
No raw I/Q, accurate RF level metadata for rtl_433, LoRa demodulation,
simultaneous OOK/FSK reception, or automatic modem-profile scanning
is provided. rtl_433 still selects/decodes the protocol; not every FSK
device will work with a single modem configuration. The live reconstructed I/Q path has decoded the WH31L on real Cardputer
Zero hardware using --fsk-threshold -75. Other FSK modem profiles remain
experimental.

## Mixed OOK / FSK reception (new in 0.4.0)

    sudo rtl_433_cc1101 --mixed -F json --fsk-threshold -75 --mixed-debug -T 600

The same CC1101 alternates between asynchronous OOK and asynchronous
2-FSK at the selected frequency. Two persistent rtl_433 decoder processes
receive each mode's data and share stdout; JSON is recommended. Omit -R
to enable the usual rtl_433 default protocols in both processes. GPIO
ownership is held throughout the session, not released on each switch.
The default slot is approximately four seconds for each modulation, with
±10% jitter to avoid regularly missing periodic transmitters. An active
burst can extend a slot by up to about 150 ms; incomplete captures are
discarded when switching. For more time receiving ordinary OOK sensors:

    sudo rtl_433_cc1101 --mixed --ook-dwell 8 --fsk-dwell 4 -F json --fsk-threshold -75

Dwell values are seconds (0.5–300); --mixed-debug prints mode transitions
to stderr. The generic FSK tuning flags and capture files remain available
and apply only to the FSK slots. Mixed mode supports one stdout format:
kv or json. The default command without --mixed still receives only OOK.

The CC1101 has one hardware demodulator; this is time-sharing, not
simultaneous reception. The bridge cannot hear an OOK transmission in
an FSK slot, or vice versa, and switching also introduces a short blind
interval. A single modem profile cannot decode every FSK device.
For maximum reception of one modulation, choose its dedicated mode.
Full SDR-equivalent reception is not possible on this hardware. Mixed
mode was validated on a Cardputer Zero using a Vauno-EN8822C and a
FineOffset-WH31L during one session; clean GPIO release on Ctrl+C was
confirmed. Broader hardware and long-running tests are still needed.

## Known behavior

- The RSSI monitor can show temporarily elevated values during the first
  few seconds of reception. Observed at 315 MHz and 869.525 MHz, with
  settling varying from roughly 1 to 5 seconds; the underlying cause is
  not established. All readings are retained, as genuine transmissions
  may also be received during this time.
- 0.2.0 successfully detected controlled radio transmissions at 869.525
  MHz. The 315 MHz receiver configuration entered RX successfully, but
  no known 315 MHz transmitter was available. 915 MHz remains untested.

## Architecture

OOK mode sets the CC1101 to asynchronous OOK reception at the selected frequency (default 433.92 MHz),
collects hardware GPIO edge timestamps via libgpiod, converts them into
pulse/gap pairs (microseconds), and streams pulse blocks to one running
rtl_433 -r ook:- process. It does not create intermediate capture files.
The default burst split is 10 ms of low signal. OOK output and flags like
-R, -F, -M and -X are passed to rtl_433. OOK timestamps are requested
with -M time:iso (the time represents decoding, not exact RF arrival).
OOK signal strength, noise, and I/Q samples aren't available.

FSK mode sets a fixed modem register profile, with selectable frequency (default 433.92 MHz), for the WH31L, uses
the CC1101 FIFO to read a nine-byte packet and appended status bytes,
and invokes the existing rtl_433 protocol 190 decoder via -y for each
candidate. The displayed time is the host decode time, and rssi_dBm is
an approximate reading from the CC1101 status byte.
Only validated decoder output is emitted, using the original rtl_433
WH31L data keys. FSK supports kv and JSON output, not arbitrary FSK.
FSK FIFO key/value presentation is bridge-generated, not native rtl_433.
The separate --fsk-pulse path gates GPIO symbol transitions using RSSI,
then reconstructs synthetic CU8 I/Q to pass to rtl_433.

The radio can be tuned for only one of these modes and one frequency at a
time. Mixed mode switches the radio profile without restarting the decoder
processes, and will miss some packets during the other profile.
No transmission functionality is implemented.

## Development and tests

    python3 -m unittest discover -s tests -v
    ./build-deb.sh

The preliminary hardware experiments confirmed the radio SPI connection
and reception of OOK weather sensors and the WH31L with individual
scripts. A separate synthetic two-block pipe test confirmed rtl_433
can consume OOK blocks over stdin. Version 0.1.0 was tested on real Cardputer Zero hardware, confirmed
live OOK key/value and JSON output and WH31L FSK. Version 0.2.0 added frequency selection, switching and RSSI monitoring,
and was tested at 315 and 869.525 MHz (see known behavior).
0.3.0 captured live generic FSK-mode bursts on real hardware without
reported GPIO sequence gaps, but stock rtl_433 25.02 did not decode the
FSK pulse-file input. A separate synthetic I/Q test decoded a known
WH31L packet correctly. 0.3.1 combines these paths; live integration decoded repeated
CRC-validated WH31L frames at 433.92 MHz using --fsk-threshold -75.
0.4.0 adds time-sharing between OOK and FSK and exclusive GPIO ownership.
One live mixed-mode session decoded both Vauno-EN8822C and WH31L,
and gpioinfo confirmed both GPIO lines were released on Ctrl+C.
The test started with manually prepared GPIO functions; automatic
restoration of the boot-time UART mux still needs hardware verification.

Next steps: test new bands and RSSI monitor, compare timestamps/packet reception
against an RTL-SDR, test over long sessions, improve burst grouping and
evaluate additional FSK profiles. A possible later upstream contribution
would integrate a CC1101 input backend rather than emulate I/Q.

## License and upstream

GPL-2.0-or-later; see COPYING. Independent project using the installed
rtl_433 program, which is maintained at https://github.com/merbanan/rtl_433.
Pulse stream format: https://github.com/merbanan/rtl_433/blob/master/docs/IQ_FORMATS.md
GPIO Python API: https://libgpiod.readthedocs.io/

rtl_433 25.02 pulse reader and input dispatch (the reason for software I/Q):
https://github.com/merbanan/rtl_433/blob/25.02/src/pulse_data.c
https://github.com/merbanan/rtl_433/blob/25.02/src/rtl_433.c

Cap band switching: https://docs.m5stack.com/en/cap/Cap_CC1101
Hardware switch implementation: https://docs.m5stack.com/en/arduino/projects/cap/cap_cc1101
CC1101 datasheet: https://www.ti.com/lit/ds/symlink/cc1101.pdf
