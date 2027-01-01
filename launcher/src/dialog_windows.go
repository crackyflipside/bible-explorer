//go:build windows

package main

// Windows dialogs: the browser choice (task dialog with two command buttons), yes/no questions, and the download progress window.

import (
	"fmt"
	"runtime"
	"sync"
	"time"
	"sync/atomic"
	"syscall"
	"unsafe"

	"golang.org/x/sys/windows"
)

var (
	user32   = windows.NewLazySystemDLL("user32.dll")
	comctl32 = windows.NewLazySystemDLL("comctl32.dll")
	kernel32 = windows.NewLazySystemDLL("kernel32.dll")

	pTaskDialogIndirect = comctl32.NewProc("TaskDialogIndirect")
	pCreateWindowExW    = user32.NewProc("CreateWindowExW")
	pDefWindowProcW     = user32.NewProc("DefWindowProcW")
	pRegisterClassExW   = user32.NewProc("RegisterClassExW")
	pDestroyWindow      = user32.NewProc("DestroyWindow")
	pShowWindow         = user32.NewProc("ShowWindow")
	pGetMessageW        = user32.NewProc("GetMessageW")
	pTranslateMessage   = user32.NewProc("TranslateMessage")
	pDispatchMessageW   = user32.NewProc("DispatchMessageW")
	pPostMessageW       = user32.NewProc("PostMessageW")
	pSendMessageW       = user32.NewProc("SendMessageW")
	pSetWindowTextW     = user32.NewProc("SetWindowTextW")
	pPostQuitMessage    = user32.NewProc("PostQuitMessage")
	pGetSystemMetrics   = user32.NewProc("GetSystemMetrics")
	pGetModuleHandleW   = kernel32.NewProc("GetModuleHandleW")
	pInitCommonControls = comctl32.NewProc("InitCommonControls")
)

func utf16(s string) *uint16 { p, _ := windows.UTF16PtrFromString(s); return p }

// ---------------------------------------------------------------- choice dialog

type taskDialogButton struct {
	id   int32
	text *uint16
}

type taskDialogConfig struct {
	cbSize                  uint32
	hwndParent              uintptr
	hInstance               uintptr
	dwFlags                 uint32
	dwCommonButtons         uint32
	pszWindowTitle          *uint16
	pszMainInstruction      *uint16
	pszContent              *uint16
	cButtons                uint32
	pButtons                *taskDialogButton
	nDefaultButton          int32
	cRadioButtons           uint32
	pRadioButtons           *taskDialogButton
	nDefaultRadioButton     int32
	pszVerificationText     *uint16
	pszExpandedInformation  *uint16
	pszExpandedControlText  *uint16
	pszCollapsedControlText *uint16
	hFooterIcon             uintptr
	pszFooter               *uint16
	pfCallback              uintptr
	lpCallbackData          uintptr
	cxWidth                 uint32
}

const (
	tdfAllowDialogCancellation = 0x0008
	tdfUseCommandLinks         = 0x0010
	tdfPositionRelativeToWin   = 0x1000
	idDefaultBrowser           = 101
	idPrivateBrowser           = 102
)

