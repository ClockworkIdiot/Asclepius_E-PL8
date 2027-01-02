# Asclepius v0.2

For the **Olympus PEN E-PL8** with firmware **1.1**.

**Get it:** [web builder](https://clockworkidiot.github.io/Asclepius_GUI/), see [how to use it](WEB-BUILDER-GUIDE.md), or build on your own computer with the [install guide](INSTALL.md). Read the [disclaimer and first-flash checklist](DISCLAIMER.md) first.

## Highlights

- **[Web builder](https://clockworkidiot.github.io/Asclepius_GUI/):** make your firmware file in the browser, with your own LUTs. Nothing to install, and nothing leaves your local machine.
- **Silent drive mode:** single photos without the shutter sound.
- **ISO-Auto Min. Shutter:** choose the slowest shutter speed to use with Auto ISO.
- Improved Halation simulation.
- Quick access to all your look settings via the Super Control Panel.
- New bespoke look fitting model for the E-PL8.

## Before you install

- **Coming from v0.1:** the saved settings of the 15 looks go back to their defaults.
- Expired, Cross Process and Golden Hour are built on another picture mode than in v0.1. If one of them was set, choose a picture mode once after the update, and save Mysets again that use one of them.
- The 15 looks look a little different from v0.1.

## New

### Shooting

- **Silent:** a drive mode for single photos without the shutter sound, from 5 s to 1/1000 s. **Long silent exposures have no noise reduction.** See [when Silent works](USER-GUIDE.md#silent).
- **ISO-Auto Min. Shutter** in Custom Menu E: from 1/15 to 1/2000 s. The camera raises the ISO first.

### Looks

- **Own LUTs:** in the web builder, or with `epl8looks.py` on the command line. The best base picture mode is proposed, and you can choose another.
- **The 15 looks are fitted again,** with a new fitting tool and measurements of the E-PL8 itself. They follow their designs more closely.
- **Names** can have 20 characters in every slot.

### Grain and halation

- **Halation is new:** bright lights get a soft ring on the darker parts next to them, and the lights stay white.
- **Halation Colour** for each look: Neutral, Warm or Red. Black-and-white looks always use Neutral.
- **Fine grain** has a different pattern in every photo. No grain type repeats its pattern after the camera is switched off and on.

### Menus

- The **Super Control Panel** has four buttons for the look in use: Grain & Halation, Highlight & Shadow, the H/S/L Wheel and Channel Swap. A green dot shows that the look has something set there. Colour Space and Face Priority have moved off the panel; both are still in the Custom Menu.
- **Reset Picture Modes** on the page Reset/Myset. The camera's own Reset is now called Reset Camera Settings.
- **Setup Menu > Firmware** shows the Asclepius version at the bottom left.

## Fixed

- Video no longer slows down when the look has Grain or Halation on. In v0.1 both were also worked out for video. **Now they are for photos only:** video keeps the look, without grain and halation.
- After a visit to the official firmware, an old look no longer appears on another picture mode.
- A Verbose Diagnostic Log no longer fills up with the same few records.
- The builder checks the written file. A full disk can no longer leave a cut-off firmware file behind a success message.
- Building from the copy in `out/RESTORE` works, and your official firmware file can no longer be overwritten.
- Clear messages for a missing or wrong file and for a damaged look set.

## Known issues

See [Known issues](KNOWN-ISSUES.md).
