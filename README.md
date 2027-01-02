# Asclepius

An E-PL8 firmware mod for massively configurable creative control. Adjustable film simulation and looks, all in camera, for the Olympus PEN E-PL8 (firmware 1.1).

Pick a look, then finesse it as you shoot: H/S/L, colour, contrast, split toning, tone curves, channel swaps, grain and Halation. Every look keeps its own settings, and the camera's stock Picture Modes and Art Filters come along for the ride too. You can add looks made from your own `.cube` LUTs, and build it all in your browser with the [web builder](https://clockworkidiot.github.io/Asclepius_GUI/).

Asclepius: kinda like Caduceus, but with fewer snakes.

> **Warning.** Flashing modified firmware can brick your camera, and recovery from a bad modified firmware on the E-PL8 has not been proven. Use it entirely at your own risk.
>
> **Tested on one camera, by one person.** Best efforts have been made to find bugs, but some may remain. Please report any you find in the [repository issues](https://github.com/ClockworkIdiot/Asclepius_E-PL8/issues).

Asclepius is an unofficial, independent project. It is not affiliated with or endorsed by OM Digital Solutions or Olympus. No camera firmware is distributed here: you will need your own copy of the official v1.1 file.

## What's new in v0.2

- **[Web builder](https://clockworkidiot.github.io/Asclepius_GUI/):** make your firmware file in the browser, with your own LUTs. Nothing to install, and nothing leaves your local machine. [How to use it](docs/WEB-BUILDER-GUIDE.md).
- **Silent drive mode:** single photos without the shutter sound.
- **ISO-Auto Min. Shutter:** choose the slowest shutter speed to use with Auto ISO.
- Improved Halation simulation.
- Quick access to all your look settings via the Super Control Panel.
- New bespoke look fitting model for the E-PL8.

## Guides

- [Disclaimer and first-flash checklist](docs/DISCLAIMER.md): read this first.
- [Web builder guide](docs/WEB-BUILDER-GUIDE.md): build in the browser with the [web builder](https://clockworkidiot.github.io/Asclepius_GUI/).
- [Install guide](docs/INSTALL.md): flash, go back to the stock firmware, or build with the command line.
- [User guide](docs/USER-GUIDE.md): Silent, Grain & Halation, ISO-Auto Min. Shutter.
- [v0.2 release notes](docs/RELEASE-NOTES-v0.2.md) and [all changes](docs/CHANGELOG.md)
- [Sample photos](docs/SAMPLES.md) of all 15 looks
- [Known issues](docs/KNOWN-ISSUES.md)

## Features

### New film looks

15 looks, listed after the stock Picture Modes, each with its own name and a colour or B&W identifier.

**All the camera's own Picture Modes and Art Filters stay untouched.** The looks are added alongside them, so there is nothing to give up and nothing to choose between.

**Every look is an original creation for Asclepius.** Each was built from scratch. None is copied, converted or sourced from another LUT, preset, film scan or mod. "Inspired by" describes the intended character, not an exact emulation.

You can also add your own: see the [web builder guide](docs/WEB-BUILDER-GUIDE.md#add-a-lut) or, for the command line, [your own LUTs](docs/INSTALL.md#your-own-luts-optional).

See [sample photos of all 15 looks](docs/SAMPLES.md).

| Type | Name | Inspired by |
|---|---|---|
| <img src="docs/images/icon-bw.png" width="54" alt=""> B&W | Punch Mono | Ilford HP5 Plus and Rollei Retro 80S, as punchy press film |
| <img src="docs/images/icon-bw.png" width="54" alt=""> B&W | Sierra | Classic black and white landscape printing |
| <img src="docs/images/icon-bw.png" width="54" alt=""> B&W | Ortho Mono | Early orthochromatic film |
| <img src="docs/images/icon-bw.png" width="54" alt=""> B&W | Classic Mono | Kodak Tri-X 400 documentary work |
| <img src="docs/images/icon-bw.png" width="54" alt=""> B&W | Faded Mono | Aged matte black and white prints |
| <img src="docs/images/icon-bw.png" width="54" alt=""> B&W | Tintype | The wet-plate tintype process |
| <img src="docs/images/icon-bw.png" width="54" alt=""> B&W | Daguerreotype | The daguerreotype process |
| <img src="docs/images/icon-colour.png" width="54" alt=""> Colour | Cool Slide | Fujifilm Velvia |
| <img src="docs/images/icon-colour.png" width="54" alt=""> Colour | Warm Chrome | Kodak Kodachrome |
| <img src="docs/images/icon-colour.png" width="54" alt=""> Colour | Soft Portrait | Kodak Portra |
| <img src="docs/images/icon-colour.png" width="54" alt=""> Colour | Cross Process | Cross-processed slide film |
| <img src="docs/images/icon-colour.png" width="54" alt=""> Colour | Golden Hour | Late-afternoon light |
| <img src="docs/images/icon-colour.png" width="54" alt=""> Colour | Neon Night | Neon-lit street photography |
| <img src="docs/images/icon-colour.png" width="54" alt=""> Colour | Instant | Vintage Polaroid instant prints |
| <img src="docs/images/icon-colour.png" width="54" alt=""> Colour | Expired | Expired colour negative film |

### The H/S/L Wheel

**Twelve colours, three controls, one wheel.** Shape each colour look right on the camera: pick a colour, set its **Hue**, **Saturation** and **Lightness** from -7 to +7, and see the result in live view as you turn the dial.

<img src="docs/images/hsl-wheel-mockup.png" width="720" alt="Mock-up of the H/S/L Wheel over live view">

*Mock-up of the wheel screen, not a camera screenshot.*

**Everything is applied and saved individually per look.** Changing the reds on one look leaves every other look, and the stock Picture Modes, untouched.

**Put it on a button.** Assign **H/S/L Wheel** directly to a function button in Button Function, and it opens over live view in one press. You can also open it with INFO from the Picture Mode strip (Super Control Panel or Live Control), or from the look's settings page.

| Control | Action |
|---|---|
| Left / Right | Choose a colour |
| Up / Down | Choose Hue, Saturation or Lightness |
| Dial | Change the value |
| INFO | Adjust all colours together, or one |
| OK | Done |
| Hold OK | Reset the look's colours |

Opened over live view, the wheel closes 8 seconds after your last input. Opened from the look's settings page, it stays open on a black background.

The wheel is for colour looks. It does nothing on black and white looks or stock Picture Modes, and cannot be opened while a video is recording.

### Independent settings for every look

- Each look's settings can be adjusted independently in camera, including contrast, sharpness, saturation, gradation, H/S/L colours, highlight and shadow settings, film grain and Halation. The camera remembers them across power-off. Press Right on a look to open its settings.
- Looks on the Monotone base also keep their own colour filter and monochrome toning.
- Mysets and the mode dial remember which look you were using.
- Contrast changes a look's tone curve, as it does on the stock modes. As on those, it has no effect with Gradation set to High Key, Low Key or Auto.

### Highlight and shadow (looks only)

Under **Highlight & Shadow Settings** on a look's page:

- **Split toning:** tint shadows and highlights separately, with eight colours and five levels each.
- **Blacks** and **Whites:** -5 to +5.
- **Base Curve:** the look's own, Soft, Light, Pop, Flat or Log.

**Channel Swap** (colour looks: R-G, G-B, R-B, GBR or BRG) sits on the look's page, under Gradation.

These work in live view, in photos and in RAW Data Edit.

### Film grain and Halation

Under **Grain & Halation Settings** on every look. The stock Picture Modes stay stock, with no added grain or halation.

- **Grain Intensity:** Off, Light, Medium, Heavy or X-Heavy. Colour is kept.
- **Grain Type:** Fine, Medium, Coarse or X-Coarse.
- **Halation:** Off, Light, Medium, Heavy or X-Heavy. Bright lights get a soft ring on the darker parts next to them, and the lights stay white.
- **Halation Colour:** Neutral, Warm or Red. Black and white looks always use Neutral.

Grain and halation are for photos only. They are not applied to video.

### Super Control Panel

Four buttons for the look in use: **Grain & Halation**, **Highlight & Shadow**, the **H/S/L Wheel** and **Channel Swap**. A green dot shows that the look has something set there. Colour Space and Face Priority have moved off the panel; both are still in the Custom Menu.

### Silent drive mode

Single photos without the shutter sound, from 5 s to 1/1000 s. See [when Silent works](docs/USER-GUIDE.md#silent). **Long silent exposures have no noise reduction.**

### ISO-Auto Min. Shutter

In Custom Menu E: choose the slowest shutter speed to use with Auto ISO, from 1/15 to 1/2000 s. The camera raises the ISO first.

### Changes to stock features

- **Monochrome Color and Color Filter:** strength now adjustable. Press Up or Down on their Super Control Panel strips to set the strength from -5 (none) through 0 (stock) to +5 (twice stock).
- **RAW Data Edit:** choose any look as the picture mode in Custom 1 or Custom 2.
- **Look name in your photos:** saved in the ImageDescription field (JPEG and RAW) and shown during playback.
- **Reset Picture Modes:** on the page Reset/Myset. It puts every look and stock Picture Mode back to its defaults. The camera's own Reset is now called Reset Camera Settings.
- **Version number:** Setup Menu > Firmware shows the Asclepius version.
- **Diagnostic Log:** a new row in Custom Menu J (Utility), Off by default. It writes a log to the card to help track down faults.

## Known issues

See [Known issues](docs/KNOWN-ISSUES.md).

## Reporting problems

Check [Known issues](docs/KNOWN-ISSUES.md) first, then open a GitHub issue. Please attach a diagnostic log:

1. Set **Diagnostic Log** (Custom Menu J, Utility) to **Basic**.
2. Make the problem happen, then take a photo so the log is written to the card.
3. Copy `EPL8LOG.DAT` off the card **before** changing the log level, which clears it.
4. Put the file in a `.zip` and attach it to your issue, with a description of what you did.

To read a log yourself, open it in the [log reader](https://clockworkidiot.github.io/Asclepius_GUI/log.html). The file stays on your computer.

## Special thanks

- **[om10mi-mods](https://github.com/Meghnus/om10mi-mods)** by Meghnus, a mod for the OM-D E-M10 (Mark I). The initial inspiration for Asclepius. v0.1 still relied on its fit model and tools; v0.2 no longer does. The code had already been rewritten, although this was not a clean room: the earlier code had been seen. The thanks still remain.
- **[EPM2Mod](https://github.com/cfu288/EPM2Mod)** by Christopher Fu: its method for interrogating the camera's internal colour model was mentioned at just the right time!
- **[Caduceus port for the E-M5 Mark II](https://github.com/yogihybo/Olympus-EM5ii-Firmware)** by yogihybo, based on [Caduceus for the E-P7](https://github.com/cakelesscoder/caduceus-ep7) by cakelesscoder.
- **[olympus-firmware-notes](https://github.com/nsud-dev/olympus-firmware-notes)** by nsud-dev and **[Caduceus for the OM-3](https://github.com/androidfanman/caduceus-om3)** by androidfanman.
- **The other Caduceus projects**, the inspiration for the name, among them [Caduceus for the E-M10 Mark IV](https://github.com/hessius/Caduceus-EM10IV) by hessius.

### Research and references

- [oly_fw_analysis](https://github.com/fishcu/oly_fw_analysis) by fishcu
- [fenykl](https://github.com/atx/fenykl) by atx
- [om-firmware-atlas](https://github.com/xulfr/om-firmware-atlas) by xulfr
- [ghidra-mn103](https://github.com/nsud-dev/ghidra-mn103) by nsud-dev
- [em10-fw](https://github.com/cmdada/em10-fw) by cmdada
- [fovea](https://github.com/leanderkuehnel0/fovea) by leanderkuehnel0
- db firmware, the E-M1 III Mod Builder and OMKit, surveyed for feature ideas

## Licence

**Film looks:** © 2026 ClockworkIdiot, licensed [CC BY-NC-SA 4.0](LICENSE-LOOKS). You may use, share and modify them with credit, but not sell them or use them commercially, and modified versions must carry the same licence. The licence covers the looks, not your photos: pictures you take with them are yours to use as you like, including commercially.

**Code:** © 2026 ClockworkIdiot, licensed under the [GNU General Public License, version 3](LICENSE). You may use, modify and share it, but if you share a modified version you must publish its source under the same licence.

The licence of each part is listed in [NOTICE](NOTICE).

Camera and film names, including Olympus, OM System, PEN, OM-D, Kodak, Fujifilm, Ilford, Rollei and Polaroid, are trademarks of their owners. They are used only to identify products or describe inspiration, and imply no endorsement.