// nativeChoiceDialog asks on first start (or with --choose-browser). Returns "default", "private" or "" (closed).
func nativeChoiceDialog() string {
	buttons := []taskDialogButton{
		{idDefaultBrowser, utf16("Use my default browser\nOpens Bible Explorer in the browser Windows already uses (any browser).")},
		{idPrivateBrowser, utf16("Use a private open-source browser\nungoogled-chromium kept inside the Bible Explorer folder, with its own profile there. Downloaded (about 196 MB) and checked with SHA256 if it is not there yet; Firefox is used if it is installed and the download is declined.")},
	}
	cfg := taskDialogConfig{
		dwFlags:            tdfAllowDialogCancellation | tdfUseCommandLinks | tdfPositionRelativeToWin,
		pszWindowTitle:     utf16(appTitle),
		pszMainInstruction: utf16("Which browser should open Bible Explorer?"),
		pszContent:         utf16("You can change this later in Settings, or by starting \"Bible Explorer.exe\" with --choose-browser. The choice is saved in config\\launcher.json inside the Bible Explorer folder."),
		cButtons:           uint32(len(buttons)),
		pButtons:           &buttons[0],
		nDefaultButton:     idPrivateBrowser,
		cxWidth:            260,
	}
	cfg.cbSize = uint32(unsafe.Sizeof(cfg))
	var pressed int32
	hr, _, _ := pTaskDialogIndirect.Call(uintptr(unsafe.Pointer(&cfg)), uintptr(unsafe.Pointer(&pressed)), 0, 0)
	runtime.KeepAlive(buttons)
	if hr != 0 {
		// task dialog unavailable: fall back to Yes/No
		r, _ := windows.MessageBox(0, utf16("Open Bible Explorer in a private open-source browser (ungoogled-chromium in the app folder)?\n\nYes = private open-source browser\nNo = my default browser"), utf16(appTitle), 0x04|0x20|mbForeground)
		if r == 6 {
			return "private"
		}
		if r == 7 {
			return "default"
		}
		return ""
	}
	switch pressed {
	case idDefaultBrowser:
		return "default"
	case idPrivateBrowser:
		return "private"
	}
	return ""
}

// nativeAskYesNo: a Yes/No question. Returns true for Yes.
func nativeAskYesNo(text string) bool {
	r, _ := windows.MessageBox(0, utf16(text), utf16(appTitle), 0x04|0x20|mbForeground)
	return r == 6
}

// nativeAskRetryCancel: returns true for Retry.
func nativeAskRetryCancel(text string) bool {
	r, _ := windows.MessageBox(0, utf16(text), utf16(appTitle), 0x05|0x10|mbForeground) // MB_RETRYCANCEL
	return r == 4
}

// ---------------------------------------------------------------- progress window

const (
	wmDestroy  = 0x0002
	wmClose    = 0x0010
	wmCommand  = 0x0111
	wmApp      = 0x8000
	wmProgress = wmApp + 1
	wmDone     = wmApp + 2
	pbmSetRange32 = 0x0406
	pbmSetPos     = 0x0402
	wsChild       = 0x40000000
	wsVisible     = 0x10000000
	wsCaption     = 0x00C00000
	wsSysMenu     = 0x00080000
	idCancelBtn   = 2
)

type wndClassEx struct {
	cbSize     uint32
	style      uint32
	wndProc    uintptr
	clsExtra   int32
	wndExtra   int32
	hInstance  uintptr
	hIcon      uintptr
	hCursor    uintptr
	background uintptr
	menuName   *uint16
	className  *uint16
	iconSm     uintptr
}

type winMsg struct {
	hwnd    uintptr
	message uint32
	wParam  uintptr
	lParam  uintptr
	time    uint32
	pt      struct{ x, y int32 }
}

type progressWindow struct {
	hwnd, bar, label uintptr
	cancel           atomic.Bool
	finished         atomic.Bool
	mu               sync.Mutex
	done, total      int64
	stage            string
	closed           chan struct{}
}

var activeProgress atomic.Pointer[progressWindow]

func progressWndProc(hwnd uintptr, msg uint32, wp, lp uintptr) uintptr {
	pw := activeProgress.Load()
	switch msg {
	case wmProgress:
		if pw != nil {
			pw.mu.Lock()
			d, t, s := pw.done, pw.total, pw.stage
			pw.mu.Unlock()
			if t <= 0 {
				t = 1
			}
			pSendMessageW.Call(pw.bar, pbmSetRange32, 0, 1000)
			pSendMessageW.Call(pw.bar, pbmSetPos, uintptr(d*1000/t), 0)
			txt := s
			if s == "download" {
				txt = fmt.Sprintf("Downloading ungoogled-chromium: %.1f MB of %.1f MB", float64(d)/1048576, float64(t)/1048576)
			} else if s == "extract" {
				txt = fmt.Sprintf("Extracting: %d%%", d*100/t)
			} else if s == "verify" {
				txt = "Checking the download (SHA256)..."
			}
			if pw.cancel.Load() {
				txt = "Cancelling..."
			}
			pSetWindowTextW.Call(pw.label, uintptr(unsafe.Pointer(utf16(txt))))
		}
		return 0
	case wmDone:
		if pw != nil {
			pw.finished.Store(true)
		}
		pDestroyWindow.Call(hwnd)
		return 0
	case wmCommand:
		if wp&0xffff == idCancelBtn && pw != nil {
			pw.cancel.Store(true)
			pPostMessageW.Call(hwnd, wmProgress, 0, 0)
		}
		return 0
	case wmClose:
		if pw != nil {
			pw.cancel.Store(true)
			pPostMessageW.Call(hwnd, wmProgress, 0, 0)
		}
		return 0
	case wmDestroy:
		pPostQuitMessage.Call(0)
		return 0
	}
	r, _, _ := pDefWindowProcW.Call(hwnd, uintptr(msg), wp, lp)
	return r
}

