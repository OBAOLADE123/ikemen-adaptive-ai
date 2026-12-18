-- Adaptive AI :: compatibility with other Ikemen GO builds (v4.0)
-- Ikemen GO 1.0 renamed its Lua triggers to camelCase (stateNo, roundState, moveType...); builds from before (such as the
-- nightly of 2025.11.21 that DCvsSNK Type-R runs on) have them in lower case (stateno, roundstate, movetype). Called by
-- the old names the Adaptive AI found none of them there and switched itself off after 30 errors - it never played.
-- Each trigger the Adaptive AI uses that a build does not have under its own name is given that name here, pointing at
-- the build's own function of the same name in another case. Only missing names are added; nothing is replaced.
local C = {}

-- every engine trigger the Adaptive AI calls by a name with capitals (tests/test_compat.py keeps this list complete)
C.NAMES = {
	"aiLevel", "backEdge", "backEdgeDist", "canRecover", "displayName", "enemyNear", "frontEdge", "frontEdgeDist", "gameMode",
	"gameOption", "getCharFileName", "getMovelist", "hitDefVar", "inGuardDist", "isAsserted", "isHelper", "lifeMax",
	"mapSet", "matchNo", "matchOver", "moveContact", "moveGuarded", "moveHit", "moveType", "p2BodyDistX", "p2BodyDistY",
	"playerNo", "posX", "posY", "powerMax", "redLife", "roundNo", "roundState", "setAILevel", "stateNo", "stateType",
	"teamMode", "teamSide", "timeRemaining"
}

-- names the Adaptive AI can do without (always called through pcall): not reported when a build lacks them
C.OPTIONAL = { getMovelist = true }

C.aliased = {}
C.missing = {}	-- names this build has under no case at all (the parts of the Adaptive AI that use them fail)

function C.install()
	C.aliased, C.missing = {}, {}
	local by_lower
	for _, n in ipairs(C.NAMES) do
		if rawget(_G, n) == nil then
			if not by_lower then
				by_lower = {}
				for k, v in pairs(_G) do
					if type(k) == "string" and type(v) == "function" then
						local lk = string.lower(k)
						if by_lower[lk] == nil then by_lower[lk] = v end
					end
				end
			end
			local f = by_lower[string.lower(n)]
			if f then
				rawset(_G, n, f)
				C.aliased[#C.aliased + 1] = n
			elseif not C.OPTIONAL[n] then
				C.missing[#C.missing + 1] = n
			end
		end
	end
	return C.aliased
end

-- one line for the console: nil when the build has every name as the Adaptive AI writes it
function C.note()
	if #C.aliased == 0 and #C.missing == 0 then return nil end
	local s = ""
	if #C.aliased > 0 then s = "older Ikemen GO build - " .. #C.aliased .. " trigger names mapped to its own spelling" end
	if #C.missing > 0 then
		s = s .. (s ~= "" and "; " or "") .. "this build has no " .. table.concat(C.missing, ", ")
	end
	return s
end

C.install()
return C
