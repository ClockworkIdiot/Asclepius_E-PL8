#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v0_2_03.py - writes caves_epl8_v0.2.03g.json = v0.2.02a + the drive mode "Silent" (project docs 147 to 149). New code: part SIL of block DLOGSCR.

What it does. A single photo without the shutter: the sensor is reset row by row, and read out row by row. Between 1/13 and 1/1000 s ; anything else (other
times, flash, Bulb / Time) is taken with the ordinary shutter. A silent photo gets no noise-reduction frame; ordinary ones keep it.

The drive mode. The camera keeps a drive mode as a set of seven settings (row 0x81b of its table of combined items) ; "Single with Anti-Shock" is "Single" with
the Anti-Shock flag (item 0xa6, setting 39393) at 1. "Silent" is the same with the flag at 2. So the camera stores, recalls and resets it like any other drive
mode, and everything that only asks "flag set?" sees Single with Anti-Shock.
  - The table of the sets has 64 bytes per row, 28 used: written with 32 bytes per row it has room for the 13th row and for the list of values, in its old place.
    The same for the shorter table that the strip uses while Anti-Shock is Off in the menu (item 0x8b1).
  - RULES: the rules that forbid a drive mode (video, HDR, scene modes ...) do not know value 26: it is treated as Single ; if they replace Single, Silent is replaced too.
  - Lists with pictures and texts get a 13th row ; lists of numbers (viewers) take it for value 12, Single with Anti-Shock (ALIAS).

The photo. Found with test builds A to F (branch silent-probe, doc 148), each checked on the camera:
  - The camera's own shot programs stay as they are. The two places that hand a command to the shutter driver and to the shutter motor answer "done" through the
    driver's own queue and notification routines. No curtain and no motor moves ; the shutter stays open, as in live view.
  - 0x7dbb043f sends the sensor the speed profile of the shutter curtain: a plain list in its place (RSCUR). Line time of the read-out for commands 0x12, 0x13 (B12).
  - The sensor's clocks keep running during command 0x12 (SLEEP) and are stopped only just before command 0x13 starts them (WAKE).
  - Command 0x13 starts the row-by-row reset at the first row ; the read-out starts when the shutter 'has closed'. So the exposure is the time between them, less
    about 1.1 ms (OFFS, measured in daylight at 1/640 s; the read-out never starts less than about 2.35 ms after 0x13, so 1/1000 s comes out as about 1/900). The time before 0x13 (START) does not count.
  - The aperture opens only HOLD ms later, when the read-out is over (LAG).
