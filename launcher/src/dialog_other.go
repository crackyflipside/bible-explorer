//go:build !windows

package main

// Stand-ins for the Windows dialogs, used by the tests on Linux. Each is a variable so tests can script the answers.

var (
	choiceAnswer = ""
	yesNoAnswer  = false
	retryAnswer  = false
)

func nativeChoiceDialog() string            { return choiceAnswer }
func nativeAskYesNo(text string) bool       { return yesNoAnswer }
func nativeAskRetryCancel(text string) bool { return retryAnswer }

type progressWindow struct{ cancel bool }

func startProgress() *progressWindow                              { return &progressWindow{} }
func (pw *progressWindow) update(stage string, done, total int64) {}
func (pw *progressWindow) close()                                 {}
func (pw *progressWindow) cancelled() bool                        { return pw.cancel }
