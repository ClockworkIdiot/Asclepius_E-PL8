#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v43a.py: v43a = v41a + colour wheel over live view for the 12-colour editor (project docs 131, 138), new row order, Grain and
Halation off in the stock picture modes. Writes dev/caves/caves_epl8_v43a.json.

OPENING: Super Control Panel or Live Control, Picture Mode strip, a colour look chosen (not on the Monotone base), INFO. Stock does the same for
Partial Color (GUI value 27 -> strip item 662). HA / HB let a colour look through, HC (strip state 7 of app 4, entry) then loads the look's values
(HLOAD) and lets stock open Partial Color's own screen (item 662, screen 118); HD (exit) ends it. (v42a used stock's Color Creator screen 129: that
screen was never drawn on the camera. Its background picture 0xfff8 is loaded first and the first paint waits for it, or is thrown away if the
load fails; the E-PL8 does not offer Color Creator.)
KEYS (state 7 handler table 0x7e63f554): left / right colour, up / down Hue / Saturation / Lightness, dial value (events 0x9031 and 0x9032), INFO all
colours / one colour, OK closes on release, OK held 1 s resets the 12 colours. Touch is ignored (stock would move Partial Color's own value).
Everything else is stock's (half-press, MENU, playback, Fn).
SCREEN: panel class 0x7e5437c0, slots +364 (first build-up, WINIT), +400 (screen parts changed, WPAINT: nothing to do while the wheel is open) and +448 (draw, WDRAW). While the wheel is
open its eight stock pictures are hidden and the ring picture (0xfff4) is not loaded: WINIT asks for "live view through" (0xfffd) as the look strip
does; when that is ready the camera repaints the whole screen and shows it (events 0xa401, check_Sync_Osd_update). WW draws the wheel with the camera's own polygon, line, rectangle and text calls. A key asks the
panel itself to redraw (WUPD: the call stock's panels use, on the panel WINIT noted in WPAN). v42c changed a screen part instead ; on the camera that never
reached the panel.
DRAWING JOBS: every line, dot and rectangle is a job (16 bytes, pictures 36) in a list of 16 KB that the camera hands to the graphics hardware only when a
picture is shown. A full list refuses jobs, and each refusal writes an error text to the serial port, which takes milliseconds: v42c sent 2,071 to 3,870 jobs per
drawing, so the ring was cut off and the camera stood still for seconds. FLSH runs the list (stock's own pair 0x7dfd74b5 run and wait, 0x7dfd745f open)
as soon as JOBMAX bytes are used.
LAYERS: the screen is three layers on top of each other (1: 16 colours, 2: 256 colours, 3: 8 colours) and the panel's draw slot is called once for each. v42d drew
on all three: the top layer showed its own 8 colours (white text green, letter edges blue), and since a redraw after a key only renews the panel's own layer,
the old picture on top hid every change. WDRAW now draws on layer 2 only, and WINIT makes that the panel's layer.
Colours: WW sets 8 empty palette entries (PAL0 = 0x77 up) with the driver's own palette call before it draws; everything else uses numbers that are the
same in all palettes. Numbers from 0x80 up do not work on the camera (they came out as the same number less 0x80 ; seen in a photo).
TIP: the shooting strip (Super Control Panel and Live Control) takes its tip from a list {value, text}: record 25 at 0x7e62e6bc, +28 list, +32 count ; stock has one row,
value 27 (Partial Color) -> 1213. The builder (lib/epl8_plumbing.py, wheel_tip) writes a longer list with a row for every colour look -> 2421 "H/S/L" and the INFO symbol.
v42e had hooked 0x7e3a614c instead: that is the strip of RAW Data Edit (items 505 / 506), so no tip was seen. The hook is gone.
MENU: the row Colour Settings of a look's page (record 0xa3) opens the same screen: {0xa3, 0x1b, 662, 0x5d, 0, WMIN} instead of the list page 0x63 (its tables stay in the file, nothing
leads to them). WMIN is called before the screen is made. Keys: WMNU at 0x7e367405, the one call through which every ordinary menu page passes them ; answer 1 = back one page.
AUTO-CLOSE: the strip closes itself after 8 s (timer 500 -> event 0x972b). Stock's key slots start it again ; keys that the wheel uses never got there. WTIM does it now.
Key guide: the camera's own button symbols, written in the text as @A055@ and so on (the camera's text writer turns the code into the symbol). The picture is centred for the panel's size (640 x 480, 720 x 480 or 800 x 600), never beyond the drawing area of the display.
v42b was drawn but not seen: RGB values used as palette numbers (transparent entries), text colour in the wrong field, and no background asked for.
Not active (RAM flag WACT) = stock code only: Partial Color is unchanged, Color Creator's class is not touched any more.

ROWS of a look's page: Colour Settings, Highlight & Shadow Settings, Grain & Halation Settings. Stock modes: the row Grain & Halation Settings is
gone and LEVEL / HLEVEL answer 0 without a look (their stored values stay, unused).
RAM: 0xbda61504..0xbda6151f. Log 0x0a05, 0x0a07, 0x0a08, 0x8a05, 0x8a06, 0x8a08 to 0x8a0a, 0x8a0d, 0x8a0f.
"""
import json, math, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
import gen_caves_v27e as V
import gen_caves_v41a as H
from mn103asm import TextAsm, roundtrip

B = V.B if hasattr(V, "B") else 0x7d971020
WMAG, WMV, WACT, WHL, WROW, WALL, WPR, WCNT = 0xbda61504, 0x4c454857, 0xbda61508, 0xbda61509, 0xbda6150a, 0xbda6150b, 0xbda6150c, 0xbda61510
WMNF = 0xbda6150d                                                                     # 1 = opened from the menu: no live view behind it
WPAN, WFL, JOBMAX = 0xbda61518, 0xbda6151c, 0x1800                                          # the wheel's panel ; lists run during a drawing ; bytes of the 16 KB list that may fill up
RECL = {"WH10": "list of the allowed values of three buttons (items 573, 571, 572), now one shared list"}      # code in space that held stock data: written over known bytes
UNITS = (("WH10", 0x7dcab418 - 0x7d971020, 0x7dcab4b4 - 0x7d971020), ("WH1", 0x3cde0, 0x3d000), ("WH2", 0xedd90, 0xee000), ("WH3", 0xe8bd0, 0xe9000), ("WH4", 0xecea0, 0xed000), ("WH5", 0xeef60, 0xeefe0), ("WH6", 0x3e758, 0x3e800), ("WH7", 0x3f868, 0x3f900), ("WH8", 0xea1e0, 0xea260), ("WH9", 0xea344, 0xea400))   # WH3, WH6 and WH8 were kept for DLOG
DATA = (("WHD1", 0x3a320, 0x3a400), ("WHD2", 0xe9510, 0xe9600), ("WHD3", 0xe9a6c, 0xe9b00))
RGB = (0xe53935, 0xfb8c00, 0xfdd835, 0xaed534, 0x43a047, 0x2fbf8f, 0x10a5a5, 0x2f9be8, 0x2f5fd8, 0x7e4bd0, 0xd03fc0, 0xe8417f)
CX, CY, RO, RI, R0, RK = 206, 254, 158, 134, 76, 7                                  # ring radii ; shape: value v at radius R0 + RK v (27 .. 125)
# Colours are 8-bit palette numbers (the low byte is all the camera's drawing calls use), not RGB. 0x01-0x15 are the same in every palette of the camera's screens;
# text takes three numbers from the one given: full, 2/3, 1/3 tone. 0x77-0x7e are empty in every 256-colour palette of SetPalette (0x7e37f724): 0x77-0x7e take eight of the 12 colours, the other four are the camera's own.
LAYER = 2                                                                             # the layer with 256 colours
COLN = (0x77, 0x0d, 0x01, 0x02, 0x08, 0x78, 0x79, 0x7a, 0x7b, 0x7c, 0x7d, 0x7e)        # palette number of each colour ; own ones in the order of RGB
TIP_ID, TIP_TEXT = 2421, "H/S/L @A02A@"                                              # stock text about the @A08D@ lever, which the E-PL8 does not have
TIP_AT, TIP_END = 0xea260, 0xea344                                                    # the strip's tip list, written by the builder: 1 + 18 rows of 12 bytes (from DLOG's rest)
WHITE, YELLOW, GREY, BAR, SHADE, PAL0, CLEAR, LINE, BLACK = 0x04, 0x01, 0x13, 0x0b, 0x11, 0x77, 0x7f, 0x14, 0x10       # CLEAR: empty = see-through in every palette
HOLD, ROWH = 1000, 38
T7 = 0x7e63f554
KEYS = {76: 0x7e34c2b8, 77: 0x7e34c2d2, 78: 0x7e34c2ec, 79: 0x7e34c306, 80: 0x7e34c3d5, 84: 0x7e34c487, 85: 0x7e34c5c4, 86: 0x7e34c320, 87: 0x7e34c33a, 92: 0x7e34c828, 104: 0x7e34d037, 105: 0x7e34d0b4}
VT, PART, PLEN = 0x7e5437c0, 60, 82                                                        # Partial Color's panel class and its screen part
TAGS = {
    "0x0a05": "wheel, all colours: one dial move applied to the 12 colours, value = look slot << 16 | setting << 8 | signed step (setting 0 Hue, 1 Saturation, 2 Lightness)",
    "0x0a07": "colour wheel opened, value = look slot ; + 0x10000 if from the menu (Colour Settings)",
    "0x0a09": "a button opens the wheel, value = look slot (0 = no colour look: not expected)",
    "0x8a05": "wheel: dial moved, value = event << 16 | signed count as the camera gives it (low 16 bits)",
    "0x8a06": "wheel: key, value = event << 16 | all colours << 12 | setting << 8 | colour (after the key)",
    "0x0a08": "wheel could not ask for a redraw: no panel noted, value = panel address found",
    "0x8a08": "wheel drawing starts, value = panel width << 16 | redraw counter",
    "0x8a09": "wheel's panel built, value = screen number << 16 | layer the camera gave the panel << 8 (now 2) | paint gate (screen 118 and gate 0 expected; gate not 0 = the first paint is thrown away)",
    "0x8a0a": "wheel's panel told to redraw, value = redraw counter",
    "0x8a0f": "wheel: input used, strip's auto-close started again, value = its time in ms (8000)",
    "0x8a10": "wheel left in the menu (back to the look's page) or, opened by a button, closed with OK, value = event (0x900d OK, 0x900e MENU)",
    "0x8a0d": "wheel drawing done, value = job lists run during the drawing << 16 | bytes waiting in the last list (16320 = full: jobs refused ; never 0)",
}

KEYCODE = """
; ==== LOOKQ(d0 = GUI picture mode) -> d0 = slot of a colour look or 0. Uses d1, a0. call [],0 ====
LOOKQ:  add -29,d0
        cmp 17,d0
        bhi lq_0
        mov BASET,a0
        add d0,a0
        movbu (a0),d1
        cmp 4,d1
        bhi lq_0
        cmp 3,d1                ; Monotone base
        beq lq_0
        inc d0
        ret [],0
lq_0:   clr d0
        ret [],0

; ==== HA / HB: INFO on the Picture Mode strip, in place of value == 27? ====
HA:     mov (8,sp),d0
        cmp 27,d0
        beq ha_27
        call WASK,[],4
        cmp 0,d0
        beq ha_n
        jmp 0x7e34c531          ; as stock after its availability check: item 662, same state again
ha_27:  jmp 0x7e34c51e
ha_n:   jmp 0x7e34c540
HB:     mov (20,sp),d0
        cmp 27,d0
        beq hb_27
        call WASK,[],4
        cmp 0,d0
        beq hb_n
        jmp 0x7e34ca0f
hb_27:  jmp 0x7e34c9fb
hb_n:   jmp 0x7e34ca19
WASK:   call LOOKQ,[],0
        movbu d0,(WHL)
        cmp 0,d0
        beq wa_x
        clr d1
        movbu d1,(WACT)
        mov WMV,d1
        mov d1,(WMAG)
wa_x:   ret [],4

; ==== HC: strip state entry, in place of the call that opens the screen (d0 = 18, d1 = item) ; HD: strip state exit ====
HC:     clr d2
        movbu d2,(WACT)
        cmp 662,d1
        bne hc_x
        mov (WMAG),d2
        cmp WMV,d2
        bne hc_x
        movbu (WHL),d2
        cmp 0,d2
        beq hc_x
        clr d0
        movbu d0,(WMNF)
        mov d2,d0
        call WSTART,[d2],8
        mov 18,d0
        mov 662,d1
hc_x:   jmp 0x7e31a5fc

; ==== HCB: a button's screen (state 2 of app 2), in place of the call that opens it (d0 = 18, d1 = item) ====
HCB:    cmp 662,d1
        bne hcb_x
        call 0x7e026552,[],4
        mov (a0),a2
        mov sp,a1
        add 16,a1
        mov 111,d0
        mov (4,a2),a2
        calls (a2)
        mov (16,sp),d0
        call WASK,[],4
        mov 0x0a09,d1
        call PUTB,[],0
        mov 18,d0
        mov 662,d1
        jmp HC
hcb_x:  jmp 0x7e31a5fc

; ==== WCHK: the camera's core asks before it starts the button function: 1 = a colour look is set. The other rules are those of White Balance ; entered by calls ====
WCHK:   add -4,sp
        mov 111,d0
        call 0x7e22cd0d,[d2,a2],24
        call LOOKQ,[],0
        cmp 0,d0
        beq wc_x
        mov 1,d0
wc_x:   ret [],4

; ==== WISW(a0 = screen controller) -> d0: 1 = it holds the open wheel. Keeps a0. call [],0 ====
WISW:   clr d0
        mov (a0),a1
        cmp 0,a1
        beq wi_x
        mov (a1),d1
        cmp 0x7e618b80,d1       ; strip object with item 662 ; no other menu page has it
        bne wi_x
        movhu (96,a1),d1
        cmp 662,d1
        bne wi_x
        movbu (WACT),d0
wi_x:   ret [],0

; ==== WEND: a screen controller is destroyed (first instructions of 0x7e31a57a): whichever way the wheel is left, it is off then ====
WEND:   mov a0,a2
        call WISW,[],0
        cmp 1,d0
        bne we_x
        call HD,[d2],8
we_x:   mov 20,a1
        add a2,a1
        jmp 0x7e31a57f

; ==== WSTART(d0 = look slot): the wheel is open. call [d2],8 ====
WSTART: mov d0,d2
        mov WMV,d1
        mov d1,(WMAG)
        clr d1
        mov d1,(WROW-2)         ; WACT, WHL (used up), WROW, WALL
        movbu d1,(WPR)
        movhu d1,(WCNT)
        mov d1,(WPAN)
        mov d2,d0
        add 28,d0
        call HLOAD,[d2,d3,a2,a3],20
        mov 1,d0
        movbu d0,(WACT)
        movbu (WMNF),d0
        asl 16,d0
        or d2,d0
        mov 0x0a07,d1
        call PUTB,[],0
        ret [d2],8

; ==== WMIN: start-up routine of the menu record 0xa3 (row Colour Settings), called by the camera before the screen is made ; entered by calls ====
WMIN:   add -4,sp
        mov 1,d0
        movbu d0,(WMNF)
        movbu (HENT),d0         ; slot of the look whose page is open
        call WSTART,[d2],8
        ret [],4

; ==== WMNU: menu page, or a button's screen (0x7e360c3d), in place of the call that gives a key to the page's controller. a0 = controller, d0 = event, d1 = its data -> d0: 1 = back one page ====
WMNU:   mov d0,(12,sp)          ; where WDO looks for it
        mov a0,(16,sp)
        mov d1,(20,sp)
        call WISW,[],0
        cmp 1,d0
        bne wm_s
        mov (12,sp),d0
        call WDO,[d2,d3,a2,a3],28
        cmp 1,d0
        beq wm_c
        bhi wm_p
        movbu (WMNF),d0
        cmp 0,d0
        bne wm_0
        mov (16,sp),a0          ; opened by a button: start the auto-close again
        call WTIM,[],8
wm_0:   clr d0
        ret [d2,d3,a2,a3],56
wm_p:   mov (12,sp),d0
        cmp 0x900e,d0           ; MENU: back, as OK (only in the menu: with a button's screen the camera's core ends it itself)
        beq wm_c
wm_s:   mov (16,sp),a0
        mov (12,sp),d0
        mov (20,sp),d1
        jmp 0x7e31a786
wm_c:   call HD,[d2],8
        mov (12,sp),d0
        mov 0x8a10,d1
        call PUTV,[],0
        mov 1,d0
        ret [d2,d3,a2,a3],56

; ==== HD(): strip state exit, or wheel left in the menu ====
HD:     clr d2
        mov d2,(WPAN)
        movbu d2,(WACT)          ; WHL stays: INFO set it, and the state is left and entered again
        mov 537,d0              ; OK may still be held
        call 0x7e37f1a8,[d2],8
        mov 512,d0
        jmp 0x7e37f1a8

; ==== WKEY: every key handler of the strip state. d0 = event, a1 = its data, a0 = stock's handler (set by the stubs) ====
WKEY:   mov (WMAG),d1
        cmp WMV,d1
        bne wk_s
        movbu (WACT),d1
        cmp 1,d1
        bne wk_s
        add -16,sp
        mov a0,(4,sp)
        mov a1,(8,sp)
        mov d0,(12,sp)
        call WDO,[d2,d3,a2,a3],28
        cmp 1,d0
        beq wk_c
        bhi wk_p
        mov (0x604a23e8),a0     ; strip controller
        call WTIM,[],8
        clr d0
        ret [],16
wk_c:   add 16,sp               ; done: stock's OK
        mov 0x900c,d0
        jmp 0x7e34c3d5
wk_p:   mov (4,sp),a0
        mov (8,sp),a1
        mov (12,sp),d0
        add 16,sp
wk_s:   jmp (a0)

; ==== WTIM: used after each input of the wheel: restart the strip's auto-close (timer 500, 8 s) as stock's own key slots do (0x7e30de72) ====
WTIM:   cmp 0,a0                ; screen controller -> its key object
        beq wt_x0
        mov (a0),a0
        cmp 0,a0
        beq wt_x0
        mov (4,a0),d0           ; auto-close in use
        cmp 1,d0
        bne wt_x0
        mov (104,a0),d1         ; its time in ms
        mov d1,(4,sp)
        mov 500,d0
        call 0x7e37f181,[d2,d3],12
        mov (4,sp),d0
        mov 0x8a0f,d1
        call PUTV,[],0
wt_x0:  ret [],8
"""
WDO = """
; ==== WDO(d0 = event) -> d0: 0 handled, 1 close, 2 not ours ====
WDO:    mov d0,d2
        cmp 0xf802,d2
        beq wd_rep
        cmp 0x9a51,d2           ; touch: not for stock's Partial Color
        beq wd_0
        add 0-0x9004,d2
        cmp 0x2e,d2
        bhi wd_2
        beq wd_dial             ; 0x9032
        cmp 0x2d,d2
        beq wd_dial             ; 0x9031
        cmp 8,d2
        beq wd_ok
        cmp 9,d2
        beq wd_off
        cmp 0x10,d2
        beq wd_info
        cmp 0x11,d2
        beq wd_0
        cmp 6,d2
        bhi wd_2
        btst 1,d2
        bne wd_2                ; key released: stock's
        cmp 4,d2
        bcc wd_lr
        add -1,d2               ; up -1, down +1
        movbu (WROW),d0
        add d2,d0
        bge wd_r1
        mov 2,d0
wd_r1:  cmp 2,d0
        ble wd_r2
        clr d0
wd_r2:  movbu d0,(WROW)
        bra wd_key
wd_lr:  add -5,d2               ; left -1, right +1 ; right = clockwise = one colour back
        movbu (HSEL),d0
        sub d2,d0
        bge wd_c1
        mov 11,d0
wd_c1:  cmp 11,d0
        ble wd_c2
        clr d0
wd_c2:  movbu d0,(HSEL)
        bra wd_key
wd_info: movbu (WALL),d0
        xor 1,d0
        movbu d0,(WALL)
wd_key: movbu (WALL),d0
        asl 4,d0
        movbu (WROW),d1
        or d1,d0
        asl 8,d0
        movbu (HSEL),d1
        or d1,d0
        mov (40,sp),d1          ; WKEY's copy of the event
        asl 16,d1
        or d1,d0
        mov 0x8a06,d1
        call PUTV,[],0
wd_b:   call WUPD,[],8
wd_0:   clr d0
        ret [d2,d3,a2,a3],28
wd_2:   mov 2,d0
        ret [d2,d3,a2,a3],28

wd_ok:  mov 1,d0
        movbu d0,(WPR)
        mov 537,d0
        mov HOLD,d1
        call 0x7e37f181,[d2,d3],12
        bra wd_0
wd_off: movbu (WPR),d2
        clr d0
        movbu d0,(WPR)
        mov 537,d0
        call 0x7e37f1a8,[d2],8
        cmp 1,d2
        bne wd_0
        mov 1,d0
        ret [d2,d3,a2,a3],28
wd_rep: movbu (WPR),d0
        cmp 1,d0
        bne wd_0
        movbu d0,(HRST)         ; held: all 12 colours of the look to 0 (HSAVE clears, stores, logs)
        mov 2,d0
        movbu d0,(WPR)
        call HSAVE,[d2,d3,a2,a3],28
        bra wd_b

wd_dial: call 0x7e380bfb,[],0
        exth d0
        mov d0,d3               ; 0x9032 counts forward as positive, 0x9031 as negative (as in stock's own handlers)
        mov (40,sp),d1          ; WKEY's copy of the event
        cmp 0x9031,d1
        bne wd_d1
        clr d3
        sub d0,d3
wd_d1:  exthu d0
        asl 16,d1
        or d1,d0
        mov 0x8a05,d1
        call PUTV,[],0
        mov HVV,a2
        movbu (WROW),d0
        add d0,a2
        mov 12,d2
        movbu (WALL),d0
        cmp 0,d0
        bne wd_a
        movbu (HSEL),d0
        add d0,a2
        add d0,d0
        add d0,a2
        mov 1,d2
wd_a:   movbu (a2),d0
        call HBY,[],0
        add d3,d0
        cmp LIM,d0
        ble wd_m1
        mov LIM,d0
wd_m1:  cmp 0-LIM,d0
        bge wd_m2
        mov 0-LIM,d0
wd_m2:  movbu d0,(a2)
        add 3,a2
        add -1,d2
        bne wd_a
        movbu (WALL),d0
        cmp 0,d0
        beq wd_s
        mov 2,d0                ; HSAVE: one record of ours instead of twelve
        movbu d0,(HRST)
        extbu d3
        movbu (WROW),d0
        asl 8,d0
        or d3,d0
        movbu (HENT),d1
        asl 16,d1
        or d1,d0
        mov 0x0a05,d1
        call PUTB,[],0
wd_s:   call HSAVE,[d2,d3,a2,a3],28
        bra wd_b
"""
PAINT = """
; ==== WUPD: have the wheel's panel drawn again. call [],8 ====
WUPD:   movhu (WCNT),d0
        inc d0
        movhu d0,(WCNT)
        mov (WPAN),d1
        cmp 0,d1
        beq wu_x
        mov d1,a0
        mov (a0),d0
        cmp VT,d0               ; still that panel
        bne wu_x
        mov 1,d0
        mov 0,a1
        call 0x7e2554cf,[],4
        movhu (WCNT),d0
        mov 0x8a0a,d1
        call PUTV,[],0
        ret [],8
wu_x:   mov d1,d0
        mov 0x0a08,d1
        call PUTB,[],0
        ret [],8

; ==== FLSH: run the drawing jobs so far if the list fills up. Always BEFORE a drawing call, so that the camera never gets an empty list to wait for. Uses d0, d1, a0, a1. call [],4 ====
FLSH:   mov (0x60897170),d0
        cmp JOBMAX,d0
        bcs fl_x
        movhu (0x60897164),d0   ; list open?
        cmp 1,d0
        bne fl_x
        movbu (WFL),d0
        inc d0
        movbu d0,(WFL)
        call 0x7dfd74b5,[],4
        call 0x7dfd745f,[],4
fl_x:   ret [],4

; ==== WINIT: panel class, first build-up. a0 = panel ; entered by calls ====
WINIT:  add -24,sp
        mov a0,(12,sp)
        call WON,[],0
        cmp 0,d0
        bne wn_1
        mov (12,sp),a0
        call 0x7e2b3167,[a2,a3],36
        ret [],24
wn_1:   mov (12,sp),a0
        mov a0,(WPAN)
        movhu (30,a0),d0
        mov d0,(20,sp)
        mov LAYER,d0
        movhu d0,(30,a0)        ; the panel's layer: redraws renew this one ; then the panel's copy of the part, as stock
        add 828,a0
        mov PART,d0
        mov PLEN,d1
        call 0x7e24f6cf,[],4
        mov (12,sp),a0
        call WHIDE,[d2,d3,a2,a3],32
        mov 0xfffd,d0           ; live view through, as the look strip: the camera shows the new screen when that is ready
        movbu (WMNF),d1         ; in the menu 0xffff: no picture, as stock's own menu screens
        add d1,d0
        add d1,d0
        mov 1,d1
        mov 2,a0
        call 0x7e37f9e1,[d2,d3,a2,a3],44
        call 0x7e37f1be,[d2,d3,a2,a3],20
        mov d0,(16,sp)
        movhu (0x604a28d8),d0
        asl 16,d0
        mov (0x604a28c0),d1
        or d1,d0
        mov (20,sp),d1
        asl 8,d1
        or d1,d0
        mov 0x8a09,d1
        call PUTV,[],0
        mov (16,sp),d0
        ret [],24

; ==== WPAINT: panel class, screen parts changed. a0 = panel, a1 = changed parts ; entered by calls ====
WPAINT: add -24,sp
        mov a0,(12,sp)
        mov a1,(16,sp)
        call WON,[],0
        cmp 0,d0
        bne wp_1
        mov (12,sp),a0
        mov (16,sp),a1
        call 0x7e2b31ca,[d2,d3,a2,a3],44
        ret [],24
wp_1:   ret [],24               ; ours redraws by itself (WUPD)

; ==== WON -> d0 = 1 wheel open, 0 not. Uses d1. call [],0 ====
WON:    clr d0
        mov (WMAG),d1
        cmp WMV,d1
        bne wo_x
        movbu (WACT),d0
wo_x:   ret [],0

; ==== WHIDE(a0 = panel): hide the panel's stock pictures 1..8 (the panel is built anew each time, so nothing to bring back) ====
WHIDE:  mov a0,a3
        mov 1,d2
wi_1:   mov a3,a0
        mov d2,d0
        call 0x7e2b3053,[],0
        cmp 0,a0
        beq wi_n
        clr d0
        call 0x7e36c1f4,[d2,d3,a2],16
wi_n:   inc d2
        cmp 9,d2
        bne wi_1
        ret [d2,d3,a2,a3],32

; ==== WDRAW: panel class, draw. a0 = panel, a1 = drawing context ; entered by calls ====
WDRAW:  add -24,sp
        mov a0,(12,sp)
        mov a1,(16,sp)
        call 0x7e2535c3,[d2,a2,a3],116
        mov d0,(20,sp)
        call WON,[],0
        cmp 0,d0
        beq wr_x
        mov (12,sp),a0
        mov (16,sp),a1
        movhu (4,a1),d0         ; called once per layer
        cmp LAYER,d0
        bne wr_x
        call WW,[d2,d3,a2,a3],252
wr_x:   mov (20,sp),d0
        ret [],24
"""
GEO = """
; Drawing. a3 = frame of WW for every routine here:
; 4, 8 arguments ; 16 gc ; 20 / 24 centre x / y ; 28 colour ; 32 number of points ; 40 polygon {count, pointer} ; 48 points (24) ; 144 rectangle ;
; 152 text attributes (24 bytes) ; 176 UTF-16 text (22) ; 220 / 232 shift x / y ; 224 list pointer ; 228 font handle
; ==== PT(d0 = angle, 48 steps of 7.5 degrees, 0 top, anticlockwise ; d1 = radius): next point ====
PT:     mov d1,d2
        cmp 0,d0
        bge pt_1
        add 48,d0
pt_1:   cmp 48,d0
        blt pt_2
        add -48,d0
pt_2:   add d0,d0
        mov SIN,a1
        add d0,a1
        movhu (a1),d0
        call PTM,[],0
        mov (20,a3),d3
        sub d0,d3
        movhu (24,a1),d0
        call PTM,[],0
        mov (24,a3),d2
        sub d0,d2
        mov (32,a3),d0
        mov d0,d1
        inc d1
        mov d1,(32,a3)
        asl2 d0
        mov a3,a0
        add d0,a0
        movhu d3,(48,a0)
        movhu d2,(50,a0)
        ret [d2,d3],12
PTM:    exth d0
        mul d2,d0
        add 8192,d0
        asr 14,d0
        ret [],0

; ==== ARC(d0 = colour 0..11, d1 = outer radius, a0 = inner radius): ten points of a 30 degree piece ====
ARC:    mov d1,(4,sp)
        mov a0,(8,sp)
        clr d1
        mov d1,(32,a3)
        asl2 d0
        mov d0,d2
        add -2,d2
        mov 5,d3
ar_1:   mov d2,d0
        mov (4,sp),d1
        call PT,[d2,d3],12
        inc d2
        add -1,d3
        bne ar_1
        mov 5,d3
ar_2:   add -1,d2
        mov d2,d0
        mov (8,sp),d1
        call PT,[d2,d3],12
        add -1,d3
        bne ar_2
        ret [d2,d3],20

; ==== DISC(d0 = angle step, d1 = radius): 48 / step points on a circle ====
DISC:   mov d0,(4,sp)
        mov d1,(8,sp)
        clr d2
        mov d2,(32,a3)
di_1:   mov d2,d0
        mov (8,sp),d1
        call PT,[d2,d3],12
        mov (4,sp),d0
        add d0,d2
        cmp 48,d2
        blt di_1
        ret [d2],16

; ==== FILL(d0 = colour): the points as a filled polygon ====
FILL:   mov d0,(8,sp)
        call FLSH,[],4
        mov (8,sp),d0
        mov 1,d1
        mov d1,(4,sp)
        clr d1
        mov d1,(8,sp)
        mov d0,d1
        mov (32,a3),d0
        mov d0,(40,a3)
        mov a3,a0
        add 48,a0
        mov a0,(44,a3)
        mov a3,a1
        add 40,a1
        mov d1,d0
        mov (16,a3),a0
        call 0x7e25db4d,[d2,d3,a2,a3],68
        ret [],12

; ==== PEN(d0 = colour, d1 = line width) ====
PEN:    mov d1,(12,sp)
        mov (16,a3),a0
        call 0x7e25ec5f,[d2,d3,a2,a3],16
        mov (12,sp),d0
        mov d0,d1
        mov (16,a3),a0
        call 0x7e25ed20,[d2,d3],8
        ret [],16

; ==== RING(d0 = 0 closed line through the points ; 1 every second piece only) ====
RING:   mov d0,(12,sp)
        clr d2
ri_1:   call FLSH,[],4
        mov d2,d0
        call XY,[],0
        call 0x7e25e819,[],4
        mov d2,d0
        inc d0
        mov (32,a3),d1
        cmp d1,d0
        bne ri_2
        clr d0
ri_2:   call XY,[],0
        call 0x7e25e5a6,[d2,d3,a2,a3],32
        inc d2
        mov (12,sp),d0
        add d0,d2
        mov (32,a3),d0
        cmp d0,d2
        blt ri_1
        ret [d2],20
XY:     asl2 d0                 ; point d0 -> d0, d1 = x, y ; a0 = gc
        mov a3,a0
        add d0,a0
        movhu (48,a0),d0
        exth d0
        movhu (50,a0),d1
        exth d1
        mov (16,a3),a0
        ret [],0
"""
TEXT = """
; ==== RCT(a1 = x0, y0, x1, y1 ; d1 = added to y): the rectangle, moved by the screen's shift ====
RCT:    mov (220,a3),d2
        movhu (a1),d0
        add d2,d0
        movhu d0,(144,a3)
        movhu (4,a1),d0
        add d2,d0
        movhu d0,(148,a3)
        mov (232,a3),d2
        add d1,d2
        movhu (2,a1),d0
        add d2,d0
        movhu d0,(146,a3)
        movhu (6,a1),d0
        add d2,d0
        movhu d0,(150,a3)
        ret [d2],4

; ==== BOX(a1, d1 as RCT ; d0 = colour): filled rectangle ====
BOX:    mov d0,(12,sp)
        call RCT,[d2],4
        call FLSH,[],4
        mov (16,a3),a0
        mov -1,d0
        call 0x7e25ec5f,[d2,d3,a2,a3],16
        mov (16,a3),a0
        mov (12,sp),d1
        mov d1,a1
        mov -2,d0
        call 0x7e25ea1f,[d2,d3,a2],16
        mov (16,a3),a0
        mov a3,a1
        add 144,a1
        call 0x7e25b67c,[d2,a2,a3],52
        ret [],16

; ==== TXA(a0 = ASCII text, then as TXU) ; TXU(a2 = UTF-16 text, d0 = colour, d1 = 0 left, 1 centre, 2 right): text in the rectangle ====
TXA:    mov a3,a1
        add 176,a1
        mov a1,a2
        mov d0,d2
ta_1:   movbu (a0),d0
        movhu d0,(a1)
        inc a0
        add 2,a1
        cmp 0,d0
        bne ta_1
        mov d2,d0
        call TXU,[],4
        ret [d2,a2],12
TXU:    mov d0,(152,a3)         ; text colour ; the next two stay 0 as in stock's text elements
        clr d0
        mov d0,(156,a3)
        mov d0,(160,a3)
        mov d0,(164,a3)
        mov d0,(168,a3)
        mov d0,(172,a3)
        movbu d1,(164,a3)
        mov 1,d0
        movbu d0,(165,a3)
        call FLSH,[],4
        mov a3,a1
        add 144,a1
        mov a3,d0
        add 152,d0
        mov a2,d1
        mov (16,a3),a0
        call 0x7e2901b1,[d2,d3,a2,a3],220
        ret [],4
"""
WW = """
; ==== WW(a0 = panel, a1 = context): the whole wheel screen ====
WW:     mov sp,a3
        movhu (14,a0),d3        ; panel height
        call 0x7e24e4e8,[],0
        mov d0,d2
        asl 16,d0
        movhu (WCNT),d1
        or d1,d0
        mov 0x8a08,d1
        mov a1,a2
        call PUTV,[],0
        mov a2,a0
        call 0x7e255939,[],0
        mov a0,(16,a3)
        movhu (8,a0),d0         ; right and bottom edge of the drawing area
        movhu (10,a0),d1
        inc d0
        inc d1
        cmp d0,d2
        ble ww_w
        mov d0,d2
ww_w:   cmp d1,d3
        ble ww_h
        mov d1,d3
ww_h:   add -720,d2             ; centred in the panel
        asr 1,d2
        mov d2,(220,a3)
        add -480,d3
        asr 1,d3
        mov d3,(232,a3)
        clr d0
        movbu d0,(WFL)

        mov BOXES,a2            ; dark areas
        mov BOXN,d2
ww_b:   mov a2,a1
        mov (8,a2),d0
        cmp SHADE,d0            ; shaded boxes: solid black in the menu (one number less)
        bne ww_e
        movbu (WMNF),d1
        sub d1,d0
ww_e:   cmp CLEAR,d0            ; first box: see-through over live view, black in the menu
        bne ww_c
        movbu (WMNF),d1
        cmp 0,d1
        beq ww_c
        mov BLACK,d0
ww_c:   clr d1
        call BOX,[],16
        add 12,a2
        add -1,d2
        bne ww_b
        mov (0x60493ec8),d0     ; a palette waits for the next picture: put it in force now, it would replace ours
        cmp 0,d0
        beq ww_p
        call 0x7e249d06,[d2,d3,a2,a3],52
        call 0x7dfd745f,[],4
ww_p:   mov (16,a3),a0          ; the wheel's own palette entries
        mov PAL0,d0
        mov 8,d1
        mov COLS,a1
        call 0x7e249311,[d2,d3,a2,a3],52

        call CEN,[],0
        mov 2,d0
        mov RI,d1
        call DISC,[d2],16
        mov SHADE,d0            ; in the menu solid black
        movbu (WMNF),d1
        sub d1,d0
        call FILL,[],12

        clr d2                  ; ring
ww_r:   mov d2,d0
        mov RO,d1
        mov RI,a0
        call ARC,[d2,d3],20
        mov d2,d0
        call COLR,[],0
        call FILL,[],12
        inc d2
        cmp 12,d2
        bne ww_r
        mov WHITE,d0
        mov 3,d1
        call PEN,[],16
        clr d2                  ; chosen piece, or all
ww_o:   mov d2,d0
        call SELQ,[],0
        cmp 0,d0
        bne ww_o1
        mov d2,d0
        mov RO,d1
        mov RI,a0
        call ARC,[d2,d3],20
        clr d0
        call RING,[d2],20
ww_o1:  inc d2
        cmp 12,d2
        bne ww_o

        mov GREY,d0             ; circle of value 0
        mov 1,d1
        call PEN,[],16
        mov 2,d0
        mov R0,d1
        call DISC,[d2],16
        mov 1,d0
        call RING,[d2],20
        clr d2                  ; the values as a shape
        mov d2,(32,a3)
ww_s:   mov d2,d0
        call VRAD,[],4
        mov d0,d1
        mov d2,d0
        asl2 d0
        call PT,[d2,d3],12
        inc d2
        cmp 12,d2
        bne ww_s
        mov WHITE,d0
        mov 2,d1
        call PEN,[],16
        clr d0
        call RING,[d2],20
        clr d2                  ; dots, 16 or 10 across
ww_d:   call CEN,[],0
        clr d0
        mov d0,(32,a3)
        mov d2,d0
        call VRAD,[],4
        mov d0,d1
        mov d2,d0
        asl2 d0
        call PT,[d2,d3],12
        movhu (48,a3),d0
        exth d0
        mov d0,(20,a3)
        movhu (50,a3),d0
        exth d0
        mov d0,(24,a3)
        mov 5,d3
        mov d2,d0
        call SELQ,[],0
        cmp 0,d0
        bne ww_d1
        mov 8,d3
ww_d1:  mov 6,d0
        mov d3,d1
        add 2,d1
        call DISC,[d2],16
        mov WHITE,d0
        call FILL,[],12
        mov 6,d0
        mov d3,d1
        call DISC,[d2],16
        mov d2,d0
        call COLR,[],0
        call FILL,[],12
        inc d2
        cmp 12,d2
        bne ww_d
        call WT,[d2,d3,a2],24
        movbu (WFL),d0
        asl 16,d0
        mov (0x60897170),d1
        or d1,d0
        mov 0x8a0d,d1
        call PUTV,[],0
        ret [d2,d3,a2,a3],252

CEN:    mov (220,a3),d0
        add CX,d0
        mov d0,(20,a3)
        mov (232,a3),d0
        add CY,d0
        mov d0,(24,a3)
        ret [],0
COLR:   mov COLNT,a0
        add d0,a0
        movbu (a0),d0
        ret [],0
SELQ:   movbu (HSEL),d1         ; d0 = 0: colour d0 is chosen (or all are)
        sub d1,d0
        beq sq_x
        movbu (WALL),d1
        cmp 1,d1
        bne sq_x
        clr d0
sq_x:   ret [],0
VAL:    mov d0,d1               ; value of colour d0 for the setting chosen
        add d0,d0
        add d1,d0
        movbu (WROW),d1
VAL1:   add d1,d0
        mov HVV,a0
        add d0,a0
        movbu (a0),d0
        call HBY,[],0
        ret [],4
VRAD:   call VAL,[],4
        mov RK,d1
        mul d1,d0
        add R0,d0
        ret [],4
"""
WT = """
; ==== WT: the texts ====
WT:     mov (16,a3),a0
        mov 1,d0
        call 0x7e25ed3a,[a2],8
        mov a0,(228,a3)
        mov (16,a3),a0
        mov 2,d0
        call 0x7e25eddd,[],0
        movbu (WROW),d1         ; bar behind the setting chosen
        mov ROWH,d0
        mul d0,d1
        mov RBAR,a1
        mov BAR,d0
        call BOX,[],16

        movbu (HENT),d0         ; name of the look
        add -1,d0
        cmp 17,d0
        bhi wt_1
        add d0,d0
        mov NAMES,a0
        add d0,a0
        movhu (a0),d0
        call 0x7e25f47b,[d2],8
        mov a0,a2
        cmp 0,a2
        beq wt_1
        mov RNAME,a1
        clr d1
        call RCT,[d2],4
        mov WHITE,d0
        clr d1
        call TXU,[],4

wt_1:   mov STAT,a2             ; fixed texts: 4 white, 6 grey (keys), 6 white
        clr d2
wt_2:   mov a2,a1
        clr d1
        call RCT,[d2],4
        mov (8,a2),a0
        cmp 13,d2               ; All colours -> One colour
        bne wt_3
        movbu (WALL),d0
        cmp 0,d0
        beq wt_3
        mov TONE,a0
wt_3:   mov WHITE,d0
        cmp 4,d2
        blt wt_4
        cmp 9,d2
        bgt wt_4
        mov GREY,d0
wt_4:   clr d1
        call TXA,[d2,a2],12
        add 12,a2
        inc d2
        cmp 16,d2
        bne wt_2

        mov RCOL,a1             ; colour name with its swatch, or All colours
        clr d1
        call RCT,[d2],4
        mov (STAT+164),a0
        movbu (WALL),d0
        cmp 0,d0
        bne wt_5
        movbu (HSEL),d0
        call COLR,[],0
        mov RSW,a1
        clr d1
        call BOX,[],16
        mov RCOL,a1
        clr d1
        call RCT,[d2],4
        movbu (HSEL),d0
        mov 12,d1
        mul d1,d0
        mov VCOL+8,a0
        add d0,a0
        mov (a0),a0
wt_5:   mov WHITE,d0
        clr d1
        call TXA,[d2,a2],12

        clr d2                  ; three values
wt_6:   mov RVAL,a1
        mov ROWH,d1
        mul d2,d1
        call RCT,[d2],4
        movbu (HSEL),d0
        mov d0,d1
        add d0,d0
        add d1,d0
        mov d2,d1
        call VAL1,[],4
        mov d0,d3
        movbu (WALL),d0
        cmp 0,d0
        beq wt_8
        mov HVV,a0              ; all colours: the value if it is the same everywhere
        add d2,a0
        mov 12,d1
wt_7:   movbu (a0),d0
        extb d0
        cmp d0,d3
        bne wt_mix
        add 3,a0
        add -1,d1
        bne wt_7
wt_8:   clr d1                  ; 0, +3, -3
        mov d3,d0
        cmp 0,d0
        beq wt_9
        mov 0x2b,d1
        bgt wt_9
        mov 0x2d,d1
        not d0
        inc d0
wt_9:   add 0x30,d0
        cmp 0,d1
        beq wt_a
        asl 8,d0
        or d1,d0
wt_a:   mov d0,(4,sp)
        mov sp,a0
        inc4 a0
        bra wt_b
wt_mix: mov TMIX,a0
wt_b:   movbu (WROW),d1
        mov WHITE,d0
        cmp d1,d2
        bne wt_c
        mov YELLOW,d0
wt_c:   mov 2,d1
        call TXA,[d2,a2],12
        inc d2
        cmp 3,d2
        bne wt_6
        mov (228,a3),a0
        call 0x7e25ef7f,[],4
        ret [d2,d3,a2],24
"""


def layout():
    """Rectangles (x0, y0, x1, y1) in the 720 x 480 frame ; used by the build and by the rendered check"""
    X0, XK, XA, X1, Y = 384, 392, 524, 676, 82
    r = {"BOXES": [((0, 0, 720, 480), CLEAR), ((40, 30, 680, 70), SHADE), ((X0, 78, 680, 446), SHADE), ((XK, Y + 42 + 3 * ROWH + 6, 672, Y + 42 + 3 * ROWH + 7), LINE)], "RNAME": (150, 32, 672, 68), "RSW": (XK, Y + 7, XK + 24, Y + 31), "RCOL": (XK + 34, Y, X1 - 4, Y + 38),
         "RBAR": (X0, Y + 42, 680, Y + 42 + ROWH), "RVAL": (590, Y + 42, X1 - 4, Y + 42 + ROWH)}
    st = [((52, 32, 144, 68), "H/S/L")] + [((XK, Y + 42 + ROWH * k, 588, Y + 42 + ROWH * (k + 1)), t) for k, t in enumerate(("Hue", "Saturation", "Lightness"))]
    keys = (("@A055@", "Colour"), ("@A057@", "Setting"), ("@A083@", "Value"), ("@A02A@", "All colours"), ("@A028@", "Done"), ("Hold @A028@", "Reset look"))   # left / right, up / down, dial, INFO, OK
    y0 = Y + 42 + 3 * ROWH + 14; h = 32
    st += [((XK, y0 + h * k, XA - 2, y0 + h * (k + 1)), a) for k, (a, _) in enumerate(keys)] + [((XA, y0 + h * k, 680, y0 + h * (k + 1)), b) for k, (_, b) in enumerate(keys)]
    r["STAT"] = st; return r


BTN = 662                                                                             # value of a button's setting: item number of Partial Color, known to the camera's core, not offered by the E-PL8
BTN_HELP, BTN_HTXT = 2488, "Edit the look's 12 colours."                                # help text of the same value on the setting's own page
BTN_ID, BTN_TEXT = 2531, "H/S/L Wheel"                                               # stock text "ISO/WB" of the value 2346, which no list of allowed values holds


def button_tables(site, p0, g):
    """data only: the camera's core and menus know the value 662. Every change in place"""
    U = lambda a, n=1, f="I": struct.unpack_from("<%d%s" % (n, f), p0, a - B); P = lambda f, *v: struct.pack("<" + f, *v)
    def put(va, new, what): site(va, p0[va - B:va - B + len(new)].hex(), new, "Button Function: " + what)
    # core: value -> function 59, which names no "camera mode must be Partial Color" ; its rule record: Picture Mode must be settable (as Color Creator's), stock's checks and our own (20, used by no function)
    assert U(0x7e493590, 3) == (BTN, 57, 2000); put(0x7e493594, P("I", 59), "662 starts function 59")
    r43, r59 = U(0x7e49a270, 6), U(0x7e49a3f0, 6); assert r43[0] == 43 and U(r43[2]) == (111,) and r43[3] == 1 and r59[0] == 59 and U(r59[2]) == (BTN,) and r59[3] == 1 and r59[5] == 8
    recs = [U(0x7e499eb0 + 24 * i, 6) for i in range(0x44)]; assert not any(20 in U(q[4], q[5]) for q in recs if q[5]) and U(0x7e4990dc + 160) == (0x7e232eeb,)
    assert sum(r59[4] <= q[4] < r59[4] + 32 or q[4] < r59[4] < q[4] + 4 * q[5] for q in recs) == 1
    c = list(U(r59[4], 8)); assert c == [5, 12, 26, 36, 42, 49, 50, 51]
    LST = 0x7dcaa844; put(0x7e49a3f8, P("4I", r43[2], 1, LST, 9), "rules of function 59"); put(0x7e4990dc + 160, P("I", g["WCHK"]), "check 20 = WCHK")
    # app 2: number of the function (29) -> item. Row 23 is a number that the core never sends
    assert U(0x7e645e0c + 12 * 21, 3) == (23, 569, 0) and all(U(0x7e645e0c + 12 * k)[0] != 29 for k in range(31)); put(0x7e645e0c + 12 * 21, P("3I", 29, BTN, 0), "function number 29 -> item 662")
    # allowed values: 662 before Off. Items 47-49 share one list, 54, 55, 571-573 another
    recs = {47: 0x7dcac134, 48: 0x7dcac148, 49: 0x7dcac15c, 56: 0x7dcac198, 54: 0x7dcac1ac, 55: 0x7dcac1c0, 573: 0x7dcae1a0, 571: 0x7dcae1b4, 572: 0x7dcae1c8}; v = {}
    for it, a in recs.items(): q = U(a, 10, "H"); assert (q[0], q[1], q[7]) == (it, 0x80, 2) and q[4] == 0 == q[5]; l = U(U(a + 4)[0], q[6] // 2, "H"); assert l[-1] == 2000 and BTN not in l; v[it] = l[:-1] + (BTN, 2000)
    assert v[47] == v[48] == v[49] and v[54] == v[55] == v[573] == v[571] == v[572]
    A, C, L = 0x7dcaa7d8, 0x7dcaa80c, 0x7dcaa88e; a, c_, l = (P("%dH" % len(x), *x) for x in (v[47], v[54], v[56])); assert A + len(a) <= C and C + len(c_) <= LST and LST + 36 <= 0x7dcaa86e and L + len(l) <= 0x7dcaa92a
    put(A, a.ljust(C - A, b"\xff") + c_.ljust(LST - C, b"\xff") + P("9I", *c, 20).ljust(0x7dcaa86e - LST, b"\xff"), "allowed values of items 47-49 and 54, 55, 571-573 ; checks of function 59"); put(L, l.ljust(0x7dcaa92a - L, b"\xff"), "allowed values of item 56")
    for it, a_ in recs.items(): put(a_ + 4, P("I", L if it == 56 else A if it in (47, 48, 49) else C), "list of item %d" % it); put(a_ + 12, P("H", 2 * len(v[it])), "its length")
    # rule maps {value, replacement} of items 47, 48, 49, 56: the entry 781, a value that nothing offers, becomes 662: kept where White Balance (9) is kept
    done = {}
    for i in range(155):
        it, gp, n = U(0x7dc78b68 + 20 * i, 1, "H")[0], *U(0x7dc78b6c + 20 * i, 2)
        if it not in recs: continue
        for k in range(n):
            m, cnt = U(gp + 16 * k + 8, 2); cnt &= 0xffff; q = {U(m + 4 * j, 2, "H")[0]: j for j in range(cnt)}
            if m not in done: w9 = U(m + 4 * q[9] + 2, 1, "H")[0]; assert len(q) == cnt and BTN not in q; done[m] = w9; put(m + 4 * q[781], P("2H", BTN, BTN if w9 == 9 else w9), "rule map 0x%08x" % m)
    assert len(done) == 34, len(done)
    # the settings' own pages: 13 records of 28 bytes at 0x7e659d98 {page, names ; icons, help (rows) ; title, names, icons, help, footer}. Six have the unused row 2346 ; five (items 54, 55, 571-573)
    # hold the same names and icons, so they share one copy and the space in between takes the new rows
    T_ = 0x7e659d98; NM, HP = BTN_ID << 16 | 4, BTN_HELP << 16 | 4; q = [U(T_ + 28 * i, 7) for i in range(13)]; row = lambda a, n, v: [a + 12 * k for k in range(n) if U(a + 12 * k)[0] == v]
    for i in (0, 1, 2, 3, 4, 12):
        n = q[i][0] >> 16; a, b = row(q[i][3], n, 2346), row(q[i][5], n, 2346); assert len(a) == len(b) == 1 and U(a[0] + 4)[0] == NM and U(b[0] + 4)[0] == HP; put(a[0], P("I", BTN), "name on page %d" % (q[i][0] & 0xffff)); put(b[0], P("I", BTN), "help on page %d" % (q[i][0] & 0xffff))
    F = (5, 6, 7, 10, 11); raw = lambda a, n: p0[a - B:a - B + n]; assert all(q[i][0] >> 16 == 26 and q[i][1] & 0xffff == 15 and q[i][4] == q[i][3] + 312 and q[i][5] == q[i][4] + 180 for i in F)
    assert len({raw(q[i][3], 312) for i in F}) == len({raw(q[i][4], 180) for i in F}) == 1 and not any(U(a)[0] == BTN for i in F for a in range(q[i][3], q[i][5] + 312, 12))
    names, icons = q[7][3], q[6][3]; put(icons, raw(q[6][4], 180), "icons shared by five pages"); put(names + 312, P("3I", BTN, NM, U(names + 8)[0]), "name, shared by five pages")
    for i in F:
        h = q[i][5] - 12; put(h, P("3I", BTN, HP, U(q[i][5] + 8)[0]), "help on page %d" % (q[i][0] & 0xffff)); put(T_ + 28 * i, P("2I", q[i][0] + 0x10000, q[i][1] + 0x10000), "one row more: names, help"); put(T_ + 28 * i + 12, P("3I", names, icons, h), "its lists")
    # texts: menu lists and the button cell of the control panel, both sets: the rows of 2346, a value that cannot be chosen on this camera
    for a in (0x7e64f67c, 0x7e64f7f0): assert U(a, 2) == (2346, BTN_ID << 16 | 4); put(a, P("I", BTN), "menu text")
    for a, z in ((0x7e630520, 272), (0x7e632410, 248)): assert U(a, 2) == (2346, 0x9e3) and U(a + z, 2) == (2346, 1), hex(a); put(a, P("2I", BTN, BTN_ID), "text in the control panel"); put(a + z, P("I", BTN), "kind: text")


def main(src="caves_epl8_v40d.json", out_name="caves_epl8_v43a.json", tag="v43a", objdump=os.environ.get("EPL8_OBJDUMP"), mutate=None, mutate41=None):
    from epl8_plumbing import NAME_DONOR
    m41 = {"        cmp 0,d0\n        beq hs_1\n        movbu d1,(HRST)\n": "        cmp 0,d0\n        beq hs_1\n        movbu d1,(HRST)\n        cmp 2,d0\n        beq hs_1\n",
           # Channel Swap has left the page behind the row Colour Settings: it no longer makes that row say "On"
           "        mov (VVM),a0\n        cmp VMAG,a0\n        bne g5_0\n        movbu (VV+7),d0\n        cmp 0,d0\n        beq g5_0\n": "        bra g5_0\n", **(mutate41 or {})}
    cv, _ = H.main(src, out_name, "v41a", objdump, m41, tail_order=(H.ROW, 908, 909))                # everything of v41a ; HSAVE: HRST 2 = no record per value ; new row order
    p0 = V.stock_p0(); ew, dl = cv["extra_writes"], cv["dlog"]["labels"]; cl = {k: int(v, 16) for k, v in cv["colour_editor"]["labels"].items()}
    img = bytearray(p0)
    for b in cv["blocks"].values(): h = bytes.fromhex(b["hex"]); img[b["file_off"]:b["file_off"] + len(h)] = h
    for w in ew: h = bytes.fromhex(w["new"]); img[w["va"] - B:w["va"] - B + len(h)] = h
    rd = lambda va, n, f="I": struct.unpack_from("<%d%s" % (n, f), img, va - B)
    txt = lambda va: bytes(img[va - B:img.index(0, va - B)]).decode("ascii")
    assert not set(TAGS) & set(cv["dlog"]["tags"])
    for nm, o, e in UNITS + DATA:
        assert (nm in RECL or all(x == 0xff for x in p0[o:e])) and all(b["file_off"] + len(b["hex"]) // 2 <= o or b["file_off"] >= e for b in cv["blocks"].values()), nm
    # ---- data ----
    ly = layout(); sym = {}; pools = [[nm, o, e, bytearray()] for nm, o, e in DATA]
    def put(data, al=4):
        for p in (pools if al > 1 else pools[::-1]):
            q = len(p[3]) + (-(p[1] + len(p[3])) % al)
            if data in p[3] and al == 1: return B + p[1] + p[3].index(data)
            if p[1] + q + len(data) <= p[2]: p[3].extend(bytes(q - len(p[3])) + data); return B + p[1] + q
        raise AssertionError("wheel data too long")
    VCOL = cv.pop("colour_editor_value_rows")
    r4 = lambda r: struct.pack("<4h", *r)
    have = {t: rd(VCOL + 12 * k + 8, 1)[0] for k, t in enumerate(H.COLOURS)}
    have.update(cv.pop("colour_editor_text"))
    s = lambda t: have[t] if t in have else put(t.encode() + b"\0", 1)
    for t, va in have.items(): assert txt(va) == t
    sym["SIN"] = put(struct.pack("<60h", *[round(16384 * math.sin(2 * math.pi * k / 48)) for k in range(60)]))
    sym["COLS"] = put(struct.pack("<8I", *[0xff000000 | c for c, k in zip(RGB, COLN) if k >= PAL0])); sym["NAMES"] = put(struct.pack("<18H", *[NAME_DONOR[k] for k in range(1, 19)]))
    strs = {t: s(t) for _, t in ly["STAT"]}; sym["COLNT"] = put(bytes(COLN), 1); sym["TMIX"], sym["TONE"] = s("Mixed"), s("One colour")
    stat = b"".join(r4(r) + struct.pack("<I", strs[t]) for r, t in ly["STAT"])
    small = {k: r4(ly[k]) for k in ("RNAME", "RSW", "RCOL", "RBAR", "RVAL")}; small["BOXES"] = b"".join(r4(r) + struct.pack("<I", c) for r, c in ly["BOXES"])
    # ---- code: units find each other's labels by iteration ----
    sym.update(BASET=int(cv["per_look"]["strengths"]["labels"]["BASET"], 16), WMAG=WMAG, WMV=WMV, WACT=WACT, WHL=WHL, WROW=WROW, WALL=WALL, WPR=WPR, WCNT=WCNT, WPAN=WPAN, WFL=WFL, JOBMAX=JOBMAX, VT=VT, PART=PART, PLEN=PLEN, HVV=H.HVV, HSEL=H.HSEL,
               HRST=H.HRST, HENT=H.HENT, LIM=H.LIM, HOLD=HOLD, ROWH=ROWH, CX=CX, CY=CY, RO=RO, RI=RI, R0=R0, RK=RK, WHITE=WHITE, YELLOW=YELLOW, GREY=GREY, BAR=BAR, SHADE=SHADE, PAL0=PAL0, LAYER=LAYER, WMNF=WMNF, CLEAR=CLEAR, BLACK=BLACK, BOXN=len(ly["BOXES"]),
               PUTB=int(dl["PUTB"], 16), PUTV=int(dl["PUTV"], 16), VCOL=VCOL, **{k: cl[k] for k in ("HLOAD", "HSAVE", "HBY")})
    stubs = "".join("K%d:    mov %d,a0\n        bra WKEY\n" % (k, v) for k, v in KEYS.items())
    for k, v in sorted(list(small.items()) + [("STAT", stat)], key=lambda x: -len(x[1])): sym[k] = put(v)
    parts = [(x.split("(")[0].split(":")[0].strip(), "; ==== " + x) for t in (KEYCODE + stubs, WDO, PAINT, GEO, TEXT, WW, WT) for x in t.split("; ==== ")[1:]]    # one part per routine
    for x, y in (mutate or {}).items():
        k = [i for i, (_, t) in enumerate(parts) if x in t]; assert len(k) == 1 and parts[k[0]][1].count(x) == 1, x; parts[k[0]] = (parts[k[0]][0], parts[k[0]][1].replace(x, y))
    import re
    names = lambda t: set(re.findall(r"^([A-Za-z_]\w*):", t, re.M)); glob = {n: 0x7da58000 for _, t in parts for n in names(t)}; assert len(glob) == sum(len(names(t)) for _, t in parts)
    size = lambda t, va, g: len(TextAsm(va, {k: v for k, v in {**sym, **g}.items() if k not in names(t)}, tight=True).text(t).done())
    if os.environ.get("SIZES"): print({nm: size(t, B + 0xe9000, glob) for nm, t in parts}, sum(size(t, B + 0xe9000, glob) for _, t in parts), sum(e - o for _, o, e in UNITS))
    room = {nm: [o, e, []] for nm, o, e in UNITS}
    for nm, t in sorted(parts, key=lambda p: -size(p[1], B + 0xe9000, glob)):                      # largest first into the piece where least is left over
        n = size(t, B + 0xe9000, glob); k = min((u for u in room if room[u][1] - room[u][0] - sum(x[2] for x in room[u][2]) >= n), key=lambda u: room[u][1] - room[u][0] - sum(x[2] for x in room[u][2]), default=None)
        assert k, "no room for %s (%d bytes): %s" % (nm, n, {u: room[u][1] - room[u][0] - sum(x[2] for x in room[u][2]) for u in room}); room[k][2].append((nm, t, n))
    for _ in range(8):
        new = {}; out = {}
        for u, (o, e, l) in room.items():
            if not l: continue
            t = "\n".join(x[1] for x in l); a = TextAsm(B + o, {k: v for k, v in {**sym, **glob}.items() if k not in names(t)}, tight=True).text(t); c = a.done(); assert o + len(c) <= e, (u, len(c)); out[u] = (o, e, c, a); new.update({k: a.addr(k) for k in names(t)})
        done = new == glob; glob = new
        if done: break
    assert done
    n = sum(roundtrip(a, objdump) for *_, a in out.values()) if objdump else 0
    for u in RECL:                                                                                  # the rest of the reclaimed piece is blanked
        o, e, c, _ = out[u]; ew.append({"va": B + o, "old": p0[o:e].hex(), "new": (c + b"\xff" * (e - o - len(c))).hex(), "what": "%s: %s, code in the place of the %s" % (tag, u, RECL[u])})
    for u, (o, e, c, _) in out.items():
        if u in RECL: continue
        cv["blocks"][u] = {"file_off": o, "hex": c.hex()}
    for nm, o, e, d in pools: cv["blocks"][nm] = {"file_off": o, "hex": bytes(d).hex()}
    print("%s: %s ; %d instructions checked against objdump" % (tag, ", ".join("%s %d of %d" % (u, len(bytes.fromhex(cv["blocks"][u]["hex"])), e - o) for u, o, e in UNITS + DATA if u in cv["blocks"]), n))

    # ---- sites ----
    J = lambda va, t, k: b"\xdc" + struct.pack("<i", t - va) + b"\xcb" * (k - 5)
    def site(va, old, new, what):
        old = bytes.fromhex(old); assert len(old) == len(new) and p0[va - B:va - B + len(old)] == old, (hex(va), p0[va - B:va - B + len(old)].hex()); assert not [w for w in ew if w["va"] < va + len(old) and va < w["va"] + len(w["new"]) // 2]
        ew.append({"va": va, "old": old.hex(), "new": new.hex(), "what": "%s: %s" % (tag, what)})
    g = glob
    site(0x7e34c518, "5808a01bc924", J(0x7e34c518, g["HA"], 6), "Picture Mode strip, INFO: colour looks open the wheel (HA)")
    site(0x7e34c9f5, "5814a01bc920", J(0x7e34c9f5, g["HB"], 6), "the same from Live Control (HB)")
    cl_ = lambda va, t, r_, n_: b"\xdd" + struct.pack("<i", t - va) + bytes([r_, n_])
    site(0x7e34c7d3, cl_(0x7e34c7d3, 0x7e31a5fc, 0xf0, 52).hex(), cl_(0x7e34c7d3, g["HC"], 0xf0, 52), "strip state entry: wheel on for a look (HC)")
    site(0x7e34c7f9, cl_(0x7e34c7f9, 0x7e37f1a8, 0x80, 8).hex(), cl_(0x7e34c7f9, g["HD"], 0x80, 8), "strip state exit: wheel closed (HD)")
    site(0x7e367405, cl_(0x7e367405, 0x7e31a786, 0xf0, 56).hex(), cl_(0x7e367405, g["WMNU"], 0xf0, 56), "menu page: keys to the wheel while its screen is on top (WMNU)")
    q = [x for x in cv["look_pages"]["sub_pages"] if x["rec"] == H.REC]; assert len(q) == 1; q[0]["raw"] = [0x1b, 662, 0x5d, 0, g["WMIN"]]      # Colour Settings opens the wheel's screen instead of the list page
    for k, v in KEYS.items(): site(T7 + 4 * k, struct.pack("<I", v).hex(), struct.pack("<I", g["K%d" % k]), "strip state key handler %d -> wheel first" % k)
    site(VT + 364, struct.pack("<I", 0x7e2b3162).hex(), struct.pack("<I", g["WINIT"]), "Partial Color panel, first build-up -> WINIT")
    site(VT + 400, struct.pack("<I", 0x7e2b31c5).hex(), struct.pack("<I", g["WPAINT"]), "Partial Color panel, screen parts changed -> WPAINT")
    site(VT + 448, struct.pack("<I", 0x7e2535be).hex(), struct.pack("<I", g["WDRAW"]), "Partial Color panel, draw -> WDRAW")

    # ---- Button Function: the value 662 opens the wheel ----
    site(0x7e31a57a, "929514f179", J(0x7e31a57a, g["WEND"], 5), "screen controller destroyed: wheel off (WEND)")
    site(0x7e360b19, cl_(0x7e360b19, 0x7e31a5fc, 0xf0, 52).hex(), cl_(0x7e360b19, g["HCB"], 0xf0, 52), "a button's screen: wheel on for a look (HCB)")
    site(0x7e360c3d, cl_(0x7e360c3d, 0x7e31a786, 0xf0, 56).hex(), cl_(0x7e360c3d, g["WMNU"], 0xf0, 56), "a button's screen: keys to the wheel (WMNU)")
    button_tables(site, p0, g)

    # ---- Channel Swap (907): from the old Colour Settings page, which nothing opens any more, to the look's page, under Gradation (user, 24 Dec) ----
    lp = cv["look_pages"]; b = cv["blocks"]["HSLM"]; h = bytearray.fromhex(b["hex"]); hb = B + b["file_off"]; sp = q[0]; old5, rl = sp["rows"], lp["look_rows"]["3"][0]; at = lambda a, n: bytes(h[a - hb:a - hb + n])
    assert all(lp["look_rows"][k] == [rl, 7] for k in "3456") and struct.unpack_from("<I", at(old5 + 180, 4))[0] == 907 and sp["n"] == 6 and sp["title"] - old5 >= 288
    r7 = [at(rl + 36 * k, 36) for k in range(7)]; id_ = lambda r: struct.unpack_from("<I", r)[0]; assert [id_(r) for r in r7] == [735, 740, 741, 760, 910, 908, 909]
    r7[4] = r7[4][:8] + struct.pack("<I", rl + 76) + r7[4][12:]                                       # row 910: its name is now BTN_TEXT (user, 24 Dec), written behind the lists below
    r8 = r7[:4] + [at(old5 + 180, 36)] + r7[4:]; h[old5 - hb:old5 - hb + 288] = b"".join(r8)                       # in the place of the old page's rows and lists
    LL = int(cv["tone_group"]["labels"]["LONG"], 16); pops = [x for x in ew if x["what"].startswith("v40b: settings page 0x") and len(x["new"]) == 32]; assert len(pops) == 4
    pp = {rd(x["va"] - 8, 2) for x in pops}; assert len(pp) == 1; pp, np_ = pp.pop(); assert np_ == 4
    for a in (cl["CTE5"] + 16, cl["SUBE5"] + 8): assert at(a, 4) == b"\6\0\0\0", hex(a); h[a - hb] = 0          # the dead page: empty lists
    new = bytes(img[pp - B:pp - B + 48]) + struct.pack("<IHHI", 0, 907, 0, 0) + struct.pack("<8H", *[id_(r) for r in r8]); assert len(new) == 76; new += BTN_TEXT.encode() + b"\0"; h[rl - hb:rl - hb + 252] = new.ljust(252, b"\xff"); b["hex"] = h.hex()
    for k in "3456": lp["look_rows"][k] = [old5, 8]
    sp["rows"] = old5                                                                               # six of the new rows: never shown, but nothing invalid either
    for x in pops:
        w = [w for w in ew if w["va"] <= x["va"] - 8 < w["va"] + len(w["new"]) // 2]; v2 = struct.pack("<2I", rl, 5)
        if w: assert len(w) == 1; n2 = bytearray.fromhex(w[0]["new"]); o = x["va"] - 8 - w[0]["va"]; assert o + 8 <= len(n2); n2[o:o + 8] = v2; w[0]["new"] = n2.hex(); w[0]["what"] += "; %s: + Channel Swap" % tag
        else: site(x["va"] - 8, p0[x["va"] - 8 - B:x["va"] - B].hex(), v2, "look's page: value list of Channel Swap")
    tb = cv["blocks"]["TGL"]; h = bytearray.fromhex(tb["hex"])
    for k in range(4): o = LL + 12 * k + 4 - B - tb["file_off"]; assert struct.unpack_from("<I", h, o + 4)[0] == 7; struct.pack_into("<2I", h, o, rl + 60, 8)
    tb["hex"] = h.hex()

    # ---- Grain & Halation only on looks ----
    fg = {k: int(v, 16) for k, v in cv["film_grain"]["labels"].items()}; b = cv["blocks"]["LUI"]; h = bytearray.fromhex(b["hex"])
    for k in ("LEVEL", "HLEVEL"):                                                                   # "no look slot -> stock mode's value" becomes "-> 0"
        o = fg[k] + 0x28 - B - b["file_off"]; assert h[o:o + 2] == bytes([0xc5, 6]), h[o:o + 2].hex(); h[o + 1] = 0x3a
        assert h[o + 0x3a:o + 0x3c] == b"\0\xdf"
    b["hex"] = h.hex()
    for va in list(range(0x7e652d38, 0x7e652d9c, 20)) + list(range(0x7e6107cc, 0x7e610802, 12)):
        w = [w for w in ew if w["va"] == va]; assert len(w) == 1; w = w[0]; ptr, n_ = struct.unpack_from("<II", bytes.fromhex(w["new"])); st = 36 if va > 0x7e650000 else 2
        assert struct.unpack_from("<I" if st == 36 else "<H", img, ptr - B + st * (n_ - 1))[0] == 909 and n_ in (5, 6), (hex(va), n_)
        w["new"] = (struct.pack("<II", ptr, n_ - 1) + bytes.fromhex(w["new"])[8:]).hex(); w["what"] += "; %s: without Grain & Halation Settings" % tag
    lp = cv["look_pages"]; vt = bytearray.fromhex(lp["view_table"])                                  # the copy of the page table that the camera really reads
    for v in range(3, 8):
        id_, ptr, n_ = struct.unpack_from("<III", vt, 20 * v); st = [w for w in ew if w["va"] == 0x7e652d38 + 20 * (v - 3)][0]
        assert id_ == v and struct.pack("<II", ptr, n_ - 1).hex() == st["new"][:16], v; struct.pack_into("<I", vt, 20 * v + 8, n_ - 1)
    lp["view_table"] = vt.hex()
    for w in ew:                                                                                    # longer pieces of stock data: only their hash goes into the repo
        if w["what"].startswith(tag) and len(w.get("old", "")) > 128: import hashlib; w["old_sha256"] = hashlib.sha256(bytes.fromhex(w.pop("old"))).hexdigest()
    cv["dlog"]["tags"].update(TAGS)
    cv["extra_strings"] = cv["extra_strings"] + [{"id": TIP_ID, "text": TIP_TEXT, "symbols": True, "stock_sha256": V.string_sha(TIP_ID), "what": "tip of the look strip (string %d)" % TIP_ID}, {"id": BTN_ID, "text": BTN_TEXT, "stock_sha256": V.string_sha(BTN_ID), "what": "Button Function: %s (string %d)" % (BTN_TEXT, BTN_ID)}, {"id": BTN_HELP, "text": BTN_HTXT, "stock_sha256": V.string_sha(BTN_HELP), "what": "Button Function: help (string %d)" % BTN_HELP}]
    cv["wheel"] = {"doc": "138", "tip": {"string": TIP_ID, "file": TIP_AT, "end": TIP_END}, "ram": {"WMAG": hex(WMAG), "WACT": hex(WACT), "WROW": hex(WROW), "WALL": hex(WALL), "WCNT": hex(WCNT), "WPAN": hex(WPAN), "WFL": hex(WFL), "WMNF": hex(WMNF)}, "part": PART, "screen": 118,
                   "labels": {k: hex(v) for k, v in sorted({**{k: v for k, v in sym.items() if k in ("SIN", "COLS", "NAMES")}, **glob}.items()) if k[:2].isupper() or k == "SIN"}}
    cv["edits"] = cv["edits"] + ["%s: colour wheel over live view for a colour look (INFO on the Picture Mode strip, doc 138); also from the row H/S/L Wheel in the look's page and by a button (Button Function: H/S/L Wheel); look pages: Channel Swap under Gradation, then H/S/L Wheel first; Grain & Halation removed from the stock picture modes" % tag]
    json.dump(cv, open(os.path.join(V.HERE, "dev", "caves", out_name), "w"), indent=1)
    return cv, glob


if __name__ == "__main__":
    main()