Deciding. LIM sits in the camera's preparation of every photo, where the electronic first curtain is chosen: it sees the setting, the shutter time and a flash,
drops the noise-reduction frame, and leaves a mark (WANT) for ARM, which runs when the shot programs are chosen. Release Lag-Time Short is set to Normal for a silent photo.
Log: Basic 0x0c00 (a silent photo), 0x0c01, 0x0c02 (why not) ; Verbose 0x8c01 to 0x8c07.
Usage: EPL8_OBJDUMP=<objdump> python tools/gen_caves_v0_2_03.py (normally through build_caves.py)
"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(HERE, "tools"))
from mn103asm import TextAsm, roundtrip
import gen_caves_v35t_bootreset as BR
B = 0x7d971020
OFF, LIMIT = 0xe7800, 0xe8688                               # inside block DLOGSCR: the old copy of the camera's screen table, which nothing uses since v35u (space map, section 2)
SIL, WANT, GAP, ICON = 0xbda6152c, 0xbda61530, 0xbda61534, 0xbda61538         # gap RAM: this shot is silent ; LIM's mark (MARK | time code) ; exposure + OFFS in microseconds ; live view's last answer
S1, MARK = 0x53490001, 0x53570000
SILENT = 26                                                 # value of the new drive mode ; 0 to 25 are stock's (gaps included)
TC_LONG, TC_SHORT = 853, 2585                               # time codes 256 x log2(1/t): longer than 1/10 s has its own steps ; 1/1000 s = 2551
START, HOLD, OFFS = 28, 170, 1100                           # ms, ms, microseconds
SPLIT = 50000                                               # microseconds: longer ones are timed by the millisecond timer, the start by the other one
TEXT_ID, TEXT = 113, "Silent"
PIC = {"strip": 3382, "selected": 3385, "info": 2927, "cell": 2931}       # pictures: 50 x 38, 64 x 48, 28 x 32, 134 x 32 (drawn by lib/icons_epl8.py into unused "NONE" pictures)
TAGS = {
    "0x0c00": "silent photo, value = shutter time code (256 x log2(1/t)) << 20 | exposure + 1100 in microseconds",
    "0x0c01": "drive mode Silent, but the shot programs say no: ordinary photo, value = option word (0x8001 needed under the mask 0x1919f) | 0x80000000 other program",
    "0x0c02": "drive mode Silent, but this photo needs the shutter, value = reason (1 shutter time, 2 flash, 4 sequence or other shot program) << 16 | shutter time code",
    "0x8c01": "silent photo: the noise-reduction frame is left out",
    "0x8c02": "photo in drive mode Silent, what is known about the flash: flash marker of the shot << 16 | state of an external flash (2 = on) << 8 | charge of the small flash (1 charging, 2 full) << 4 | a flash may fire (flash mode not Off, small flash not closed) << 3 | a flash is to fire << 2 | small flash raised << 1 | small flash on the hot shoe, or an external one that is on",
    "0x8c03": "silent photo: time in microseconds, the timers start",
    "0x8c06": "silent photo: time in microseconds, the exposure starts (pretended second curtain starts)",
    "0x8c04": "drive mode Silent, the icon in live view changes: 1 = S, the next photo will be silent ; 2 = ordinary Single, it will click",
    "0x8c05": "silent photo: time in microseconds, the read-out starts (pretended second curtain has closed)",
    "0x8c07": "silent photo: time in microseconds, over",
}
CODE = """
; ---- LIM: in the preparation of a photo, in place of the 1/320 s limit for the electronic first curtain. Jumped to ; d1 = time code. d2, d3, a2, a3 stay ----
LIM:    add -8,sp
        mov d1,(4,sp)
        clr d0
        mov d0,(WANT)
        call ISON,[d2,d3],12
        cmp 0,d0
        beq li_s
        mov (4,sp),d1
        cmp TC_SHORT,d1
        bgt li_1
        cmp TC_LONG,d1
        ble li_1
        call SHOEF,[d2],8               ; 1 = a flash that can fire is on the hot shoe
        cmp 0,d0
        bne li_2
li_f:   movbu (SEQ),d0
        cmp 0,d0
        bne li_4
        movhu (DARK),d0
        cmp 0,d0
        beq li_d
        mov 0x8c01,d1
        call PUTV,[],0
        clr d0
        movhu d0,(DARK)                 ; no noise-reduction frame after a silent photo: decided just before, read only after this (user, 30 Dec 2026)
li_d:   mov (4,sp),d1
        mov d1,d0
        or MARK,d0
        mov d0,(WANT)
        clr d0
        movhu d0,(FLASH)                ; no flash job in this photo: it would fire a simple flash in the middle of the exposure, and the Take would wait for its report
        movbu d0,(SHORTLAG)             ; Release Lag-Time Short has a shot program of its own: Normal for this photo
        add 8,sp
        jmp LIMYES
li_1:   mov 0x10000,d0
        bra li_n
li_2:   mov (4,sp),d1
        mov 0x20000,d0
        bra li_n
li_4:   mov (4,sp),d1
        mov 0x40000,d0
li_n:   exthu d1
        or d1,d0
        mov 0x0c02,d1
        call PUTB,[],0
li_s:   mov (4,sp),d1
        add 8,sp
        cmp 2133,d1
        bgt li_x
        jmp LIMYES
li_x:   jmp LIMNO

; ---- LIM2: the same question in another calculation of the camera. Jumped to ; d3 = time code ----
LIM2:   call ISON,[d2,d3],12
        mov 2133,d1
        cmp 0,d0
        beq l2_1
        mov TC_SHORT,d1
l2_1:   cmp d1,d3
        bgt l2_x
        jmp LIM2YES
l2_x:   jmp LIM2NO

; ---- ISON -> d0 = 1 if the drive mode is Silent. call [d2,d3],12 ----
ISON:   mov FLAG,d0
        mov 0,a0
        clr d1
        call SETTING,[d2,d3],12
        extbu d0
        cmp 2,d0
        beq is_1
        clr d0
        bra is_x
is_1:   mov 1,d0
is_x:   ret [d2,d3],12

; ---- DELAY: in place of the read of the Anti-Shock time (setting 35906): none for Silent. call [d2,d3],12 ----
DELAY:  call ISON,[d2,d3],12
        cmp 0,d0
        bne de_1
        mov 35906,d0
        mov 0,a0
        clr d1
        call SETTING,[d2,d3],12
        ret [d2,d3],12
de_1:   clr d0
        ret [d2,d3],12

; ---- ARM(a2 = program, a3 = shot context): end of the program choice of phase Ready ; does the three instructions it replaces at the end. call [],0 ----
ARM:    add -16,sp
        mov d2,(12,sp)
        mov (WANT),d2
        clr d0
        mov d0,(SIL)
        mov d0,(WANT)
        mov d2,d0
        lsr 16,d0
        cmp MARK16,d0                   ; no mark, or old memory contents after power-on
        bne ar_x
        mov (88,a3),d0
        mov PROG_EFS,d1
        cmp d1,a2
        bne ar_p
        and 0x1919f,d0
        cmp 0x8001,d0                   ; first curtain electronic ; no sequence, no bulb / time, not longer than 1/10 s
        bne ar_n
        movhu (DARK),d0
        cmp 0,d0
        bne ar_n
        mov (80,a3),a0
        mov (a0),a0
        cmp 0,a0
        beq ar_n
        movhu (4,a0),d1
        mov d1,d0
        or MARK,d0
        cmp d0,d2                       ; the photo that LIM has seen
        bne ar_n
        call TIME,[d2,d3],12
        mov d0,(GAP)
        mov S1,d1
        mov d1,(SIL)
        exthu d2                        ; the time code
        asl 20,d2
        or d2,d0
        mov 0x0c00,d1
        bra ar_l
ar_p:   or 0x80000000,d0
        bra ar_m
ar_n:   mov (88,a3),d0
ar_m:   mov 0x0c01,d1
ar_l:   call PUTB,[],0
ar_x:   mov (a2),d0
        mov a3,a0
        call SETEXP,[],0                ; it ends with retf: a jump would go back to our own last call
        mov (12,sp),d2
        add 16,sp
        ret [],0

; ---- TIME(d1 = time code, 854 to 2585) -> d0 = 1000000 x 2^-(d1/256) + OFFS, microseconds. call [d2,d3],12 ----
TIME:   mov d1,d2
        lsr 8,d2                        ; whole stops
        mov d1,d0
        and 0xff,d0
        mov d0,d3
        and 31,d3                       ; 32nds of an eighth of a stop
        lsr 5,d0
        asl2 d0
        add STOPS,d0
        mov d0,a0
        mov (a0),d0
        mov (4,a0),d1
        sub d0,d1                       ; negative
        mul d3,d1
        asr 5,d1
        add d1,d0
        lsr d2,d0
        add OFFS,d0
        ret [d2,d3],12

; ---- STAMP(d1 = tag): logs the camera's microsecond counter. Keeps all registers. call [],0 ----
STAMP:  add -8,sp
        mov d0,(4,sp)
        mov (USCNT),d0
        not d0
        add 0x40000000,d0
        call PUTV,[],0
        mov (4,sp),d0
        add 8,sp
        ret [],0

; ---- INJ(d0 = event bit, a2 = command): the shutter driver's own notification, through its own queue. DONE: its own 'finished'. call [],0 ----
DONE:   clr d0
        mov DRV_DONE,a1
        bra in_1
INJ:    mov DRV_EVENT,a1
in_1:   add -4,sp
        mov a2,d1
        mov (DRV),a0
        mov (96,a0),a0
        call QPOST,[d2,d3,a2,a3],32
        ret [],4


; ---- SHUT(a0 = command): in place of the shutter driver. call [a2],8 ----
SHUT:   mov (SIL),d0
        add NS1,d0
        cmp 0,d0
        beq sh_1
        jmp SHUTDRV
sh_1:   mov a0,a2
        clr d0
        movhu d0,(64,a2)                ; what the driver clears at the start of a command
        mov d0,(68,a2)
        mov d0,(72,a2)
        mov d0,(12,a2)
        mov d0,(16,a2)
        movhu (a2),d0
        cmp 0x93,d0                     ; magnets
        beq sh_2
        cmp 0x98,d0                     ; first curtain
        beq sh_3
        cmp 0x90,d0                     ; second curtain, timed
        bne sh_x                        ; no other command belongs to these shot programs: ignored
        mov (76,a2),a0
        mov (116,a0),d0
        btst 4,d0
        beq sh_6                        ; 'first curtain has started' only if the program waits for it: an event too many would hang the shot
        mov 0x10000,d0
        call INJ,[],0
sh_6:   mov 0x8c03,d1
        call STAMP,[],0
        mov (GAP),d0
        cmp SPLIT,d0
        bcc sh_4
        mov START,d1                    ; short: the start by the millisecond timer, the exposure by the microsecond timer (TM1A)
        mov TM1A,a1
        call MS,[a2],24
        cmp 0,d0
        beq sh_x
        mov a2,a0                       ; timer refused: go on at once, never leave the shot waiting
        mov TM1A,a1
        calls (a1)
        bra sh_x
sh_4:   mov 9,d0                        ; long: the other way round ; 9 is the second one-shot timer of the shot engine, stock uses it in bursts only
        mov START1,d1
        mov a2,a0
        mov TM1,a1
        call HWTIMER,[d2,d3,a2],16
        cmp 0,d0
        beq sh_5
        mov a2,a0
        mov TM1,a1
        calls (a1)
sh_5:   mov (GAP),d1
        add START1+500,d1
        mov 8389,d0                     ; / 1000, exact enough up to 262 ms
        mul d0,d1
        lsr 23,d1
        mov TM2,a1
        call MS,[a2],24
        cmp 0,d0
        beq sh_x
        mov a2,a0
        mov TM2,a1
        calls (a1)
        bra sh_x
sh_2:   mov 0x200000,d0
        call INJ,[],0
        mov 0x400000,d0
        call INJ,[],0
sh_3:   call DONE,[],0
sh_x:   clr d0
        ret [a2],8

; ---- MS(d1 = ms, a1 = callback, a2 = its argument) -> d0 = 0 if the timer runs. Millisecond timer 2 of the shot engine: registered by stock, never started. call [a2],24 ----
MS:     mov d1,(4,sp)
        clr d1
        mov d1,(8,sp)
        mov 2,d0
        mov a2,a0
        call MSTIMER,[d2,d3,a2,a3],32
        exthu d0
        ret [a2],24

; ---- TM1A(a0 = command): the start is over ; the exposure is timed from here. calls (a1) ----
TM1A:   add -8,sp
        mov a2,(4,sp)
        mov a0,a2
        mov 9,d0
        mov (GAP),d1
        mov TM2,a1
        call HWTIMER,[d2,d3,a2],16
        cmp 0,d0
        beq ta_1
        mov a2,a0
        call TM1,[],0
        mov a2,a0
        call TM2,[],0
        bra ta_2
ta_1:   mov a2,a0
        call TM1,[],0
ta_2:   mov (4,sp),a2
        ret [],8

; ---- TM1(a0 = command): 'second curtain starts' ; command 0x13 follows. calls (a1) ----
TM1:    add -8,sp
        mov a2,(4,sp)
        mov a0,a2
        mov 0x20000,d0
        call INJ,[],0
        mov 0x8c06,d1
        call STAMP,[],0
        mov (4,sp),a2
        ret [],8

; ---- TM2(a0 = command): 'second curtain has closed', command finished. The camera now starts the read-out. calls (a1) ----
TM2:    add -8,sp
        mov a2,(4,sp)
        mov a0,a2
        mov 0x40000,d0
        call INJ,[],0
        call DONE,[],0
        mov 0x8c05,d1
        call STAMP,[],0
        mov (4,sp),a2
        ret [],8

; ---- MOT(a0 = command): in place of the motor driver. call [d2],16 ----
MOT:    mov (SIL),d0
        add NS1,d0
        cmp 0,d0
        beq mo_1
mo_0:   jmp MOTDRV
mo_1:   movhu (a0),d0
        cmp 0x0d,d0                     ; close and charge
        beq mo_2
        cmp 0x90,d0                     ; open
        beq mo_2
        clr d0                          ; not from a silent shot (left over from one that was given up): ordinary again
        mov d0,(SIL)
        bra mo_0
mo_2:   mov a0,d1
        mov MOTF,a1
        clr d0
        mov (DRV),a0
        mov (96,a0),a0
        call QPOST,[d2,d3,a2,a3],32
        clr d0
        ret [d2],16

; ---- MOTF(a0 = command): runs from the driver's queue ; answers the motor's notifications. calls (a1) ----
MOTF:   add -8,sp
        mov a2,(4,sp)
        mov a0,a2
        mov (8,a2),a1
        call ANSW,[],0
        movhu (a2),d0
        cmp 0x90,d0
        beq mf_1
        mov (12,a2),a1
        call ANSW,[],0
        bra mf_2
mf_1:   mov (20,a2),a1
        call ANSW,[],0
        mov (4,a2),a1
        call ANSW,[],0
        clr d0
        mov d0,(SIL)                    ; the last mechanical step of the shot
mf_2:   movhu (a2),d0
        mov 0x8c07,d1
        call STAMP,[],0
        mov (DRV),a0
        mov (96,a0),a0
        call QNEXT,[d2,a2,a3],24
        mov (4,sp),a2
        ret [],8
ANSW:   cmp 0,a1
        beq an_1
        add -4,sp
        mov a2,a0
        clr d0
        clr d1
        calls (a1)
        ret [],4
an_1:   ret [],0

; ---- B12: end of the settings of sensor commands 0x12 and 0x13 (a2 = a0 = its record). call [],0, no calls of our own: B12END ends with retf ----
B12:    mov (SIL),d0
        add NS1,d0
        cmp 0,d0
        bne b1_x
        mov (a2),a1
        mov (12,a1),a1
        mov 0x0f940204,d0               ; line time of the read-out and of command 0x1a: 4000 clocks instead of 2152
        mov d0,(120,a1)
        mov 0x02000fa0,d0
        mov d0,(124,a1)
b1_x:   jmp B12END

; ---- LAG: -> d1 = ms, a1 = callback of timer 5, which lets the aperture open (stock: 0 ms). Keeps d0, a0. call [],0 ----
LAG:    mov (SIL),d1
        add NS1,d1
        cmp 0,d1
        bne lg_1
        mov HOLDMS,d1
        bra lg_2
lg_1:   clr d1
lg_2:   mov LENSCB,a1
        ret [],0

; ---- RSCUR: the sensor registers with the curtain's speed profile. Jumped to from their routine, back at its call ----
RSCUR:  extbu d0
        mov LISTCUR,a0
        mov (SIL),a1
        add NS1,a1
        cmp 0,a1
        bne rc_1
        mov LISTP,a0
rc_1:   jmp REGSCUR

; ---- SLEEP: the first call of the routine that puts the sensor to sleep (0x7dba5d46, a2 = its record). Silent: only its last step, 'done'. call [d2,d3,a2],20 ----
SLEEP:  mov (SIL),a1
        add NS1,a1
        cmp 0,a1
        beq sl_1
        jmp PINS
sl_1:   mov SLEEPEND,a1                 ; back to the end of the routine
        mov a1,(20,sp)
        mov a2,a0
        clr d0
        mov SLEEPCB,a1
        calls (a1)
        ret [d2,d3,a2],20

; ---- WAKE: sets the arguments for the start of the clocks when command 0x13 wakes the sensor (0x7dba5e31). Silent: they still run, so stop them first. call [],0 ----
WAKE:   mov (SIL),a1
        add NS1,a1
        cmp 0,a1
        bne wk_1
        add -4,sp
        mov 5,d0
        clr d1
        mov 0,a0
        mov a0,a1
        call CLOCKS,[d2,d3,a2,a3],36
        add 4,sp
wk_1:   mov 6,d0
        mov 1,d1
        mov 0,a0
        mov a0,a1
        ret [],0
        .align 4
LISTP:  .word ENT_P,GAINREGS,LBREGS,0
ENT_P:  .word 2,REG_P,0
REG_P:  .word 0x18000000,0x00040002,0x18000000,0x00880102

; ---- RULE: the rule engine has no replacement for the wanted value (38,sp). Silent: go by the rule's row for Single, its first ; a replacement counts. Jumped to ----
RULE:   movhu (38,sp),d0
        cmp SILENT,d0
        bne ru_x
        mov (20,sp),a0
        movhu (a0),d1
        cmp DRIVE,d1
        bne ru_x
        mov (8,sp),a0
        mov (8,a0),a0
        movhu (a0),d1
        cmp 0,d1
        bne ru_x
        movhu (2,a0),d1
        cmp 0,d1
        beq ru_x
        mov d1,d0
ru_x:   movhu d0,(46,sp)
        jmp RULEBACK

; ---- RULEQ: may this value be chosen (d0 = item, a0 = value): Silent wherever Single may. Start of the rule engine, jumped to ----
RULEQ:  mov d0,d2
        exthu d2
        cmp DRIVE,d2
        bne rq_1
        cmp SILENT,a0
        bne rq_1
        mov 0,a0
rq_1:   movbu (RQCOUNT),d2
        jmp RULEQBACK

; ---- lookups in lists of numbers: value 26 as 12, Single with Anti-Shock ; AL32 (number of the name) answers itself. A16X also changes the caller's own copy of the value. Reached by calls of the camera ----
AL32:   cmp SILENT,d0
        bne a3_1
        mov (12,sp),a0                  ; the place for the result ; names are numbered 0 to 11, ours is 12
        mov 12,d0
        mov d0,(a0)
        retf [d2,d3],8
a3_1:   jmp LOOK32
A16X:   cmp SILENT,d0
        bne ax_1
        mov 12,d0
        mov d0,(20,sp)
ax_1:   jmp LOOK16
AL16:   cmp SILENT,d0
        bne a6_1
        mov 12,d0
a6_1:   jmp LOOK16
ALCELL: cmp SILENT,d0
        bne ac_1
        mov (12,sp),a0                  ; the place for the result ; picture 14 - 2 = the 13th of the control panel's drive cell
        mov 14,d0
        movhu d0,(a0)
        retf [d2,d3],8
ac_1:   jmp LOOK16
; ---- LVA, LVB: live view's drive picture, in two numberings. The S if the next photo will be silent, else ordinary Single. call [d2,d3],8 ----
LVA:    cmp SILENT,d0
        bne lv_x
        mov 17,d2                       ; picture 17 - 2 = the 16th
        mov 2,d3
        bra lv_1
LVB:    cmp SILENT,d0
        bne lv_x
        mov 13,d2                       ; picture 13 - 1 = the 13th
        mov 1,d3
lv_1:   add -4,sp
        call WILL,[],4
        add 4,sp
        cmp 1,d0
        beq lv_2
        mov d3,d2
lv_2:   mov (12,sp),a0                  ; the place for the result
        movbu d2,(a0)
        ret [d2,d3],8                   ; not retf: WILL's calls have used mdr
lv_x:   jmp LOOK8

; ---- SHOEF -> d0 = 1: a flash is on the hot shoe and may fire (user, 30 Dec 2026: any flash mode but Off; the small one open) ; logs what is known about it. call [d2],8 ----
SHOEF:  call THERE,[],4
        mov d0,d2
        mov ALLOWED,d0
        mov 0,a0
        clr d1
        call SETTING,[d2,d3],12
        extbu d0
        cmp 1,d0
        bne se_1
        or 8,d2
se_1:   mov d2,d0
        movbu (RAISED),d1
        asl 1,d1
        or d1,d0
        movbu (WANTED),d1
        asl 2,d1
        or d1,d0
        movbu (CHARGE),d1
        asl 4,d1
        or d1,d0
        movhu (EXTFL),d1
        asl 8,d1
        or d1,d0
        movhu (FLASH),d1
        asl 16,d1
        or d1,d0
        mov 0x8c02,d1
        call PUTV,[],0
        clr d0
        cmp 9,d2
        bne se_x
        mov 1,d0
se_x:   ret [d2],8

; ---- THERE -> d0 = 1: the small flash is on the hot shoe (its own contact), or an external flash that is on and talks to the camera (user's log, 30 Dec 2026: the contact does not see that one). call [],4 ----
THERE:  call SHOE,[d2],8
        cmp 0,d0
        bne th_x
        call FLASHON,[],0
th_x:   ret [],4

; ---- WILL -> d0 = 1: the next photo will be silent, 2: it will click. The same questions as LIM's (time, flash), asked of the settings. call [],4 ----
WILL:   mov ALLOWED,d0                  ; the same two questions as SHOEF
        mov 0,a0
        clr d1
        call SETTING,[d2,d3],12
        extbu d0
        cmp 0,d0
        beq wi_t
        call THERE,[],4
        cmp 0,d0
        bne wi_2
wi_t:   mov LIVETV,d0
        call RAWGET,[d2,d3,a2],20       ; the time code live view shows, too
        exth d0
        cmp TC_SHORT,d0
        bgt wi_2
        cmp TC_LONG,d0
        ble wi_2
        mov 1,d0
        bra wi_l
wi_2:   mov 2,d0
wi_l:   mov (ICON),d1
        cmp d0,d1
        beq wi_x
        mov d0,(ICON)
        mov 0x8c04,d1
        call PUTV,[],0
        mov (ICON),d0
wi_x:   ret [],4
        .align 4
STOPS:  .word %s
"""
SYMS = dict(ICON=ICON, LIVETV=3000, RAWGET=0x7dc0bd5e, SIL=SIL, WANT=WANT, GAP=GAP, S1=S1, NS1=-S1 & 0xffffffff, MARK=MARK, MARK16=MARK >> 16, SILENT=SILENT, DRIVE=0x81b, TC_LONG=TC_LONG, TC_SHORT=TC_SHORT, START=START, START1=START * 1000, OFFS=OFFS, SPLIT=SPLIT,
            SETTING=0x7d9c6c18, FLAG=39393, FLASH=0x60704a48, SHOE=0x7dbf02ee, FLASHON=0x7dbf9c1c, RAISED=0x60724d10, WANTED=0x607049e8, CHARGE=0x60724af0, EXTFL=0x60724a74, ALLOWED=0x83a1, DARK=0x60704916, SEQ=0x60704930, SHORTLAG=0x60704924, LIMYES=0x7db84a88, LIMNO=0x7db84a85, LIM2YES=0x7db8b091, LIM2NO=0x7db8b08e,
            SLEEPEND=0x7dba5d85, SLEEPCB=0x7dba5d88, PINS=0x7dbc0172, CLOCKS=0x7dba6099, REGSCUR=0x7dbb0446, LISTCUR=0x7dc4ca3c, HOLDMS=HOLD, LENSCB=0x7dbd14db, USCNT=0x98900074,
            PROG_EFS=0x7dc5af4c, SETEXP=0x7dbd7d9d, DRV=0x60700320, DRV_EVENT=0x7dac7034, DRV_DONE=0x7dac6f35, QPOST=0x7dac64a3, QNEXT=0x7dac6534, SHUTDRV=0x7dac6b63, MOTDRV=0x7dac50f1,
            HWTIMER=0x7dac82f9, MSTIMER=0x7dac7f60, B12END=0x7dbbe467, GAINREGS=0x7dc4b1b0, LBREGS=0x7dc4c1fc, RULEBACK=0x7dbe4b52, RULEQBACK=0x7dbe4d4a, RQCOUNT=0x6071f488,
            LOOK32=0x7e31c5d4, LOOK16=0x7e31c5ed, LOOK8=0x7e31c607)
