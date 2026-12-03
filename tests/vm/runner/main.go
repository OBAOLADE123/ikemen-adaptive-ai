package main

import (
	"fmt"
	"os"

	lua "github.com/yuin/gopher-lua"
)

// Runs a Lua file in a default state, exactly like Ikemen GO (src/system.go: lua.NewState()).
func main() {
	l := lua.NewState()
	defer l.Close()
	arr := l.NewTable()
	for i, a := range os.Args[2:] {
		arr.RawSetInt(i+1, lua.LString(a))
	}
	l.SetGlobal("ARGS", arr)
	if err := l.DoFile(os.Args[1]); err != nil {
		fmt.Println("LUA ERROR:", err)
		os.Exit(1)
	}
}
