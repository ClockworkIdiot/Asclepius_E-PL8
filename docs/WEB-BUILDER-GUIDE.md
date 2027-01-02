# How to use the web builder

The [web builder](https://clockworkidiot.github.io/Asclepius_GUI/) makes your firmware file in the browser. You can keep the 15 looks, change them, and add looks made from your own LUTs. **Nothing to install, and nothing leaves your local machine.** The page reads your files in the browser.

Read the [disclaimer and first-flash checklist](DISCLAIMER.md) before you flash anything.

## What you need

- A computer with a current browser. The page has only been tested in Chrome; performance in other browsers may vary. It is made for a desktop computer; phones have not been tested.
- Your own copy of the **official E-PL8 v1.1 firmware file**. Asclepius does not include, distribute or link to it.
- For your own looks: 3D LUTs in `.cube` format.
- To flash: a fully charged battery, an SD card and a card reader.

## Step 1: Pick your base camera

1. Choose the camera model.
2. Press **Choose firmware file** and pick the official v1.1 file. You can also drop it onto the page.

The page checks the file at once. Any other file, or one that was changed, is refused. Firmware that already holds looks is refused too: always start from the official file.

If you received the file as a zip, unzip it first.

## Step 2: Select your looks

The list starts with the 15 Asclepius looks. There is room for 18, so three slots are free. The numbers are the places in the camera's Picture Mode menu, counted after the stock modes.

### Add a LUT

Drop one or more `.cube` files onto the page, or press **Choose .cube files**. Each one is fitted in turn, which can take a minute. You can go on working meanwhile.

- The LUT must be made for ordinary pictures (sRGB / Rec.709), not for LOG footage.
- `.xmp` files are not supported.
- A LUT's licence also applies to the look and the firmware file made from it.

If all 18 slots are taken, remove a look first.

### Check how close it is

The camera cannot load a LUT directly. A look is built from the camera's own colour and tone tools, so it comes close rather than matching exactly. The **ΔE₀₀** value says how close: lower is better.

| ΔE₀₀ | Meaning |
|---|---|
| below 1 | Very close: you can hardly tell the look from the LUT |
| 1 to 2.4 | Close: small differences, mostly seen side by side |
| 2.5 to 4.9 | Rough: differences you notice in a photo |
| 5 and more | Poor: clearly another look |

Choose a look in the list to see it:

- **On a photo.** Drag the line to compare. Use the sample photos, or press **Add photos** to try your own (JPEG or PNG, not RAW). Photos taken on Natural show it best.
- **On colour patches.** The upper half is the LUT, the lower half the camera.

The preview is close to the camera, but not exact. Toning, grain and halation are not shown.

**Detailed Look Fitting Info**, above the list, explains the fitting and its limits.

### Change a look

Type in **Look name** to rename it: 20 characters at most, without accents or `@`. Above about 17, the Super Control Panel cuts the name off. This does no harm.

Switch from **Basic** to **Advanced** at the top of the look to change more while you watch the photo:

- **Base mode:** the camera's picture mode that the look is built on. The best one is already chosen.
- **Tone:** brightness, contrast, shadows, highlights and fade. A fade lifts the blacks, which can make live view noisy in very dim light.
- **Colour:** saturation, warmth and tint.
- **Black-and-white looks:** a colour filter (reds, greens, blues).
- **Reset** undoes all of it.

If a change goes too far, a warning says what is lost, and a yellow triangle marks the sliders that cause it.

The camera's own settings for a look still work on top.

A LUT with lifted (faded) blacks also offers **Reduced** or **Full**. Reduced, the default, keeps live view cleaner in very dim light.

### Order and remove

Drag looks in the list to re-order them. On a small screen, open a look and use **Move up** and **Move down**. Black-and-white looks stand together first unless you move one yourself, and **Auto-Order** puts them back. The red cross takes a look out of the list.

### Save your look set

**Save look set** (top of the page) saves `my-looks.json`. **Open look set** brings it back later. It does not hold your LUT files, so to move one of your own looks to another base mode, add the LUT again.

The command-line builder reads the same file.

## Step 3: Build your firmware

1. Press **Build firmware**.
2. Tick **Reset all look settings after flashing** only if you want every look and stock picture mode back to its defaults. The settings you made on the camera are then lost. A slot with a new look is reset without it.
3. Read the disclaimer and tick the box under it.
4. Press **Build firmware**. This takes 30 seconds to a minute.
5. Press **Save zip**.

The zip holds:

| In the zip | What it is |
|---|---|
| `DCOLYMP` | Your new firmware |
| `RESTORE` | The official firmware, for going back |
| `my-looks.json` | Your look set |
| `HOW-TO.txt` | Short flashing steps |

Unzip it before copying anything to a card.

A build of the 15 standard looks, unchanged and without the reset, is the released v0.2 file. The page says so. A build with your own looks or changes has not been tried on a camera.

Only the 15 standard looks, unchanged, give the SHA-256 in the [install guide](INSTALL.md#2-build) (with the reset, the one under [reset all look settings](INSTALL.md#optional-reset-all-look-settings)). Any other build has its own SHA-256, which the page and `HOW-TO.txt` show.

**Do not share the firmware files.** They contain Olympus software. Share the look set instead, if the licences of the LUTs in it allow that.

## Flash it

Follow the [install guide](INSTALL.md#3-make-the-restore-card-first) from "Make the restore card first". Where it says `out/`, use the folder you unzipped.

## Going back to your looks later

Open your `my-looks.json` on the page, choose the firmware file again, make the changes and build.

## If something does not work

- **"Do not flash" at the top of the page:** files from the page are not ready to be flashed. Wait, or build with the command line.
- **Not enough memory:** close other tabs and programs, then reload the page.
- **The page stays on "loading":** it must be opened from its web address, not as a saved file. Reload it.
- Anything else: [report it](../README.md#reporting-problems), and say which browser you used.
