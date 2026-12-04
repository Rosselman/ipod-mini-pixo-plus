# baselines/

Put **your own** stock Apple iPod mini 2G `1.4.1` firmware here as `stock_mdfw.bin`
(or pass an Apple `1.4.1` `.ipsw` directly with `--input`).

Accepted container formats: `macpod_32m` (33,554,432 B), `winpod_39m` (41,094,144 B),
`partition_raw`, `compact_ata`, and `.ipsw`.

Genuine stock `1.4.1` `osos` SHA-256:
`346504450c5201a632cafa38312093fc04b402b4ca37c79d7ca4a4167bb8f34d`
(`34650445...bb8f34d`). The builder reports `stock_osos_sha256` in
`build/build_manifest.json`; it should match.

Firmware binaries are copyrighted by Apple, so everything here except this
file is git-ignored and never distributed. Never edit files in this folder:
builds write to `build/`.

See the [root README](../README.md) for how to dump your firmware.
