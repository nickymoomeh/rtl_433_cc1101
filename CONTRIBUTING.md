# Contributing and testing

Thank you for taking an interest in the project. It is an experimental, receive-only companion for the M5Stack Cardputer Zero with the Cap CC1101; feedback and patches are welcome.

## Hardware reports

When opening an issue, please include:

- Cardputer Zero board and cap revision, if known, OS version and kernel (`uname -a`, `cat /etc/os-release`).
- Companion version (`rtl_433_cc1101 -V`) and upstream rtl_433 version (`rtl_433 -V`).
- Frequency, antenna, modulation mode, complete command and approximate test duration.
- Which device you expected to receive and what was observed. Distinguish activity detection from successful protocol decoding.
- Relevant diagnostic output, with sensor IDs, precise timestamps, hostnames, personal paths and other identifying details removed. Do not post private RF payloads.
- If a GPIO issue occurred, include relevant `gpioinfo` and `pinctrl get 14-15` output after removing unrelated personal information.

If reporting a loss of reception, compare a dedicated mode against mixed mode before assuming a decoder defect. It is expected that time-shared reception misses some packets.

## Development

Run `python3 -m unittest discover -s tests -v` before submitting changes. Use mock GPIO/SPI objects or synthetic fixtures where possible. Do not run radio control code on an unsupported board. Keep changes receive-only and compatible with Debian's libgpiod v2 Python API.

For a new FSK profile, document the expected rate, bandwidth and deviation, the test conditions and the actual decoded protocol. Avoid claims of blanket device support without hardware evidence.

Contributions are accepted under the project's GPL-2.0-or-later licence.
