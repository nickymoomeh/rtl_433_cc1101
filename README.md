# rtl_433_cc1101

**A receive-only command-line companion for rtl_433 on the M5Stack Cardputer Zero with the Cap CC1101.**

Turn your Linux-based Cardputer Zero into a portable receiver for supported wireless weather sensors and other compatible sub-GHz devices, without plugging in a separate RTL-SDR dongle.

This is an independent, experimental community project (v0.4.0). It uses the real, unmodified [rtl_433](https://github.com/merbanan/rtl_433) for protocol decoding. It is not an official M5Stack application, an rtl_433 fork, or a native SDR driver. There is no GUI, background service, or transmit functionality.

## Quick start

### Requirements

- M5Stack **Cardputer Zero** (Linux-based Compute Module 0), with the **Cap CC1101** fitted.
- Correct antenna for the selected frequency. Power off before changing the antenna or cap.
- Debian 13 (Trixie) / Raspberry Pi OS on the tested Cardputer Zero, with SPI enabled and `/dev/spidev0.1` available.
- `rtl-433` 25.02 or later, Python 3, Python libgpiod v2 bindings, Python spidev, Raspberry Pi's `pinctrl` utility, coreutils and psmisc.

The hardware mapping is specific to Cardputer Zero. The ESP32-based Cardputer and Cardputer ADV are not supported.

### Install a Debian package

Download [rtl433-cc1101_0.4.0-2_all.deb](dist/rtl433-cc1101_0.4.0-2_all.deb) from this repository (open the file and use **Download raw file**), transfer it to the Cardputer Zero, and run from the directory containing it:

```sh
sudo apt update
sudo apt install ./rtl433-cc1101_0.4.0-2_all.deb
rtl_433_cc1101 -V
```

The package is architecture-independent Python; this does not imply compatibility with other boards. Debian's package manager installs the dependencies available from your configured repositories. The Raspberry Pi `pinctrl` utility must already be installed.

The package is unsigned; its [SHA-256 checksum](dist/SHA256SUMS) is provided for download integrity. The package and source have the same GPL-2.0-or-later licence. Packaging revision `-2` updates the documentation only; the receiver code is identical to the hardware-tested `0.4.0-1`.

### Listen

Close any other applications or scripts using the Cap CC1101 or GPIO14/15 first. With the 433 MHz antenna fitted:

```sh
sudo rtl_433_cc1101
```

This listens for OOK signals at 433.92 MHz and displays decoded messages in the familiar rtl_433 key/value format. Press Ctrl+C to stop.

To listen for OOK **and** compatible 2-FSK devices in one session:

```sh
sudo rtl_433_cc1101 --mixed -F json --fsk-threshold -75
```

Mixed mode switches between OOK and FSK roughly every four seconds. It is time-shared, **not simultaneous**. The threshold is an example that worked with the test lightning sensor; weaker signals may need a lower threshold.

## Modes and examples

| Mode | Purpose |
| --- | --- |
| Default / `--mode ook` | OOK pulse reception; lets rtl_433 choose the decoder. |
| `--fsk` | Dedicated FineOffset-WH31L lightning sensor FIFO profile. |
| `--fsk-pulse` | Experimental general-purpose 2-FSK symbol capture and rtl_433 decoding. |
| `--mixed` | Alternates OOK and compatible generic FSK on one frequency. |
| `--rssi` | Approximate channel activity (median and peak RSSI), no decoding. |

```sh
# JSON lines, with the rtl_433 protocol number
sudo rtl_433_cc1101 -F json -M protocol

# Receive a dedicated FineOffset-WH31L FSK lightning sensor
sudo rtl_433_cc1101 --fsk -F json

# General-purpose FSK, with hardware burst diagnostics
sudo rtl_433_cc1101 --fsk-pulse -F json --fsk-threshold -75 --fsk-debug

# Ten-minute mixed scan; show radio mode changes on stderr
sudo rtl_433_cc1101 --mixed -F json --fsk-threshold -75 --mixed-debug -T 600

# Bias mixed mode towards OOK, 8s OOK / 4s FSK
sudo rtl_433_cc1101 --mixed --ook-dwell 8 --fsk-dwell 4 -F json

# OOK on another supported band (fit the correct antenna)
sudo rtl_433_cc1101 -f 868.3M

# RF activity only, e.g. on 869.525 MHz
sudo rtl_433_cc1101 --rssi -f 869.525M -T 60

# Pulse analysis without enabled protocol decoders
sudo rtl_433_cc1101 -A -R 0
```

Use `rtl_433_cc1101 --help` for the supported options and `rtl_433 -R help` for upstream protocol numbers. Selected rtl_433 options such as `-R`, `-F`, `-M`, `-X` and `-A` are supported where appropriate, but this is not a drop-in implementation of every upstream command-line option. Output modes and metadata differ by receiver mode; use `-F json` for mixed reception and automation.

## What has actually been tested?

Tests were conducted with a Cardputer Zero, Debian 13 arm64, rtl_433 25.02, and a Cap CC1101.

| Hardware test | Result |
| --- | --- |
| Live SPI radio identification and RX state | Passed |
| 433.92 MHz OOK | Live decoding of Vauno-EN8822C, Oregon-THGR122N and inFactory-TH |
| Dedicated WH31L reception | Live CRC-validated FSK decoding |
| General-purpose FSK at 433.92 MHz | Repeated CRC-valid FineOffset-WH31L messages via the upstream decoder |
| v0.4.0 mixed reception | Vauno-EN8822C and FineOffset-WH31L decoded in the **same running session** |
| v0.4.0 GPIO cleanup | Both GPIO lines released on Ctrl+C; confirmed with gpioinfo |
| 315 MHz | Radio entered RX; no known 315 MHz transmitter to validate decoding |
| 869.525 MHz | RX activity observed from controlled LoRa/Meshtastic transmissions; power detection only |
| 915 MHz | Not yet tested on air |

The software unit tests also pass (40 tests). These are preliminary single-device results, not exhaustive receiver performance or protocol coverage tests. Long-term reception, additional bands, fresh-boot UART restoration, and compatibility with other system images still need testing.

## Why is this different from an RTL-SDR?

An RTL-SDR supplies raw I/Q samples. rtl_433 can demodulate OOK and FSK from the same sampled RF channel.

The CC1101 instead demodulates signals in hardware and outputs a digital signal. It has to be configured for **one modulation and frequency at a time**. The bridge captures GPIO edge timestamps and feeds OOK pulse data into rtl_433. In generic FSK mode it reconstructs synthetic I/Q from the demodulated symbol timings so the same upstream decoder can process it. The synthetic samples are not actual RF I/Q measurements.

Mixed mode keeps separate rtl_433 decoder processes running and alternates the radio profile, with jitter to avoid sampling periodic transmitters at exactly the same point in their cycles. Some transmissions will be missed. Other FSK devices may require different data rate, deviation, bandwidth or polarity settings.

## GPIO and cleanup

The bridge uses `/dev/spidev0.1`, GPIO14 for the cap's RF switch and GPIO15 for demodulated data. It checks pin ownership and expected pin functions, refuses detected UART conflicts, and reserves both lines for the duration of reception. The tested board's familiar UART/GPIO states are handled automatically where safe.

Ctrl+C, SIGTERM and a normal timeout attempt orderly cleanup: stop the decoders, return the radio to idle, restore modified registers, release GPIO requests and restore previous pin functions. A forced kill releases kernel GPIO ownership but may prevent manual pinmux or radio restoration.

After exit, verify the lines no longer have the companion as a consumer:

```sh
gpioinfo -c gpiochip0 14 15
```

No permanent boot configuration changes are made. Always stop the bridge before starting another application using the radio or pins. Its lock only prevents concurrent instances of the companion; it does not protect against every other radio application.

## Limitations

- One radio, one frequency and one modem profile at a time. No frequency hopping or simultaneous OOK/FSK.
- A single FSK profile will not decode every protocol in the rtl_433 list.
- No raw I/Q, LoRa decoding, spectrum analysis or calibrated rtl_433 RF level/SNR metadata.
- Approximate hardware RSSI can initially read high for a few seconds. All samples are retained.
- Compatible antenna and matching circuitry are required for each band. Frequency configuration is not the same as reception being validated.
- GPIO timestamps and Python capture may lose edges under load. Some short or weak bursts may be missed.
- `Test mode active. Reading samples from file: <stdin>` is expected: rtl_433 is reading live data from a pipe, not replaying prerecorded samples.

See [technical notes](docs/technical.md) for hardware configuration, frequency ranges, troubleshooting, timing, FSK settings and diagnostics.

## Build from source

```sh
git clone https://github.com/nickymoomeh/rtl_433_cc1101.git
cd rtl_433_cc1101
python3 -m unittest discover -s tests -v
./build-deb.sh
sudo apt install ../rtl433-cc1101_0.4.0-2_all.deb
```

Alternatively install the relevant dependencies and invoke `sudo python3 rtl_433_cc1101 --help` directly. The tests use mocks and synthetic signals and do not require hardware.

## Feedback and contributions

Hardware testing on other Cardputer Zero units, additional sensors and frequencies is very welcome. Please see [CONTRIBUTING.md](CONTRIBUTING.md) for useful information to include in a report. The [changelog](CHANGELOG.md) describes each development version.

## Licence and acknowledgements

GPL-2.0-or-later. See [COPYING](COPYING). Thanks to the upstream [rtl_433](https://github.com/merbanan/rtl_433) contributors for maintaining the protocol decoders, M5Stack for the hardware and public documentation, and the open-source Linux GPIO/SPI ecosystem.

This project is not endorsed by or affiliated with M5Stack or the rtl_433 project.
