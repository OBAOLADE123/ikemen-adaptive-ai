-- Stub of the Ikemen GO Lua API used by external/adaptive_ai/engine.lua (names/returns follow src/script.go).
-- Slots are 1-based indexes: odd = P1 side, even = P2 side, exactly like Ikemen's sys.chars.
-- Shared by the Python (lupa) tests and the real gopher-lua tests.
STATE, MAPS, DEFS, MOVELIST = {}, {}, {}, {}
CUR, OPP = 1, nil
RS, RNO, MODE, MATCHNO, OVER = 2, 1, "versus", 1, false
HOOKS, DRAWN = {}, {}
hook = { add = function(l, n, f) HOOKS[n] = f end }
start = { p = { { t_selected = {} }, { t_selected = {} } } }
function getCharFileName(ref) return DEFS[ref] end
CHARNAMES = {}
-- the select screen's name of a character (its displayname, else its name)
function getCharName(ref) return CHARNAMES[ref] end
function player(n) if STATE[n] then CUR, OPP = n, nil return true end return false end
function enemyNear(i)
  local list = {}
  for pn = 1, 12 do if STATE[pn] and STATE[pn].teamSide ~= STATE[CUR].teamSide then list[#list + 1] = pn end end
  table.sort(list, function(a, b) return math.abs(STATE[a].posX - STATE[CUR].posX) < math.abs(STATE[b].posX - STATE[CUR].posX) end)
  if list[i + 1] then OPP = list[i + 1] return true end
  return false
end
local function S() return STATE[OPP or CUR] end
function isHelper() return false end
-- like Ikemen: our own NoAILevel flag (published as map aai_noai) makes aiLevel() return 0
function aiLevel() if MAPS[CUR] and MAPS[CUR].aai_noai == 1 and NOAI_FLAG ~= false then return 0 end return STATE[CUR].ai end
TIME_LEFT, OPTIONS = nil, {}
function timeRemaining() if TIME_LEFT == nil then error("no timer in this stub run") end return TIME_LEFT end
function isAsserted(f) return (S().asserted or {})[f] == true end
function gameOption(k) local v = OPTIONS[k] if v == nil then error("Invalid argument: " .. tostring(k)) end return v end
function roundState() return RS end
function roundNo() return RNO end
function gameMode(m) if m then return MODE == m end return MODE end
function matchNo() return MATCHNO end
function matchOver() return OVER end
function win() return STATE[CUR].won == true end
function lose() return STATE[CUR].won == false end
function teamSide() return STATE[CUR].teamSide end
function standby() return S().standby == true end
function alive() return S().alive ~= false end
function playerNo() return S().pn end
function name() return S().name end
function getMovelist() return MOVELIST[CUR] or "" end
function var(n) return (S().vars and S().vars[n]) or 0 end
function fvar(n) return (S().fvars and S().fvars[n]) or 0 end
function mapSet(k, v) MAPS[CUR] = MAPS[CUR] or {} MAPS[CUR][k] = v end
function map(k) return (MAPS[CUR] or {})[k] end
function p2BodyDistX() return STATE[CUR].dist or 100 end
function p2BodyDistY() return 0 end
function hitDefVar(k) return S().guardflag end
for _, f in ipairs({ "stateNo", "stateType", "moveType", "ctrl", "time", "life", "lifeMax", "power", "powerMax", "facing",
  "moveHit", "moveGuarded", "moveContact", "inGuardDist", "canRecover", "posX", "dizzy", "redLife" }) do
  _G[f] = function() return S()[f] end
end
function backEdgeDist() return S().backEdge end
function frontEdgeDist() return S().frontEdge end
-- text API (records what would be drawn)
function fontNew(n) return { font = n } end
function textImgNew() return { text = "" } end
function textImgSetFont(ts, f) ts.f = f end
function textImgSetText(ts, t) ts.text = t end
function textImgSetPos(ts, x, y) ts.x, ts.y = x, y end
function textImgSetAlign(ts, a) ts.a = a end
function textImgSetScale() end
function textImgSetColor() end
function textImgSetLocalcoord() end
function textImgDraw(ts) DRAWN[#DRAWN + 1] = ts.text end

STUB = {}
local BASE = { stateNo = 0, stateType = "S", moveType = "I", ctrl = true, time = 0, life = 1000, lifeMax = 1000, power = 0, powerMax = 3000,
  facing = 1, moveHit = 0, moveGuarded = 0, moveContact = 0, inGuardDist = false, backEdge = 300, frontEdge = 300, canRecover = false,
  guardflag = "HA", posX = 300, ai = 8 }
-- list of { pn=, name=, def=, ai=, standby=, alive=, posX=, vars=... }
function STUB.set_slots(list)
  STATE, DEFS, MOVELIST, CHARNAMES = {}, {}, {}, {}
  start.p[1].t_selected, start.p[2].t_selected = {}, {}
  for i, sl in ipairs(list) do
   if sl.sel_only then
    -- a team member who is not a player now (Turns: waits for its turn) - on the select list only
    DEFS[i - 1], CHARNAMES[i - 1] = sl.def, sl.selname or sl.name
    local side = start.p[sl.teamSide or (sl.pn % 2 == 1 and 1 or 2)].t_selected
    side[#side + 1] = { pn = sl.pn, ref = i - 1 }
   else
    local d = {}
    for k, v in pairs(BASE) do d[k] = v end
    for k, v in pairs(sl) do d[k] = v end
    d.teamSide = d.teamSide or (sl.pn % 2 == 1 and 1 or 2)
    d.facing = d.teamSide == 1 and 1 or -1
    d.dist = 100
    STATE[sl.pn] = d
    DEFS[i - 1] = sl.def
    CHARNAMES[i - 1] = sl.selname or sl.name
    local side = start.p[d.teamSide].t_selected
    side[#side + 1] = { pn = sl.selpn or sl.pn, ref = i - 1 }
    if sl.movelist then MOVELIST[sl.pn] = sl.movelist end
   end
  end
end
function STUB.step(n) for _ = 1, n or 1 do HOOKS["adaptive_ai"]() end end
function STUB.round_end(side1_wins, frames)
  RS = 2
  STUB.step(frames or 12)
  for _, s in pairs(STATE) do s.won = (s.teamSide == 1) == side1_wins end
  RS = 3
  STUB.step(3)
  RS = 0
  STUB.step(1)
end

-- setAILevel (redirectable: acts on the current player) - records calls for the tests
AILEVEL_CALLS = {}
function setAILevel(l) STATE[CUR].ai = l AILEVEL_CALLS[#AILEVEL_CALLS + 1] = { CUR, l } end
