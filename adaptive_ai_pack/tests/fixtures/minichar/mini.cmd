[Remap]
x = x
y = y
a = a
b = b

[Defaults]
command.time = 15
command.buffer.time = 1

[Command]
name = "QCF_x"
command = ~D, DF, F, x
[Command]
name = "DP_y"
command = ~F, D, DF, y
[Command]
name = "QCFx2_x"
command = ~D, DF, F, D, DF, F, x
[Command]
name = "charge_BF_a"
command = ~30B, F, a
[Command]
name = "throw_cmd"
command = b+y
[Command]
name = "a"
command = a
[Command]
name = "b"
command = b
[Command]
name = "x"
command = x
[Command]
name = "y"
command = y
[Command]
name = "start"
command = s
[Command]
name = "holddown"
command = /$D
[Command]
name = "holdfwd"
command = /$F
[Command]
name = "FF"
command = F, F

[Statedef -1]

[State -1, Taunt]
type = ChangeState
value = 195
trigger1 = command = "start"
trigger1 = statetype = S
trigger1 = ctrl

[State -1, Super]
type = ChangeState
value = 3000
triggerall = command = "QCFx2_x"
triggerall = power >= 1000
trigger1 = statetype = S
trigger1 = ctrl
trigger2 = stateno = [200, 230]
trigger2 = movecontact

[State -1, Fireball]
type = ChangeState
value = 1000
triggerall = command = "QCF_x"
triggerall = statetype = S
trigger1 = ctrl

[State -1, DP]
type = ChangeState
value = 1100
triggerall = command = "DP_y"
triggerall = statetype != A
trigger1 = ctrl
trigger2 = stateno = 200 || stateno = 210
trigger2 = movecontact

[State -1, Charge kick]
type = ChangeState
value = 1200
triggerall = command = "charge_BF_a"
triggerall = statetype = S
trigger1 = ctrl

[State -1, Throw]
type = ChangeState
value = 800
triggerall = command = "throw_cmd"
triggerall = statetype = S
trigger1 = ctrl

[State -1, Crouch A]
type = ChangeState
value = 400
triggerall = command = "a"
triggerall = command = "holddown"
trigger1 = statetype = C
trigger1 = ctrl

[State -1, Forward X]
type = ChangeState
value = 230
triggerall = command = "x"
triggerall = command = "holdfwd"
trigger1 = statetype = S
trigger1 = ctrl

[State -1, Stand A]
type = ChangeState
value = 200
triggerall = command = "a"
trigger1 = statetype = S
trigger1 = ctrl

[State -1, Stand B chain]
type = ChangeState
value = 210
triggerall = command = "b"
trigger1 = statetype = S
trigger1 = ctrl
trigger2 = stateno = 200
trigger2 = movecontact

[State -1, Air A]
type = ChangeState
value = 600
triggerall = command = "a"
trigger1 = statetype = A
trigger1 = ctrl

[State -1, run]
type = ChangeState
value = 100
trigger1 = command = "FF"
trigger1 = statetype = S
trigger1 = ctrl
