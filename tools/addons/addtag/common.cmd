; Common Commands
; The commands defined in this file will be appended to every character's command list.
; Commands used by common states should be placed here to prevent crashing due to missing commands.
; Most of these are kept blank so that they won't interfere with a character trying to remap them.

[Command]

name = "d"

command = d

time = 1



; x‰‡ƒ{ƒ^ƒ“:“ñl–Ú / Œã‚Ìƒp[ƒgƒi[
; assist:2nd partner / shift_back
[command]
	name="superassist_fwd"
	command=/$D,d
	time=1


; x‰‡ƒ{ƒ^ƒ“:“ñl–Ú / Œã‚Ìƒp[ƒgƒi[
; assist:2nd partner / shift_back
[command]
	name="superassist_back"
	command=/$D,w
	time=1



[Command]

name = "w"

command = w

time = 1



;---
; tagin/tagout
; Œğ‘ãƒ{ƒ^ƒ“:ˆêl–Ú / ‘O‚Ìƒp[ƒgƒi[
; tag:1st partner / shift_fwd
[command]
	name="shift_fwd"
	command=/F,d
	time=1
[command]
	name="shift_fwd"
	command=/B,d
	time=1

; Œğ‘ãƒ{ƒ^ƒ“:“ñl–Ú / Œã‚Ìƒp[ƒgƒi[
; tag:2nd partner / shift_back
[command]
	name="shift_back"
	command=/F,w
	time=1
[command]
	name="shift_back"
	command=/B,w
	time=1

;--- call assist
; x‰‡ƒ{ƒ^ƒ“:ˆêl–Ú / ‘O‚Ìƒp[ƒgƒi[
; assist:1st partner / shift_fwd
[command]
	name="assist_fwd"
	command=d
	time=1

; x‰‡ƒ{ƒ^ƒ“:“ñl–Ú / Œã‚Ìƒp[ƒgƒi[
; assist:2nd partner / shift_back
[command]
	name="assist_back"
	command=w
	time=1
;---
;---
; ƒXƒ^[ƒgƒ{ƒ^ƒ“
[command]
	name="start"
	command=s
	time=1




[Command]
name = "recovery"
command = 
time = 1
buffer.time = 1
buffer.hitpause = 1
buffer.pauseend = 1

[Command]
name = "TagShiftBack"
command = d
time = 1
buffer.time = 1
buffer.hitpause = 1
buffer.pauseend = 1

[Command]
name = "TagShiftFwd"
command = w
time = 1
buffer.time = 1
buffer.hitpause = 1
buffer.pauseend = 1

[Command]
name = "holdfwd"
command =
time = 1
buffer.time = 1
buffer.hitpause = 1
buffer.pauseend = 1

[Command]
name = "holdback"
command =
time = 1
buffer.time = 1
buffer.hitpause = 1
buffer.pauseend = 1

[Command]
name = "holdup"
command =
time = 1
buffer.time = 1
buffer.hitpause = 1
buffer.pauseend = 1

[Command]
name = "holddown"
command =
time = 1
buffer.time = 1
buffer.hitpause = 1
buffer.pauseend = 1

; Every common command below this point is deprecated.
; It is recommended that a character that doesn't need commands for itself but still wishes to use the command trigger should still define the necessary commands in its own command file.

[Command]
name = "x"
command =
time = 1
buffer.time = 1
buffer.hitpause = 1
buffer.pauseend = 1

[Command]
name = "y"
command =
time = 1
buffer.time = 1
buffer.hitpause = 1
buffer.pauseend = 1

[Command]
name = "z"
command =
time = 1
buffer.time = 1
buffer.hitpause = 1
buffer.pauseend = 1

[Command]
name = "a"
command =
time = 1
buffer.time = 1
buffer.hitpause = 1
buffer.pauseend = 1

[Command]
name = "b"
command =
time = 1
buffer.time = 1
buffer.hitpause = 1
buffer.pauseend = 1

[Command]
name = "c"
command =
time = 1
buffer.time = 1
buffer.hitpause = 1
buffer.pauseend = 1

[Command]
name = "start"
command =
time = 1
buffer.time = 1
buffer.hitpause = 1
buffer.pauseend = 1

[Command]
name = "d"
command =
time = 1
buffer.time = 1
buffer.hitpause = 1
buffer.pauseend = 1

[Command]
name = "w"
command =
time = 1
buffer.time = 1
buffer.hitpause = 1
buffer.pauseend = 1

[Command]
name = "m"
command =
time = 1
buffer.time = 1
buffer.hitpause = 1
buffer.pauseend = 1

[Command]
name = "menu"
command =
time = 1
buffer.time = 1
buffer.hitpause = 1
buffer.pauseend = 1
