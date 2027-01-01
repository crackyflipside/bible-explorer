//go:build !windows

package main

// Stand-ins so the logic can be built and tested on Linux. The shipped program is the Windows build.

import (
	"fmt"
	"os"
	"os/exec"
	"strconv"
	"strings"
	"syscall"
)

const (
	mbInfo  = 0x40
	mbWarn  = 0x30
	mbError = 0x10
)

func hideCmd(cmd *exec.Cmd) {}

func nativeMsgBox(title, text string, kind uint32) { fmt.Fprintf(os.Stderr, "[%s] %s\n", title, text) }

func procStat(pid int) (ppid int, start uint64, ok bool) {
	b, err := os.ReadFile("/proc/" + strconv.Itoa(pid) + "/stat")
	if err != nil {
		return 0, 0, false
	}
	s := string(b)
	i := strings.LastIndexByte(s, ')')
	if i < 0 {
		return 0, 0, false
	}
	f := strings.Fields(s[i+1:])
	if len(f) < 20 || f[0] == "Z" {
		return 0, 0, false
	}
	ppid, _ = strconv.Atoi(f[1])
	start, _ = strconv.ParseUint(f[19], 10, 64)
	return ppid, start, true
}

func procInfo(pid int) (exe string, created uint64, running bool) {
	_, st, ok := procStat(pid)
	if !ok {
		return "", 0, false
	}
	exe, err := os.Readlink("/proc/" + strconv.Itoa(pid) + "/exe")
	if err != nil {
		return "", 0, false
	}
	return exe, st, true
}

func killPID(pid int) error { return syscall.Kill(pid, syscall.SIGKILL) }

func childPIDs(pid int) []int {
	ents, _ := os.ReadDir("/proc")
	var out []int
	for _, e := range ents {
		if n, err := strconv.Atoi(e.Name()); err == nil {
			if pp, _, ok := procStat(n); ok && pp == pid {
				out = append(out, n)
			}
		}
	}
	return out
}

func singleInstance(name string) bool { return true }

func lookPath(name string) (string, error) { return exec.LookPath(name) }
