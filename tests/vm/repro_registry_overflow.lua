-- Shows why saving broke in the real game: on gopher-lua v1.1.0 table.concat fails above ~2,500 pieces.
for _, n in ipairs({500, 2000, 2400, 2600, 5000, 20000}) do
  local t = {}
  for i = 1, n do t[i] = "x" end
  local ok, err = pcall(table.concat, t)
  print("table.concat of", n, "pieces:", ok and "ok" or ("FAILED: " .. tostring(err)))
end
-- the chunked approach
local t = {}
for i = 1, 200000 do t[i] = "x" end
local parts = {}
for i = 1, #t, 200 do parts[#parts+1] = table.concat(t, "", i, math.min(i+199, #t)) end
local ok, err = pcall(table.concat, parts)
print("chunked 200k pieces:", ok and "ok" or err, #parts, "chunks")
