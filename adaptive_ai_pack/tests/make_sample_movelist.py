"""Writes a sample movelist in Ikemen's glyph-token format to /tmp/ml_sample.txt for the tests."""
import os, tempfile
txt = """Fireball\t\t_QCF^X
Dragon Punch\t_F_D_DF^Y
Fierce Punch\t^Z
Forward Kick\t_F_+^A
Sweep\t\t_D^C
Tatsumaki\t_QCB^B
Super Fireball\t_QCF_QCF^X
Hyper Combo\t_QCF_QCF^LP
Charge Kick\t~B_F^C
Air Kick\t_AIR _D^B
Overhead\t_F^HK
Spin Throw\t_F_+^Y
Giga Move\t_FDF^X
Dash\t\t_XFF
Notes: Some text that is not a move
Crouching Jab\t_=^A
"""
open(os.path.join(tempfile.gettempdir(), "ml_sample.txt"), "w", newline="\n").write(txt)
