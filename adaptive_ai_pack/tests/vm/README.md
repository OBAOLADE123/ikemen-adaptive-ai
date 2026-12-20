# Tests on the real Ikemen GO Lua VM

Ikemen GO embeds **gopher-lua v1.1.0**, which differs from normal Lua in ways that matter
(for example `table.concat` overflows the register stack above ~2,500 pieces). These tests run on that exact VM.

Build the runner once (needs Go 1.21+ and git):

    git clone --depth 1 --branch v1.1.0 https://github.com/yuin/gopher-lua.git lib
    sed -i '/^require/,$d' lib/go.mod        # the library itself has no dependencies
    cd tests/vm/runner && go mod edit -replace github.com/yuin/gopher-lua=../../../lib && go build -o ../glua . && cd ../../..

Then, from the pack root:

    tests/vm/glua tests/vm/test_perf.lua       # per-tick cost
    tests/vm/glua tests/vm/test_persist.lua    # save/load format, slicing, caps, damaged files
    tests/vm/glua tests/vm/test_engine_vm.lua  # several characters in one match, failing saves, legacy import, demo mode
    tests/vm/glua tests/vm/test_paths.lua      # every feature path for thousands of ticks
    tests/vm/glua tests/vm/test_scan.lua       # character scan: loading, cost gating, cancel routes, observer, engine pickup
    tests/vm/glua tests/vm/test_keys.lua       # character keys identical in Python and on the VM, no collisions

Known VM quirk (covered by test_keys): in gopher-lua v1.1.0, reassigning a function *parameter* from a parenthesised call,
`s = (s:gsub(...))`, crashes the VM with a nil-pointer error. The pack avoids that form.
