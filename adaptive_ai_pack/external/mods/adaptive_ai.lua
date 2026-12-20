-- Adaptive AI :: Ikemen GO module entry point (auto-loaded from external/mods).
-- Errors are contained and logged (save/adaptive_ai_faults.log); a bug here can never crash a match.
local ok, E = pcall(require, "external.adaptive_ai.engine")
if not ok then
	print("[AdaptiveAI] failed to load: " .. tostring(E))
	return
end

local consecutive, total = 0, 0
hook.add("loop", "adaptive_ai", function()
	if consecutive >= 30 then return end
	local good, err = xpcall(E.step, function(e) return tostring(e) .. "\n" .. (debug and debug.traceback and debug.traceback("", 2) or "") end)
	if good then
		consecutive = 0
		return
	end
	consecutive, total = consecutive + 1, total + 1
	pcall(E.fault, "runtime error (" .. consecutive .. " in a row, " .. total .. " total): " .. tostring(err))
	if consecutive >= 30 then
		pcall(E.fault, "too many errors in a row - Adaptive AI is switched off for this session")
		pcall(E.release_all)
	end
end)
print("[AdaptiveAI] module loaded")
if E.compat and E.compat.note then
	local okn, note = pcall(E.compat.note)
	if okn and note then
		print("[AdaptiveAI] " .. note)
	end
end