// startProgress opens the progress window on its own locked OS thread and returns it.
func startProgress() *progressWindow {
	pw := &progressWindow{closed: make(chan struct{})}
	activeProgress.Store(pw)
	go func() {
		runtime.LockOSThread()
		defer runtime.UnlockOSThread()
		defer close(pw.closed)
		pInitCommonControls.Call()
		hInst, _, _ := pGetModuleHandleW.Call(0)
		cls := utf16("BibleExplorerProgress")
		wc := wndClassEx{wndProc: syscall.NewCallback(progressWndProc), hInstance: hInst, background: 16 /* COLOR_BTNFACE+1 */, className: cls}
		wc.cbSize = uint32(unsafe.Sizeof(wc))
		pRegisterClassExW.Call(uintptr(unsafe.Pointer(&wc)))
		sw, _, _ := pGetSystemMetrics.Call(0)
		sh, _, _ := pGetSystemMetrics.Call(1)
		w, h := 460, 150
		x, y := (int(sw)-w)/2, (int(sh)-h)/2
		hwnd, _, _ := pCreateWindowExW.Call(0, uintptr(unsafe.Pointer(cls)), uintptr(unsafe.Pointer(utf16("Bible Explorer: installing the open-source browser"))),
			wsCaption|wsSysMenu|wsVisible, uintptr(x), uintptr(y), uintptr(w), uintptr(h), 0, 0, hInst, 0)
		pw.hwnd = hwnd
		pw.label, _, _ = pCreateWindowExW.Call(0, uintptr(unsafe.Pointer(utf16("STATIC"))), uintptr(unsafe.Pointer(utf16("Starting download..."))),
			wsChild|wsVisible, 16, 16, 420, 24, hwnd, 0, hInst, 0)
		pw.bar, _, _ = pCreateWindowExW.Call(0, uintptr(unsafe.Pointer(utf16("msctls_progress32"))), 0,
			wsChild|wsVisible, 16, 46, 420, 22, hwnd, 0, hInst, 0)
		pCreateWindowExW.Call(0, uintptr(unsafe.Pointer(utf16("BUTTON"))), uintptr(unsafe.Pointer(utf16("Cancel"))),
			wsChild|wsVisible, 350, 80, 86, 26, hwnd, idCancelBtn, hInst, 0)
		var m winMsg
		for {
			r, _, _ := pGetMessageW.Call(uintptr(unsafe.Pointer(&m)), 0, 0, 0)
			if int32(r) <= 0 {
				return
			}
			pTranslateMessage.Call(uintptr(unsafe.Pointer(&m)))
			pDispatchMessageW.Call(uintptr(unsafe.Pointer(&m)))
		}
	}()
	return pw
}

func (pw *progressWindow) update(stage string, done, total int64) {
	pw.mu.Lock()
	pw.stage, pw.done, pw.total = stage, done, total
	pw.mu.Unlock()
	if pw.hwnd != 0 {
		pPostMessageW.Call(pw.hwnd, wmProgress, 0, 0)
	}
}

func (pw *progressWindow) close() {
	for i := 0; i < 200 && pw.hwnd == 0; i++ {
		time.Sleep(10 * time.Millisecond)
	}
	if pw.hwnd != 0 {
		pPostMessageW.Call(pw.hwnd, wmDone, 0, 0)
	}
	<-pw.closed
}
