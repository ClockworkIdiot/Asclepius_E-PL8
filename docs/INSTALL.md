# Installing Asclepius v0.1

For the **Olympus PEN E-PL8** with firmware **1.1** only. Do not use it on any other camera, including the E-PL7, E-PL9 or E-M10.

Read the [disclaimer and first-flash checklist](DISCLAIMER.md) before you start.

## What you need

- An E-PL8 and a fully charged battery.
- An SD card and a card reader. Use a card with nothing on it that you have not backed up.
- A Windows, macOS or Linux computer with **Python 3.10 or newer** ([python.org](https://www.python.org/downloads/)). On Windows, tick "Add python.exe to PATH" during installation.
- Your own copy of the **stock E-PL8 v1.1 firmware file**. You will need to track this down yourself; Asclepius does not include, distribute or link to it.

## Check your firmware file

The builder accepts only the exact stock file. Its SHA-256 is:

```
923aab3d8e761c3b4a3108bcc6059b10ff6a9055a0630e0aea8a4707c59daeeb
```

To check yours:

- **Windows:** `certutil -hashfile "<firmware file>" SHA256`
- **macOS:** `shasum -a 256 "<firmware file>"`
- **Linux:** `sha256sum "<firmware file>"`

If the result differs, do not use the file. If you received it as a zip, unzip it first and check the file inside.

## 1. Update the camera to v1.1

Check the version your camera shows. If it is older than 1.1, update it with the official Olympus / OM System software (OM Workspace) first, and check the camera works normally.

## 2. Build

Download Asclepius from this page (**Code > Download ZIP**) and unzip it. Everything needed to build is in the **FW_Builder** folder.

- **Windows:** drag the firmware file onto `epl8-build.bat`.
- **macOS:** double-click `epl8-build.command`, then enter the firmware file's path.
- **Linux:** run `./epl8-build.sh "<firmware file>"`.

The build tool has only been tested on Windows. The macOS and Linux launchers are included but untested.

Or, from a terminal in the **FW_Builder** folder:

```
python epl8mods.py "<firmware file>" out
```

You get two files, in the `out` folder inside **FW_Builder**, both called `E1269999.BIN`:

| File | What it is |
|---|---|
| `out/DCOLYMP/E1269999.BIN` | Asclepius |
| `out/RESTORE/DCOLYMP/E1269999.BIN` | The official v1.1 firmware, for going back |

The builder prints each file's SHA-256. For v0.1 with the standard looks, the Asclepius file must be:

```
d27cf9da189e5d2fe25df524bf22e1025e049dfb1025646179b11b6b02f58d52
```

If it is different, **do not flash it**. (A build made with the reset option below has its own SHA-256.)

### Optional: reset all look settings

By default, flashing keeps the settings already saved in the camera. To start again from the defaults instead, build with
`--reset-looks-on-flash yes`. This is only needed if a clean start is wanted; a first installation does not need it.

The launchers do not take this option, so use a terminal in the **FW_Builder** folder:

```
python epl8mods.py "<firmware file>" out --reset-looks-on-flash yes
```

For v0.1 with the standard looks, this file's SHA-256 must be:

```
415517b3ab530fcd986141cdc20bf19db2d7020b6d5ed8b37d16c9d41f7001bf
```

- **What is reset:** every look's settings, including H/S/L colours, tints and other tone settings, toning and filter
  strengths, grain and Pseudo-Halation. **The stock picture modes are reset too:** Vivid, Natural, Muted, Portrait and
  Monotone go back to their default settings. None of this can be undone.
- **To finish the reset:** after flashing, switch on, set the dial to **P**, **A**, **S** or **M** and select a Picture Mode
  once (the one already in use will do).
- It happens once. Flashing the same file again does not reset again.
- The reset option was tried on an earlier development build, not on v0.1.

## 3. Make the restore card first

Copy the folder `out/RESTORE/DCOLYMP` to the root of an SD card and label that card **RESTORE**. If you only have one card, keep the `out` folder on your computer where you can find it.

## 4. Flash

1. On a second card, or the same one after removing the old folder, copy `out/DCOLYMP` to the root. The result is `DCOLYMP/E1269999.BIN`.
2. Switch the camera off and put the card in. Disconnect any USB cable.
3. Hold **OK** and switch the camera on. Keep holding until the AF lamp lights.
4. The screen stays black and the orange AF lamp stays lit while the camera writes. This takes a minute or two. **Do not switch off, remove the card or open the battery door.**
5. A rapidly blinking lamp means it has finished. Switch off.
6. Take the card out and delete the `DCOLYMP` folder, or format the card.

If the camera starts normally at step 3, it did not accept the file. Check the folder name, the file name and that both are in the root of the card.

## 5. Check it worked

1. Switch on and set the dial to **P**.
2. Open Picture Mode. The new looks are listed after the stock modes.
3. Take a few photos with a stock mode and with a look.

## Going back to the official firmware

1. If any button is set to **H/S/L Wheel**, set it to something else first. The official firmware does not know that setting.
2. Flash the **RESTORE** card using the steps in section 4.

## If something goes wrong

- **The camera behaves oddly:** go back using the RESTORE card, then [report it](../README.md#reporting-problems).
- **The camera does not start normally:** try the RESTORE card with the hold-OK method. Recovery from a bad modified firmware has **not been proven** on the E-PL8.
- **Writing was interrupted:** try the RESTORE card. Recovery is not guaranteed.

## Updating to a later version

Build the new version from the official v1.1 file, not from an earlier Asclepius file, and flash it the same way. Read its release notes in [CHANGELOG.md](CHANGELOG.md) first.