# place, length, what stock has there (checked in the user's file), new target, what. "call": the target of a call changes, its registers and frame stay ; "jump": two compares or a store give way to a jump.
SITES = [(0x7db84a7f, 6, "jump", "LIM", "electronic first curtain: Silent up to 1/1000 s"), (0x7db8b088, 6, "jump", "LIM2", "the same question in another calculation"),
         (0x7db8941a, 7, "SETTING", "DELAY", "no Anti-Shock time for Silent"), (0x7db8b07c, 7, "SETTING", "DELAY", "the same in the other calculation"),
         (0x7dbd7396, 7, "tail", "ARM", "Ready program chosen"), (0x7dbd77ca, 7, "SHUTDRV", "SHUT", "shutter command"), (0x7dbd76de, 7, "MOTDRV", "MOT", "motor command"),
         (0x7dbb35c8, 7, "B12END", "B12", "settings of sensor command 0x12"), (0x7dbb3668, 7, "B12END", "B12", "settings of sensor command 0x13"),
         (0x7dba5d52, 7, "PINS", "SLEEP", "sensor asleep during the exposure"), (0x7dba5e37, 7, "wake", "WAKE", "sensor awake again"),
         (0x7dbb043f, 7, "listc", "RSCUR", "registers with the speed profile of the curtain"), (0x7dbcfbe2, 7, "lens", "LAG", "aperture opens after the exposure"),
         (0x7dbe4b4c, 6, "jump", "RULE", "rules for the drive mode: wanted value"), (0x7dbe4d44, 6, "jump", "RULEQ", "rules for the drive mode: may it be chosen"),
         (0x7e32476b, 7, "LOOK32", "AL32", "viewer list"), (0x7e3288d7, 7, "LOOK16", "ALCELL", "control panel, drive cell"), (0x7e32c749, 7, "LOOK16", "AL16", "viewer list"),
         (0x7e32d185, 7, "LOOK16", "A16X", "viewer list"), (0x7e32edf3, 7, "LOOK16", "A16X", "viewer list"), (0x7e339077, 7, "LOOK8", "LVA", "live view list"), (0x7e339088, 7, "LOOK8", "LVB", "live view list")]
