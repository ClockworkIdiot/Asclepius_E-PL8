# Known issues

## Settings

- Per-look settings are kept in P, A, S and M. Toning and filter strength changes made in the ART position are not kept.
- A Myset applies the values it was saved with to the look. If a different look occupied that slot when you saved it, the old look's values are applied.
- If a later version changes the look in a slot, that slot's settings are reset.
- The camera's own Reset does not clear H/S/L colours, highlight and shadow settings, or toning and filter strengths. Hold OK in the wheel to reset a look's colours. To reset everything, see [the reset option](INSTALL.md#optional-reset-all-look-settings).
- Settings are saved at a normal switch-off. Changes are lost if the battery runs out or is pulled.
- While a Monotone look has a split tint, its Monochrome Color setting is ignored.
- Toning and filter strength have no control on the full-screen menus, and Art Filters keep the stock strength.

## Picture quality

- Ortho Mono is noisy at high ISO, especially in warm light.
- Pseudo-Halation has no red-orange ring, and any very bright area glows, including a white sky.
- Grain, halation and toning strength may differ slightly between the preview and the saved file in RAW Data Edit when the Custom set's picture mode is "Custom".
- On some looks, split tint levels 4 and 5 can look almost identical (most on Tintype).
- Base Curve "Log" is a flat curve applied to the finished picture. It recovers no extra highlight detail, and strong settings may show banding.

## Grain and halation

- They are set only on each look's settings page, not from the Super Control Panel or Live Control. The value pop-ups have no title.
- Stills take a little longer to save. Medium grain is the slowest, at about a second extra.
- Fine grain repeats the same pattern from photo to photo.
- A camera Reset may set the last-opened look's grain or halation to Off.

## RAW Data Edit

- White balance, exposure and gradation come from the Custom set, not from the look.
- Do not switch off while a RAW is being developed or saved. The chosen look could stay as the picture mode; selecting a mode again fixes this.
- If a later build removes or rebases a look used in a Custom set, the set shows ART14 until you choose again.
- ART bracketing cannot select looks. It uses the active look for its first picture only.

## Names, icons and playback

- The looks share two icons (colour and B+W) and have no small symbol beside their names in the menu.
- The picture mode tag in your photo files still holds the look's base mode (for example Muted), not the look's name.
- A Photo Story made while a look is active may carry the look's name even though it used another picture mode.
- When printing over PictBridge to a printer with panorama paper sizes, some mod text can appear in the paper-size list.

## H/S/L Wheel

- Before flashing an older build or stock firmware, set any button assigned to the wheel to something else.
- Mysets and settings restore have not been tested with a button assigned to the wheel.

## Diagnostic Log

- Changing the log level clears the log, so copy `EPL8LOG.DAT` off first.
- The file grows with each power-on and is never trimmed. It has to be decoded on a computer.
- Take a photo before switching off, or the last records may be lost.
- Logging during video has not been tested.

## Not included

- The 60-minute video limit and other om10mi-mods extras.

External viewfinders (VF-2, VF-3 and VF-4) are supported.
