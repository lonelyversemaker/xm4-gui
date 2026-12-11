# Sony WH-1000XM4 firmware 3.0.1

[Описание прошивок на русском](README.md) · [Installation guide](../../README.md#installing-firmware) · [Backup and NVDM](../../README.md#working-with-nvdm)

All four files target the **WH-1000XM4** (MDRID294300). The headset reports **3.0.1** with each one. Choose by filename and use the SHA-256 checksum to verify the download.

| Download | What happens when powered on without an audio cable | Mode controls |
| --- | --- | --- |
| [Sony stock](https://raw.githubusercontent.com/SharpRoma/xm4-gui/main/firmware/3.0.1/UPG_3.0.1_enc.bin) | Noise cancelling (ANC) starts on. | Standard Sony controls. Reinstallation over stock 3.0.1 and reconnection to the Mac were tested. |
| [Start with both modes off](https://raw.githubusercontent.com/SharpRoma/xm4-gui/main/firmware/3.0.1/WH-1000XM4_3.0.1_wireless-start-off_experimental.bin) | ANC and Ambient Sound are off after “Power on”. | Either mode can still be selected using CUSTOM or Sound Connect. |
| [Start with Ambient Sound](https://raw.githubusercontent.com/SharpRoma/xm4-gui/main/firmware/3.0.1/WH-1000XM4_3.0.1_wireless-start-ambient_experimental.bin) | Ambient Sound lets you hear your surroundings immediately after “Power on”. | CUSTOM keeps its usual cycle. ANC is also available in Sound Connect. |
| [No noise cancelling](https://raw.githubusercontent.com/SharpRoma/xm4-gui/main/firmware/3.0.1/WH-1000XM4_3.0.1_no-anc_off-ambient_experimental.bin) | Both modes are off after “Power on”. | CUSTOM cycles between Off and Ambient Sound. **The noise-cancelling button in Sony Sound Connect cannot be pressed.** ANC cannot be selected in this build. |

The CUSTOM behaviour above applies when the button is assigned to Ambient Sound Control. The owner tested all three experimental images on one WH-1000XM4 using macOS and confirmed the Sound Connect button behaviour on the no-ANC build.

## Verify and install

1. Download your chosen BIN and open Terminal in its folder. To check one image, run the command below with its filename and compare the result with the matching entry in the [SHA-256 list](SHA256SUMS).

   ```sh
   shasum -a 256 WH-1000XM4_3.0.1_no-anc_off-ambient_experimental.bin
   ```

2. Before every operation, disconnect the headset from Sony Sound Connect, the phone and all other devices. Keep it connected over Bluetooth only to the computer running XM4 Controls. Save an NVDM backup. Select the downloaded image in the firmware panel. For any of the three experimental BIN files, verify the checksum and enable **Allow unknown images**.
3. After any reflash the headset reboots and flashes blue. This is normal. Wait for the utility to finish, reconnect to the computer, then check the version and the behaviour of the chosen image. Bluetooth recovery following a failed boot remains unverified.

If you downloaded all four BIN files and `SHA256SUMS` to the same folder, you can verify them together.

```sh
shasum -a 256 -c SHA256SUMS
```

[Other stock images in the MDR_Proxy archive](https://github.com/lzghzr/MDR_Proxy/tree/master/firmware/2943/MDRID294300)