JUMPS = {0x7db84a7f: "fac95508c305", 0x7db8b088: "facb5508c305", 0x7dbe4b4c: "f8bc26f8932e", 0x7dbe4d44: "fcaa88f47160"}
# the tables of the drive modes: combined items 0x81b and 0x8b1
N, OLDROW, ROW = 12, 64, 32
TABLES = [(0x7dcab5b8, 0x81b, 0x7dc9c4d0, 0x7dc9b5fc, 12), (0x7dcab5cc, 0x8b1, 0x7dc9c7d0, 0x7dc9b62c, 6)]      # record, item, sets, values, rows ; 0x8b1: what the strip offers while Anti-Shock is Off in the menu
STOCK = [0, 1, 4, 5, 11, 12, 13, 16, 17, 23, 24, 25]         # the camera's drive modes
AFTER = 0                                                   # Silent comes between Single and Sequential H (user, 29 Dec 2026)
FLAGCOL = 6                                                 # column of item 0xa6
# lists with a picture or a text per drive mode: name, address, row length, places of its pointer, places of its count (u16 or u32), field of the new row
LISTS = [("live control, normal", 0x7e62c178, 12, (0x7e62e520,), ((0x7e62e528, "<I"),), (3, "strip")), ("live control, selected", 0x7e62c208, 12, (0x7e62e524,), (), (3, "selected")),
         ("live control, names", 0x7e62c2e0, 12, (0x7e62e540,), ((0x7e62e544, "<I"),), (4, "text")),
         ("control panel, normal", 0x7e6348f0, 12, (0x7e63583c,), ((0x7e63583a, "<H"),), (3, "strip")), ("control panel, selected", 0x7e634980, 12, (0x7e635840,), (), (3, "selected")),
         ("information screen 1", 0x7e637628, 12, (0x7e637880,), ((0x7e63787e, "<H"),), (3, "info")), ("information screen 2", 0x7e637dc8, 12, (0x7e63821c,), ((0x7e63821a, "<H"),), (3, "info")),
         ("control panel cell", 0x7e6335d0, 16, (0x7e633cbc,), ((0x7e633cb8, "<I"),), None)]

