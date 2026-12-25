# Camera test record

All testing was done by the author on one Olympus PEN E-PL8 with firmware 1.1. It has two parts:

- [the v0.1 build itself](#v01-24-december-2026);
- [earlier development builds](#earlier-development-builds-7-to-24-december-2026), which tested far more, but are not the same file as v0.1.

## v0.1, 24 December 2026

Tested by the author on one Olympus PEN E-PL8 with firmware 1.1, before release. The file flashed is byte for byte the v0.1
build:

```
d27cf9da189e5d2fe25df524bf22e1025e049dfb1025646179b11b6b02f58d52
```

**Result: pass.** Everything tried worked and no faults were seen. Two diagnostic logs from the camera were checked.

### Covered

- Photos in Natural, Monotone, an Art Filter and the looks Warm Chrome and Punch Mono.
- All 15 looks selected in turn.
- On Warm Chrome: Contrast, shadow and highlight tints, Blacks, Whites, Base Curve and H/S/L colours, used for photos.
- Channel Swap (R-G and GBR), then back to Off.
- Turning the mode dial away and back.
- Switching off and on: Warm Chrome and its settings were kept.
- Recalling a Myset saved with a different look.
- RAW Data Edit: previews with Neon Night and Golden Hour, a file saved with Golden Hour, and Warm Chrome restored afterwards.

### Not covered by this test

- Film grain and Pseudo-Halation.
- The H/S/L Wheel assigned to a button.
- Video.
- The option to reset look settings when flashing.
- Flashing back to the stock firmware.

### Seen in the logs

With the log set to Verbose, some entries repeat many times and the file fills faster. No effect on pictures or the camera was seen.

## Earlier development builds, 7 to 24 December 2026

Features were tested on the camera as they were built. This list joins those tests, with repeats removed. It covers features
that are in v0.1. These builds are **not** byte for byte v0.1, and the code that applies the looks was rewritten before the
release, so treat this as history rather than a test of v0.1.

### Looks and settings

- One photo with each of the 15 looks.
- Contrast on looks.
- Settings kept for each look across switching off and on.
- Settings across the mode dial positions, including ART, and Myset recall.
- A look slot's settings reset when a different look is put in it.
- Colour filter and Monochrome Color strength, including live view and keeping the level across switching off and on.
- Split toning on colour and Monotone looks, checked by measuring the photos on the Monotone looks.
- Blacks, Whites, Base Curve and Channel Swap.

### H/S/L Wheel

- Opening from the look's page, from the Super Control Panel and Live Control, and from an assigned button.
- Changing values over live view, resetting the colours, leaving the wheel, and closing by itself.
- No wheel on Monotone looks, stock Picture Modes or while filming.
- The camera's own Partial Color still works.

### Film grain and Pseudo-Halation

- Each strength, and the grain types.
- Photos from ISO 200 to 12800. The camera's noise reduction, Noise Filter setting and lens colour-fringe correction still apply.
- 16:9, 1:1 and small JPEG sizes (small JPEG was last tried before the noise reduction fix).
- RAW+JPEG bursts.
- Art Filters Pop Art and Grainy Film unaffected.

### RAW Data Edit, playback and files

- Looks in Custom 1 and Custom 2, with the preview matching the saved file, and the camera's own look restored afterwards.
- The look's name in JPEG and RAW files and in playback.
- ART bracketing: the first frame takes the active look.

### Flashing and the log

- Many card flashes from one development build to another.
- The option to reset look settings when flashing, on a build made before the tint and H/S/L settings were added.
- The diagnostic log carried on after a failed write to the card.

Going back to the stock firmware from a modified build is not recorded as tested.
