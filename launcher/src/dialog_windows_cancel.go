//go:build windows

package main

func (pw *progressWindow) cancelled() bool { return pw.cancel.Load() }