LIVE18, LIVE12 = (0x7e55e684, 0x7e568ac8, 0x7e58c8c4, 0x7e592594, 0x7e594d44), 0x7e5d0b40       # live view's panels, the same kind of values as CELL's
CELL = 0x7e59aa40, 0x7e597bc0, 0x7e597c80                   # drive cell of the control panel: its kind and count in the panel's start values, pictures, numbers


def main(src="caves_epl8_v0.2.02a.json", out_name="caves_epl8_v0.2.03g.json", tag="v0.2.03g", objdump=os.environ.get("EPL8_OBJDUMP"), mutate=None):
    cv = json.load(open(os.path.join(HERE, "dev", "caves", src))); bl, dl = cv["blocks"], cv["dlog"]
    p0 = BR.V.stock_p0(); u32 = lambda a: struct.unpack_from("<I", p0, a - B)[0]; at = lambda a, n: p0[a - B:a - B + n]; ew = cv["extra_writes"]
    code = CODE % ",".join(str(round(1e6 * 2 ** (-k / 8))) for k in range(9))
    for x, y in (mutate or {}).items(): assert code.count(x) == 1, (code.count(x), x); code = code.replace(x, y)
    a = TextAsm(B + OFF, dict(SYMS, **{k: int(dl["labels"][k], 16) for k in ("PUTB", "PUTV")}), tight=True); a.text(code); c = a.done(); A = a.addr
    if objdump: print("round trip: %d instructions" % roundtrip(a, objdump))
    assert not set(TAGS) & set(dl["tags"])

    def write(va, new, what):
        assert not any(x["va"] < va + len(new) and va < x["va"] + len(x["new"]) // 2 for x in ew), hex(va)
        ew.append({"va": va, "old": at(va, len(new)).hex(), "new": bytes(new).hex(), "what": "%s Silent: %s" % (tag, what)})
    for va, n, old, new, what in SITES:
        b = at(va, n); rel = struct.pack("<i", A(new) - va)
        if old == "tail": assert b[:3] == bytes([0x72, 0x9c, 0xcd]) and va + 2 + struct.unpack_from("<h", b, 3)[0] == SYMS["SETEXP"] and b[5:] == b"\0\0", b.hex(); nb = b"\xdd" + rel + b"\0\0"
        elif old == "listc": assert b[1:3] == b"\xfc\xdc" and struct.unpack_from("<I", b, 3)[0] == SYMS["LISTCUR"], b.hex(); nb = b"\xdc" + rel + b"\xcb\xcb"
        elif old == "lens": assert b[0] == 0x04 and b[1:3] == b"\xfc\xdd" and struct.unpack_from("<I", b, 3)[0] == SYMS["LENSCB"], b.hex(); nb = b"\xdd" + rel + b"\0\0"
        elif old == "wake": assert b.hex() == "80068501900091", b.hex(); nb = b"\xdd" + rel + b"\0\0"
        elif old.startswith("jump"): assert b.hex() == JUMPS[va], (hex(va), b.hex()); nb = b"\xdc" + rel + b"\xcb"
        else: assert b[:5] == b"\xdd" + struct.pack("<i", SYMS[old] - va), (hex(va), b.hex()); nb = b"\xdd" + rel + b[5:]
        assert len(nb) == n; write(va, nb, what)

    # ---- the drive modes and what they consist of ----
    for rec, item, sets, values, n in TABLES:
        assert struct.unpack_from("<HHIIHH", p0, rec - B) == (item, 128, sets, values, n * OLDROW, OLDROW)
        have = [u32(values + 4 * i) for i in range(n)]; row = [struct.unpack_from("<16I", p0, sets - B + OLDROW * i) for i in range(n)]
        assert len(set(have)) == n and SILENT not in have and all(not any(r[FLAGCOL + 1:]) for r in row)
        single = row[have.index(0)]; assert single[FLAGCOL] == 0
        if 12 in have: assert row[have.index(12)] == tuple(int(i == FLAGCOL) or v for i, v in enumerate(single))
        k = have.index(AFTER) + 1; have.insert(k, SILENT); row.insert(k, tuple(2 if i == FLAGCOL else v for i, v in enumerate(single)))
        new = b"".join(struct.pack("<8I", *r[:8]) for r in row); at2 = sets + len(new); new += struct.pack("<%dI" % (n + 1), *have); assert len(new) <= n * OLDROW
        write(sets, new, "drive modes (item 0x%x) as sets of settings, 32 bytes per row, and the list of values behind them" % item)
        write(rec + 8, struct.pack("<IHH", at2, (n + 1) * ROW, ROW), "size of that table")

    # ---- lists with pictures and texts ----
    data = bytearray(); lists = {}; c += b"\xcb" * (-len(c) % 4); DATA = B + OFF + len(c)
    for name, va, stride, ptrs, counts, field in LISTS:
        body = at(va, N * stride); keys = [struct.unpack_from("<I", body, stride * i)[0] for i in range(N)]; names = name.endswith("names")
        assert keys == list(range(N)) if names else sorted(keys) == STOCK, name                    # names go by number, see AL32
        like = bytearray(body[stride * keys.index(N - 1 if names else 12):][:stride]); struct.pack_into("<I", like, 0, N if names else SILENT)
        if field:
            kind, what = field; assert like[4:6] == struct.pack("<H", kind), name; struct.pack_into("<H", like, 6, TEXT_ID if what == "text" else PIC[what])
        lists[name] = DATA + len(data); data += body + like
        for q in ptrs: assert u32(q) == va, name; write(q, struct.pack("<I", lists[name]), name)
        for q, f in counts: assert struct.unpack_from(f, p0, q - B)[0] == N, name; write(q, struct.pack(f, N + 1), name + ", number of rows")
    # ---- the drive cell of the control panel: element 48 of the panel, a list of pictures {0xffff, 7, 7, picture} and one number each ----
    el, pics, nums = CELL; assert struct.unpack_from("<BBHII", p0, el - B) == (2, N, 0, pics, nums) and at(nums, 2 * N) == bytes(2 * N) and u32(pics) == 0xffff
    lists["cell"] = DATA + len(data); data += at(pics, 16 * N) + at(pics, 12) + struct.pack("<I", PIC["cell"]) + bytes(2 * N + 2); data += bytes(-len(data) % 4)
    write(el, struct.pack("<BBHII", 2, N + 1, 0, lists["cell"], lists["cell"] + 16 * (N + 1)), "control panel, drive cell: 13 pictures")
    # ---- live view's drive picture. Five panels with the same 18 pictures: number 17 is the infrared remote (2 s, Anti-Shock), which this camera
    #      does not have and never sends ; it becomes the S. (Not a 19th picture: three of the panels use numbers 20 to 29 for the self-timer.)
    for e in LIVE18:
        pics = u32(e + 4); assert p0[e - B:e - B + 4] == bytes((2, 18, 0, 0)) and at(pics + 16 * 15, 16) == struct.pack("<4I", 0xffff, 7, 7, 514)
        write(pics + 16 * 15 + 12, struct.pack("<I", PIC["strip"]), "live view, drive picture 17")
    #      One panel with 12 pictures: a 13th.
    pics, nums = u32(LIVE12 + 4), u32(LIVE12 + 8); assert p0[LIVE12 - B:LIVE12 - B + 4] == bytes((2, 12, 0, 0)) and at(nums, 24) == bytes(24) and u32(pics) == 0xffff
    lists["live12"] = DATA + len(data); data += at(pics, 16 * N) + at(pics, 12) + struct.pack("<I", PIC["strip"]) + bytes(2 * N + 2); data += bytes(-len(data) % 4)
    write(LIVE12, struct.pack("<BBHII", 2, N + 1, 0, lists["live12"], lists["live12"] + 16 * (N + 1)), "live view, drive picture: 13 pictures")
    c += bytes(data); assert OFF + len(c) <= LIMIT, (len(c), LIMIT - OFF)

    d = bl["DLOGSCR"]; h = bytearray.fromhex(d["hex"]); o = OFF - d["file_off"]; old = at(0x7e61fe38, 240 * 24)          # the camera's own table, whose old copy starts the block
    assert d["file_off"] == 0xe6ff0 and h[:len(old)] == old and LIMIT == d["file_off"] + len(old) + 24, "the old copy of the screen table is not where it was"
    h[o:o + len(c)] = c; d["hex"] = h.hex()
    assert "Silent" not in [s["text"] for s in cv["extra_strings"]] and TEXT_ID not in [s["id"] for s in cv["extra_strings"]]
    cv["extra_strings"] = cv["extra_strings"] + [{"id": TEXT_ID, "text": TEXT, "stock_sha256": BR.V.string_sha(TEXT_ID), "what": "drive mode Silent (string %d, a leftover text)" % TEXT_ID}]
    dl["tags"].update(TAGS)
    cv["silent"] = {"doc": "147, 148, 149", "labels": {x: hex(v) for x, v in a.lab.items() if x.isupper() or x[:2] in ("AL", "A1", "TM")}, "ram": {"SIL": hex(SIL), "WANT": hex(WANT), "GAP": hex(GAP)}, "file_off": OFF, "size": len(c),
                    "value": SILENT, "lists": {n: hex(v) for n, v in lists.items()}, "pictures": PIC}
    cv["edits"] = ["%s: drive mode Silent, single photos without the shutter from 1/13 to 1/1000 s (docs 147 to 149)" % tag] + cv["edits"]
    json.dump(cv, open(os.path.join(HERE, "dev", "caves", out_name), "w"), indent=1)
    print("%s: part SIL %d bytes of code, %d of lists, %d of %d" % (out_name, len(c) - len(data), len(data), len(c), LIMIT - OFF))


if __name__ == "__main__":
    main()
