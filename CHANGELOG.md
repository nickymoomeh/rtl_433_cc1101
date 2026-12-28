# Changelog

## 0.4.0 (experimental)
- Add --mixed to alternate between OOK and generic 2-FSK reception at one
  frequency, with separate persistent rtl_433 processes and combined output.
- Default dwell: four seconds each, jittered; adjustable using --ook-dwell
  and --fsk-dwell. Brief extension for in-progress bursts; no cross-mode
  concatenation. This is not simultaneous reception.
- Exclusively request GPIO14 and GPIO15 using libgpiod for all receive modes;
  release both and restore previous pin functions on Ctrl+C, SIGTERM or
  normal exit. No permanent boot configuration changes.
- Preserve original radio register values across profile changes.
- Generic FSK 0.3.1 confirmed on hardware with repeated CRC-valid WH31L
  reception. v0.4.0 mixed mode decoded both Vauno-EN8822C and WH31L
  in the same live session; both GPIO lines were released on Ctrl+C.
- Packaging revision 0.4.0-2 improves public documentation and includes
  technical notes. Receiver code is unchanged from 0.4.0-1.

## 0.3.1 (experimental)
- Work around the rtl_433 25.02 FSK pulse-file dispatch limitation with
  software-only reconstructed CU8 I/Q, padded for live decoder reads.
- Separate --iq-file replay option and --pulse-file diagnostic output.
- Automatically prepare the known Cardputer Zero GPIO/UART pin functions,
  check for GPIO/UART conflicts and restore changed pin functions on exit.
  --no-auto-pins retains the explicit manual setup path.
- Live edge capture and a synthetic WH31L IQ decode were separately
  validated on hardware. Integrated decoding subsequently verified with
  repeated CRC-valid WH31L reception.

## 0.3.0 (experimental)
- New --fsk-pulse mode: RSSI-gated, kernel-timestamped asynchronous 2-FSK
  symbol transitions streamed to rtl_433 for protocol decoding.
- Adjustable modem data rate, channel bandwidth, deviation, RSSI threshold
  and symbol polarity; optional pulse-file capture and debug statistics.
- Existing OOK, RSSI and WH31L FIFO modes preserved.
- 315 MHz configuration and 869.525 MHz activity detection tested on device.
- Known behavior: initial RSSI can read high for roughly 1–5 seconds before
  stabilizing; readings remain visible, and the cause is unconfirmed.
- Live generic pulse decoding still requires hardware testing; frequency
  hopping and simultaneous reception remain unimplemented.

## 0.2.0 (experimental)
- Added -f / --frequency for a single frequency, with SI suffixes.
- Automatically select the cap's RF switches and program the CC1101 frequency word.
- Added --rssi for basic received-power monitoring (median and peak, no decoding).
- Preserve the original 433.92 MHz register profiles.
- Added unit tests for frequency parsing, register values, switch control,
  restoration and RSSI statistics.
- New bands and RSSI mode await hardware validation.
- General FSK decoding and frequency hopping remain future work.

## 0.1.0
- Initial live OOK and FineOffset-WH31L FSK receiver.
- Tested OOK key/value + JSON output and WH31L decoding on Cardputer Zero.
