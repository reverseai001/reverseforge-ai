-- Original cases for the benchmark. Every line of output depends on work of the interpreter.
local function show(...) print(select("#", ...), ...) end
show(("ab"):rep(5, "-"), pcall(string.rep, "x", 1 << 62))
show(tonumber("7f", 16), tonumber("zz", 36), tonumber("8", 8), tonumber("  0x1p4  "), pcall(tonumber, "1", 99))
show(load("do goto x; local a; ::x:: print(a) end")); show(load("return [[a\nb]]")()); show(load("return [==[never"))
local d = string.dump(function(a, b) return a * b + 1 end); show(load(d, "d", "b")(6, 7)); show(load(d:sub(1, 20), "d", "b")); show(load("\27Luaxyz", "d", "b"))
local function deep(n) return n == 0 and 0 or 1 + deep(n - 1) end
show(deep(5000)); show(pcall(function() local function f() return 1 + f() end return f() end) == false)
show(string.format("%q %q %q %5.2f|%-8s|%x", 1 / 3, "a\n\0b\"", math.mininteger, 3.14159, "hi", 255)); show(pcall(string.format, "%q", {}))
local t = {}; for i = 1, 200 do t[i] = (i * 7919) % 1009 end; table.sort(t); local ok = true; for i = 2, #t do ok = ok and t[i - 1] <= t[i] end
show(ok, t[1], t[200], table.concat(t, ",", 1, 5)); show(pcall(table.sort, { 3, 1, 2, 5, 4, 9, 8, 7, 6, 0 }, function() return true end) == false)
show(("hello world"):find("o w"), ("k=v; x=y"):gsub("(%w+)=(%w+)", "%2=%1"), ("%d"):match("%%d"), pcall(string.find, "a", "[a")); show(("x"):byte(), utf8.char(228, 8364, 128512), utf8.len("äöü"))
show(string.unpack("<i4 z s1", string.pack("<i4 z s1", -5, "abc", "de"))); show(math.type(3 // 1), 7 // 2, -7 // 2, -7 % 3, 7.5 % -2, 1 << 63, "10" + 5, 2 ^ 0.5)
local co = coroutine.wrap(function(a) for i = 1, 3 do a = a + coroutine.yield(a * i) end return "end" end); show(co(1), co(2), co(3), co(4))
local m = setmetatable({}, { __index = function(_, k) return k .. "!" end, __call = function(_, x) return x * 2 end, __lt = function() return true end, __concat = function() return "cat" end, __close = function() print("closed") end })
show(m.foo, m(21), m < m, m .. "x"); do local c <close> = m end
show(select("#", table.unpack({ 1, nil, 3 }, 1, 3)), next({}), rawlen({ 1, 2 }), rawequal(t, t)); show(select(2, pcall(error, { code = 5 })).code); show(xpcall(function() local x = nil; return x.y end, function(e) return (e:gsub("^.-:%d+: ", "")) end))
collectgarbage("generational"); for i = 1, 2000 do local g = { i, tostring(i) } end; collectgarbage("incremental"); collectgarbage(); local w = setmetatable({}, { __mode = "k" }); w[{}] = 1; collectgarbage(); show(next(w))
for a, b in pairs({ 10, 20, x = 30 }) do io.write(a, "=", b, " ") end; print(); show(os.time({ year = 2020, month = 1, day = 2, hour = 12 }) - os.time({ year = 2020, month = 1, day = 1, hour = 12 }))
